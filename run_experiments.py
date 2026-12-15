"""Étape 6 : lance les expériences et produit les graphiques et tableaux de résultats.

Lancement, depuis la racine du dépôt (avec le .venv activé) :
    python run_experiments.py                  # tout (≈ 20 min avec tous les cœurs)
    python run_experiments.py --quick          # essai rapide (10 graines)
    python run_experiments.py --plots-only     # refait les graphiques depuis results/*.csv.gz

Chaque simulation tourne jusqu'à ce que les 10 survivants soient trouvés : on compare la
durée de la mission. Résultats dans results/ (ignoré par git) :
    found_vs_time.png       % de survivants trouvés au cours du temps (2 échelles)
    missions_completed.png  % de missions terminées au cours du temps (2 échelles)
    comm_range.png          durée de la mission selon la portée radio (échelle 1)
    n_drones.png            durée selon le nombre de drones, avec et sans communication (échelle 1)
    resultats.txt           tableaux de résultats
"""

import argparse
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from drone_swarm.experiments import (  # noqa: E402
    SCALES, completion_curve, duration_stats, found_curve, pad_runs, run_batch, run_scale,
    summary,
)

RESULTS = Path(__file__).resolve().parent / "results"
# Limites de sécurité, en ticks : bien au-delà des durées observées, elles ne servent que
# pour les cartes où un survivant est hors de portée de la batterie
HORIZON = {"sim1": 2000, "sim2": 5000}
COMM_RANGES = [1, 2, 3, 5, 8, 13, 161]        # balayage de la portée (échelle 1), en cases
N_DRONES = [1, 2, 3, 5, 8, 12]                # balayage du nombre de drones (échelle 1)

# Palette catégorielle (ordre fixe, validée daltonisme) : une couleur par configuration
COLORS = ["#257de0", "#f47230", "#00b894"]
TEXT, GRID = "#333333", "#e5e5e5"


# ---------------------------------------------------------------------------
# Expériences
# ---------------------------------------------------------------------------

def experiment_scales(seeds1, seeds2, processes):
    """Expérience principale : 3 configurations de communication × 2 échelles."""
    out = {}
    for name, seeds in [("sim1", seeds1), ("sim2", seeds2)]:
        t0 = time.time()
        out[name] = run_scale(SCALES[name], seeds, HORIZON[name], processes, progress=True)
        print(f"{name} : {len(seeds)} graines × 3 configurations en {time.time() - t0:.0f} s")
    return out


def experiment_comm_range(seeds, processes):
    """Échelle 1 : durée de la mission selon la portée radio (0 = sans communication)."""
    scale, horizon = SCALES["sim1"], HORIZON["sim1"]
    off = run_batch({**scale.params(), "comm_enabled": False, "comm_range": 0},
                    seeds, horizon, processes, progress=True)
    on = run_batch({**scale.params(), "comm_enabled": True, "comm_range": COMM_RANGES},
                   seeds, horizon, processes, progress=True)
    df = pd.concat([off, on], ignore_index=True)
    df["portee"] = df["comm_range"].where(df["comm_enabled"], 0)
    return df.assign(config="range")


def experiment_n_drones(seeds, processes):
    """Échelle 1 : nombre de drones, sans communication et avec communication locale."""
    scale, horizon = SCALES["sim1"], HORIZON["sim1"]
    configs = list(scale.comm_configs().items())[:2]          # sans / locale
    frames = []
    for config, comm in configs:
        df = run_batch({**scale.params(), **comm, "n_drones": N_DRONES},
                       seeds, horizon, processes, progress=True)
        frames.append(df.assign(config=config))
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------
# Graphiques
# ---------------------------------------------------------------------------

def style(ax, xlabel, ylabel):
    """Axes discrets : grille horizontale claire, pas de cadre haut/droite."""
    ax.set_xlabel(xlabel, color=TEXT)
    ax.set_ylabel(ylabel, color=TEXT)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(colors=TEXT)


def display_limit(df, name):
    """Fin de l'axe du temps : 2,5 × la plus longue durée médiane (sans dépasser la limite)."""
    medians = duration_stats(df)["median"]
    return int(min(HORIZON[name], 2.5 * medians.max()))


