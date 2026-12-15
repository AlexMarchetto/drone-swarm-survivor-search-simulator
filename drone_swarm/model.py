import asyncio
import dataclasses

import mesa
from mesa.discrete_space import OrthogonalVonNeumannGrid

from drone_swarm.agents import DroneAgent, SurvivorAgent
from drone_swarm.async_runtime import get_runtime
from drone_swarm.comms import CommNetwork
from drone_swarm.config import Params
from drone_swarm.environment import Pos, generate_map, neighbors


class SwarmModel(mesa.Model):
    """Simulation de l'essaim de drones."""

    def __init__(self, params: Params | None = None, seed: int | None = None, scenario=None,
                 **overrides):
        """Deux façons de créer un modèle :

        - SwarmModel(Params(n_drones=3))  : à partir d'un objet Params (scripts, tests) ;
        - SwarmModel(n_drones=3)          : avec des arguments nommés, comme l'exigent
          la visualisation Solara et batch_run (étape 6).

        `scenario` est ignoré : depuis Mesa 3.5.4, le bouton Reset de Solara passe toujours
        un objet Scenario (mécanisme expérimental de Mesa) ; nos paramètres sont dans Params.

        `seed` est un paramètre explicite (et pas seulement un champ de Params) car batch_run
        regarde la signature du constructeur : s'il y trouve `seed`, il lui passe la graine de
        chaque répétition ; sinon il passerait un argument `rng` inconnu de Params.
        """
        if seed is not None:
            overrides["seed"] = seed
        if params is None:
            params = Params(**overrides)
        elif overrides:
            params = dataclasses.replace(params, **overrides)
        super().__init__(rng=params.seed)   # la graine initialise self.random
        self.params = params

        # 1. La carte, générée avec le générateur du modèle (donc reproductible)
        self.city = generate_map(params, self.random)

        # 2. La grille Mesa (pas de capacité : plusieurs drones peuvent être à la base)
        self.grid = OrthogonalVonNeumannGrid(
            (params.width, params.height), torus=False, random=self.random
        )

        # 3. Les survivants, aux positions choisies par generate_map
        self.survivors = []
        for position in self.city.survivors:
            cell = self.grid[position]
            self.survivors.append(SurvivorAgent(self, cell))

        # 4. Les drones, tous à la base
        self.drones = []
        base_cell = self.grid[params.base]
        for _ in range(params.n_drones):
            self.drones.append(DroneAgent(self, base_cell))

        # 5. Le réseau radio entre drones
        self.network = CommNetwork(params.comm_enabled, params.comm_range)

        # Mode asyncio : la barrière ne se désactive que pour démontrer son utilité (tests)
        self.use_barrier = True

        # Statistiques
        self.blocked_moves = 0          # déplacements refusés pour éviter une collision
        self.finished_at = None         # tick où le dernier survivant est trouvé (durée de la mission)

        # 6. Collecte des indicateurs, une ligne par tick (courbes de la visualisation,
        #    analyse des expériences). Les noms des colonnes sont ceux des courbes.
        self.datacollector = mesa.DataCollector(model_reporters={
            "Trouvés (%)": lambda m: 100 * m.n_found() / len(m.survivors),
            "Rapportés (%)": lambda m: 100 * m.n_reported() / len(m.survivors),
            "Couverture (%)": lambda m: 100 * m.coverage(),
            "Drones en vol": lambda m: sum(d.state != "charging" and d.position != m.params.base
                                           for d in m.drones),
            "Messages reçus": lambda m: m.network.messages_delivered,
            "Déplacements bloqués": lambda m: m.blocked_moves,
        })
        self.datacollector.collect(self)    # état initial (tick 0)

    def step(self):
        """Un tick de simulation (self.steps est déjà incrémenté par Mesa)."""
        # ---- Phase 1 : chaque drone lit, décide, envoie (aucun drone ne bouge) ----
        if self.params.async_mode:
            intentions = get_runtime().run(self.concurrent_phase())
        else:
            intentions = self.sequential_phase()

        # ---- Phase 2 : environnement ----
        self.apply_moves(intentions)

        for drone in self.drones:
            drone.update_battery()
            if drone.battery < 0:
                raise RuntimeError(f"Le drone {drone.unique_id} est tombé en panne en {drone.position}")

        self.detect_survivors()
        self.report_to_base()
        self.datacollector.collect(self)

        # Fin de simulation : dès que tous les survivants sont trouvés (durée de la mission),
        # ou à la limite de sécurité si certains restent introuvables
        if self.n_found() == len(self.survivors):
            self.finished_at = self.steps
            self.running = False
        elif self.steps >= self.params.max_ticks:
            self.running = False

    def sequential_phase(self) -> dict[DroneAgent, Pos]:
        """Phase 1, version séquentielle (référence) : tout le monde lit, puis décide, puis envoie."""
        for drone in self.drones:
            drone.read_inbox()
        intentions = {drone: drone.decide() for drone in self.drones}
        for drone in self.drones:
            self.network.broadcast(drone, drone.make_message(self.steps), self.drones)
        return intentions

    async def concurrent_phase(self) -> dict[DroneAgent, Pos]:
        """Phase 1, version concurrente : chaque drone est une coroutine (run_turn).

        asyncio.gather lance toutes les coroutines « en même temps » et attend qu'elles
        aient toutes fini. La barrière (une par tick) sépare la lecture de l'envoi.
        """
        barrier = asyncio.Barrier(len(self.drones)) if self.use_barrier else None
        targets = await asyncio.gather(
            *(drone.run_turn(barrier, self.steps) for drone in self.drones)
        )
        return dict(zip(self.drones, targets))      # gather rend les résultats dans l'ordre

    def apply_moves(self, intentions: dict[DroneAgent, Pos]) -> None:
        """Applique les déplacements en évitant les collisions entre drones.

        Règle : un drone en exploration ne peut pas entrer dans une case déjà occupée
        par un drone, ni dans une case qu'un autre drone vient de réserver ce tick-ci.
        S'il est bloqué, il s'écarte sur une case voisine libre tirée au hasard (esquive),
        ou reste sur place si aucune n'est libre. Sans esquive, deux drones qui visent
        chacun la case de l'autre restent bloqués face à face jusqu'à ce que leur batterie
        les oblige à rentrer (interblocage découvert lors des expériences de l'étape 6).
        Exceptions : la base (plusieurs drones peuvent s'y poser), et les drones qui
        rentrent ou rechargent (couloir de retour prioritaire, à une autre altitude).
        Ces exceptions garantissent qu'un drone qui rentre n'est jamais retardé,
        donc que l'invariant « batterie >= distance à la base » reste vrai.
        """
        base = self.params.base
        occupied = {drone.position for drone in self.drones if drone.position != base}
        reserved = set()
        for drone in self.drones:                 # ordre fixe : ordre de création
            target = intentions[drone]
            wants_to_move = target != drone.position
            if drone.state == "exploring" and wants_to_move and target != base:
                if target in occupied or target in reserved:
                    self.blocked_moves += 1
                    target = self.sidestep(drone, occupied | reserved)
            if target != base:
                reserved.add(target)
            drone.move_to(target)

    def sidestep(self, drone: DroneAgent, taken: set[Pos]) -> Pos:
        """Case d'esquive d'un drone bloqué : une voisine libre au hasard, sinon sa case.

        Une esquive coûte un déplacement comme un autre ; elle ne viole pas l'invariant de
        batterie car le drone n'explore que s'il a au moins 2 ticks de marge.
        """
        free = [cell for cell in neighbors(drone.position, self.params.width,
                                           self.params.height, self.city.obstacles)
                if cell not in taken]
        return drone.own_random.choice(free) if free else drone.position

    def detect_survivors(self):
        """Un survivant est repéré dès qu'il est à portée de détection d'un drone."""
        for drone in self.drones:
            dx, dy = drone.position
            for survivor in self.survivors:
                sx, sy = survivor.cell.coordinate
                distance = abs(dx - sx) + abs(dy - sy)
                if distance <= self.params.detection_radius:
                    drone.known_survivors.add((sx, sy))
                    if survivor.found_at is None:
                        survivor.found_at = self.steps

    def report_to_base(self):
        """Un drone posé à la base transmet aux secouristes les survivants qu'il connaît.

        La base ne renvoie rien aux drones : ce n'est pas un relais d'information
        (sinon, même « communication OFF », les drones partageraient via la base).
        """
        for drone in self.drones:
            if drone.position != self.params.base:
                continue
            for survivor in self.survivors:
                if survivor.reported_at is None and survivor.cell.coordinate in drone.known_survivors:
                    survivor.reported_at = self.steps

    # ---- Indicateurs ----

    def n_found(self) -> int:
        """Nombre de survivants trouvés par au moins un drone."""
        return sum(1 for s in self.survivors if s.found_at is not None)

    def n_reported(self) -> int:
        """Nombre de survivants dont la position est connue à la base."""
        return sum(1 for s in self.survivors if s.reported_at is not None)

    def coverage(self) -> float:
        """Part des cases libres explorées par au moins un drone (entre 0 et 1)."""
        explorees = set().union(*(drone.explored for drone in self.drones))
        return len(explorees) / len(self.city.dist_to_base)
