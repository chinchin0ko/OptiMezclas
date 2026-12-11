"""Verificación independiente de un plan (no depende de la aptitud)."""

from collections import Counter

from .common import EPS


def audit(s,p):
    """Verificación final que no depende de la aptitud del cromosoma."""
    errors=[]; acts={a['id']:a for a in p['activities']}; original={a['id']:a for a in s['activities']}; recipes={r['id']:r for r in s['recipes']}; mix=s['mixer']
    batches={b['id']:b for b in p['batches']}; used=Counter()
    for aid,a in acts.items():
        assigned=sum(x['volume'] for x in p['allocations'] if x['activity']==aid)
        if abs(assigned-a['demand'])>EPS: errors.append('Demanda: '+aid)
        recs={x['recipe'] for x in p['allocations'] if x['activity']==aid}
        if len(recs)>1: errors.append('Receta por actividad: '+aid)
        for pred in a['predecessors']:
            if a['start']+EPS<acts[pred]['end']+acts[pred]['wait']: errors.append('Precedencia: '+aid)
    for b in batches.values():
        if not mix['min']-EPS<=b['volume']<=mix['max']+EPS or abs((b['volume']-mix['min'])/mix['step']-round((b['volume']-mix['min'])/mix['step']))>EPS: errors.append('Capacidad: '+b['id'])
        allocated=sum(x['volume'] for x in p['allocations'] if x['batch']==b['id'])
        if abs(allocated+b['remaining']-b['volume'])>EPS or b['remaining'] < -EPS: errors.append('Balance: '+b['id'])
        if b['start']<mix['start']-EPS or b['end']>mix['end']+EPS: errors.append('Horario: '+b['id'])
        for k,rate in recipes[b['recipe']]['ingredients'].items(): used[k]+=rate*b['volume']
    for x in p['allocations']:
        b=batches[x['batch']]
        if original[x['activity']]['kind'] not in recipes[b['recipe']]['allowed']: errors.append('Compatibilidad')
        if x['volume']<=0 or x['start']<b['end']+s['transfer']-EPS or x['end']>b['expires']+EPS: errors.append('Vida útil')
        if not s['reuse'] and x['activity']!=b['owner']: errors.append('Reaprovechamiento deshabilitado')
    for m in s['materials']:
        if used[m['id']]>m['stock']+EPS: errors.append('Inventario: '+m['id'])
    for i in range(1,mix['count']+1):
        seq=sorted([b for b in batches.values() if b['mixer']==i],key=lambda b:b['start'])
        if any(b['start']<a['end']-EPS for a,b in zip(seq,seq[1:])): errors.append('Solapamiento de mezcladora')
    for i in range(1,s['crews']+1):
        seq=sorted([a for a in acts.values() if a['crew']==i],key=lambda a:a['start'])
        if any(b['start']<a['end']-EPS for a,b in zip(seq,seq[1:])): errors.append('Solapamiento de cuadrilla')
    for aid,a in acts.items():
        seq=sorted([x for x in p['allocations'] if x['activity']==aid],key=lambda x:x['start'])
        if any(y['start']<x['end']-EPS for x,y in zip(seq,seq[1:])): errors.append('Solapamiento de aplicación: '+aid)
        for x in seq:
            expected=original[aid]['duration']*x['volume']/original[aid]['demand']*recipes[x['recipe']]['application']
            if abs(x['end']-x['start']-expected)>EPS: errors.append('Duración de aplicación: '+aid)
    cost=sum(used[m['id']]*m['price'] for m in s['materials'])+sum(recipes[b['recipe']]['operation'] for b in batches.values())
    if abs(cost-p['metrics']['cost'])>EPS: errors.append('Costo duplicado o incorrecto')
    if abs(p['metrics']['produced']-p['metrics']['demand']-p['metrics']['waste'])>EPS: errors.append('Balance global')
    if abs(p['metrics']['delay']-max(0,p['metrics']['finish']-s['target']))>EPS: errors.append('Retraso')
    # --- Recomputaciones independientes (P2 auditoría) ---
    nodes={n['id']:n for n in p['graph']}
    # 1. Terminación: máximo fin entre actividades y tandas.
    finish=max([a['end'] for a in acts.values()]+[b['end'] for b in batches.values()],default=0)
    if abs(finish-p['metrics']['finish'])>EPS: errors.append('Terminación recomputada')
    # 2. Fin de cada actividad: máximo fin de sus asignaciones (soporte:
    # habilitación + duración; terminada: su habilitación).
    for aid,a in acts.items():
        own=[x for x in p['allocations'] if x['activity']==aid]
        if own: expected=max(x['end'] for x in own)
        else:
            ready=max([acts[p]['end']+acts[p]['wait'] for p in a['predecessors']],default=0)
            expected=ready+(0 if a['status']=='terminada' or original[aid]['kind']!='soporte' else original[aid]['duration'])
        if abs(expected-a['end'])>EPS: errors.append('Fin de actividad: '+aid)
    # 3. Desperdicio y producción desde las tandas.
    produced=sum(b['volume'] for b in batches.values())
    waste=sum(b['volume']-sum(x['volume'] for x in p['allocations'] if x['batch']==b['id']) for b in batches.values())
    if abs(produced-p['metrics']['produced'])>EPS: errors.append('Producción recomputada')
    if abs(waste-p['metrics']['waste'])>EPS: errors.append('Desperdicio recomputado')
    # 4. La receta de cada asignación es la de su tanda.
    for x in p['allocations']:
        if x['recipe']!=batches[x['batch']]['recipe']: errors.append('Receta de asignación: '+x['batch'])
    # 5. Orden y traslados por tanda.
    for b in batches.values():
        seq=sorted([x for x in p['allocations'] if x['batch']==b['id']],key=lambda x:x['start'])
        if seq and seq[0]['start']<b['end']+s['transfer']-EPS: errors.append('Traslado por tanda: '+b['id'])
        if any(y['start']<x['end']+s['transfer']-EPS for x,y in zip(seq,seq[1:])): errors.append('Traslado por tanda: '+b['id'])
    # 6. Precedencia por fragmento: cada asignación empieza después de la
    # habilitación de su actividad (predecesoras + esperas).
    for x in p['allocations']:
        a=acts[x['activity']]
        ready=max([acts[p]['end']+acts[p]['wait'] for p in a['predecessors']],default=0)
        if x['start']<ready-EPS: errors.append('Precedencia por fragmento: '+x['activity'])
    # 7. Coherencia con el grafo exportado.
    for x in p['allocations']:
        n=nodes.get(x['node'])
        if not n or abs(n['start']-x['start'])>EPS or abs(n['end']-x['end'])>EPS: errors.append('Grafo: asignación '+x['activity'])
    for b in batches.values():
        n=nodes.get(b['node'])
        if not n or abs(n['start']-b['start'])>EPS or abs(n['end']-b['end'])>EPS: errors.append('Grafo: tanda '+b['id'])
    return dict(valid=not errors,errors=errors,checks=['Precedencias y esperas','Demanda completa','Compatibilidad autorizada','Vida útil hasta fin de aplicación','Capacidad e incrementos','Horario y exclusión de mezcladora','Disponibilidad de cuadrillas','Inventario','Conservación de volumen','Sobrantes contabilizados una vez','Retraso respecto al objetivo','Terminación recomputada','Fin de actividad recomputado','Desperdicio y producción recomputados','Receta de asignación igual a la de su tanda','Orden y traslados por tanda','Precedencia por fragmento','Coherencia con el grafo exportado','Una sola receta por actividad'])
