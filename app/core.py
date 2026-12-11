"""Lógica de la API de OptiMezclas, sin atarse a ningún servidor.

`handle(method, path, headers, body)` devuelve
(status, payload, content_type, filename). payload es dict (JSON) o
bytes/str. La usan tanto el servidor local (app/server.py) como las
funciones de Vercel (api/*.py), así que el comportamiento es el mismo en
los dos lados.

Ejecución de experimentos:
- Local: como antes, en un hilo en segundo plano; el front sondea el
  progreso ("Ronda X de 50") y puede cancelar.
- Vercel (OPTIMEZCLAS_SYNC_RUNS=1): el experimento corre dentro de la
  propia llamada (unos 3 s: caso base 2.7 s, Torre 2.8 s, dentro del
  límite de 10 s del plan Hobby). El front espera la respuesta y luego
  sondea una vez y lo ve completado. El progreso en vivo no se anima en
  la web: el overlay se queda en 0 % unos segundos y salta a "Terminado".
  Cancelar sí funciona: marca la fila como cancelada y el optimizador se
  detiene en la siguiente ronda.
"""
import csv
import hashlib
import hmac
import io
import json
import logging
import os
import re
import secrets
import threading
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from .model import default_scenario, estimate_demand, validate, ValidationError
from .optimizer import optimize
from . import store

SYNC_RUNS = os.environ.get('OPTIMEZCLAS_SYNC_RUNS', '') == '1'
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


# --- Cuentas y sesiones (login simple, sin dependencias nuevas) ---
# Contraseñas con PBKDF2-HMAC-SHA256 (stdlib): 600 000 iteraciones y sal
# aleatoria de 16 bytes. La sesión es una cookie HttpOnly con un token
# aleatorio; en la base solo se guarda el hash del token, no el token.
SESSION_DAYS = 7
_PBKDF2_ITERS = 600_000
_USERNAME_RE = re.compile(r'^[A-Za-z0-9_]{3,20}$')
_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'),
                                 salt, _PBKDF2_ITERS)
    return (f'pbkdf2_sha256${_PBKDF2_ITERS}$'
            f'{salt.hex()}${digest.hex()}')


