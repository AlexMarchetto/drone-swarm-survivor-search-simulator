"""Tests de l'étape 3 : messages, réseau radio, partage d'information, collisions."""

import dataclasses
import math

import pytest

from drone_swarm.comms import CommNetwork
from drone_swarm.config import Params
from drone_swarm.messages import Message
from drone_swarm.model import SwarmModel

INFINI = math.inf


# ---------- Message ----------

def test_un_message_ne_peut_pas_etre_modifie():
    message = Message(sender_id=1, tick=0, explored=frozenset(), survivors=frozenset(), target=None)
    with pytest.raises(dataclasses.FrozenInstanceError):
        message.tick = 5


def test_un_message_est_une_copie_figee():
    # Le drone continue d'explorer après l'envoi : le message, lui, ne change pas
    m = SwarmModel(Params(n_drones=1, seed=1))
    drone = m.drones[0]
    message = drone.make_message(tick=0)
    drone.move_to((1, 0) if (1, 0) not in m.city.obstacles else (0, 1))
    assert len(message.explored) == 1
    assert len(drone.explored) == 2


def test_un_drone_qui_rentre_n_annonce_pas_de_cible():
    m = SwarmModel(Params(n_drones=1, seed=1))
    drone = m.drones[0]
    drone.target = (5, 5)
    drone.state = "returning"
    assert drone.make_message(tick=0).target is None
    drone.state = "exploring"
    assert drone.make_message(tick=0).target == (5, 5)


# ---------- Réseau ----------

def test_portee_euclidienne():
    reseau = CommNetwork(enabled=True, comm_range=5)
    assert reseau.in_range((0, 0), (3, 4))          # 3-4-5 : distance exactement 5
    assert not reseau.in_range((0, 0), (4, 4))      # distance 5,66
    assert not CommNetwork(True, 4).in_range((0, 0), (3, 4))


def test_diffusion_seulement_aux_drones_a_portee():
    m = SwarmModel(Params(n_drones=3, seed=2, obstacle_ratio=0, comm_range=2))
    a, b, c = m.drones                              # a reste à la base, au centre (5, 5)
    b.move_to((5, 7))                               # à 2 cases de a : à portée
    c.move_to((0, 0))                               # trop loin (7,07 cases)
    m.network.broadcast(a, a.make_message(tick=0), m.drones)
    assert a.mailbox.qsize() == 0                        # on ne s'envoie pas de message à soi-même
    assert b.mailbox.qsize() == 1
    assert c.mailbox.qsize() == 0
    assert m.network.messages_delivered == 1


def test_communication_desactivee():
    m = SwarmModel(Params(n_drones=3, seed=2, comm_enabled=False))
    m.network.broadcast(m.drones[0], m.drones[0].make_message(tick=0), m.drones)
    assert all(drone.mailbox.qsize() == 0 for drone in m.drones)


# ---------- Fusion des connaissances ----------

def test_lire_un_message_fusionne_les_connaissances():
    m = SwarmModel(Params(n_drones=2, seed=3))
    a, b = m.drones
    b.receive(Message(
        sender_id=a.unique_id, tick=0,
        explored=frozenset({(3, 3), (3, 4)}), survivors=frozenset({(7, 7)}), target=(6, 6),
    ))
    b.read_inbox()
    assert {(3, 3), (3, 4), m.params.base} <= b.explored
    assert (7, 7) in b.known_survivors
    assert b.others_targets == {a.unique_id: (6, 6)}
    assert b.mailbox.empty()                         # la boîte est vidée après lecture


def test_les_cibles_des_autres_ne_sont_gardees_qu_un_tick():
    m = SwarmModel(Params(n_drones=2, seed=3))
    b = m.drones[1]
    b.others_targets = {99: (6, 6)}
    b.read_inbox()                                  # aucun nouveau message
    assert b.others_targets == {}


def test_un_message_est_lu_au_tick_suivant():
    # Envoyé au tick t, déposé dans la boîte, lu seulement au début du tick t+1
    m = SwarmModel(Params(n_drones=2, seed=4, comm_range=INFINI))
    m.step()
    assert all(drone.mailbox.qsize() == 1 for drone in m.drones)   # reçu, pas encore lu


def test_avec_communication_tout_le_monde_apprend_un_survivant():
    # Portée infinie : un survivant détecté au tick t est connu de tous au tick t + 2
    # (t+1 : il part dans les messages ; t+2 : les messages sont lus)
    m = SwarmModel(Params(seed=5, comm_range=INFINI, storm_tick=10_000))
    while m.n_found() == 0:
        m.step()
    premier = next(s for s in m.survivors if s.found_at is not None).cell.coordinate
    m.step()
    m.step()
    assert all(premier in drone.known_survivors for drone in m.drones)


