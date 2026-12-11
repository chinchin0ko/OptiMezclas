"""Escenario de ejemplo (caso base) que recibe cada cuenta nueva."""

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
