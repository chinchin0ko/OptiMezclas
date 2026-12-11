"""Genoma: dónde vive cada gen y cómo un gen elige una opción."""

import math


def layout(s):
    result={}; offset=0
    for a in s['activities']:
        slots=0 if a['kind']=='soporte' or a['status']=='terminada' else math.ceil(2*a['demand']/s['mixer']['min'])+2
        result[a['id']]=(offset,slots); offset+=1+slots*6
    return result,offset

 #Convierte un gen en una elección
def choose(items,g): return items[min(len(items)-1,int(max(0,min(1,g))*len(items)))]