def test_sans_communication_chacun_ne_connait_que_ce_qu_il_a_vu():
    m = SwarmModel(Params(seed=6, comm_enabled=False, storm_tick=10_000))
    visitees = {drone: {drone.position} for drone in m.drones}
    for _ in range(200):
        m.step()
        for drone in m.drones:
            visitees[drone].add(drone.position)
    for drone in m.drones:
        assert drone.explored == visitees[drone]
        assert drone.known_survivors <= visitees[drone]   # rayon 0 : vus en passant dessus


# ---------- Répartition des cibles ----------

def test_une_cible_annoncee_par_un_autre_est_evitee():
    # Sans obstacle, depuis la base (5,5), les 4 inconnues les plus proches sont ses voisines.
    # Trois sont annoncées par d'autres drones : il ne reste que (5,4).
    m = SwarmModel(Params(n_drones=2, seed=7, obstacle_ratio=0))
    drone = m.drones[1]
    drone.others_targets = {101: (6, 5), 102: (4, 5), 103: (5, 6)}
    for _ in range(20):
        assert drone._choose_target() == (5, 4)


def test_si_tout_est_pris_on_choisit_quand_meme():
    m = SwarmModel(Params(n_drones=2, seed=7, obstacle_ratio=0))
    drone = m.drones[1]
    toutes = {case for case in m.city.dist_to_base if case not in drone.explored}
    drone.others_targets = {i: case for i, case in enumerate(toutes)}
    assert drone._choose_target() is not None


def test_en_cas_de_conflit_seul_le_drone_au_plus_grand_id_cede():
    m = SwarmModel(Params(n_drones=2, seed=8))
    petit, grand = m.drones                         # créés dans cet ordre : petit id d'abord
    petit.target = grand.target = (5, 5)
    petit.others_targets = {grand.unique_id: (5, 5)}
    grand.others_targets = {petit.unique_id: (5, 5)}
    assert not petit._target_taken()
    assert grand._target_taken()


def test_la_communication_reduit_les_cibles_en_double():
    def doublons(comm):
        total = 0
        for graine in range(5):
            m = SwarmModel(Params(seed=graine, comm_enabled=comm, comm_range=INFINI, storm_tick=10_000))
            for _ in range(100):
                m.step()
                cibles = [d.target for d in m.drones if d.state == "exploring" and d.target]
                total += len(cibles) - len(set(cibles))
        return total

    assert doublons(comm=True) < doublons(comm=False)


# ---------- Collisions ----------

def test_jamais_deux_drones_en_exploration_sur_la_meme_case():
    for graine in range(5):
        m = SwarmModel(Params(seed=graine, storm_tick=10_000))
        for _ in range(300):
            m.step()
            positions = [d.position for d in m.drones
                         if d.state == "exploring" and d.position != m.params.base]
            assert len(positions) == len(set(positions))


def test_un_drone_qui_rentre_n_est_jamais_bloque():
    for graine in range(5):
        m = SwarmModel(Params(seed=graine, storm_tick=10_000))
        for _ in range(300):
            distances_avant = {d: m.city.dist_to_base[d.position] for d in m.drones}
            m.step()
            for drone in m.drones:
                if drone.state == "returning":
                    assert m.city.dist_to_base[drone.position] == distances_avant[drone] - 1


def test_l_evitement_de_collision_se_declenche():
    # 5 drones sur une petite carte : ils se gênent forcément de temps en temps
    m = SwarmModel(Params(seed=9, storm_tick=10_000))
    for _ in range(300):
        m.step()
    assert m.blocked_moves > 0


# ---------- Rapport à la base ----------

def test_un_survivant_est_rapporte_apres_avoir_ete_trouve():
    m = SwarmModel(Params(seed=10, storm_tick=10_000))
    for _ in range(300):
        m.step()
    assert m.n_reported() > 0
    for survivant in m.survivors:
        if survivant.reported_at is not None:
            assert survivant.found_at is not None
            assert survivant.reported_at >= survivant.found_at


def test_rapporte_seulement_par_un_drone_pose_a_la_base():
    m = SwarmModel(Params(n_drones=1, seed=11))
    drone, survivant = m.drones[0], m.survivors[0]
    drone.known_survivors.add(survivant.cell.coordinate)
    drone.move_to((1, 0) if (1, 0) not in m.city.obstacles else (0, 1))   # hors de la base
    m.report_to_base()
    assert survivant.reported_at is None
    drone.move_to(m.params.base)
    m.report_to_base()
    assert survivant.reported_at is not None


# ---------- Reproductibilité ----------

def test_simulation_avec_communication_reproductible():
    def trajectoire():
        m = SwarmModel(Params(seed=42, storm_tick=10_000))
        positions = []
        for _ in range(100):
            m.step()
            positions.append([d.position for d in m.drones])
        return positions

    assert trajectoire() == trajectoire()
