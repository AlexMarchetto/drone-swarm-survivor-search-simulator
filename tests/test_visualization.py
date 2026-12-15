"""Tests de l'étape 5 : DataCollector, carte matplotlib, tableau de bord, application Solara."""

import dataclasses

import matplotlib

matplotlib.use("Agg")      # dessin sans fenêtre (pas d'écran pendant les tests)

from matplotlib.figure import Figure  # noqa: E402

from drone_swarm.config import Params  # noqa: E402
from drone_swarm.model import SwarmModel  # noqa: E402
from drone_swarm.visualization import draw_city, legend_handles, status_text  # noqa: E402

COLONNES = ["Trouvés (%)", "Rapportés (%)", "Couverture (%)", "Drones en vol",
            "Messages reçus", "Déplacements bloqués"]


# ---------- Création du modèle avec des arguments nommés (Solara, batch_run) ----------

def test_arguments_nommes_equivalents_a_params():
    def positions(m):
        for _ in range(50):
            m.step()
        return [d.position for d in m.drones]

    assert positions(SwarmModel(n_drones=3, seed=1)) == positions(SwarmModel(Params(n_drones=3, seed=1)))


def test_params_et_surcharge():
    m = SwarmModel(Params(n_drones=3, seed=1), comm_enabled=False)
    assert m.params.n_drones == 3
    assert m.params.comm_enabled is False


def test_arguments_nommes_base_au_centre():
    assert SwarmModel(width=30, height=30).params.base == (15, 15)


# ---------- DataCollector ----------

def donnees(n_ticks=60, **reglages):
    m = SwarmModel(max_ticks=10_000, **reglages)
    for _ in range(n_ticks):
        m.step()
    return m, m.datacollector.get_model_vars_dataframe()


def test_une_ligne_par_tick_plus_l_etat_initial():
    m, df = donnees(n_ticks=60, seed=1)
    assert len(df) == 61                     # tick 0 + 60 ticks
    assert list(df.columns) == COLONNES


def test_etat_initial():
    _, df = donnees(n_ticks=0, seed=1)
    debut = df.iloc[0]
    assert debut["Trouvés (%)"] == 0
    assert debut["Rapportés (%)"] == 0
    assert debut["Messages reçus"] == 0
    assert debut["Drones en vol"] == 0      # tout le monde est posé à la base


def test_pourcentages_entre_0_et_100_et_croissants():
    _, df = donnees(n_ticks=200, seed=2)
    for colonne in ["Trouvés (%)", "Rapportés (%)", "Couverture (%)"]:
        assert df[colonne].between(0, 100).all()
        assert df[colonne].is_monotonic_increasing      # on ne « perd » jamais un survivant trouvé


def test_la_derniere_ligne_correspond_au_modele():
    m, df = donnees(n_ticks=100, seed=3)
    fin = df.iloc[-1]
    assert fin["Trouvés (%)"] == 100 * m.n_found() / len(m.survivors)
    assert fin["Messages reçus"] == m.network.messages_delivered
    assert fin["Déplacements bloqués"] == m.blocked_moves


# ---------- La carte ----------

def dessiner(m):
    fig = Figure()
    ax = fig.subplots()
    draw_city(ax, m)
    return ax


def test_la_carte_se_dessine_a_toutes_les_etapes():
    for reglages in [dict(), dict(comm_enabled=False), dict(n_drones=1), dict(width=30, height=30)]:
        m = SwarmModel(seed=4, max_ticks=10_000, **reglages)
        dessiner(m)                          # état initial
        for _ in range(80):
            m.step()
        ax = dessiner(m)
        assert "Tick 80" in ax.get_title()


def test_le_titre_affiche_la_duree_de_recherche():
    m = SwarmModel(seed=5, max_ticks=10_000)
    for _ in range(40):
        m.step()
    assert "20 min de recherche" in dessiner(m).get_title()    # 40 ticks de 30 s


def test_liens_radio_dessines_seulement_si_communication():
    def nb_lignes_pleines(comm):
        m = SwarmModel(seed=6, comm_enabled=comm, comm_range=30, max_ticks=10_000)
        for _ in range(20):
            m.step()
        return sum(1 for ligne in dessiner(m).get_lines() if ligne.get_linestyle() == "-")

    assert nb_lignes_pleines(comm=True) > 0
    assert nb_lignes_pleines(comm=False) == 0


def test_la_legende_contient_tous_les_elements():
    assert len(legend_handles()) == 3 + 3 + 5    # 3 états de drone, 3 de survivant, 5 zones/liens


# ---------- Tableau de bord ----------

def test_tableau_de_bord_pendant_la_recherche():
    m = SwarmModel(seed=7)
    texte = status_text(m)
    assert "Recherche en cours" in texte
    assert "0 / 10" in texte


def test_tableau_de_bord_mission_reussie():
    m = SwarmModel(seed=7)
    for survivant in m.survivors:
        survivant.found_at = 0
    assert "Mission terminée" in status_text(m)


def test_tableau_de_bord_duree_de_la_mission():
    m = SwarmModel(seed=7, max_ticks=10_000)
    while m.running:
        m.step()
    assert f"en {m.finished_at} ticks" in status_text(m)


def test_tableau_de_bord_limite_de_securite():
    m = SwarmModel(seed=7, max_ticks=3)
    while m.running:
        m.step()
    assert "Limite de simulation atteinte" in status_text(m)


def test_plus_aucune_mention_de_tempete_dans_la_simulation():
    m = SwarmModel(seed=7)
    m.step()
    assert "tempête" not in status_text(m).lower()
    assert "tempête" not in dessiner(m).get_title().lower()


# ---------- L'application Solara ----------

def test_les_parametres_de_l_application_existent_dans_params():
    import app

    champs = {champ.name for champ in dataclasses.fields(Params)}
    assert set(app.model_params) <= champs


def test_le_modele_affiche_au_demarrage_utilise_les_valeurs_par_defaut():
    import app

    defauts = app.valeurs_par_defaut(app.model_params)
    for nom, valeur in defauts.items():
        assert getattr(app.model.params, nom) == valeur


def test_reset_solara_avec_scenario_mesa():
    """Mesa >= 3.5.4 : le Reset de Solara ajoute scenario=... aux paramètres des curseurs."""
    from mesa.experimental.scenarios import Scenario

    m = SwarmModel(n_drones=3, seed=1, scenario=Scenario())
    assert m.params.n_drones == 3
