"""Tests de l'étape 4 : drones en coroutines asyncio, boucle dans un thread, barrière."""

import asyncio
import math
import threading

import pytest

from drone_swarm.async_runtime import get_runtime
from drone_swarm.config import Params
from drone_swarm.model import SwarmModel


def simuler(n_ticks=150, **reglages):
    """Lance une simulation et renvoie tout ce qui doit être identique d'un mode à l'autre."""
    m = SwarmModel(Params(storm_tick=10_000, **reglages))
    trajectoire = []
    for _ in range(n_ticks):
        m.step()
        trajectoire.append([(d.position, d.battery, d.state, d.target) for d in m.drones])
    return {
        "trajectoire": trajectoire,
        "trouves": [s.found_at for s in m.survivors],
        "rapportes": [s.reported_at for s in m.survivors],
        "bloques": m.blocked_moves,
        "messages": m.network.messages_delivered,
    }


# ---------- Le test central : asyncio ne change pas le résultat ----------

@pytest.mark.parametrize("reglages", [
    dict(comm_enabled=True, comm_range=4),
    dict(comm_enabled=True, comm_range=math.inf),
    dict(comm_enabled=False),
    dict(n_drones=1),
    dict(n_drones=8, width=20, height=20),
    dict(strategy="random"),
])
def test_asyncio_et_sequentiel_donnent_le_meme_resultat(reglages):
    for graine in range(3):
        asynchrone = simuler(seed=graine, async_mode=True, **reglages)
        sequentiel = simuler(seed=graine, async_mode=False, **reglages)
        assert asynchrone == sequentiel


# ---------- Pourquoi la barrière est indispensable ----------

def test_avec_barriere_aucun_message_n_est_lu_le_tick_meme():
    m = SwarmModel(Params(seed=1, comm_range=math.inf))
    m.step()
    # Au 1er tick, personne n'avait encore rien reçu au moment de décider
    assert all(d.others_targets == {} for d in m.drones)


def test_sans_barriere_un_drone_lit_un_message_du_tick_meme():
    # Sans rendez-vous, une coroutine qui a fini d'envoyer laisse la suivante lire
    # un message envoyé PENDANT ce tick : la radio deviendrait instantanée.
    m = SwarmModel(Params(seed=1, comm_range=math.inf))
    m.use_barrier = False
    m.step()
    assert any(d.others_targets != {} for d in m.drones)


def test_sans_barriere_le_resultat_change():
    def trajectoire(avec_barriere):
        m = SwarmModel(Params(seed=2, comm_range=math.inf, storm_tick=10_000))
        m.use_barrier = avec_barriere
        positions = []
        for _ in range(100):
            m.step()
            positions.append([d.position for d in m.drones])
        return positions

    assert trajectoire(avec_barriere=False) != trajectoire(avec_barriere=True)


# ---------- Le runtime : une boucle asyncio dans un thread ----------

def test_les_coroutines_tournent_dans_le_thread_dedie():
    threads = []

    async def ou_suis_je():
        threads.append(threading.current_thread())

    get_runtime().run(ou_suis_je())
    assert threads[0] is get_runtime().thread
    assert threads[0] is not threading.current_thread()
    assert get_runtime().thread.daemon


def test_un_seul_runtime_pour_tous_les_modeles():
    SwarmModel(Params(seed=1)).step()
    runtime = get_runtime()
    SwarmModel(Params(seed=2)).step()
    assert get_runtime() is runtime


def test_step_appelable_depuis_une_boucle_asyncio_deja_lancee():
    # C'est la situation de la visualisation Solara : step() est appelé alors qu'une
    # boucle asyncio tourne déjà. asyncio.run() échouerait ; notre thread, non.
    m = SwarmModel(Params(seed=3))

    async def interface_graphique():
        for _ in range(10):
            m.step()
        return m.steps

    assert asyncio.run(interface_graphique()) == 10


def test_une_erreur_dans_une_coroutine_remonte_dans_step():
    m = SwarmModel(Params(seed=4))

    def decide_en_panne():
        raise ValueError("capteur en panne")

    m.drones[2].decide = decide_en_panne
    with pytest.raises(ValueError, match="capteur en panne"):
        m.step()


# ---------- Boîtes aux lettres et hasard propres à chaque drone ----------

def test_chaque_drone_a_sa_propre_boite_aux_lettres():
    m = SwarmModel(Params(seed=5))
    boites = [d.mailbox for d in m.drones]
    assert len({id(boite) for boite in boites}) == len(boites)
    assert all(isinstance(boite, asyncio.Queue) for boite in boites)


def test_chaque_drone_a_son_propre_generateur_reproductible():
    tirages_1 = [d.own_random.random() for d in SwarmModel(Params(seed=6)).drones]
    tirages_2 = [d.own_random.random() for d in SwarmModel(Params(seed=6)).drones]
    assert tirages_1 == tirages_2                    # même graine : mêmes tirages
    assert len(set(tirages_1)) == len(tirages_1)     # mais chaque drone a les siens
