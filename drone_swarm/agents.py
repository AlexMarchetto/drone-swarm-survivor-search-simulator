import asyncio
import math
import random

from mesa.discrete_space import CellAgent, FixedAgent

from drone_swarm.environment import Pos, bfs_distances, neighbors
from drone_swarm.messages import Message


class SurvivorAgent(FixedAgent):
    """Un survivant immobile dans les ruines."""

    def __init__(self, model, cell):
        super().__init__(model)      # enregistre l'agent auprès du modèle
        self.cell = cell             # le place sur la grille
        self.found_at = None         # tick de la première détection (None = pas encore trouvé)
        self.reported_at = None      # tick où sa position est rapportée à la base


class DroneAgent(CellAgent):
    """Un drone autonome. Il décide uniquement à partir de ce qu'il sait."""

    def __init__(self, model, cell):
        super().__init__(model)
        self.cell = cell
        self.battery = model.params.battery_ticks
        self.explored = self.scanned_cells(cell.coordinate)   # cases que CE drone sait explorées (par lui ou par les autres)
        self.known_survivors = set()        # survivants que CE drone connaît
        self.state = "exploring"            # état du drone : exploring, returning, charging
        self.target = None                  # case inexplorée visée (None = pas de cible)

        # Générateur aléatoire PROPRE au drone, tiré du générateur du modèle (donc reproductible).
        # Ainsi ses tirages ne dépendent pas de l'ordre dans lequel les drones s'exécutent :
        # indispensable en mode asyncio, où cet ordre n'est pas celui de création.
        self.own_random = random.Random(model.random.getrandbits(64))

        # Communication
        self.mailbox: asyncio.Queue[Message] = asyncio.Queue()   # boîte aux lettres
        self.others_targets: dict[int, Pos] = {}   # cibles annoncées par les drones à portée

        # Mémoire des distances vers la cible (évite un BFS par tick)
        self._target_distances: dict[Pos, int] = {}
        self._distances_for: Pos | None = None

    @property
    def position(self) -> Pos:
        """Position (x, y) du drone."""
        return self.cell.coordinate

    # ------------------------------------------------------------------
    # Phase 1 : lire, décider, envoyer
    # ------------------------------------------------------------------

    async def run_turn(self, barrier: asyncio.Barrier | None, tick: int) -> Pos:
        """Le tour du drone, exécuté comme une coroutine (mode asyncio).

        Tous les drones tournent en même temps dans la boucle asyncio. La barrière
        garantit que TOUS ont lu leurs messages avant que QUICONQUE n'envoie les siens :
        sinon un drone pourrait lire un message envoyé pendant ce même tick, alors que
        la radio met un tick à livrer un message. (barrier=None ne sert qu'à le démontrer
        dans les tests.)
        """
        self.read_inbox()
        if barrier is not None:
            await barrier.wait()          # point de rendez-vous : on attend les autres drones
        target = self.decide()
        self.model.network.broadcast(self, self.make_message(tick), self.model.drones)
        return target

    def receive(self, message: Message) -> None:
        """Appelé par le réseau : dépose un message dans la boîte aux lettres."""
        self.mailbox.put_nowait(message)

    def read_inbox(self) -> None:
        """Vide la boîte aux lettres et fusionne les messages avec la connaissance du drone.

        Les cibles des autres ne sont gardées que pour CE tick : on n'évite que les
        cibles des drones actuellement à portée (information fraîche et locale).
        La fusion ne dépend pas de l'ordre des messages (unions d'ensembles, dictionnaire
        indexé par expéditeur) : peu importe quel drone a envoyé en premier.
        """
        self.others_targets = {}
        while not self.mailbox.empty():
            message = self.mailbox.get_nowait()
            self.explored |= message.explored
            self.known_survivors |= message.survivors
            if message.target is not None:
                self.others_targets[message.sender_id] = message.target

    def decide(self) -> Pos:
        """Choisit la case visée, par subsomption (le 1er comportement actif gagne)."""
        city = self.model.city
        distance = city.dist_to_base[self.position]

        # Priorité 1 — Recharge : posé à la base et batterie pas pleine
        if self.position == self.model.params.base and self.battery < self.model.params.battery_ticks:
            self.state = "charging"
            return self.position

        # Priorité 2 — Retour : plus assez d'énergie pour s'éloigner
        if self.battery < distance + 2:
            self.state = "returning"
            return self._step_toward_base()

        # Priorité 3 — Exploration (comportement par défaut)
        self.state = "exploring"
        if self.model.params.strategy == "random":
            return self._wander()
        return self._explore()

    def make_message(self, tick: int) -> Message:
        """Le message que le drone diffuse : tout ce qu'il sait, plus sa cible.

        La cible n'est annoncée qu'en exploration : un drone qui rentre recharger
        ne doit pas « bloquer » une zone qu'il ne visitera pas avant longtemps.
        """
        return Message(
            sender_id=self.unique_id,
            tick=tick,
            explored=frozenset(self.explored),
            survivors=frozenset(self.known_survivors),
            target=self.target if self.state == "exploring" else None,
        )

    # ------------------------------------------------------------------
    # Comportements
    # ------------------------------------------------------------------

    def _wander(self) -> Pos:
        """Une case voisine accessible au hasard."""
        city = self.model.city
        choix = neighbors(self.position, city.width, city.height, city.obstacles)
        if not choix:
            return self.position
        return self.own_random.choice(choix)

    def _step_toward(self, distances: dict[Pos, int]) -> Pos:
        """La case voisine la plus proche de la destination décrite par `distances`."""
        city = self.model.city
        choix = neighbors(self.position, city.width, city.height, city.obstacles)
        return min(choix, key=distances.get)

    def _step_toward_base(self) -> Pos:
        return self._step_toward(self.model.city.dist_to_base)

    def _choose_target(self) -> Pos | None:
        """La case inexplorée la plus proche, en évitant les cibles annoncées par les autres.

        Égalités départagées au hasard. Si toutes les cases inconnues sont déjà
        visées par d'autres, on en prend quand même une (mieux que rester inactif).
        """
        city = self.model.city
        distances = bfs_distances(self.position, city.width, city.height, city.obstacles)

        # 1. Les cases atteignables que CE drone ne sait pas encore explorées
        inconnues = sorted(case for case in distances if case not in self.explored)
        if not inconnues:
            return None

        # 2. On retire celles que d'autres drones visent déjà (idée du « scatter » de l'article)
        prises = set(self.others_targets.values())
        libres = [case for case in inconnues if case not in prises]
        candidates = libres or inconnues

        # 3. Les plus proches, puis tirage au hasard parmi les ex aequo
        d_min = min(distances[case] for case in candidates)
        plus_proches = [case for case in candidates if distances[case] == d_min]
        return self.own_random.choice(plus_proches)

    def _target_taken(self) -> bool:
        """Vrai si un drone à portée vise la même case et a la priorité (plus petit unique_id).

        Sans cette règle de priorité, deux drones qui découvrent qu'ils visent la
        même case abandonneraient TOUS LES DEUX ; ici, un seul cède.
        """
        return any(
            other_id < self.unique_id and other_target == self.target
            for other_id, other_target in self.others_targets.items()
        )

    def _explore(self) -> Pos:
        """Avance d'un pas vers la case inexplorée la plus proche."""
        city = self.model.city

        # 1. Pas de cible, cible déjà explorée (par lui ou un autre), ou prise : on en change
        if self.target is None or self.target in self.explored or self._target_taken():
            self.target = self._choose_target()

        # 2. Tout est exploré : on se balade (comportement de dernier recours)
        if self.target is None:
            return self._wander()

        # 3. Distances depuis la cible, calculées une seule fois par cible
        if self._distances_for != self.target:
            self._target_distances = bfs_distances(self.target, city.width, city.height, city.obstacles)
            self._distances_for = self.target

        # 4. Un pas vers la cible
        return self._step_toward(self._target_distances)

    # ------------------------------------------------------------------
    # Phase 2 : appelées par le modèle
    # ------------------------------------------------------------------

    def move_to(self, pos: Pos) -> None:
        """Applique le déplacement décidé (et validé par le modèle)."""
        self.cell = self.model.grid[pos]
        self.explored |= self.scanned_cells(pos)

    def scanned_cells(self, pos: Pos) -> set[Pos]:
        """Cases balayées par le capteur depuis `pos` : rayon de détection (distance de Manhattan).

        Une case est « explorée » dès que le capteur l'a balayée, même si le drone n'y est
        pas passé : il n'a plus besoin d'y aller pour savoir si un survivant s'y trouve.
        Avec un rayon de 0 (échelle 2), seule la case survolée est explorée.
        """
        radius = self.model.params.detection_radius
        width, height = self.model.params.width, self.model.params.height
        x, y = pos
        return {(x + dx, y + dy)
                for dx in range(-radius, radius + 1)
                for dy in range(-radius + abs(dx), radius - abs(dx) + 1)
                if 0 <= x + dx < width and 0 <= y + dy < height
                and (x + dx, y + dy) not in self.model.city.obstacles}

    def update_battery(self) -> None:
        """Consommation en vol, recharge à la base."""
        params = self.model.params
        if self.state == "charging":
            # Posé à la base : on recharge, sans dépasser la batterie pleine
            taux = math.ceil(params.battery_ticks / params.recharge_ticks)
            self.battery = min(params.battery_ticks, self.battery + taux)
        else:
            # En vol (exploration ou retour) : 1 tick de vol = 1 unité d'énergie
            self.battery -= 1
