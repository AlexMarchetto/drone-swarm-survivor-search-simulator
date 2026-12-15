"""Étape 6 : expériences en lot (batch_run) et analyse des résultats.

Chaque simulation tourne jusqu'à ce que les 10 survivants soient trouvés (la tempête n'est
que le contexte du scénario : la recherche a lieu après). On compare donc les configurations
sur la DURÉE DE LA MISSION (tick où le dernier survivant est trouvé) et sur la courbe
« % de survivants trouvés au cours du temps ». Une limite de sécurité (max_ticks) arrête
les rares simulations où un survivant est hors de portée de la batterie.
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
    horizon : limite de sécurité, en ticks (la simulation s'arrête avant si tout est trouvé).
    """
    results = mesa.batch_run(
        SwarmModel,
        parameters={**params, "max_ticks": horizon},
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
    candidates = ("scale", "config", "seed", "comm_enabled", "comm_range", "portee", "n_drones")
    return [c for c in candidates if c in df.columns]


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


def mission_durations(df: pd.DataFrame) -> pd.DataFrame:
    """Durée de chaque mission : tick où le dernier survivant est trouvé.

    NaN si la mission n'est pas terminée à la limite de sécurité (survivant hors de portée).
    """
    keys = run_keys(df)
    done = df[df[FOUND] >= 100].groupby(keys)["Step"].min()
    runs = df.groupby(keys).size().index
    return done.reindex(runs).rename("duration").reset_index()


def completion_curve(df: pd.DataFrame, ticks, by: str = "config") -> pd.DataFrame:
    """Proportion des missions terminées au tick t, pour chaque t (fonction de répartition)."""
    d = mission_durations(df)
    rows = [{by: group, "tick": t, "completed": (sub["duration"] <= t).mean()}
            for group, sub in d.groupby(by) for t in ticks]
    return pd.DataFrame(rows)


def quantile(durations: pd.Series, q: float) -> float:
    """Quantile d'une série de durées où une mission non terminée compte comme infinie.

    On ne peut pas simplement ignorer les missions non terminées : ce sont les plus longues,
    les retirer rendrait la configuration meilleure qu'elle ne l'est.
    """
    values = sorted(durations.fillna(math.inf))
    return values[max(0, math.ceil(q * len(values)) - 1)]


def duration_stats(df: pd.DataFrame, by: str = "config") -> pd.DataFrame:
    """Médiane et quartiles de la durée de la mission (en ticks), par configuration."""
    d = mission_durations(df)
    return d.groupby(by)["duration"].agg(
        q25=lambda s: quantile(s, 0.25),
        median=lambda s: quantile(s, 0.5),
        q75=lambda s: quantile(s, 0.75),
        completed=lambda s: 100 * s.notna().mean(),
    )


def final_state(df: pd.DataFrame) -> pd.DataFrame:
    """Dernière ligne de chaque simulation (état à la fin de la mission)."""
    return df.sort_values("Step").groupby(run_keys(df)).tail(1)


def summary(df: pd.DataFrame, scale: Scale | None = None, by: str = "config") -> pd.DataFrame:
    """Tableau de résultats : une ligne par configuration."""
    stats = duration_stats(df, by)
    end = final_state(df).groupby(by)
    table = pd.DataFrame({
        "Missions terminées (%)": stats["completed"],
        "Durée médiane (ticks)": stats["median"],
        "Durée Q1 (ticks)": stats["q25"],
        "Durée Q3 (ticks)": stats["q75"],
    })
    if scale is not None:
        table.insert(2, "Durée médiane (min)", scale.minutes(stats["median"]))
    table["Survivants trouvés à la fin"] = end[FOUND].mean() / 10
    table["Messages reçus"] = end["Messages reçus"].mean()
    table["Déplacements bloqués"] = end["Déplacements bloqués"].mean()
    return table
