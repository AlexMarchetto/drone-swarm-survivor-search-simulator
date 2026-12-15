from dataclasses import dataclass

from drone_swarm.environment import Pos


@dataclass(frozen=True)
class Message:
    """Ce qu'un drone diffuse à ses voisins à chaque tick.

    frozen=True : un message ne peut plus être modifié une fois envoyé
    (comme un vrai paquet radio). Les ensembles sont des frozenset, c'est-à-dire
    des COPIES figées : si l'expéditeur continue d'explorer, le message ne change pas.
    """
    sender_id: int                  # unique_id Mesa de l'expéditeur
    tick: int                       # tick d'envoi
    explored: frozenset[Pos]        # toutes les cases que l'expéditeur sait explorées
    survivors: frozenset[Pos]       # tous les survivants que l'expéditeur connaît
    target: Pos | None              # case qu'il est en train de viser (None = aucune)
