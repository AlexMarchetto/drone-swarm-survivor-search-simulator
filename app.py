"""Interface graphique web de la simulation (SolaraViz).

Lancement, depuis la racine du dépôt (avec le .venv activé) :
    solara run app.py
puis ouvrir http://localhost:8765 dans un navigateur.
"""

import sys
from pathlib import Path

# Permet à Solara de trouver le package drone_swarm, quel que soit le dossier de lancement
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mesa.visualization import SolaraViz, make_plot_component  # noqa: E402

from drone_swarm.model import SwarmModel  # noqa: E402
from drone_swarm.visualization import CityMap, Status  # noqa: E402

# Paramètres réglables dans le panneau de gauche. Une valeur simple (width, height)
# est fixe ; un dictionnaire avec "type" devient un curseur, une case ou une liste.
# Libellés courts : un libellé long écrase le curseur. Solara n'affiche pas la valeur
# d'un curseur : les valeurs choisies sont rappelées dans le tableau de bord (Status).
# Portée radio en cases : 26 cases = les 805 m de l'article (Tableau 3).
model_params = {
    "width": 30,
    "height": 30,
    "seed": {"type": "SliderInt", "value": 42, "min": 0, "max": 99, "step": 1,
             "label": "Graine (carte)"},
    "n_drones": {"type": "SliderInt", "value": 5, "min": 1, "max": 15, "step": 1,
                 "label": "Drones"},
    "comm_enabled": {"type": "Checkbox", "value": True, "label": "Communication"},
    "comm_range": {"type": "SliderInt", "value": 4, "min": 0, "max": 30, "step": 1,
                   "label": "Portée radio"},
    "strategy": {"type": "Select", "value": "frontier", "values": ["frontier", "random"],
                 "label": "Stratégie"},
    "storm_tick": {"type": "SliderInt", "value": 240, "min": 60, "max": 600, "step": 20,
                   "label": "Tempête (tick)"},
    "n_survivors": {"type": "SliderInt", "value": 10, "min": 1, "max": 30, "step": 1,
                    "label": "Survivants"},
    "obstacle_ratio": {"type": "SliderFloat", "value": 0.15, "min": 0.0, "max": 0.3, "step": 0.05,
                       "label": "Ruines"},
    "detection_radius": {"type": "SliderInt", "value": 0, "min": 0, "max": 2, "step": 1,
                         "label": "Détection"},
    "async_mode": {"type": "Checkbox", "value": True, "label": "Asyncio"},
}


def valeurs_par_defaut(params: dict) -> dict:
    """La valeur de départ de chaque paramètre (pour créer le premier modèle affiché)."""
    return {nom: (p["value"] if isinstance(p, dict) and "type" in p else p)
            for nom, p in params.items()}


model = SwarmModel(**valeurs_par_defaut(model_params))

courbes_recherche = make_plot_component(
    {"Trouvés (%)": "#d62728", "Rapportés (%)": "#2ca02c", "Couverture (%)": "#1f77b4"},
    post_process=lambda ax: ax.set_ylim(0, 100),
)
courbes_essaim = make_plot_component(
    {"Messages reçus": "#9467bd", "Déplacements bloqués": "#7f7f7f"},
    page=1,
)

page = SolaraViz(
    model,
    components=[(CityMap, 0), courbes_recherche, (Status, 0), courbes_essaim],
    model_params=model_params,
    name="Essaim de drones — Grenoble 2077",
    play_interval=150,
)
