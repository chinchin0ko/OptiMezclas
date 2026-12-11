"""Algoritmo genético real, decodificador factible y CPM del grafo de recursos."""
import copy
import math
import random
from collections import Counter
from .model import validate

EPS=1e-7

class Infeasible(ValueError): pass

class Graph:
    def __init__(self): self.nodes={}
    def add(self,key,duration=0,edges=(),floor=0,label='',kind='event'):
        edges=list(edges)
        start=max([floor]+[self.nodes[p]['end']+lag for p,lag in edges])
        self.nodes[key]=dict(id=key,label=label or key,kind=kind,duration=duration,edges=edges,start=start,end=start+duration,floor=floor)
        return self.nodes[key]
    def cpm(self,terminals):
        end=max((self.nodes[k]['end'] for k in terminals),default=0)
        latest={k:end-n['duration'] for k,n in self.nodes.items()}
        for k in reversed(list(self.nodes)):
            n=self.nodes[k]
            for p,lag in n['edges']:
                latest[p]=min(latest[p],latest[k]-lag-self.nodes[p]['duration'])
        result=[]
        for k,n in self.nodes.items():
            result.append({**n,'slack':max(0,latest[k]-n['start']),'critical':abs(latest[k]-n['start'])<EPS})
        # Una ruta representativa de la red ampliada; pueden existir rutas paralelas.
        route=[]
        key=max(terminals,key=lambda k:self.nodes[k]['end']) if terminals else None
        while key:
            n=self.nodes[key]; route.append(key)
            tight=[p for p,lag in n['edges'] if abs(self.nodes[p]['end']+lag-n['start'])<EPS]
            key=max(tight,key=lambda p:self.nodes[p]['end']) if tight else None
        return end,result,list(reversed(route))


def layout(s):
    result={}; offset=0
    for a in s['activities']:
        slots=0 if a['kind']=='soporte' or a['status']=='terminada' else math.ceil(2*a['demand']/s['mixer']['min'])+2
        result[a['id']]=(offset,slots); offset+=1+slots*6
    return result,offset

 #Convierte un gen en una elección
def choose(items,g): return items[min(len(items)-1,int(max(0,min(1,g))*len(items)))]


 #
