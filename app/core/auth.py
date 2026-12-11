"""Cuentas y sesiones (login simple, sin dependencias nuevas).

Contraseñas con PBKDF2-HMAC-SHA256 (stdlib): 600 000 iteraciones y sal
aleatoria de 16 bytes. La sesión es una cookie HttpOnly con un token
aleatorio; en la base solo se guarda el hash del token, no el token.
"""

import hashlib
import hmac
import json
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from .. import store
from ..model import default_scenario
from .common import _parse_body
from .state import JSON, now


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



def handle_auth(method, path, h, body):
    """Rutas /api/auth/* (register, login, logout, me).

    Las que crean sesión devuelven una tupla de 5 (con Set-Cookie);
    handle() normaliza el resto a 5.
    """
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
