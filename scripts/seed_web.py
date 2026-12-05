"""Siembra los 8 escenarios y sus experimentos en una instancia de
OptiMezclas, local o en Vercel. Solo usa la stdlib.

Uso:
    python3 scripts/seed_web.py http://localhost:8090
    python3 scripts/seed_web.py https://optimezclas.vercel.app
    python3 scripts/seed_web.py https://optimezclas.vercel.app \
        --user supersu --password SECRETO

La siembra se hace dentro de una cuenta: el script entra con el usuario
dado (o lo crea si no existe, con el correo dado o <usuario>@optimezclas
.local) y los 8 casos quedan en esa cuenta. La contraseña también se
puede pasar con la variable OPTIMEZCLAS_PASSWORD.

Por cada fixture en seed/scenarios/*.json: crea el escenario y ejecuta el
experimento (con su semilla guardada, el resultado es el mismo que en la
copia local). Si el escenario ya existe en esa cuenta (mismo nombre) o
el experimento ya existe (misma semilla y mismos datos), no se duplica.
"""
import argparse
import http.client
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

OPENER = None


def call(base, path, method='GET', data=None):
    """Una llamada a la API. Los errores de conexión (la conexión se
    corta a veces entre la VM y Vercel) se reintentan: una respuesta
    HTTP, aunque sea de error, no se reintenta."""
    req = urllib.request.Request(base + path, method=method)
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        req.add_header('Content-Type', 'application/json')
    last = (0, {'error': 'sin respuesta'})
    for attempt in range(3):
        try:
            with OPENER.open(req, data=body, timeout=120) as res:
                return res.status, json.loads(res.read() or b'null')
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b'null')
        except (TimeoutError, urllib.error.URLError,
                http.client.HTTPException) as e:
            # Sin respuesta o respuesta cortada: reintentar, el
            # servidor puede haber completado la operación.
            last = (0, {'error': str(e)})
            time.sleep(2)
    return last


def authenticate(base, user, password, email):
    """Entra con la cuenta o la crea si no existe. Devuelve el usuario."""
    status, out = call(base, '/api/auth/login', 'POST',
                       {'login': user, 'password': password})
    if status == 200:
        print(f'Cuenta {user}: sesión iniciada')
        return out['user']
    status, out = call(base, '/api/auth/register', 'POST',
                       {'username': user, 'email': email,
                        'password': password})
    if status == 201:
        print(f'Cuenta {user}: creada')
        return out['user']
    print(f'No se pudo entrar ni crear la cuenta {user} '
          f'(HTTP {status}): {out}')
    return None


def main():
    global OPENER
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base', help='URL de la instancia')
    parser.add_argument('--user', default='supersu',
                        help='usuario dueño de los casos (def: supersu)')
    parser.add_argument('--password',
                        default=os.environ.get('OPTIMEZCLAS_PASSWORD', ''),
                        help='contraseña (o variable OPTIMEZCLAS_PASSWORD)')
    parser.add_argument('--email', default='',
                        help='correo al crear la cuenta '
                             '(def: <usuario>@optimezclas.local)')
    args = parser.parse_args()
    if not args.password:
        print('Falta la contraseña: usa --password o '
              'OPTIMEZCLAS_PASSWORD.')
        return 2
    base = args.base.rstrip('/')
    OPENER = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    status, health = call(base, '/api/health')
    if status != 200:
        print(f'No responde {base}/api/health (HTTP {status}): {health}')
        return 1
    email = args.email or f'{args.user}@optimezclas.local'
    if not authenticate(base, args.user, args.password, email):
        return 1
    status, existing = call(base, '/api/scenarios')
    if status != 200:
        print(f'No se pudieron listar los escenarios ({status}): {existing}')
        return 1
    have = {s['name'] for s in existing}
    root = Path(__file__).resolve().parents[1]
    fixtures = sorted((root / 'seed' / 'scenarios').glob('*.json'))
    print(f'Sembrando {len(fixtures)} escenarios en {base} '
          f'(cuenta {args.user})')
    for fixture in fixtures:
        scenario = json.loads(fixture.read_text(encoding='utf-8'))
        if scenario['name'] in have:
            print(f"  {fixture.stem}: el escenario ya existe en la cuenta")
        else:
            status, out = call(base, '/api/scenarios', 'POST', scenario)
            if status not in (200, 201):
                print(f'  {fixture.stem}: ERROR creando escenario '
                      f'({status}) {out}')
                continue
            have.add(scenario['name'])
        for attempt in range(3):
            status, out = call(base, '/api/runs', 'POST', scenario)
            if status == 409:
                time.sleep(4)
                continue
            break
        if status == 0:
            print(f"  {fixture.stem}: sin respuesta en 120 s (puede que "
                  f"se haya completado en el servidor); vuelve a correr "
                  f"el seed para verificarlo")
            continue
        if status == 200 and out.get('duplicate'):
            print(f"  {fixture.stem}: ya existía ({out['id'][:8]})")
            continue
        if status != 202:
            print(f'  {fixture.stem}: ERROR ejecutando ({status}) {out}')
            continue
        rid = out['id']
        for _ in range(60):
            status, run = call(base, f'/api/runs/{rid}')
            if run.get('status') == 'completed':
                p1 = run['result']['plans'][0]['metrics']
                print(f"  {fixture.stem}: listo — Plan 1 "
                      f"${p1['cost']:.2f} / {p1['waste']:.1f} L / "
                      f"{p1['delay']:.1f} min retraso")
                break
            if run.get('status') in ('failed', 'cancelled', 'interrupted'):
                print(f"  {fixture.stem}: terminó en "
                      f"{run.get('status')}: {run.get('error')}")
                break
            time.sleep(1)
        else:
            print(f'  {fixture.stem}: sin terminar tras 60 s (id {rid[:8]})')
    print('Listo. Revisa Comparar en la app web.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
