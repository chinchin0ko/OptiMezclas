"""Servidor local sin dependencias externas. SQLite conserva escenarios y experimentos.

La lógica de la API vive en app/core.py (la misma que usan las funciones
de Vercel); este archivo es solo el adaptador HTTP local, incluido el
servicio de los archivos estáticos.
"""
import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from . import core, store
from .model import default_scenario

ROOT = Path(__file__).parent
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
       "script-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'")


class Handler(BaseHTTPRequestHandler):
    server_version = 'OptiMezclas/1.0'

    def log_message(self, fmt, *args):
        logging.info(fmt, *args)

    def send(self, status, payload, content_type='application/json; charset=utf-8',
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
        # Se lee un byte de más para detectar cuerpos de más de 1 MB;
        # el límite exacto lo aplica core (solo en las rutas que lo usan).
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
                names = {'/': 'index.html', '/styles.css': 'styles.css',
                         '/js/utils.js': 'js/utils.js',
                         '/js/views.js': 'js/views.js',
                         '/js/editor.js': 'js/editor.js',
                         '/js/runs.js': 'js/runs.js',
                         '/js/auth.js': 'js/auth.js',
                         '/js/presentation.js': 'js/presentation.js',
                         '/js/main.js': 'js/main.js'}
                if path in names:
                    types = {'.html': 'text/html', '.js': 'text/javascript',
                             '.css': 'text/css'}
                    f = ROOT / 'static' / names[path]
                    return self.send(200, f.read_bytes(),
                                     types[f.suffix] + '; charset=utf-8')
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


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    store.init_db()
    port = int(os.environ.get('PORT', '8080'))
    host = os.environ.get('HOST', '127.0.0.1')
    server = ThreadingHTTPServer((host, port), Handler)
    logging.info('OptiMezclas disponible en http://%s:%s', host, port)
    server.serve_forever()


if __name__ == '__main__':
    main()
