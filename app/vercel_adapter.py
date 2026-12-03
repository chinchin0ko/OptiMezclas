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
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse

from . import core

CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
       "script-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'")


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
