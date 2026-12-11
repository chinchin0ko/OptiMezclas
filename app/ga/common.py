"""Constantes y errores compartidos por el algoritmo genético."""


EPS = 1e-7


class Infeasible(ValueError):
    """Un individuo no puede decodificarse en un plan factible."""
    pass
