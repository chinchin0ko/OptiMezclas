"""Rutas de escenarios: listar, crear, leer, actualizar y borrar."""

import json
import uuid

from .. import store
from ..model import validate
from .common import _parse_body
from .state import JSON, now


def handle_scenarios(method, h, body, user):
    """GET/POST /api/scenarios."""
    if method == 'GET':
        with store.connect() as db:
            rows = [dict(r) for r in db.execute(
                'SELECT id,name,updated FROM scenarios '
                'WHERE user_id=? ORDER BY updated DESC',
                (user['id'],))]
        return 200, rows, JSON, None
    if method == 'POST':
        s = validate(_parse_body(body))
        sid = uuid.uuid4().hex
        with store.connect() as db:
            db.execute('INSERT INTO scenarios VALUES (?,?,?,?,?)',
                       (sid, s['name'], now(), json.dumps(s),
                        user['id']))
        return 201, {'id': sid}, JSON, None


def handle_scenario(method, sid, h, body, user):
    """GET/PUT/DELETE /api/scenarios/{id}."""
    with store.connect() as db:
        row = db.execute(
            'SELECT * FROM scenarios WHERE id=? AND user_id=?',
            (sid, user['id'])).fetchone()
        if not row:
            return 404, {'error': 'Escenario inexistente.'}, JSON, None
        if method == 'GET':
            return 200, {'id': sid,
                         'scenario': json.loads(row['data'])}, JSON, None
        if method == 'PUT':
            s = validate(_parse_body(body))
            db.execute('UPDATE scenarios SET name=?,updated=?,data=? '
                       'WHERE id=? AND user_id=?',
                       (s['name'], now(), json.dumps(s), sid,
                        user['id']))
            return 200, {'id': sid}, JSON, None
        if method == 'DELETE':
            name = json.loads(row['data'])['name']
            db.execute('DELETE FROM scenarios WHERE id=? AND user_id=?',
                       (sid, user['id']))
            # Borrar también sus experimentos, incluidas las
            # variantes ("Nombre · ...") que guardan el mismo
            # escenario modificado; si no quedarían huérfanos en
            # Comparar e Historial.
            db.execute("DELETE FROM runs WHERE user_id=? AND "
                       "(name=? OR name LIKE ?)",
                       (user['id'], name, name + ' ·%'))
            return 200, {'deleted': True}, JSON, None
