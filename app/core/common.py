"""Ayudas comunes a las rutas: cuerpo JSON y ruta crítica."""

import json

from ..model import ValidationError


def _parse_body(body):
    if body is None or len(body) <= 0 or len(body) > 1_000_000:
        raise ValidationError(
            'El cuerpo JSON debe ocupar entre 1 byte y 1 MB.')
    return json.loads(body)


def critical_labels(plan):
    nodes = {n['id']: n for n in plan.get('graph', [])}
    labels = []
    for key in plan.get('critical_path', []):
        n = nodes.get(key)
        if not n or n.get('kind') in ('release', 'finish'):
            continue
        if not labels or labels[-1] != n.get('label'):
            labels.append(n.get('label'))
    return labels

