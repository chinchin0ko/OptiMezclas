"""Escenarios académicos y validación independiente de la interfaz.

El código vive en submódulos por responsabilidad; este paquete solo
re-exporta la interfaz pública que usaban app.core, app.server y
los tests.
"""

from .errors import ValidationError
from .estimate import estimate_demand
from .kinds import KINDS
from .scenarios import default_scenario
from .validation import validate

__all__ = ['KINDS', 'ValidationError', 'default_scenario',
           'estimate_demand', 'validate']
