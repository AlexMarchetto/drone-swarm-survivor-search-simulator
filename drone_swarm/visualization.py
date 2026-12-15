"""Composants graphiques de l'interface Solara : la carte de la ville et le tableau de bord.

La carte est dessinée « à la main » avec matplotlib plutôt qu'avec le composant de grille
générique de Mesa : on peut ainsi afficher ce qui fait l'intérêt du modèle (zones
explorées, liens radio, cibles visées, état de découverte des survivants).
"""

import numpy as np
import solara
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from mesa.visualization.utils import update_counter

from drone_swarm.config import TICK_S

# Couleur d'un drone selon son comportement actif (subsomption)
STATE_COLORS = {
    "exploring": "#1f77b4",    # bleu
    "returning": "#ff7f0e",    # orange
    "charging": "#2ca02c",     # vert
}
STATE_LABELS = {"exploring": "en exploration", "returning": "retour à la base", "charging": "en recharge"}

# Fond de carte : 0 = inconnu, 1 = exploré par au moins un drone, 2 = ruines (zone interdite)
BACKGROUND = ListedColormap(["#ececec", "#cfe6ff", "#4d4d4d"])


def draw_city(ax, model) -> None:
    """Dessine l'état courant de la simulation sur des axes matplotlib."""
    city = model.city
    width, height = city.width, city.height

    # 1. Fond : inconnu / exploré / ruines
    fond = np.zeros((height, width))
    explorees = set().union(*(drone.explored for drone in model.drones))
    for x, y in explorees:
        fond[y, x] = 1
    for x, y in city.obstacles:
        fond[y, x] = 2
    ax.imshow(fond, origin="lower", cmap=BACKGROUND, vmin=0, vmax=2,
              extent=(-0.5, width - 0.5, -0.5, height - 0.5), zorder=0)

    # 2. La base (zone de survie)
    bx, by = city.base
    ax.add_patch(Rectangle((bx - 0.5, by - 0.5), 1, 1, fill=False,
                           edgecolor="#2ca02c", linewidth=2.5, zorder=3))

    # 3. Liens radio entre drones à portée (si la communication est activée)
    if model.network.enabled:
        for i, a in enumerate(model.drones):
            for b in model.drones[i + 1:]:
                if a.position != b.position and model.network.in_range(a.position, b.position):
                    ax.plot([a.position[0], b.position[0]], [a.position[1], b.position[1]],
                            color="#9467bd", linewidth=1, alpha=0.6, zorder=2)

    # 4. Cible visée par chaque drone en exploration (pointillés)
    for drone in model.drones:
        if drone.state == "exploring" and drone.target is not None:
            ax.plot([drone.position[0], drone.target[0]], [drone.position[1], drone.target[1]],
                    linestyle=":", color=STATE_COLORS["exploring"], linewidth=1, alpha=0.7, zorder=2)

    # 5. Survivants : rouge = pas encore trouvé, jaune = trouvé, vert = rapporté à la base
    #    (les trois états de découverte de la figure 3 de l'article)
    for survivor in model.survivors:
        sx, sy = survivor.cell.coordinate
        if survivor.reported_at is not None:
            ax.scatter(sx, sy, marker="o", s=90, color="#2ca02c", edgecolors="black", zorder=4)
        elif survivor.found_at is not None:
            ax.scatter(sx, sy, marker="o", s=90, color="#ffd92f", edgecolors="black", zorder=4)
        else:
            ax.scatter(sx, sy, marker="X", s=90, color="#d62728", zorder=4)

    # 6. Drones, colorés selon leur comportement actif
    for drone in model.drones:
        x, y = drone.position
        ax.scatter(x, y, marker="^", s=140, color=STATE_COLORS[drone.state],
                   edgecolors="black", linewidths=0.8, zorder=5)
    a_la_base = sum(drone.position == city.base for drone in model.drones)
    if a_la_base > 1:
        ax.annotate(f"×{a_la_base}", (bx, by), xytext=(8, 8), textcoords="offset points",
                    fontsize=9, fontweight="bold", zorder=6)

    # 7. Mise en forme
    ax.set_title(f"Tick {model.steps} — {model.steps * TICK_S // 60} min de recherche",
                 fontsize=11)
    ax.set_xlim(-0.5, width - 0.5)
    ax.set_ylim(-0.5, height - 0.5)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.legend(handles=legend_handles(), loc="upper left", bbox_to_anchor=(1.01, 1),
              fontsize=8, frameon=False)


