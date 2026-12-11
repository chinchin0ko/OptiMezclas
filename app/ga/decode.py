"""Decodificador: convierte un genoma en un plan factible."""

import math

from .common import EPS, Infeasible
from .graph import Graph
from .layout import choose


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
