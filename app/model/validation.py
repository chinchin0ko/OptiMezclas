"""Validación independiente de un escenario (la interfaz no confía en el front)."""

import math

from .errors import ValidationError
from .estimate import estimate_demand
from .kinds import KINDS


def validate(s):
    def fail(msg): raise ValidationError(msg)
    def number(v,label,low=0,high=1e9,integer=False):
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not low <= v <= high or (integer and int(v)!=v):
            fail(f'{label}: se requiere un número {"entero " if integer else ""}entre {low} y {high}.')
    def string(v,label):
        if not isinstance(v,str) or not v.strip() or len(v)>300: fail(f'{label}: texto obligatorio (máximo 300 caracteres).')
    def records(key,minimum,maximum):
        value=s[key]
        if not isinstance(value,list) or not minimum<=len(value)<=maximum: fail(f'{key}: se requieren entre {minimum} y {maximum} registros.')
        for row in value:
            string(row['id'],f'Identificador de {key}')
            if any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in row['id']): fail('Los identificadores solo admiten letras sin acentos, números, guion y guion bajo.')
        if len({r['id'] for r in value})!=len(value): fail(f'Identificadores duplicados en {key}.')
        return {r['id']:r for r in value}
    try:
        if not isinstance(s,dict): fail('El escenario debe ser un objeto JSON.')
        string(s['name'],'Nombre del escenario')
        number(s['target'],'Fecha objetivo',0,1e6)
        if type(s['reuse']) is not bool: fail('Reaprovechamiento debe ser verdadero o falso.')
        number(s['transfer'],'Traslado',0,1000)
        number(s['crews'],'Cuadrillas (0 = sin límite)',0,20,True)
        modules=records('modules',1,40); acts=records('activities',1,100); recipes=records('recipes',1,40); materials=records('materials',1,20)
        for mod in modules.values():
            string(mod['name'],'Nombre de módulo')
            if mod.get('deadline') is not None: number(mod['deadline'],'Fecha objetivo de módulo',0,1e6)
        for a in acts.values():
            string(a['name'],'Nombre de actividad')
            if a['module'] not in modules: fail(f"{a['id']}: módulo inexistente.")
            if a['kind'] not in KINDS: fail(f"{a['id']}: tipo de actividad inválido.")
            if a['status'] not in ('pendiente','terminada'): fail('Estado permitido: pendiente o terminada.')
            for key in ('demand','duration'): number(a[key],f"{a['id']} · {key}",0,10000)
            number(a['wait'],f"{a['id']} · espera",0,1e6)
            if a['kind']=='soporte' and a['demand']!=0: fail('Las actividades de soporte no se dosifican como mortero.')
            if a['kind']!='soporte' and (a['demand']<=0 or a['duration']<=0): fail('Las actividades con mortero requieren demanda y duración positivas.')
            if a.get('deadline') is not None: number(a['deadline'],'Fecha límite de actividad',0,1e6)
            if a.get('geometry') is not None:
                if a['kind'] == 'soporte': fail(f"{a['id']}: las actividades de soporte no llevan geometría.")
                estimate_demand(a['kind'], a['geometry'])
            if not isinstance(a['predecessors'],list) or len(a['predecessors'])!=len(set(a['predecessors'])) or any(p not in acts or p==a['id'] for p in a['predecessors']): fail(f"{a['id']}: predecesoras inválidas o repetidas.")
            if a['status']=='terminada' and any(acts[p]['status']!='terminada' for p in a['predecessors']): fail('Una actividad terminada no puede depender de una pendiente.')
        remaining=set(acts); visited=set()
        while remaining:
            ready={a for a in remaining if set(acts[a]['predecessors'])<=visited}
            if not ready: fail('La red de precedencias contiene un ciclo.')
            remaining-=ready; visited|=ready
        for m in materials.values():
            string(m['unit'],'Unidad de material')
            number(m['price'],'Precio de material'); number(m['stock'],'Inventario')
        for r in recipes.values():
            string(r['name'],'Nombre de receta'); string(r['type'],'Tipo de mortero')
            if not isinstance(r['allowed'],list) or not r['allowed'] or any(k not in KINDS[1:] for k in r['allowed']): fail('Compatibilidad de receta inválida.')
            if not isinstance(r['ingredients'],dict) or not r['ingredients'] or any(k not in materials for k in r['ingredients']): fail('Ingredientes desconocidos o vacíos.')
            for v in r['ingredients'].values(): number(v,'Consumo por litro')
            if sum(r['ingredients'].values())<=0: fail('La receta necesita ingredientes con consumo positivo.')
            for key in ('prep','application','life'): number(r[key],f"{r['id']} · {key}",0.001,10000)
            for key in ('wait','operation'): number(r[key],f"{r['id']} · {key}",0,10000)
        for a in acts.values():
            if a['kind']!='soporte' and not any(a['kind'] in r['allowed'] for r in recipes.values()): fail(f"{a['id']}: no hay recetas compatibles.")
        m=s['mixer']
        for key in ('min','max','step'): number(m[key],f'Mezcladora · {key}',0.01,10000)
        if m['max']<m['min'] or abs((m['max']-m['min'])/m['step']-round((m['max']-m['min'])/m['step']))>1e-7: fail('El máximo debe ser mínimo + un múltiplo del incremento.')
        for key in ('start','end','delay'): number(m[key],f'Mezcladora · {key}',0,1e6)
        if m['end']<=m['start']: fail('El fin del horario debe ser posterior al inicio.')
        number(m['count'],'Número de mezcladoras',1,4,True)
        g=s['ga']; number(g['population'],'Población',6,150,True); number(g['generations'],'Generaciones',1,300,True)
        if g['population']*g['generations']>30000: fail('El experimento admite hasta 30 000 evaluaciones (población × generaciones).')
        for key in ('crossover','mutation'): number(g[key],key,0,1)
        number(g['seed'],'Semilla',0,2**32-1,True)
        for key in ('cost','waste','delay'): number(g['weights'][key],f'Peso {key}',0,100)
        if sum(g['weights'].values())<=0: fail('Al menos un peso de aptitud debe ser positivo.')
        if sum(a['demand'] for a in acts.values() if a['status']=='pendiente')/m['min']>500: fail('El escenario excede 500 tandas mínimas; aumenta su capacidad o reduce el alcance.')
    except (KeyError,TypeError,AttributeError,OverflowError) as e:
        fail(f'Estructura de escenario incompleta o inválida: {e}.')
    return s
