"""Enrutador de la API: guardas comunes y despacho por ruta."""

import logging
from urllib.parse import urlparse

from .. import store
from ..model import (default_scenario, estimate_demand, validate,
                     ValidationError)
from . import auth, runs, scenarios, state
from .common import _parse_body
from .state import JSON


def _route(method, path, headers, body):
    state.ensure_db()
    h = {k.lower(): v for k, v in headers.items()}
    parts = path.strip('/').split('/')
    if method != 'GET':
        # Sin CORS: además se rechazan escrituras originadas desde otro sitio.
        origin = h.get('origin')
        if origin and urlparse(origin).netloc != h.get('host'):
            return 403, {'error': 'Origen no permitido.'}, JSON, None
        if method in ('POST', 'PUT') and not h.get(
                'content-type', '').startswith('application/json'):
            return 415, {'error': 'Se requiere application/json.'}, JSON, None
    if path == '/api/health':
        with store.connect() as db:
            db.execute('SELECT 1')
        return 200, {'status': 'ok', 'app': 'OptiMezclas'}, JSON, None
    if path.startswith('/api/auth/'):
        return auth.handle_auth(method, path, h, body)
    # Todo lo demás requiere sesión: cada usuario solo ve sus edificios
    # y sus experimentos.
    user = auth._user_from_headers(h)
    if not user:
        return 401, {'error': 'Inicia sesión para continuar.'}, JSON, None
    if method == 'GET' and path == '/api/default':
        return 200, default_scenario(), JSON, None
    if method == 'POST' and path == '/api/validate':
        validate(_parse_body(body))
        return 200, {'valid': True}, JSON, None
    if method == 'POST' and path == '/api/estimate':
        data = _parse_body(body)
        if not isinstance(data, dict):
            raise ValidationError('El cuerpo debe ser un objeto JSON.')
        out = estimate_demand(data.get('kind'), data.get('geometry'))
        out['unit'] = 'L'
        return 200, out, JSON, None
    if path == '/api/scenarios':
        return scenarios.handle_scenarios(method, h, body, user)
    if len(parts) == 3 and parts[:2] == ['api', 'scenarios']:
        return scenarios.handle_scenario(method, parts[2], h, body, user)
    if path == '/api/runs':
        return runs.handle_runs(method, h, body, user)
    if len(parts) >= 3 and parts[:2] == ['api', 'runs']:
        return runs.handle_run(method, parts, h, body, user)
    return 404, {'error': 'Ruta no encontrada.'}, JSON, None


def handle(method, path, headers, body):
    """Punto de entrada único. headers: mapping (o Message de http.server).
    body: bytes del cuerpo o None. Devuelve
    (status, payload, content_type, filename, extra_headers): las rutas
    de cuentas que crean sesión ponen ahí el Set-Cookie."""
    try:
        out = _route(method, path, headers, body)
        if len(out) == 4:
            status, payload, ctype, filename = out
            return status, payload, ctype, filename, None
        return out
    except (ValidationError, ValueError, KeyError, TypeError) as e:
        return 400, {'error': str(e)}, JSON, None, None
    except Exception:
        logging.exception('Fallo de API')
        return 500, {'error': 'Error interno del servidor. '
                              'Consulta sus registros.'}, JSON, None, None
