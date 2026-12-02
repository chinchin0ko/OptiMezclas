"""Siembra los 8 escenarios y sus experimentos en una instancia de
OptiMezclas, local o en Vercel. Solo usa la stdlib.

Uso:
    python3 scripts/seed_web.py http://localhost:8090
    python3 scripts/seed_web.py https://optimezclas.vercel.app

Por cada fixture en seed/scenarios/*.json: crea el escenario y ejecuta el
experimento (con su semilla guardada, el resultado es el mismo que en la
copia local). Si el experimento ya existe (misma semilla y mismos datos),
la API devuelve el existente y no se duplica.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def call(base, path, method='GET', data=None):
    req = urllib.request.Request(base + path, method=method)
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        req.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(req, data=body, timeout=60) as res:
            return res.status, json.loads(res.read() or b'null')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'null')


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    base = sys.argv[1].rstrip('/')
    status, health = call(base, '/api/health')
    if status != 200:
        print(f'No responde {base}/api/health (HTTP {status}): {health}')
        return 1
    root = Path(__file__).resolve().parents[1]
    fixtures = sorted((root / 'seed' / 'scenarios').glob('*.json'))
    print(f'Sembrando {len(fixtures)} escenarios en {base}')
    for fixture in fixtures:
        scenario = json.loads(fixture.read_text(encoding='utf-8'))
        status, out = call(base, '/api/scenarios', 'POST', scenario)
        if status not in (200, 201):
            print(f'  {fixture.stem}: ERROR creando escenario ({status}) {out}')
            continue
        for attempt in range(3):
            status, out = call(base, '/api/runs', 'POST', scenario)
            if status == 409:
                time.sleep(4)
                continue
            break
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
