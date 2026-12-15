"""Boucle asyncio dédiée, qui tourne dans son propre thread.

Pourquoi un thread ? Mesa appelle `model.step()` de façon SYNCHRONE (une fonction
normale), et la visualisation Solara fait tourner sa propre boucle asyncio. Or on ne
peut pas lancer une boucle asyncio (`asyncio.run`) depuis une boucle qui tourne déjà :
Python lève « RuntimeError: asyncio.run() cannot be called from a running event loop ».

Solution : une seconde boucle, la nôtre, dans un thread à part. `step()` lui envoie
les coroutines des drones avec `asyncio.run_coroutine_threadsafe`, puis attend le
résultat. Pendant ce temps le thread principal est bloqué : le modèle n'est donc
jamais modifié par deux threads en même temps.
"""

import asyncio
import threading
from collections.abc import Coroutine
from typing import Any


class AsyncRuntime:
    """Une boucle asyncio qui tourne en permanence dans un thread « démon »."""

    def __init__(self):
        self.loop = asyncio.new_event_loop()
        # daemon=True : le thread s'arrête tout seul quand le programme se termine
        self.thread = threading.Thread(target=self.loop.run_forever, name="drones-asyncio", daemon=True)
        self.thread.start()

    def run(self, coroutine: Coroutine) -> Any:
        """Exécute une coroutine dans la boucle du thread et attend son résultat.

        Une exception levée dans la coroutine est relancée ici, dans le thread appelant.
        """
        future = asyncio.run_coroutine_threadsafe(coroutine, self.loop)
        return future.result()


_runtime: AsyncRuntime | None = None
_lock = threading.Lock()


def get_runtime() -> AsyncRuntime:
    """Le runtime partagé par tous les modèles du processus (créé au premier appel).

    Un seul thread suffit, même pour plusieurs simulations : chaque `step()` attend
    la fin de ses propres coroutines avant de rendre la main.
    """
    global _runtime
    with _lock:                      # deux threads ne doivent pas le créer en même temps
        if _runtime is None:
            _runtime = AsyncRuntime()
    return _runtime
