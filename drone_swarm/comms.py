import math

from drone_swarm.environment import Pos
from drone_swarm.messages import Message


class CommNetwork:
    """Réseau Wi-Fi ad hoc entre drones (pas d'infrastructure : les réseaux sont détruits).

    Un message diffusé est déposé dans la boîte aux lettres (`inbox`) de chaque drone
    à portée. Il ne sera lu qu'au tick suivant : la radio n'est pas instantanée.
    """

    def __init__(self, enabled: bool, comm_range: float):
        self.enabled = enabled
        self.comm_range = comm_range
        self.messages_delivered = 0       # statistique : nombre de messages reçus

    def in_range(self, a: Pos, b: Pos) -> bool:
        """Portée radio = un disque : distance euclidienne (à vol d'oiseau, la radio
        n'a pas besoin de contourner les obstacles comme un drone)."""
        return math.dist(a, b) <= self.comm_range

    def broadcast(self, sender, message: Message, drones: list) -> None:
        """Dépose `message` dans la boîte aux lettres de chaque autre drone à portée."""
        if not self.enabled:
            return
        for other in drones:
            if other is not sender and self.in_range(sender.position, other.position):
                other.inbox.append(message)
                self.messages_delivered += 1
