"""Algoritmo genético real, decodificador factible y CPM del grafo de recursos.

El código vive en submódulos por responsabilidad; este paquete solo
re-exporta la interfaz pública que usaban app.optimizer, app.core y
los tests.
"""

from .audit import audit
from .common import EPS, Infeasible
from .decode import decode
from .graph import Graph
from .layout import choose, layout
from .optimize import optimize

__all__ = ['EPS', 'Infeasible', 'Graph', 'layout', 'choose', 'decode',
           'audit', 'optimize']
