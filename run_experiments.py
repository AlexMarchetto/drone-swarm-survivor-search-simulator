"""Étape 6 : lance les expériences et produit les graphiques et tableaux de résultats.

Lancement, depuis la racine du dépôt (avec le .venv activé) :
    python run_experiments.py                  # tout (≈ 25 min avec tous les cœurs)
    python run_experiments.py --quick          # essai rapide (10 graines)
    python run_experiments.py --plots-only     # refait les graphiques depuis results/*.csv.gz

Résultats dans results/ (ignoré par git) :
    found_vs_time.png       % de survivants trouvés au cours du temps (2 échelles)
    success_vs_storm.png    taux de réussite selon l'heure d'arrivée de la tempête
    comm_range.png          effet de la portée radio (échelle 1)
    n_drones.png            effet du nombre de drones, avec et sans communication (échelle 1)
    resultats.txt           tableaux de résultats à l'arrivée de la tempête
"""

import argparse
import json
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from drone_swarm.experiments import (  # noqa: E402
    FOUND, SCALES, calibrate_storm, found_curve, pad_runs, run_batch, run_scale,
    success_vs_deadline, summary_at,
)

RESULTS = Path(__file__).resolve().parent / "results"
HORIZON = {"sim1": 400, "sim2": 2500}         # ticks simulés au maximum (≈ 6,7 min / 21 h)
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
        df = run_scale(SCALES[name], seeds, HORIZON[name], processes, progress=True)
        out[name] = pad_runs(df, HORIZON[name])
        print(f"{name} : {len(seeds)} graines × 3 configurations en {time.time() - t0:.0f} s")
    return out


def experiment_comm_range(seeds, processes):
    """Échelle 1 : taux de réussite selon la portée radio (0 = sans communication)."""
    scale, horizon = SCALES["sim1"], HORIZON["sim1"]
    off = run_batch({**scale.params(), "comm_enabled": False, "comm_range": 0},
                    seeds, horizon, processes, progress=True)
    on = run_batch({**scale.params(), "comm_enabled": True, "comm_range": COMM_RANGES},
                   seeds, horizon, processes, progress=True)
    return pad_runs(pd.concat([off, on], ignore_index=True).assign(config="range"), horizon)


def experiment_n_drones(seeds, processes):
    """Échelle 1 : nombre de drones, sans communication et avec communication locale."""
    scale, horizon = SCALES["sim1"], HORIZON["sim1"]
    configs = list(scale.comm_configs().items())[:2]          # sans / locale
    frames = []
    for config, comm in configs:
        df = run_batch({**scale.params(), **comm, "n_drones": N_DRONES},
                       seeds, horizon, processes, progress=True)
        frames.append(df.assign(config=config))
    return pad_runs(pd.concat(frames, ignore_index=True), horizon)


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


def storm_line(ax, x, label):
    ax.axvline(x, color=TEXT, linestyle="--", linewidth=1)
    ax.annotate(label, (x, 0.0), xycoords=("data", "axes fraction"), xytext=(4, 6),
                textcoords="offset points", fontsize=8, color=TEXT)