def plot_found_vs_time(data, path):
    """Moyenne du % trouvé au cours du temps, avec la bande 10 %–90 % des simulations."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for ax, (name, df) in zip(axes, data.items()):
        scale, limit = SCALES[name], display_limit(df, name)
        curves = found_curve(pad_runs(df, limit))
        for color, config in zip(COLORS, scale.comm_configs()):
            c = curves[curves["config"] == config]
            t = scale.minutes(c["Step"])
            ax.fill_between(t, c["q10"], c["q90"], color=color, alpha=0.12, linewidth=0)
            ax.plot(t, c["mean"], color=color, linewidth=2, label=config)
        ax.set_xlim(0, scale.minutes(limit))
        ax.set_ylim(0, 102)
        ax.set_title(scale.label, fontsize=10, color=TEXT)
        style(ax, "temps de recherche (min)", "survivants trouvés (%)")
        ax.legend(loc="lower right", fontsize=8, frameon=False)
    fig.suptitle("Survivants trouvés au cours du temps (moyenne, bande = 10 %–90 % des simulations)",
                 fontsize=11, color=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_missions_completed(data, path):
    """% de missions terminées (10/10 trouvés) au cours du temps ; à 50 % : la durée médiane."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for ax, (name, df) in zip(axes, data.items()):
        scale, limit = SCALES[name], display_limit(df, name)
        curve = completion_curve(df, range(0, limit + 1, max(1, limit // 300)))
        for color, config in zip(COLORS, scale.comm_configs()):
            c = curve[curve["config"] == config]
            ax.plot(scale.minutes(c["tick"]), 100 * c["completed"], color=color,
                    linewidth=2, label=config)
        ax.axhline(50, color=TEXT, linestyle="--", linewidth=1)
        ax.annotate("durée médiane", (0, 50), xytext=(4, 4), textcoords="offset points",
                    fontsize=8, color=TEXT)
        ax.set_xlim(0, scale.minutes(limit))
        ax.set_ylim(0, 102)
        ax.set_title(scale.label, fontsize=10, color=TEXT)
        style(ax, "temps de recherche (min)", "missions terminées (%)")
        ax.legend(loc="lower right", fontsize=8, frameon=False)
    fig.suptitle("Missions terminées (10 survivants sur 10) au cours du temps",
                 fontsize=11, color=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_duration_vs(ax, stats, x, color, label=None, annotate=False):
    """Durée médiane (ligne) et quartiles Q1–Q3 (bande), en secondes (échelle 1)."""
    def seconds(ticks):
        return ticks * SCALES["sim1"].tick_s
    ax.fill_between(x, seconds(stats["q25"]), seconds(stats["q75"]), color=color,
                    alpha=0.15, linewidth=0)
    ax.plot(x, seconds(stats["median"]), color=color, linewidth=2, marker="o",
            markersize=8, label=label)
    if annotate:
        for xi, v in zip(x, seconds(stats["median"])):
            ax.annotate(f"{v:.0f} s", (xi, v), xytext=(0, 8), textcoords="offset points",
                        ha="center", fontsize=8, color=TEXT)


def plot_comm_range(df, path):
    stats = duration_stats(df, by="portee").sort_index()
    labels = ["sans"] + [str(r) for r in stats.index[1:]]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = list(range(len(stats)))
    plot_duration_vs(ax, stats, x, COLORS[0], annotate=True)
    ax.set_xticks(x, labels)
    ax.set_ylim(bottom=0)
    style(ax, "portée radio (cases de 5 m)", "durée de la mission (s)")
    ax.set_title("Échelle 1 : durée de la mission selon la portée radio\n"
                 "(médiane, bande = 50 % central des simulations)", fontsize=11, color=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_n_drones(df, path):
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for color, (config, sub) in zip(COLORS, df.groupby("config", sort=False)):
        stats = duration_stats(sub, by="n_drones").sort_index()
        plot_duration_vs(ax, stats, stats.index, color, label=config)
    ax.set_xticks(N_DRONES)
    ax.set_ylim(bottom=0)
    style(ax, "nombre de drones", "durée de la mission (s)")
    ax.legend(loc="upper right", fontsize=8, frameon=False)
    ax.set_title("Échelle 1 : durée de la mission selon le nombre de drones\n"
                 "(médiane, bande = 50 % central des simulations)", fontsize=11, color=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Programme principal
# ---------------------------------------------------------------------------

def save(df, name):
    df.to_csv(RESULTS / f"{name}.csv.gz", index=False)


def load(name):
    return pd.read_csv(RESULTS / f"{name}.csv.gz")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, default=100, help="graines par configuration (échelle 1)")
    parser.add_argument("--seeds-sim2", type=int, default=50, help="graines par configuration (échelle 2)")
    parser.add_argument("--processes", type=int, default=None, help="processus (défaut : tous les cœurs)")
    parser.add_argument("--quick", action="store_true", help="essai rapide avec 10 graines")
    parser.add_argument("--plots-only", action="store_true", help="refait les graphiques sans simuler")
    args = parser.parse_args()
    if args.quick:
        args.seeds = args.seeds_sim2 = 10
    RESULTS.mkdir(exist_ok=True)

    if args.plots_only:
        scales = {name: load(name) for name in SCALES}
        ranges, drones = load("comm_range"), load("n_drones")
    else:
        scales = experiment_scales(range(args.seeds), range(args.seeds_sim2), args.processes)
        for name, df in scales.items():
            save(df, name)
        ranges = experiment_comm_range(range(args.seeds), args.processes)
        save(ranges, "comm_range")
        drones = experiment_n_drones(range(args.seeds // 2), args.processes)
        save(drones, "n_drones")

    plot_found_vs_time(scales, RESULTS / "found_vs_time.png")
    plot_missions_completed(scales, RESULTS / "missions_completed.png")
    plot_comm_range(ranges, RESULTS / "comm_range.png")
    plot_n_drones(drones, RESULTS / "n_drones.png")

    pd.set_option("display.width", 200)
    lines = []
    for name, df in scales.items():
        scale = SCALES[name]
        lines += [f"=== {scale.label} — {df['seed'].nunique()} cartes par configuration ===",
                  summary(df, scale).round(1).to_string(), ""]
    # Échelle 1 : 1 tick = 1 s, les durées en ticks sont donc des secondes
    lines += ["=== Portée radio (échelle 1) : durée de la mission en secondes ===",
              duration_stats(ranges, by="portee")[["q25", "median", "q75"]].to_string(), ""]
    table = pd.concat({c: duration_stats(s, by="n_drones")[["q25", "median", "q75"]]
                       for c, s in drones.groupby("config", sort=False)}, axis=1)
    lines += ["=== Nombre de drones (échelle 1) : durée de la mission en secondes ===",
              table.round(2).to_string(), ""]
    text = "\n".join(lines)
    (RESULTS / "resultats.txt").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