def _check_password(password, stored):
    try:
        _, iters, salt_hex, hash_hex = stored.split('$')
        digest = hashlib.pbkdf2_hmac(
            'sha256', password.encode('utf-8'),
            bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def _cookie_header(token, max_age):
    return {'Set-Cookie': 'session=' + token + '; HttpOnly; Path=/; '
                          f'SameSite=Lax; Max-Age={max_age}'}


def _clear_cookie_header():
    return {'Set-Cookie': 'session=; HttpOnly; Path=/; '
                          'SameSite=Lax; Max-Age=0'}


def _new_session(db, user_id):
    """Crea la sesión y devuelve (token, cabecera Set-Cookie)."""
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
    expires = (datetime.now(timezone.utc)
               + timedelta(days=SESSION_DAYS)).isoformat()
    db.execute('DELETE FROM sessions WHERE expires<?', (now(),))
    db.execute('INSERT INTO sessions VALUES (?,?,?,?)',
               (token_hash, user_id, now(), expires))
    return token, _cookie_header(token, SESSION_DAYS * 86400)


def _user_from_headers(h):
    """Usuario de la sesión (cookie) o None. Vale en local y en Vercel."""
    try:
        cookie = h.get('cookie', '')
        token = None
        for part in cookie.split(';'):
            part = part.strip()
            if part.startswith('session='):
                token = part[len('session='):]
                break
        if not token:
            return None
        token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
        with store.connect() as db:
            row = db.execute('SELECT * FROM sessions WHERE token=?',
                             (token_hash,)).fetchone()
            if not row or row['expires'] < now():
                return None
            user = db.execute(
                'SELECT id, username, email FROM users WHERE id=?',
                (row['user_id'],)).fetchone()
            return dict(user) if user else None
    except Exception:
        return None


def _public_user(user):
    return {'id': user['id'], 'username': user['username'],
            'email': user['email']}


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


def _cancel_requested(rid):
    """¿Alguien pidió cancelar este experimento? (vale en los dos modos)."""
    if CANCEL.is_set() and ACTIVE == rid:
        return True
    try:
        with store.connect() as db:
            row = db.execute(
                'SELECT status FROM runs WHERE id=?', (rid,)).fetchone()
        return bool(row and row['status'] == 'cancelled')
    except Exception:
        return False


def _finish_run(rid, result):
    """Guarda el resultado, salvo que el experimento ya se haya cancelado
    (en ese caso no se pisa la cancelación)."""
    try:
        with store.connect() as db:
            row = db.execute(
                'SELECT status FROM runs WHERE id=?', (rid,)).fetchone()
            if row and row['status'] == 'cancelled':
                return
            status = 'cancelled' if result.get('cancelled') else 'completed'
            db.execute('UPDATE runs SET status=?,result=? WHERE id=?',
                       (status, json.dumps(result, allow_nan=False), rid))
    except Exception:
        logging.exception('No se pudo guardar el resultado del experimento')


def _run_inline(rid, s):
    """Corre el optimizador en esta misma llamada (modo Vercel).

    Se llama DESPUÉS de soltar LOCK (quien llama ya dejó ACTIVE=rid);
    por eso el finally puede tomar LOCK sin bloquearse.

    El progreso y la cancelación NO tocan la base de datos en este
    modo: el optimizador los consulta una vez por individuo evaluado
    (2000 veces por experimento) y en Vercel cada consulta abre una
    conexión nueva a Postgres, lo que colgaba la petición más de 60 s
    y tumbaba la siembra. El front web no muestra el progreso
    intermedio de todos modos (consulta el resultado cuando el POST
    responde) y _finish_run deja el progreso final guardado; la
    cancelación en la web queda como antes (la petición de cancelar
    marca el experimento y _finish_run no pisa ese estado).
    """
    try:
        result = optimize(s, lambda *args: None,
                          lambda: CANCEL.is_set() and ACTIVE == rid)
        _finish_run(rid, result)
    except Exception:
        logging.exception('Fallo del optimizador')
        with store.connect() as db:
            db.execute("UPDATE runs SET status='failed',error=? WHERE id=?",
                       ('Error interno en el optimizador. '
                        'Revisa los registros del servidor.', rid))
    finally:
        global ACTIVE
        with LOCK:
            if ACTIVE == rid:
                ACTIVE = None


def _worker(rid, s):
    """Corre el optimizador en segundo plano (modo local)."""
    try:
        def progress(current, total, _):
            with store.connect() as db:
                db.execute('UPDATE runs SET progress=? WHERE id=?',
                           (current, rid))

        result = optimize(s, progress, CANCEL.is_set)
        _finish_run(rid, result)
    except Exception:
        logging.exception('Fallo del optimizador')
        with store.connect() as db:
            db.execute("UPDATE runs SET status='failed',error=? WHERE id=?",
                       ('Error interno en el optimizador. '
                        'Revisa los registros del servidor.', rid))
    finally:
        global ACTIVE
        with LOCK:
            if ACTIVE == rid:
                ACTIVE = None


def _parse_body(body):
    if body is None or len(body) <= 0 or len(body) > 1_000_000:
        raise ValidationError(
            'El cuerpo JSON debe ocupar entre 1 byte y 1 MB.')
    return json.loads(body)


def _route(method, path, headers, body):
    global ACTIVE
    ensure_db()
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
        # Rutas de cuentas. Las que crean sesión devuelven una tupla de 5
        # (con cabeceras Set-Cookie); handle() normaliza el resto a 5.
        if method == 'POST' and path == '/api/auth/register':
            data = _parse_body(body)
            username = str(data.get('username', '')).strip()
            email = str(data.get('email', '')).strip().lower()
            password = data.get('password', '')
            if not username or not email or not password:
                return 400, {'error': 'Faltan datos: usuario, correo y '
                                       'contraseña.'}, JSON, None, None
            if not _USERNAME_RE.match(username):
                return 400, {'error': 'El nombre de usuario debe tener '
                                       'entre 3 y 20 caracteres (letras, '
                                       'números y guion bajo).'}, JSON, None, None
            if not _EMAIL_RE.match(email):
                return 400, {'error': 'Escribe un correo válido.'}, \
                    JSON, None, None
            if not isinstance(password, str) or len(password) < 8:
                return 400, {'error': 'La contraseña debe tener al menos '
                                       '8 caracteres.'}, JSON, None, None
            with store.connect() as db:
                if db.execute('SELECT id FROM users WHERE username=?',
                              (username,)).fetchone():
                    return 409, {'error': 'Ese nombre de usuario ya está '
                                           'en uso.'}, JSON, None, None
                if db.execute('SELECT id FROM users WHERE email=?',
                              (email,)).fetchone():
                    return 409, {'error': 'Ese correo ya tiene una '
                                           'cuenta.'}, JSON, None, None
                uid = uuid.uuid4().hex
                db.execute('INSERT INTO users VALUES (?,?,?,?,?)',
                           (uid, username, email, _hash_password(password),
                            now()))
                # El primer usuario reclama los datos de antes del login
                # (la cuenta de demostración, supersu).
                n = db.execute(
                    'SELECT COUNT(*) AS n FROM users').fetchone()['n']
                if n == 1:
                    db.execute('UPDATE scenarios SET user_id=? '
                               'WHERE user_id IS NULL', (uid,))
                    db.execute('UPDATE runs SET user_id=? '
                               'WHERE user_id IS NULL', (uid,))
                # Cada cuenta nueva empieza con el caso base, salvo que
                # ya tenga escenarios (por ejemplo, los reclamados).
                has = db.execute(
                    'SELECT COUNT(*) AS n FROM scenarios WHERE user_id=?',
                    (uid,)).fetchone()['n']
                if has == 0:
                    s = default_scenario()
                    db.execute('INSERT INTO scenarios VALUES (?,?,?,?,?)',
                               (uuid.uuid4().hex, s['name'], now(),
                                json.dumps(s), uid))
                token, headers = _new_session(db, uid)
            return 201, {'user': {'id': uid, 'username': username,
                                  'email': email}}, JSON, None, headers
        if method == 'POST' and path == '/api/auth/login':
            data = _parse_body(body)
            login = str(data.get('login', '')).strip()
            password = data.get('password', '')
            if not login or not password:
                return 400, {'error': 'Escribe tu usuario o correo y tu '
                                       'contraseña.'}, JSON, None, None
            with store.connect() as db:
                user = db.execute(
                    'SELECT * FROM users WHERE username=? OR email=?',
                    (login, login.lower())).fetchone()
            if not user or not _check_password(password,
                                               user['password_hash']):
                return 401, {'error': 'Usuario o contraseña '
                                       'incorrectos.'}, JSON, None, None
            with store.connect() as db:
                token, headers = _new_session(db, user['id'])
            return 200, {'user': _public_user(user)}, JSON, None, headers
        if method == 'POST' and path == '/api/auth/logout':
            token = None
            for part in h.get('cookie', '').split(';'):
                part = part.strip()
                if part.startswith('session='):
                    token = part[len('session='):]
            if token:
                with store.connect() as db:
                    db.execute(
                        'DELETE FROM sessions WHERE token=?',
                        (hashlib.sha256(token.encode('utf-8')).hexdigest(),))
            return 200, {'ok': True}, JSON, None, _clear_cookie_header()
        if method == 'GET' and path == '/api/auth/me':
            me = _user_from_headers(h)
            if not me:
                return 401, {'error': 'Inicia sesión para continuar.'}, \
                    JSON, None, None
            return 200, {'user': me}, JSON, None, None
        return 404, {'error': 'Ruta no encontrada.'}, JSON, None, None
    # Todo lo demás requiere sesión: cada usuario solo ve sus edificios
    # y sus experimentos.
    user = _user_from_headers(h)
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
    if len(parts) == 3 and parts[:2] == ['api', 'scenarios']:
        sid = parts[2]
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
    if path == '/api/runs':
        if method == 'GET':
            with store.connect() as db:
                rows = []
                for row in db.execute(
                        'SELECT * FROM runs WHERE user_id=? '
                        'ORDER BY created DESC LIMIT 100', (user['id'],)):
                    r = dict(row)
                    result = json.loads(r.pop('result')) if r['result'] else None
                    scenario = json.loads(r.pop('scenario'))
                    r['summary'] = (result['plans'][0]['metrics']
                                    if result and result.get('plans') else None)
                    r['critical_path'] = (critical_labels(result['plans'][0])
                                          if result and result.get('plans') else [])
                    r['plans'] = ([dict(rank=p['rank'], metrics=p['metrics'],
                                        critical_path=critical_labels(p))
                                   for p in result['plans']]
                                  if result and result.get('plans') else [])
                    r['target'] = scenario['target']
                    r['reuse'] = scenario['reuse']
                    r['seed'] = scenario['ga']['seed']
                    r['mixers'] = scenario['mixer']['count']
                    r['crews'] = scenario['crews']
                    rows.append(r)
            return 200, rows, JSON, None
        if method == 'POST':
            s = validate(_parse_body(body))
            with LOCK:
                if ACTIVE:
                    return 409, {'error': 'Ya hay un experimento en '
                                          'ejecución.', 'id': ACTIVE}, JSON, None
                with store.connect() as db:
                    for row in db.execute(
                            "SELECT id,scenario FROM runs "
                            "WHERE status='completed' AND user_id=?",
                            (user['id'],)):
                        if json.loads(row['scenario']) == s:
                            return 200, {'id': row['id'],
                                         'duplicate': True}, JSON, None
                rid = uuid.uuid4().hex
                ACTIVE = rid
                # En los dos modos: un experimento nuevo empieza sin
                # cancelación pedida (en modo síncrono un CANCEL viejo
                # de un contenedor caliente lo cancelaría al instante).
                CANCEL.clear()
                with store.connect() as db:
                    db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?)',
                               (rid, s['name'], now(), 'running', 0,
                                s['ga']['generations'], json.dumps(s),
                                None, None, user['id']))
                if not SYNC_RUNS:
                    threading.Thread(target=_worker, args=(rid, s),
                                     daemon=True).start()
            if SYNC_RUNS:
                # Fuera del LOCK: _run_inline lo toma en su finally.
                _run_inline(rid, s)
            return 202, {'id': rid}, JSON, None
    if len(parts) >= 3 and parts[:2] == ['api', 'runs']:
        rid = parts[2]
        with store.connect() as db:
            row = db.execute(
                'SELECT * FROM runs WHERE id=? AND user_id=?',
                (rid, user['id'])).fetchone()
        if not row:
            return 404, {'error': 'Experimento inexistente.'}, JSON, None
        r = dict(row)
        r['scenario'] = json.loads(r['scenario'])
        r['result'] = json.loads(r['result']) if r['result'] else None
        if method == 'GET' and len(parts) == 3:
            return 200, r, JSON, None
        if method == 'POST' and len(parts) == 4 and parts[3] == 'cancel':
            with LOCK:
                if ACTIVE == rid:
                    CANCEL.set()
            with store.connect() as db:
                db.execute("UPDATE runs SET status='cancelled' "
                           "WHERE id=? AND status='running'", (rid,))
            return 200, {'status': 'cancel_requested'}, JSON, None
        if method == 'GET' and len(parts) == 4 and parts[3] == 'export.json':
            return 200, r, JSON, f'OptiMezclas-{rid[:8]}.json'
        if method == 'GET' and len(parts) == 4 and parts[3] == 'export.csv':
            out = io.StringIO()
            writer = csv.writer(out)
            writer.writerow(['plan', 'seccion', 'id', 'actividad', 'receta',
                             'inicio_min', 'fin_min', 'volumen_L',
                             'costo_MXN', 'desperdicio_L', 'retraso_min'])

            def safe(v):
                return ("'" + v if isinstance(v, str) and v[:1] in
                        ('=', '+', '-', '@', '\t', '\r') else v)

            for p in (r['result'] or {}).get('plans', []):
                m = p['metrics']
                writer.writerow([p['rank'], 'resumen', '', '', '', '', '',
                                 m['produced'], m['cost'], m['waste'],
                                 m['delay']])
                for a in p['activities']:
                    writer.writerow([p['rank'], 'actividad', safe(a['id']),
                                     safe(a['name']), ';'.join(a['recipes']),
                                     a['start'], a['end'], a['demand'],
                                     '', '', ''])
                for b in p['batches']:
                    writer.writerow([p['rank'], 'tanda', safe(b['id']),
                                     safe(b['owner']), safe(b['recipe']),
                                     b['start'], b['end'], b['volume'], '',
                                     b['remaining'], ''])
                for x in p['allocations']:
                    writer.writerow([p['rank'], 'asignacion', safe(x['batch']),
                                     safe(x['activity']), safe(x['recipe']),
                                     x['start'], x['end'], x['volume'],
                                     '', '', ''])
            return 200, '\ufeff' + out.getvalue(), \
                'text/csv; charset=utf-8', f'OptiMezclas-{rid[:8]}.csv'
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