def plot_found_vs_time(data, storms, path):
    """Moyenne du % trouvé au cours du temps, avec la bande 10 %–90 % des simulations."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for ax, (name, df) in zip(axes, data.items()):
        scale = SCALES[name]
        curves = found_curve(df)
        for color, config in zip(COLORS, scale.comm_configs()):
            c = curves[curves["config"] == config]
            t = scale.minutes(c["Step"])
            ax.fill_between(t, c["q10"], c["q90"], color=color, alpha=0.12, linewidth=0)
            ax.plot(t, c["mean"], color=color, linewidth=2, label=config)
        storm_line(ax, scale.minutes(storms[name]), f"tempête ({scale.minutes(storms[name]):.1f} min)")
        ax.set_xlim(0, scale.minutes(3 * storms[name]))    # zoom : jusqu'à 3 × l'heure de la tempête
        ax.set_ylim(0, 102)
        ax.set_title(scale.label, fontsize=10, color=TEXT)
        style(ax, "temps simulé (min)", "survivants trouvés (%)")
        ax.legend(loc="center right", fontsize=8, frameon=False)
    fig.suptitle("Survivants trouvés au cours du temps (moyenne, bande = 10 %–90 % des simulations)",
                 fontsize=11, color=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_success_vs_storm(data, storms, path):
    """Taux de réussite (10/10 trouvés) selon l'heure d'arrivée de la tempête."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for ax, (name, df) in zip(axes, data.items()):
        scale = SCALES[name]
        deadlines = range(0, HORIZON[name] + 1, max(1, HORIZON[name] // 200))
        rates = success_vs_deadline(df, deadlines)
        for color, config in zip(COLORS, scale.comm_configs()):
            r = rates[rates["config"] == config]
            ax.plot(scale.minutes(r["deadline"]), 100 * r["success"], color=color,
                    linewidth=2, label=config)
        storm_line(ax, scale.minutes(storms[name]), "tempête calibrée")
        ax.set_ylim(0, 102)
        ax.set_title(scale.label, fontsize=10, color=TEXT)
        style(ax, "arrivée de la tempête (min)", "simulations réussies (%)")
        ax.legend(loc="lower right", fontsize=8, frameon=False)
    fig.suptitle("Taux de réussite (10 survivants sur 10) selon l'heure de la tempête",
                 fontsize=11, color=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def at_storm(df, storm, by):
    """Par valeur de `by` : survivants trouvés (moyenne) et taux de réussite à la tempête."""
    at = df[df["Step"] == storm]
    done = df[df[FOUND] >= 100].groupby([by, "seed"])["Step"].min()
    runs = df.groupby([by, "seed"]).size().index
    success = (done.reindex(runs) <= storm).groupby(level=0).mean()
    return pd.DataFrame({"found": at.groupby(by)[FOUND].mean() / 10, "success": 100 * success})


def plot_comm_range(df, storm, path):
    """Deux mesures d'échelles différentes : deux graphiques côte à côte (pas de double axe)."""
    df = df.copy()
    df["portee"] = df["comm_range"].where(df["comm_enabled"], 0)
    res = at_storm(df, storm, "portee").sort_index()
    labels = ["sans"] + [str(r) for r in res.index[1:]]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for ax, col, ylabel in [(axes[0], "found", "survivants trouvés (moyenne / 10)"),
                            (axes[1], "success", "simulations réussies (%)")]:
        x = range(len(res))
        ax.plot(x, res[col], color=COLORS[0], linewidth=2, marker="o", markersize=8)
        for xi, v in zip(x, res[col]):
            ax.annotate(f"{v:.1f}" if col == "found" else f"{v:.0f}", (xi, v), xytext=(0, 8),
                        textcoords="offset points", ha="center", fontsize=8, color=TEXT)
        ax.set_xticks(list(x), labels)
        ax.set_ylim(0, 10.5 if col == "found" else 105)
        style(ax, "portée radio (cases de 5 m)", ylabel)
    fig.suptitle(f"Échelle 1 : effet de la portée radio (tempête au tick {storm})",
                 fontsize=11, color=TEXT)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_n_drones(df, storm, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for color, (config, sub) in zip(COLORS, df.groupby("config", sort=False)):
        res = at_storm(sub, storm, "n_drones").sort_index()
        for ax, col in [(axes[0], "found"), (axes[1], "success")]:
            ax.plot(res.index, res[col], color=color, linewidth=2, marker="o", markersize=8,
                    label=config)
    for ax, ylabel, top in [(axes[0], "survivants trouvés (moyenne / 10)", 10.5),
                            (axes[1], "simulations réussies (%)", 105)]:
        ax.set_xticks(N_DRONES)
        ax.set_ylim(0, top)
        style(ax, "nombre de drones", ylabel)
        ax.legend(loc="lower right", fontsize=8, frameon=False)
    fig.suptitle(f"Échelle 1 : nombre de drones et communication (tempête au tick {storm})",
                 fontsize=11, color=TEXT)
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

    # Calibration : la tempête arrive quand la communication locale réussit 1 fois sur 2
    storms = {name: calibrate_storm(scales[name], list(SCALES[name].comm_configs())[1])
              for name in SCALES}
    (RESULTS / "storms.json").write_text(json.dumps(storms))

    plot_found_vs_time(scales, storms, RESULTS / "found_vs_time.png")
    plot_success_vs_storm(scales, storms, RESULTS / "success_vs_storm.png")
    plot_comm_range(ranges, storms["sim1"], RESULTS / "comm_range.png")
    plot_n_drones(drones, storms["sim1"], RESULTS / "n_drones.png")

    lines = []
    for name, df in scales.items():
        scale, storm = SCALES[name], storms[name]
        n = df["seed"].nunique()
        lines += [f"=== {scale.label} — {n} cartes par configuration ===",
                  f"Tempête calibrée au tick {storm} ({scale.minutes(storm):.1f} min simulées)",
                  summary_at(df, storm).round(1).to_string(), ""]
    for title, df, by in [("Portée radio (échelle 1)", ranges, "comm_range"),
                          ("Nombre de drones (échelle 1)", drones, "n_drones")]:
        if by == "comm_range":
            df = df.assign(comm_range=df["comm_range"].where(df["comm_enabled"], 0))
            table = at_storm(df, storms["sim1"], by)
        else:
            table = pd.concat({c: at_storm(s, storms["sim1"], by)
                               for c, s in df.groupby("config", sort=False)}, axis=1)
        lines += [f"=== {title}, tempête au tick {storms['sim1']} ===",
                  "found = survivants trouvés (moyenne / 10), success = % de simulations réussies",
                  table.round(1).to_string(), ""]
    text = "\n".join(lines)
    (RESULTS / "resultats.txt").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
