"""Compatibilidad: el algoritmo genético vive ahora en app.ga.

Se mantiene este módulo para no romper los imports existentes
(`from app.optimizer import optimize, audit, Graph, ...`).
"""

from .ga import (EPS, Infeasible, Graph, layout, choose, decode, audit,
                 optimize)

__all__ = ['EPS', 'Infeasible', 'Graph', 'layout', 'choose', 'decode',
           'audit', 'optimize']
