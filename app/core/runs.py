"""Rutas de experimentos y su ejecución (hilo local o síncrona en Vercel)."""

import csv
import io
import json
import logging
import threading
import uuid

from .. import store
from ..ga import optimize
from ..model import validate
from . import state
from .common import _parse_body, critical_labels
from .state import JSON, now


def _cancel_requested(rid):
    """¿Alguien pidió cancelar este experimento? (vale en los dos modos)."""
    if state.CANCEL.is_set() and state.ACTIVE == rid:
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
                          lambda: state.CANCEL.is_set() and state.ACTIVE == rid)
        _finish_run(rid, result)
    except Exception:
        logging.exception('Fallo del optimizador')
        with store.connect() as db:
            db.execute("UPDATE runs SET status='failed',error=? WHERE id=?",
                       ('Error interno en el optimizador. '
                        'Revisa los registros del servidor.', rid))
    finally:
        with state.LOCK:
            if state.ACTIVE == rid:
                state.ACTIVE = None


def _worker(rid, s):
    """Corre el optimizador en segundo plano (modo local)."""
    try:
        def progress(current, total, _):
            with store.connect() as db:
                db.execute('UPDATE runs SET progress=? WHERE id=?',
                           (current, rid))

        result = optimize(s, progress, state.CANCEL.is_set)
        _finish_run(rid, result)
    except Exception:
        logging.exception('Fallo del optimizador')
        with store.connect() as db:
            db.execute("UPDATE runs SET status='failed',error=? WHERE id=?",
                       ('Error interno en el optimizador. '
                        'Revisa los registros del servidor.', rid))
    finally:
        with state.LOCK:
            if state.ACTIVE == rid:
                state.ACTIVE = None



def handle_runs(method, h, body, user):
    """GET/POST /api/runs."""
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
        with state.LOCK:
            if state.ACTIVE:
                return 409, {'error': 'Ya hay un experimento en '
                                      'ejecución.', 'id': state.ACTIVE}, JSON, None
            with store.connect() as db:
                for row in db.execute(
                        "SELECT id,scenario FROM runs "
                        "WHERE status='completed' AND user_id=?",
                        (user['id'],)):
                    if json.loads(row['scenario']) == s:
                        return 200, {'id': row['id'],
                                     'duplicate': True}, JSON, None
            rid = uuid.uuid4().hex
            state.ACTIVE = rid
            # En los dos modos: un experimento nuevo empieza sin
            # cancelación pedida (en modo síncrono un CANCEL viejo
            # de un contenedor caliente lo cancelaría al instante).
            state.CANCEL.clear()
            with store.connect() as db:
                db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?)',
                           (rid, s['name'], now(), 'running', 0,
                            s['ga']['generations'], json.dumps(s),
                            None, None, user['id']))
            if not state.sync_runs():
                threading.Thread(target=_worker, args=(rid, s),
                                 daemon=True).start()
        if state.sync_runs():
            # Fuera del LOCK: _run_inline lo toma en su finally.
            _run_inline(rid, s)
        return 202, {'id': rid}, JSON, None


def handle_run(method, parts, h, body, user):
    """GET/POST /api/runs/{id}[/cancel|export.json|export.csv]."""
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
        with state.LOCK:
            if state.ACTIVE == rid:
                state.CANCEL.set()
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
