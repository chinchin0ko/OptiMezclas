"""Estado compartido de la API: lo que cambia mientras corre.

LOCK/CANCEL/ACTIVE coordinan el experimento en curso; _DB_READY marca la
base inicializada. SYNC_RUNS NO vive aquí: lo define el paquete
(app.core.SYNC_RUNS) porque los tests lo cambian con
`core.SYNC_RUNS = True` y el enrutador debe ver ese cambio; por eso se
lee en cada llamada con sync_runs().
"""

import os
import threading
from datetime import datetime, timezone

from .. import store

LOCK = threading.Lock()
CANCEL = threading.Event()
ACTIVE = None
_DB_READY = False
_DB_LOCK = threading.Lock()

JSON = 'application/json; charset=utf-8'


def now():
    return datetime.now(timezone.utc).isoformat()


def ensure_db():
    global _DB_READY
    if _DB_READY:
        return
    with _DB_LOCK:
        if not _DB_READY:
            store.init_db()
            _DB_READY = True


def sync_runs():
    """¿Los experimentos corren dentro de la propia llamada (Vercel)?

    Se lee del paquete en cada llamada (no se cachea en import) para
    que `core.SYNC_RUNS = True` lo active también aquí.
    """
    import app.core as pkg
    return pkg.SYNC_RUNS
