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
import io
import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

from .model import default_scenario, validate, ValidationError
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
            store.init_db(default_scenario)
            _DB_READY = True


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
    """
    try:
        def progress(current, total, _):
            with store.connect() as db:
                db.execute('UPDATE runs SET progress=? WHERE id=?',
                           (current, rid))

        result = optimize(s, progress, lambda: _cancel_requested(rid))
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
    if method == 'GET' and path == '/api/default':
        return 200, default_scenario(), JSON, None
    if method == 'POST' and path == '/api/validate':
        validate(_parse_body(body))
        return 200, {'valid': True}, JSON, None
    if path == '/api/scenarios':
        if method == 'GET':
            with store.connect() as db:
                rows = [dict(r) for r in db.execute(
                    'SELECT id,name,updated FROM scenarios '
                    'ORDER BY updated DESC')]
            return 200, rows, JSON, None
        if method == 'POST':
            s = validate(_parse_body(body))
            sid = uuid.uuid4().hex
            with store.connect() as db:
                db.execute('INSERT INTO scenarios VALUES (?,?,?,?)',
                           (sid, s['name'], now(), json.dumps(s)))
            return 201, {'id': sid}, JSON, None
    if len(parts) == 3 and parts[:2] == ['api', 'scenarios']:
        sid = parts[2]
        with store.connect() as db:
            row = db.execute(
                'SELECT * FROM scenarios WHERE id=?', (sid,)).fetchone()
            if not row:
                return 404, {'error': 'Escenario inexistente.'}, JSON, None
            if method == 'GET':
                return 200, {'id': sid,
                             'scenario': json.loads(row['data'])}, JSON, None
            if method == 'PUT':
                s = validate(_parse_body(body))
                db.execute('UPDATE scenarios SET name=?,updated=?,data=? '
                           'WHERE id=?',
                           (s['name'], now(), json.dumps(s), sid))
                return 200, {'id': sid}, JSON, None
            if method == 'DELETE':
                db.execute('DELETE FROM scenarios WHERE id=?', (sid,))
                return 200, {'deleted': True}, JSON, None
    if path == '/api/runs':
        if method == 'GET':
            with store.connect() as db:
                rows = []
                for row in db.execute(
                        'SELECT * FROM runs ORDER BY created DESC LIMIT 100'):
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
                            "WHERE status='completed'"):
                        if json.loads(row['scenario']) == s:
                            return 200, {'id': row['id'],
                                         'duplicate': True}, JSON, None
                rid = uuid.uuid4().hex
                ACTIVE = rid
                if not SYNC_RUNS:
                    CANCEL.clear()
                with store.connect() as db:
                    db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?)',
                               (rid, s['name'], now(), 'running', 0,
                                s['ga']['generations'], json.dumps(s),
                                None, None))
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
                'SELECT * FROM runs WHERE id=?', (rid,)).fetchone()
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
    body: bytes del cuerpo o None."""
    try:
        return _route(method, path, headers, body)
    except (ValidationError, ValueError, KeyError, TypeError) as e:
        return 400, {'error': str(e)}, JSON, None
    except Exception:
        logging.exception('Fallo de API')
        return 500, {'error': 'Error interno del servidor. '
                              'Consulta sus registros.'}, JSON, None
