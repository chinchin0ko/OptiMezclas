# OptiMezclas en Vercel

La misma app de la copia local, preparada para desplegarse en Vercel. El
front no cambió: sigue llamando a `/api/...` con rutas relativas. Lo que
cambió es el servidor:

- **La lógica de la API** vive en `app/core.py` y la usan tanto el servidor
  local (`app/server.py`) como las funciones de Vercel (`api/*.py`).
- **La base de datos** es SQLite en local y **Postgres en Vercel**
  (`app/store.py` elige según `DATABASE_URL`). SQLite no sirve en Vercel:
  el sistema de archivos de las funciones es de solo lectura salvo `/tmp`,
  y `/tmp` no sobrevive entre llamadas.
- **Las ejecuciones son síncronas en Vercel** (`OPTIMEZCLAS_SYNC_RUNS=1`
  en `vercel.json`): el experimento corre dentro de la propia llamada.
  Tardan ~3 s (caso base 2.7 s, Torre Mirador 2.8 s), dentro del límite de
  10 s del plan Hobby. En local siguen en segundo plano, como antes.

## Qué necesitas antes de desplegar

1. **Una base Postgres.** En el panel de Vercel: Storage → Create →
   Postgres (usa Neon, tiene capa gratuita). Al crearla, Vercel te da la
   variable `DATABASE_URL`.
2. **Conectar el repo en Vercel** (importa el repositorio) y en las
   variables de entorno del proyecto poner `DATABASE_URL` con el valor de
   la base. `OPTIMEZCLAS_SYNC_RUNS=1` ya viene en `vercel.json`, no hace
   falta ponerlo a mano.
3. **Desplegar.** En el primer despliegue Vercel crea las tablas sola
   (la app las crea si faltan) y siembra el caso base.

## Sembrar los casos de la presentación

La base web empieza vacía. Para cargar los 8 escenarios (caso base, UD3,
UD4 y los 5 casos variados) y ejecutar sus experimentos, corre desde la
raíz del proyecto:

```
python3 scripts/seed_web.py https://TU-APP.vercel.app
```

El script crea los escenarios y ejecuta cada uno con su semilla guardada,
así que los resultados son los mismos que en la copia local. Si un
experimento ya existe, no se duplica. Al final, abre Comparar en la web y
deben aparecer 8 grupos (uno por caso). El noveno grupo que ves en la
copia local (UD3 · sin reaprovechamiento) no es un escenario aparte: se
crea con el cambiador "Sin reaprovechamiento" sobre UD3, desde la propia
sección Comparar.

## Notas honestas (qué cambia en la web)

- **El progreso en vivo no se anima**: el overlay se queda en "Ronda 0
  de 50" unos 3 s y salta a "Terminado". El experimento sí corre y el
  resultado es el mismo.
- **Cancelar funciona** (marca el experimento como cancelado y el
  optimizador se detiene en la siguiente ronda), pero como todo dura ~3 s,
  casi no da tiempo a usarlo.
- **No hay login**: igual que en local, cualquiera con la dirección puede
  ver y editar los escenarios y experimentos. No publiques la URL si no
  quieres que la toquen.
- **Un experimento a la vez por instancia**: si dos personas ejecutan a la
  vez, la segunda recibe un 409 ("Ya hay un experimento en ejecución") y
  debe esperar unos segundos.
- **Límite de 10 s por llamada** (plan Hobby): los 8 casos tardan 3 s o
  menos, pero un escenario mucho más grande podría pasarse. Si eso pasa,
  el experimento queda como "interrumpido" y se puede reintentar.

## Si Vercel rechaza la versión de Python

`vercel.json` fija `python3.12`. Si el despliegue se queja de la versión,
quita el `"runtime": "python3.12"` de `vercel.json` y deja que Vercel use
su versión por defecto (el código no usa nada de 3.13, solo stdlib).

## Desarrollo local (sin cambios)

```
PORT=8090 OPTIMEZCLAS_DATA=/tmp/om-copia-2026-11-30 python3 -m app.server
```

Sigue usando SQLite y las ejecuciones en segundo plano, como siempre.