def legend_handles() -> list:
    """Éléments de la légende de la carte."""
    drones = [Line2D([], [], marker="^", linestyle="", markersize=9, markeredgecolor="black",
                     color=color, label=f"drone {STATE_LABELS[state]}")
              for state, color in STATE_COLORS.items()]
    survivants = [
        Line2D([], [], marker="X", linestyle="", markersize=9, color="#d62728", label="survivant non trouvé"),
        Line2D([], [], marker="o", linestyle="", markersize=9, color="#ffd92f",
               markeredgecolor="black", label="survivant trouvé"),
        Line2D([], [], marker="o", linestyle="", markersize=9, color="#2ca02c",
               markeredgecolor="black", label="survivant rapporté à la base"),
    ]
    zones = [
        Patch(facecolor="#cfe6ff", label="zone explorée"),
        Patch(facecolor="#4d4d4d", label="ruines (vol interdit)"),
        Patch(facecolor="none", edgecolor="#2ca02c", linewidth=2, label="base"),
        Line2D([], [], color="#9467bd", label="lien radio"),
        Line2D([], [], color=STATE_COLORS["exploring"], linestyle=":", label="cible visée"),
    ]
    return drones + survivants + zones


def status_text(model) -> str:
    """Résumé de la situation, en Markdown."""
    total = len(model.survivors)
    etats = {state: sum(d.state == state for d in model.drones) for state in STATE_COLORS}
    if model.n_found() == total:
        fin = model.finished_at if model.finished_at is not None else model.steps
        issue = (f"✅ **Mission terminée** : les {total} survivants ont été trouvés en "
                 f"{fin} ticks ({fin * TICK_S // 60} min).")
    elif not model.running:
        issue = (f"⏹️ **Limite de simulation atteinte** ({model.steps} ticks) : "
                 f"{model.n_found()} survivants sur {total} trouvés.")
    else:
        issue = "🔎 Recherche en cours…"
    comm = (f"activée, portée {model.params.comm_range} cases" if model.params.comm_enabled
            else "désactivée")
    return "\n".join([
        issue,
        "",
        f"- Survivants trouvés : **{model.n_found()} / {total}** "
        f"(rapportés à la base : {model.n_reported()})",
        f"- Zone explorée : **{model.coverage():.0%}**",
        f"- Drones : {etats['exploring']} en exploration, {etats['returning']} en retour, "
        f"{etats['charging']} en recharge",
        f"- Communication : {comm} — {model.network.messages_delivered} messages reçus",
        f"- Déplacements bloqués (anti-collision) : {model.blocked_moves}",
        f"- Exécution : {'coroutines asyncio' if model.params.async_mode else 'séquentielle'}",
        "",
        parameters_text(model.params),
    ])


def parameters_text(p) -> str:
    """Rappel des paramètres de la simulation (Solara n'affiche pas la valeur des curseurs)."""
    return (f"*Paramètres : graine {p.seed}, grille {p.width}×{p.height}, {p.n_drones} drones, "
            f"{p.n_survivors} survivants, ruines {p.obstacle_ratio:.0%}, "
            f"portée radio {p.comm_range} cases, détection {p.detection_radius}, "
            f"stratégie {p.strategy}.*")


@solara.component
def CityMap(model):
    """Composant Solara : la carte, redessinée à chaque tick."""
    update_counter.get()          # abonne le composant aux mises à jour de la simulation
    fig = Figure(figsize=(8, 6))
    ax = fig.subplots()
    draw_city(ax, model)
    solara.FigureMatplotlib(fig, bbox_inches="tight")


@solara.component
def Status(model):
    """Composant Solara : le tableau de bord textuel."""
    update_counter.get()
    solara.Markdown(status_text(model))
