"""Tests de l'étape 6 : échelles, batch_run, analyse, et les deux corrections du modèle
découvertes pendant les expériences (esquive et cases balayées par le capteur)."""

import math

import pandas as pd
import pytest

from drone_swarm.config import Params
from drone_swarm.experiments import (
    FOUND, SCALES, completion_curve, duration_stats, final_state, mission_durations, pad_runs,
    quantile, run_batch, summary,
)
from drone_swarm.model import SwarmModel


# ---------- Échelles : conversion des grandeurs physiques en cases et en ticks ----------

def test_echelle_simulation_1():
    p = SCALES["sim1"].params()
    assert p["battery_ticks"] == 1680          # 28 min / 1 s
    assert p["detection_radius"] == 3          # 15 m / 5 m
    ranges = [c["comm_range"] for c in SCALES["sim1"].comm_configs().values()]
    assert ranges == [0, 5, 161]               # 805 m / 5 m = 161 cases


def test_echelle_simulation_2():
    p = SCALES["sim2"].params()
    assert p["battery_ticks"] == 56            # 28 min / 30 s
    assert p["detection_radius"] == 0          # 15 m < une case de 30 m
    ranges = [c["comm_range"] for c in SCALES["sim2"].comm_configs().values()]
    assert ranges == [0, 4, 26]


def test_sans_communication_est_desactivee():
    for scale in SCALES.values():
        sans = next(iter(scale.comm_configs().values()))
        assert sans["comm_enabled"] is False


# ---------- batch_run ----------

def test_seed_parametre_explicite():
    a, b = SwarmModel(seed=3), SwarmModel(Params(seed=3))
    for _ in range(30):
        a.step()
        b.step()
    assert [d.position for d in a.drones] == [d.position for d in b.drones]


def test_batch_run_une_ligne_par_tick_et_par_graine():
    df = run_batch({"n_drones": 2}, seeds=[1, 2], horizon=20)
    assert sorted(df["seed"].unique()) == [1, 2]
    assert df.groupby("seed")["Step"].max().tolist() == [20, 20]
    assert FOUND in df.columns


def test_batch_run_reproductible_et_identique_au_modele():
    df = run_batch({"n_drones": 2}, seeds=[7], horizon=30)
    m = SwarmModel(seed=7, n_drones=2, max_ticks=30)
    while m.running:
        m.step()
    assert df[FOUND].iloc[-1] == 100 * m.n_found() / len(m.survivors)


# ---------- Analyse (sur des données construites à la main) ----------

def fake_runs():
    """Deux configurations × 2 graines ; « 100 % trouvés » aux ticks 3, 5 et 4, jamais pour b/2."""
    rows = []
    for config, seed, found in [("a", 1, [0, 50, 80, 100]), ("a", 2, [0, 30, 60, 90, 95, 100]),
                                ("b", 1, [0, 70, 90, 95, 100]), ("b", 2, [0, 10, 20, 30])]:
        rows += [{"config": config, "seed": seed, "Step": t, FOUND: f, "Couverture (%)": f,
                  "Messages reçus": t, "Déplacements bloqués": 0} for t, f in enumerate(found)]
    return pd.DataFrame(rows)


def test_pad_runs_prolonge_jusqu_a_l_horizon():
    df = pad_runs(fake_runs(), horizon=10)
    assert len(df) == 4 * 11
    fin = df[df["Step"] == 10].set_index(["config", "seed"])[FOUND]
    assert fin[("a", 1)] == 100 and fin[("b", 2)] == 30       # dernière valeur recopiée


def test_duree_des_missions():
    d = mission_durations(fake_runs()).set_index(["config", "seed"])["duration"]
    assert d[("a", 1)] == 3 and d[("a", 2)] == 5 and d[("b", 1)] == 4
    assert math.isnan(d[("b", 2)])                             # jamais 10/10


def test_missions_terminees_au_cours_du_temps():
    curve = completion_curve(fake_runs(), range(8)).set_index(["config", "tick"])["completed"]
    assert curve[("a", 2)] == 0 and curve[("a", 3)] == 0.5 and curve[("a", 5)] == 1
    assert curve[("b", 7)] == 0.5                              # b/2 n'est jamais terminée
    for _, c in completion_curve(fake_runs(), range(8)).groupby("config"):
        assert c["completed"].is_monotonic_increasing


