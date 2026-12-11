"""Grafo de recursos y CPM (método de la ruta crítica)."""

from .common import EPS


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
