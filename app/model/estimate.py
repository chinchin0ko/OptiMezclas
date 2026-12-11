"""Estimador de demanda de mortero a partir de la geometría del muro."""

import math

from .errors import ValidationError
from .kinds import KINDS


def estimate_demand(kind, geometry):
    """Estima la demanda de mortero (L) a partir de las dimensiones del muro.

    Devuelve {demand, area_neta, rendimiento} (litros, m², L/m²).
    `geometry` lleva largo y alto en metros y vanos en m²; para block y
    ladrillo además pieza_largo, pieza_alto, junta y espesor en cm; para
    aplanado solo espesor en cm. Lanza ValidationError si falta un campo
    o un valor está fuera de rango. Es una aproximación académica
    simplificada, no una especificación constructiva.
    """
    if kind not in KINDS[1:]:
        raise ValidationError('La estimación de demanda solo aplica a actividades con mortero.')
    if not isinstance(geometry, dict):
        raise ValidationError('La geometría debe ser un objeto con las dimensiones del muro.')
    def number(v, label, low):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < low:
            raise ValidationError(f'{label}: se requiere un número mayor o igual que {low}.')
        return float(v)
    largo = number(geometry.get('largo'), 'Geometría · largo (m)', 0.001)
    alto = number(geometry.get('alto'), 'Geometría · alto (m)', 0.001)
    vanos = number(geometry.get('vanos', 0), 'Geometría · vanos (m²)', 0)
    area_neta = largo * alto - vanos
    if area_neta <= 0:
        raise ValidationError('Geometría · vanos: los vanos deben ser menores que el área del muro (largo × alto).')
    if kind == 'aplanado':
        espesor = number(geometry.get('espesor'), 'Geometría · espesor (cm)', 0.001)
        rendimiento = espesor * 10
    else:
        pieza_largo = number(geometry.get('pieza_largo'), 'Geometría · largo de pieza (cm)', 0.001)
        pieza_alto = number(geometry.get('pieza_alto'), 'Geometría · alto de pieza (cm)', 0.001)
        junta = number(geometry.get('junta'), 'Geometría · junta (cm)', 0.001)
        espesor = number(geometry.get('espesor'), 'Geometría · espesor (cm)', 0.001)
        paso_largo = (pieza_largo + junta) / 100
        paso_alto = (pieza_alto + junta) / 100
        piezas_m2 = 1 / (paso_largo * paso_alto)
        mortero_pieza = ((pieza_largo + pieza_alto) * junta * espesor) / 1000
        rendimiento = piezas_m2 * mortero_pieza
    return {'demand': round(area_neta * rendimiento, 1), 'area_neta': round(area_neta, 2), 'rendimiento': round(rendimiento, 2)}