def test_quantile_une_mission_non_terminee_compte_comme_infinie():
    durees = pd.Series([3, float("nan")])
    assert quantile(durees, 0.5) == 3
    assert quantile(durees, 1.0) == math.inf
    assert quantile(pd.Series([10, 20, 30, 40]), 0.5) == 20


def test_duration_stats():
    stats = duration_stats(fake_runs())
    assert stats.loc["a", "median"] == 3 and stats.loc["a", "completed"] == 100
    assert stats.loc["b", "median"] == 4 and stats.loc["b", "completed"] == 50


def test_duration_stats_par_parametre_balaye():
    df = fake_runs().assign(portee=lambda d: d["config"].map({"a": 5, "b": 0}))
    stats = duration_stats(df, by="portee")
    assert stats.loc[5, "median"] == 3 and stats.loc[0, "completed"] == 50


def test_final_state_derniere_ligne_de_chaque_simulation():
    fin = final_state(fake_runs()).set_index(["config", "seed"])
    assert fin.loc[("a", 2), "Step"] == 5 and fin.loc[("b", 2), FOUND] == 30


def test_summary():
    table = summary(fake_runs(), SCALES["sim2"])
    assert table.loc["a", "Missions terminées (%)"] == 100
    assert table.loc["a", "Durée médiane (min)"] == 1.5         # 3 ticks de 30 s
    assert table.loc["b", "Survivants trouvés à la fin"] == pytest.approx((100 + 30) / 2 / 10)


# ---------- Correction 1 : cases balayées par le capteur ----------

def test_rayon_0_seule_la_case_survolee():
    m = SwarmModel(seed=1, detection_radius=0)
    drone = m.drones[0]
    assert drone.scanned_cells((3, 3)) == {(3, 3)} - m.city.obstacles


def test_rayon_3_losange_sans_obstacles():
    m = SwarmModel(seed=1, width=30, height=30, detection_radius=3)
    drone = m.drones[0]
    cases = drone.scanned_cells((15, 15))
    assert all(abs(x - 15) + abs(y - 15) <= 3 for x, y in cases)
    assert not cases & m.city.obstacles
    assert len(cases) == 25 - len({(x, y) for x in range(12, 19) for y in range(12, 19)
                                   if abs(x - 15) + abs(y - 15) <= 3} & m.city.obstacles)


def test_rayon_3_au_bord_de_la_grille():
    m = SwarmModel(seed=1, obstacle_ratio=0, detection_radius=3)
    assert all(0 <= x < 10 and 0 <= y < 10 for x, y in m.drones[0].scanned_cells((0, 0)))


def test_les_cases_balayees_sont_explorees():
    m = SwarmModel(seed=2, width=30, height=30, detection_radius=3)
    m.step()
    for drone in m.drones:
        assert drone.scanned_cells(drone.position) <= drone.explored


# ---------- Correction 2 : esquive (plus d'interblocage face à face) ----------

def test_face_a_face_un_drone_esquive():
    m = SwarmModel(seed=1, obstacle_ratio=0, n_drones=2)
    a, b = m.drones
    a.move_to((2, 2))
    b.move_to((3, 2))
    m.apply_moves({a: (3, 2), b: (2, 2)})      # chacun vise la case de l'autre
    assert m.blocked_moves >= 1
    assert a.position != b.position
    assert a.position != (3, 2) or b.position != (2, 2)     # pas d'échange « à travers »


def test_esquive_sur_place_si_aucune_case_libre():
    m = SwarmModel(seed=1, obstacle_ratio=0, n_drones=1)
    drone = m.drones[0]
    drone.move_to((0, 0))
    assert m.sidestep(drone, taken={(1, 0), (0, 1)}) == (0, 0)


@pytest.mark.parametrize("seed", [0, 2])
def test_plus_d_interblocage_sans_communication(seed):
    """Graines 0 et 2 : avant les corrections, des drones restaient bloqués des centaines de ticks."""
    m = SwarmModel(seed=seed, max_ticks=400, comm_enabled=False, comm_range=0,
                   **SCALES["sim1"].params())
    while m.running:
        m.step()
    assert m.n_found() == 10


def test_jamais_deux_drones_en_exploration_sur_la_meme_case():
    m = SwarmModel(seed=3, comm_enabled=False, max_ticks=300, **SCALES["sim1"].params())
    while m.running:
        m.step()
        positions = [d.position for d in m.drones
                     if d.state == "exploring" and d.position != m.params.base]
        assert len(positions) == len(set(positions))
