"""Lógica de la API de OptiMezclas, sin atarse a ningún servidor.

`handle(method, path, headers, body)` devuelve
(status, payload, content_type, filename). payload es dict (JSON) o
bytes/str. La usan tanto el servidor local (app/server.py) como las
funciones de Vercel (api/*.py), así que el comportamiento es el mismo en
los dos lados.

Ejecución de experimentos:
- Local: como antes, en un hilo en segundo plano; el front sondea el
  progreso ("Ronda X de 50") y puede cancelar.
- Vercel (OPTIMEZCLAS_SYNC_RUNS=1): el experimento corre dentro de la
  propia llamada (unos 3 s: caso base 2.7 s, Torre 2.8 s, dentro del
  límite de 10 s del plan Hobby). El front espera la respuesta y luego
  sondea una vez y lo ve completado. El progreso en vivo no se anima en
  la web: el overlay se queda en 0 % unos segundos y salta a "Terminado".
  Cancelar sí funciona: marca la fila como cancelada y el optimizador se
  detiene en la siguiente ronda.

El código vive en submódulos por responsabilidad; este paquete solo
re-exporta el punto de entrada y el interruptor de modo síncrono.
"""

import os

SYNC_RUNS = os.environ.get('OPTIMEZCLAS_SYNC_RUNS', '') == '1'

from .common import critical_labels
from .router import handle

__all__ = ['SYNC_RUNS', 'critical_labels', 'handle']
