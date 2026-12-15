"""Étape 6 : expériences en lot (batch_run) et analyse des résultats.

Principe : la tempête ne change pas le comportement des drones, elle arrête seulement la
simulation. On peut donc lancer chaque simulation SANS tempête (jusqu'à un horizon long)
et calculer après coup le résultat pour n'importe quelle heure d'arrivée de la tempête.
Une seule série de simulations donne ainsi les courbes « % trouvés(t) » ET le taux de
réussite pour chaque échéance possible : c'est ce qui permet de calibrer la tempête.
"""

import math
from dataclasses import dataclass

import mesa
import pandas as pd

from drone_swarm.model import SwarmModel

# Caractéristiques physiques du drone (article, tableaux 2 et 3) et choix du projet
BATTERY_MIN = 28          # autonomie : 28 min de vol (tableau 2)
DETECTION_M = 15          # rayon de détection : 15 m (tableau 3)
WIFI_M = 805              # portée Wi-Fi : 805 m (tableau 3)
RECHARGE_MIN = 5          # recharge à la base : choix du projet (non donné par l'article)

FOUND = "Trouvés (%)"     # colonne du DataCollector utilisée par l'analyse


@dataclass(frozen=True)
class Scale:
    """Une échelle de simulation : taille d'une case et durée d'un tick.

    Tous les paramètres physiques (batterie, détection, portée radio) s'en déduisent,
    ce qui permet de comparer deux interprétations de la même grille de 30 × 30 cases.
    """
    name: str
    label: str
    cell_m: float              # côté d'une case, en mètres
    tick_s: float              # durée d'un tick, en secondes
    local_comm_cells: int      # portée de la communication « locale », en cases

    def ticks(self, minutes: float) -> int:
        return int(minutes * 60 // self.tick_s)

    def cells(self, meters: float) -> int:
        return int(meters // self.cell_m)

    def params(self) -> dict:
        """Paramètres du modèle communs à toutes les configurations de cette échelle."""
        return {
            "width": 30,
            "height": 30,
            "battery_ticks": self.ticks(BATTERY_MIN),
            "recharge_ticks": self.ticks(RECHARGE_MIN),
            "detection_radius": self.cells(DETECTION_M),
        }

    def comm_configs(self) -> dict[str, dict]:
        """Les trois configurations de communication du sujet."""
        return {
            "Sans communication": {"comm_enabled": False, "comm_range": 0},
            f"Locale ({self.local_comm_cells} cases)": {
                "comm_enabled": True, "comm_range": self.local_comm_cells},
            f"Étendue ({WIFI_M} m = {self.cells(WIFI_M)} cases)": {
                "comm_enabled": True, "comm_range": self.cells(WIFI_M)},
        }

    def minutes(self, ticks):
        """Convertit des ticks en minutes simulées (pour les axes des graphiques)."""
        return ticks * self.tick_s / 60


SCALES = {
    # « Simulation 1 » du sujet (docs/IA_Projet.md) : secteur de 150 m × 150 m
    "sim1": Scale("sim1", "Simulation 1 : case de 5 m, tick de 1 s",
                  cell_m=5, tick_s=1, local_comm_cells=5),
    # Échelle utilisée pendant le développement : secteur de 900 m × 900 m,
    # où la batterie et les retours à la base deviennent une vraie contrainte
    "sim2": Scale("sim2", "Simulation 2 : case de 30 m, tick de 30 s",
                  cell_m=30, tick_s=30, local_comm_cells=4),
}


# ---------------------------------------------------------------------------
# Lancement des simulations
# ---------------------------------------------------------------------------

def run_batch(params: dict, seeds, horizon: int, processes: int | None = 1,
              progress: bool = False) -> pd.DataFrame:
    """Lance une simulation par graine avec batch_run et renvoie une ligne par tick.

    params : paramètres du modèle (une valeur, ou une liste de valeurs à balayer).
    horizon : nombre maximal de ticks ; la tempête est repoussée à l'horizon.
    """
    results = mesa.batch_run(
        SwarmModel,
        parameters={**params, "storm_tick": horizon},
        rng=list(seeds),             # passé au paramètre `seed` du modèle
        max_steps=horizon,
        data_collection_period=1,    # une ligne par tick, pour les courbes
        number_processes=processes,
        display_progress=progress,
    )
    return pd.DataFrame(results)


def run_scale(scale: Scale, seeds, horizon: int, processes: int | None = 1,
              progress: bool = False, **extra) -> pd.DataFrame:
    """Les trois configurations de communication d'une échelle, sur les mêmes cartes."""
    frames = []
    for config, comm in scale.comm_configs().items():
        df = run_batch({**scale.params(), **comm, **extra}, seeds, horizon, processes, progress)
        df["config"] = config
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    df["scale"] = scale.name
    return df


# ---------------------------------------------------------------------------
# Analyse
# ---------------------------------------------------------------------------

def run_keys(df: pd.DataFrame) -> list[str]:
    """Colonnes qui identifient une simulation (configuration + graine)."""
    keys = [c for c in ("scale", "config", "seed") if c in df.columns]
    return keys + [c for c in ("comm_range", "n_drones") if c in df.columns and c not in keys]


def pad_runs(df: pd.DataFrame, horizon: int) -> pd.DataFrame:
    """Prolonge chaque simulation jusqu'à l'horizon.

    Une simulation s'arrête dès que les 10 survivants sont trouvés : on recopie alors sa
    dernière ligne jusqu'à l'horizon, pour que toutes les courbes aient la même longueur
    et que la moyenne à l'instant t porte bien sur toutes les simulations.
    """
    keys = run_keys(df)
    steps = pd.Index(range(horizon + 1), name="Step")
    padded = []
    for key, run in df.groupby(keys, sort=False):
        run = run.set_index("Step").reindex(steps).ffill().reset_index()
        run[keys] = key
        padded.append(run)
    return pd.concat(padded, ignore_index=True)


def found_curve(df: pd.DataFrame, by: str = "config") -> pd.DataFrame:
    """% de survivants trouvés en fonction du temps : moyenne et quantiles 10 % / 90 %."""
    grouped = df.groupby([by, "Step"])[FOUND]
    return pd.DataFrame({
        "mean": grouped.mean(),
        "q10": grouped.quantile(0.1),
        "q90": grouped.quantile(0.9),
    }).reset_index()


def time_to_all(df: pd.DataFrame) -> pd.DataFrame:
    """Tick où le dernier survivant est trouvé (NaN si la simulation n'a pas tout trouvé)."""
    keys = run_keys(df)
    done = df[df[FOUND] >= 100].groupby(keys)["Step"].min()
    runs = df.groupby(keys).size().index
    return done.reindex(runs).rename("t_all").reset_index()


def success_rate(df: pd.DataFrame, deadline: int, by: str = "config") -> pd.Series:
    """Proportion des simulations qui trouvent les 10 survivants avant la tempête."""
    t = time_to_all(df)
    return (t["t_all"] <= deadline).groupby(t[by]).mean()


def success_vs_deadline(df: pd.DataFrame, deadlines, by: str = "config") -> pd.DataFrame:
    """Taux de réussite pour chaque heure d'arrivée possible de la tempête."""
    t = time_to_all(df)
    rows = [{by: group, "deadline": d, "success": (sub["t_all"] <= d).mean()}
            for group, sub in t.groupby(by) for d in deadlines]
    return pd.DataFrame(rows)


def calibrate_storm(df: pd.DataFrame, reference: str, target: float = 0.5,
                    by: str = "config") -> int:
    """Heure de la tempête où la configuration de référence réussit dans `target` des cas.

    Règle de calibration : la tempête doit arriver assez tôt pour que la mission ne soit
    pas toujours réussie (sinon toutes les configurations ont 100 % et on ne peut rien
    comparer), mais assez tard pour qu'elle reste possible.
    """
    t = time_to_all(df)
    # Une simulation qui n'a jamais tout trouvé compte comme un échec (temps infini)
    times = sorted(t.loc[t[by] == reference, "t_all"].fillna(math.inf))
    k = math.ceil(target * len(times))        # nombre de réussites nécessaires
    if times[k - 1] == math.inf:
        raise ValueError(f"{reference} n'atteint jamais {target:.0%} de réussite")
    return int(times[k - 1])                  # première échéance avec k réussites


def summary_at(df: pd.DataFrame, deadline: int, by: str = "config") -> pd.DataFrame:
    """Tableau de résultats à l'arrivée de la tempête (une ligne par configuration)."""
    at = df[df["Step"] == deadline]
    table = at.groupby(by).agg(**{
        "Survivants trouvés (moy.)": (FOUND, lambda s: s.mean() / 10),
        "Écart-type": (FOUND, lambda s: s.std() / 10),
        "Couverture (%)": ("Couverture (%)", "mean"),
        "Messages reçus": ("Messages reçus", "mean"),
        "Déplacements bloqués": ("Déplacements bloqués", "mean"),
    })
    table.insert(2, "Taux de réussite (%)", 100 * success_rate(df, deadline, by))
    return table
