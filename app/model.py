"""Escenarios académicos y validación independiente de la interfaz."""
import math

KINDS = ('soporte', 'block', 'ladrillo', 'aplanado')


def default_scenario():
    activities = []
    for i, duration in enumerate([35, 45, 25, 55], 1):
        activities.append(dict(id=f'C{i}', module=f'M{i}', name=f'Soporte habilitado {i}', kind='soporte', demand=0, duration=duration, wait=10, predecessors=[], dimensions='Dato externo', status='pendiente', deadline=None))
    for aid, module, kind, demand, duration, wait, preds in [
        ('B1','M1','block',53,38,45,['C1']), ('A1','M1','aplanado',39,30,0,['B1']),
        ('L1','M2','ladrillo',46,34,40,['C2']), ('A2','M2','aplanado',72,48,0,['L1']),
        ('B2','M3','block',67,43,0,['C3']), ('L2','M4','ladrillo',58,40,0,['C4'])]:
        activities.append(dict(id=aid,module=module,name={'block':'Pega de block','ladrillo':'Pega de ladrillo','aplanado':'Aplanado'}[kind],kind=kind,demand=demand,duration=duration,wait=wait,predecessors=preds,dimensions='Volumen de prueba',status='pendiente',deadline=None))
    recipes = [
        dict(id='MA-1',name='Multiuso estándar',type='M-A',allowed=['block','ladrillo','aplanado'],ingredients={'cemento':0.24,'arena':1.45,'agua':0.22},prep=8,application=1,wait=1,life=100,operation=12),
        dict(id='MA-2',name='Multiuso rápida',type='M-A',allowed=['block','ladrillo','aplanado'],ingredients={'cemento':0.28,'arena':1.38,'agua':0.24},prep=6,application=0.85,wait=0.8,life=80,operation=15),
        dict(id='MB-1',name='Mampostería económica',type='M-B',allowed=['block','ladrillo'],ingredients={'cemento':0.2,'arena':1.5,'agua':0.22},prep=10,application=1.12,wait=1.15,life=90,operation=10),
        dict(id='MC-1',name='Acabado estándar',type='M-C',allowed=['aplanado'],ingredients={'cemento':0.18,'arena':1.35,'agua':0.25},prep=7,application=0.95,wait=1,life=75,operation=11),
    ]
    return dict(name='Edificio · caso base',description='Cuatro módulos, seis actividades y 335 L. Datos simulados para evaluación académica.',target=220,reuse=True,transfer=2,crews=0,
        modules=[dict(id=f'M{i}',name=n,deadline=None) for i,n in enumerate(['Planta baja · norte','Planta baja · sur','Nivel 1 · norte','Nivel 1 · sur'],1)],
        mixer=dict(min=20,max=100,step=10,count=1,start=0,end=1440,delay=5),
        materials=[dict(id='cemento',unit='kg',price=4.8,stock=200),dict(id='arena',unit='kg',price=0.35,stock=1000),dict(id='agua',unit='L',price=0.03,stock=200)],
        recipes=recipes,activities=activities,
        ga=dict(population=40,generations=50,crossover=0.85,mutation=0.12,seed=42,weights=dict(cost=0.5,waste=0.3,delay=0.2)))


class ValidationError(ValueError):
    pass


def estimate_demand(kind, geometry):
    """Estima la demanda de mortero (L) a partir de las dimensiones del muro.

    Devuelve {demand, area_neta, rendimiento} (litros, m², L/m²).
    `geometry` lleva largo y alto en metros y vanos en m²; para block y
    ladrillo además pieza_largo, pieza_alto, junta y espesor en cm; para
    aplanado solo espesor en cm. Lanza ValidationError si falta un campo
    o un valor está fuera de rango. Es una aproximación académica
    simplificada, no una especificación constructiva.
    """
    if kind not in KINDS[1:]:
        raise ValidationError('La estimación de demanda solo aplica a actividades con mortero.')
    if not isinstance(geometry, dict):
        raise ValidationError('La geometría debe ser un objeto con las dimensiones del muro.')
    def number(v, label, low):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < low:
            raise ValidationError(f'{label}: se requiere un número mayor o igual que {low}.')
        return float(v)
    largo = number(geometry.get('largo'), 'Geometría · largo (m)', 0.001)
    alto = number(geometry.get('alto'), 'Geometría · alto (m)', 0.001)
    vanos = number(geometry.get('vanos', 0), 'Geometría · vanos (m²)', 0)
    area_neta = largo * alto - vanos
    if area_neta <= 0:
        raise ValidationError('Geometría · vanos: los vanos deben ser menores que el área del muro (largo × alto).')
    if kind == 'aplanado':
        espesor = number(geometry.get('espesor'), 'Geometría · espesor (cm)', 0.001)
        rendimiento = espesor * 10
    else:
        pieza_largo = number(geometry.get('pieza_largo'), 'Geometría · largo de pieza (cm)', 0.001)
        pieza_alto = number(geometry.get('pieza_alto'), 'Geometría · alto de pieza (cm)', 0.001)
        junta = number(geometry.get('junta'), 'Geometría · junta (cm)', 0.001)
        espesor = number(geometry.get('espesor'), 'Geometría · espesor (cm)', 0.001)
        paso_largo = (pieza_largo + junta) / 100
        paso_alto = (pieza_alto + junta) / 100
        piezas_m2 = 1 / (paso_largo * paso_alto)
        mortero_pieza = ((pieza_largo + pieza_alto) * junta * espesor) / 1000
        rendimiento = piezas_m2 * mortero_pieza
    return {'demand': round(area_neta * rendimiento, 1), 'area_neta': round(area_neta, 2), 'rendimiento': round(rendimiento, 2)}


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
