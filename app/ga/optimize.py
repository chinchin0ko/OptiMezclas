"""Bucle del algoritmo genético: torneo, cruce, mutación y elitismo."""

import random
from collections import Counter

from ..model import validate
from .audit import audit
from .common import Infeasible
from .decode import decode
from .layout import layout


def optimize(s,progress=lambda *args:None,cancel=lambda:False):
    validate(s); rng=random.Random(s['ga']['seed']); positions,size=layout(s); g=s['ga']
    demand=sum(a['demand'] for a in s['activities'] if a['status']=='pendiente')
    prices={m['id']:m['price'] for m in s['materials']}
    max_price=max(sum(prices[k]*v for k,v in r['ingredients'].items())+r['operation']/s['mixer']['min'] for r in s['recipes'])
    scales=dict(cost=max(1,demand*max_price),waste=max(1,demand),delay=max(1,s['target']))
    population=[[rng.random() for _ in range(size)] for _ in range(g['population'])]
    # Individuos iniciales constructivos; siguen compitiendo con la población aleatoria.
    for idx,individual in enumerate(population[:max(3,g['population']//3)]):
        for a in s['activities']:
            offset,slots=positions[a['id']]
            for slot in range(slots):
                individual[offset+1+slot*6:offset+7+slot*6]=[(idx%3)/3, (idx%2)*0.75, [0,0.3,0.6,1][idx%4],1,0, 1.0 if idx%2==0 else 0.0]
    archive={}; history=[]; reasons=Counter(); evaluated=0
    def signature(p):
        # Dos planes son "distintos" solo si cambian las decisiones, no si
        # solo se mueve el horario unos segundos: antes la firma incluía
        # inicios/fines con 6 decimales, así que el archivo se llenaba de
        # clones con el mismo costo, recetas y tandas (solo terminaban
        # 20-30 s después) y las tarjetas se veían idénticas.
        # Ahora la firma usa recetas por actividad, recetas y volúmenes
        # por tanda, volumen asignado por tanda/actividad (redondeado a
        # 1 L) y las métricas redondeadas (terminación a 5 min).
        assignment={}
        for x in p['allocations']:
            key=(x['batch'],x['activity'])
            assignment[key]=assignment.get(key,0)+x['volume']
        m=p['metrics']
        return (tuple(sorted((a['id'],tuple(a.get('recipes',[]))) for a in p['activities'])),
                tuple(sorted((b['recipe'],round(b['volume'])) for b in p['batches'])),
                tuple(sorted((key,round(v)) for key,v in assignment.items())),
                (round(m['cost']),round(m['waste']),round(m['delay']),round(m['finish']/5)*5))
    for generation in range(g['generations']):
        if cancel(): return dict(cancelled=True)
        ranked=[]; scores=[]
        for genes in population:
            if cancel(): return dict(cancelled=True)
            try:
                p=decode(s,genes,positions,scales); score=p['score']; scores.append(score)
                sig=signature(p)
                if sig in archive:
                    # Misma decisión, mejor puntuación: quedarse con el mejor.
                    if (score,p['metrics']['finish'])<(archive[sig]['score'],archive[sig]['metrics']['finish']):
                        archive[sig]=p
                elif len(archive)<3 or (score,p['metrics']['finish'])<max((v['score'],v['metrics']['finish']) for v in archive.values()):
                    archive[sig]=p
                    if len(archive)>3: del archive[max(archive,key=lambda k:(archive[k]['score'],archive[k]['metrics']['finish']))]
                ranked.append((score,p['metrics']['finish'],genes))
            except Infeasible as e:
                reasons[str(e)]+=1; ranked.append((float('inf'),float('inf'),genes))
            evaluated+=1
        ranked.sort(key=lambda x:(x[0],x[1]))
        history.append(dict(generation=generation+1,best=min((p['score'] for p in archive.values()),default=None),mean=sum(scores)/len(scores) if scores else None,feasible=len(scores)))
        progress(generation+1,g['generations'],history[-1])
        elite=max(2,g['population']//10); next_population=[r[2][:] for r in ranked[:elite]]
        def tournament(): return min(rng.sample(ranked,min(3,len(ranked))),key=lambda x:(x[0],x[1]))[2]
        while len(next_population)<g['population']:
            parent=tournament(); other=tournament(); child=parent[:]
            if rng.random()<g['crossover']:
                for k in range(size):
                    if rng.random()<0.5: child[k]=other[k]
            for k in range(size):
                if rng.random()<g['mutation']: child[k]=rng.random()
            next_population.append(child)
        population=next_population
    plans=sorted(archive.values(),key=lambda p:(p['score'],p['metrics']['finish']))
    for i,p in enumerate(plans,1):
        p['rank']=i; p['audit']=audit(s,p)
        if not p['audit']['valid']: raise RuntimeError('El verificador independiente rechazó un plan: '+str(p['audit']['errors']))
    return dict(plans=plans,history=history,scales=scales,evaluated=evaluated,rejections=dict(reasons),seed=g['seed'],notice='' if len(plans)==3 else f'Se encontraron {len(plans)} planes factibles distintos. No se fabrican alternativas. Aumenta la búsqueda o revisa las restricciones.',method='Algoritmo genético con torneo, cruce uniforme, mutación uniforme y elitismo. No garantiza el óptimo global.')