def decode(s,genome,positions,scales):
    graph=Graph(); acts={a['id']:a for a in s['activities']}; pending=set(acts); scheduled={}
    materials={m['id']:m for m in s['materials']}; used={m:0.0 for m in materials}
    recipes={r['id']:r for r in s['recipes']}; batches=[]; allocations=[]
    mixers=[None]*s['mixer']['count']; crews=[None]*s['crews']; mix=s['mixer']
    while pending:
        ready=[acts[k] for k in pending if all(p in scheduled for p in acts[k]['predecessors'])]
        a=min(ready,key=lambda a:(genome[positions[a['id']][0]],a['id']))
        aid=a['id']; pending.remove(aid)
        edges=[(scheduled[p]['end_node'],scheduled[p]['wait']) for p in a['predecessors']]
        crew=None
        if crews and a['kind']!='soporte' and a['status']!='terminada':
            crew=min(range(len(crews)),key=lambda i:graph.nodes[crews[i]]['end'] if crews[i] else 0)
            if crews[crew]: edges.append((crews[crew],0))
        base=graph.add('ready:'+aid,edges=edges,label=a['name'],kind='release')
        remaining=0 if a['status']=='terminada' else a['demand']
        start=base['start']; first=None; last=base['id']; wait=a['wait']; act_alloc=[]; resource_wait=0; act_recipe=None
        if a['kind']=='soporte':
            last=graph.add('support:'+aid,0 if a['status']=='terminada' else a['duration'],[(base['id'],0)],label=a['name'],kind='support')['id']
        if a['status']=='terminada': wait=0
        offset,slots=positions[aid]
        for slot in range(slots):
            if remaining<EPS: break
            gm,gr,gq,gx,gt,gu=genome[offset+1+slot*6:offset+7+slot*6]
            allowed=[r for r in s['recipes'] if a['kind'] in r['allowed']]
            types=sorted({r['type'] for r in allowed}); typ=choose(types,gm)
            recipe=choose([r for r in allowed if r['type']==typ],gr)
            # Una sola receta por actividad: la fija el primer fragmento.
            # En las ranuras siguientes gm/gr no eligen: la tanda nueva
            # usa la receta fijada y el reuso solo admite sobrantes de
            # esa receta.
            if act_recipe is not None: recipe=recipes[act_recipe]
            # x es una preferencia real de asignación (50–100 % de la capacidad disponible).
            fraction=0.5+0.5*gx
            batch=None; volume=0; reuse=False
            # gu decide: >=0.5 intenta reutilizar un sobrante compatible;
            # <0.5 salta el reuso y produce tanda nueva. Si la tanda nueva
            # es inviable, el individuo se descarta (no se vuelve al reuso).
            if batches and gu>=0.5:
                for b in sorted(batches,key=lambda b:(b['expires'],b['id'])):
                    r=recipes[b['recipe']]
                    if act_recipe is not None and b['recipe']!=act_recipe: continue
                    if not s['reuse'] and b['owner']!=aid: continue
                    if b['remaining']<EPS or a['kind'] not in r['allowed']: continue
                    v=min(remaining,b['remaining'])
                    if v<EPS: continue
                    t=max(graph.nodes[last]['end'],graph.nodes[b['last_node']]['end']+s['transfer'])
                    duration=a['duration']*v/a['demand']*r['application']
                    if t+duration<=b['expires']+EPS:
                        batch=b; recipe=r; volume=v; reuse=b['owner']!=aid; break
            if batch is None:
                levels=round((mix['max']-mix['min'])/mix['step'])+1
                q=mix['min']+min(levels-1,int(gq*levels))*mix['step']
                # No producir un excedente evitable por encima de la demanda pendiente.
                needed=mix['min']+max(0,math.ceil((remaining-mix['min']-EPS)/mix['step']))*mix['step']
                q=min(q,needed)
                volume=min(remaining,q)*fraction
                # El último fragmento se asigna completo para no crear una cola infinitesimal.
                if remaining<=mix['min'] or slot==slots-1: volume=min(remaining,q)
                mi=min(range(len(mixers)),key=lambda i:graph.nodes[mixers[i]]['end'] if mixers[i] else mix['start'])
                bedges=[(base['id'],gt*mix['delay'])]
                if mixers[mi]: bedges.append((mixers[mi],0))
                bid=f'T{len(batches)+1:03d}'
                node=graph.add('mix:'+bid,recipe['prep'],bedges,floor=mix['start'],label=bid,kind='mixer')
                if node['end']>mix['end']+EPS: raise Infeasible('Horario de mezcladora insuficiente')
                for material,rate in recipe['ingredients'].items():
                    used[material]+=q*rate
                    if used[material]>materials[material]['stock']+EPS: raise Infeasible('Inventario insuficiente: '+material)
                mixers[mi]=node['id']
                batch=dict(id=bid,recipe=recipe['id'],type=recipe['type'],volume=q,remaining=q,start=node['start'],end=node['end'],expires=node['end']+recipe['life'],mixer=mi+1,owner=aid,last_node=node['id'],node=node['id'])
                batches.append(batch)
                resource_wait+=max(0,node['start']-max(base['end']+gt*mix['delay'],mix['start']))
            duration=a['duration']*volume/a['demand']*recipe['application']
            dep=batch['last_node']
            seg=graph.add(f'use:{aid}:{slot}',duration,[(last,0),(dep,s['transfer'])],label=aid,kind='application')
            if seg['end']>batch['expires']+EPS: raise Infeasible('Ventana de utilización insuficiente')
            if first is None: first=seg['start']
            entry=dict(batch=batch['id'],activity=aid,recipe=recipe['id'],volume=volume,start=seg['start'],end=seg['end'],reused=reuse,node=seg['id'])
            allocations.append(entry); act_alloc.append(entry)
            batch['remaining']-=volume; batch['last_node']=seg['id']; remaining-=volume; last=seg['id']
            if act_recipe is None: act_recipe=recipe['id']
            wait=max(wait,a['wait']*recipe['wait']) if len(act_alloc)>1 else a['wait']*recipe['wait']
        if remaining>EPS: raise Infeasible('Asignación insuficiente')
        end_node=graph.add('end:'+aid,edges=[(last,0)],label=aid,kind='finish')
        if crew is not None: crews[crew]=end_node['id']
        scheduled[aid]=dict(id=aid,name=a['name'],module=a['module'],kind=a['kind'],status=a['status'],predecessors=a['predecessors'],demand=0 if a['status']=='terminada' else a['demand'],start=first if first is not None else start,end=end_node['end'],wait=wait,end_node=end_node['id'],ready=base['start'],mixer_wait=resource_wait,crew=crew+1 if crew is not None else None,deadline=a.get('deadline'),recipes=sorted({x['recipe'] for x in act_alloc}))
    finish,nodes,route=graph.cpm([v['end_node'] for v in scheduled.values()])
    ns={n['id']:n for n in nodes}
    for a in scheduled.values():
        a['completion_slack']=ns[a['end_node']]['slack']
        related=[a['end_node']]+[x['node'] for x in allocations if x['activity']==a['id']]
        if a['kind']=='soporte': related.append('support:'+a['id'])
        a['slack']=min(ns[k]['slack'] for k in related); a['critical']=a['slack']<EPS
        a['lateness']=max(0,a['end']-a['deadline']) if a['deadline'] is not None else 0
    # CPM básico de precedencias, sin esperas por producción, traslado ni recursos.
    basic=Graph()
    for a in scheduled.values():
        duration=sum(x['end']-x['start'] for x in allocations if x['activity']==a['id']) if a['kind']!='soporte' else a['end']-a['start']
        basic.add(a['id'],duration,[(p,scheduled[p]['wait']) for p in a['predecessors']],kind='activity')
    basic_finish,basic_nodes,basic_route=basic.cpm(list(scheduled))
    material_cost=sum(used[k]*materials[k]['price'] for k in used)
    operation=sum(recipes[b['recipe']]['operation'] for b in batches)
    waste=sum(max(0,b['remaining']) for b in batches); delay=max(0,finish-s['target']); weights=s['ga']['weights']; total_weight=sum(weights.values())
    metrics=dict(cost=material_cost+operation,material_cost=material_cost,operation_cost=operation,waste=waste,delay=delay,finish=finish,produced=sum(b['volume'] for b in batches),demand=sum(a['demand'] for a in scheduled.values()),reused=sum(x['volume'] for x in allocations if x['reused']),batches=len(batches),mixer_minutes=sum(b['end']-b['start'] for b in batches))
    score=sum(weights[k]/total_weight*metrics[k]/scales[k] for k in ('cost','waste','delay'))
    plan=dict(score=score,metrics=metrics,activities=list(scheduled.values()),batches=batches,allocations=allocations,materials=[dict(id=k,unit=materials[k]['unit'],used=v,stock=materials[k]['stock'],price=materials[k]['price'],cost=v*materials[k]['price']) for k,v in used.items()],critical_path=route,critical_nodes=[n['id'] for n in nodes if n['critical']],graph=nodes,basic_cpm=dict(finish=basic_finish,path=basic_route,activities=basic_nodes),modules=[dict(id=m['id'],name=m['name'],finish=max(a['end'] for a in scheduled.values() if a['module']==m['id']) if any(a['module']==m['id'] for a in scheduled.values()) else 0,deadline=m.get('deadline')) for m in s['modules']])
    return plan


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
