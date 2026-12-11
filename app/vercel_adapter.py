"""Adaptador para las funciones serverless de Vercel (Python).

Cada archivo de api/*.py hace:

    from app.vercel_adapter import make_handler
    handler = make_handler()

Vercel invoca la clase `handler` (subclase de BaseHTTPRequestHandler) con
la ruta real de la petición. Aquí solo se lee el cuerpo, se llama a
app.core.handle y se escribe la respuesta con las mismas cabeceras que el
servidor local. Toda la lógica (rutas, base de datos, optimizador) vive en
app/core.py, así que la web se comporta igual que el servidor local.
"""
import json
import logging
import os
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse

from . import core

CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
       "script-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          'static')


def make_handler():
    class VercelHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            logging.info(fmt, *args)

        def send(self, status, payload,
                 content_type='application/json; charset=utf-8',
                 filename=None, extra_headers=None):
            if content_type.startswith('application/json'):
                body = json.dumps(payload, ensure_ascii=False,
                                  allow_nan=False).encode()
            elif isinstance(payload, bytes):
                body = payload
            else:
                body = payload.encode()
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Security-Policy', CSP)
            if filename:
                self.send_header('Content-Disposition',
                                 f'attachment; filename="{filename}"')
            for name, value in (extra_headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def read_body(self):
            n = int(self.headers.get('Content-Length', '0'))
            if n <= 0:
                return None
            return self.rfile.read(min(n, 1_000_001))

        def do_GET(self):
            self.dispatch('GET')

        def do_POST(self):
            self.dispatch('POST')

        def do_PUT(self):
            self.dispatch('PUT')

        def do_DELETE(self):
            self.dispatch('DELETE')

        def dispatch(self, method):
            try:
                path = urlparse(self.path).path
                if method == 'GET' and not path.startswith('/api/'):
                    # El front lo sirve la propia función, igual que el
                    # servidor local: en este proyecto Vercel invoca una
                    # función para cualquier ruta (los rewrites de
                    # vercel.json no sirvieron el estático, todo llegaba
                    # a core.handle y la puerta de sesión devolvía 401).
                    names = {'/': 'index.html', '/styles.css': 'styles.css',
                             '/js/utils.js': 'js/utils.js',
                             '/js/views.js': 'js/views.js',
                             '/js/editor.js': 'js/editor.js',
                             '/js/runs.js': 'js/runs.js',
                             '/js/auth.js': 'js/auth.js',
                             '/js/presentation.js': 'js/presentation.js',
                             '/js/main.js': 'js/main.js',
                             '/app/static/index.html': 'index.html',
                             '/app/static/styles.css': 'styles.css',
                             '/app/static/js/utils.js': 'js/utils.js',
                             '/app/static/js/views.js': 'js/views.js',
                             '/app/static/js/editor.js': 'js/editor.js',
                             '/app/static/js/runs.js': 'js/runs.js',
                             '/app/static/js/auth.js': 'js/auth.js',
                             '/app/static/js/presentation.js':
                                 'js/presentation.js',
                             '/app/static/js/main.js': 'js/main.js'}
                    if path in names:
                        types = {'.html': 'text/html',
                                 '.js': 'text/javascript',
                                 '.css': 'text/css'}
                        f = os.path.join(STATIC_DIR, names[path])
                        with open(f, 'rb') as fh:
                            return self.send(
                                200, fh.read(),
                                types[os.path.splitext(f)[1]]
                                + '; charset=utf-8')
                body = self.read_body() if method in ('POST', 'PUT') else None
                status, payload, ctype, filename, extra = core.handle(
                    method, path, self.headers, body)
                self.send(status, payload, ctype, filename, extra)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                logging.exception('Fallo de API')
                self.send(500, {'error': 'Error interno del servidor. '
                                         'Consulta sus registros.'})

    return VercelHandler
