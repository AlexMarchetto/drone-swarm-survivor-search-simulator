from dataclasses import dataclass

# --- Échelle de la simulation (choix à justifier à l'oral) ---
CELL_SIZE_M = 30   # côté d'une case, en mètres
TICK_S = 30        # durée d'un tick, en secondes


def meters_to_cells(meters: float) -> int:
    """Convertit une distance en mètres en nombre de cases entières.
    
    On tronque : une case ne compte que si elle est entièrement dans la portée.
    """
    return int(meters // CELL_SIZE_M)


def minutes_to_ticks(minutes: float) -> int:
    """Convertit une durée en minutes en nombre de ticks."""
    return int(minutes * 60 // TICK_S)


@dataclass
class Params:
    # Environnement
    width: int = 10
    height: int = 10
    base: tuple[int, int] | None = None   # None = centre de la grille (voir __post_init__)
    obstacle_ratio: float = 0.15      # proportion de cases interdites au vol
    n_survivors: int = 10
    max_ticks: int = 5000             # limite de sécurité : la recherche s'arrête dès que tous
                                      # les survivants sont trouvés (la tempête n'est que le contexte
                                      # du scénario) ; cette limite ne sert que si un survivant
                                      # est hors de portée de la batterie

    # Drones (valeurs de l'article converties)
    n_drones: int = 5
    battery_ticks: int = minutes_to_ticks(28)       # Tableau 2, p. 11
    recharge_ticks: int = 10
    detection_radius: int = meters_to_cells(15)     # Tableau 3, p. 12
    strategy: str = "frontier"        # "frontier" (vers l'inconnu) ou "random" (wander)

    # Communication
    comm_enabled: bool = True
    comm_range: float = 4             # en cases, distance euclidienne ; réduit volontairement
                                      # (805 m = 26 cases = presque toute la grille) ;
                                      # float("inf") = portée illimitée

    # Exécution
    async_mode: bool = True           # True : drones = coroutines asyncio (étape 4) ;
                                      # False : version séquentielle de référence (même résultat)

    seed: int | None = None

    def __post_init__(self):
        """Appelé automatiquement après le __init__ généré par la dataclass.

        Base au centre par défaut : avec 56 ticks de batterie, un drone ne peut faire
        l'aller-retour que vers les cases à moins de ~28 cases de la base. Depuis un
        coin de la grille 30 x 30, cela ne couvre que 45 % de la carte ; depuis le
        centre, 99 %.
        """
        if self.base is None:
            self.base = (self.width // 2, self.height // 2)