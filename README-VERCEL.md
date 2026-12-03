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

## Cuentas (login)

La app tiene login: cada usuario ve solo sus edificios y experimentos.
El registro pide nombre de usuario (3–20 caracteres), correo y
contraseña (mínimo 8, guardada con PBKDF2-HMAC-SHA256 y sal aleatoria).
La sesión dura 7 días en una cookie HttpOnly. No hay recuperación de
contraseña: si se pierde, hay que crear otra cuenta.

- **La primera cuenta que se crea se queda con los datos que ya
  existían** (los de antes del login). La cuenta de demostración es
  `supersu`: créala primero y ahí quedan todos los casos.
- **Sembrar los casos en una cuenta** (ver abajo) se hace con el usuario
  y la contraseña de esa cuenta.

La base web empieza vacía. Para cargar los 8 escenarios (caso base, UD3,
UD4 y los 5 casos variados) y ejecutar sus experimentos en la cuenta de
demostración, corre desde la raíz del proyecto (la contraseña va con la
variable, para no dejarla en el historial):

```
OPTIMEZCLAS_PASSWORD=TU_CLAVE python3 scripts/seed_web.py https://TU-APP.vercel.app --user supersu
```

El script entra con esa cuenta (o la crea si no existe, con el correo
`supersu@optimezclas.local`) y siembra los casos ahí.

## Notas honestas (qué cambia en la web)

- **El progreso en vivo no se anima**: el overlay se queda en "Ronda 0
  de 50" unos 3 s y salta a "Terminado". El experimento sí corre y el
  resultado es el mismo.
- **Cancelar funciona** (marca el experimento como cancelado y el
  optimizador se detiene en la siguiente ronda), pero como todo dura ~3 s,
  casi no da tiempo a usarlo.
- **Hay login**: cada usuario ve solo sus edificios y experimentos (ver
  "Cuentas (login)" arriba). Sin sesión, la API responde 401. No hay
  recuperación de contraseña.
- **Un experimento a la vez por instancia**: si dos personas ejecutan a la
  vez, la segunda recibe un 409 ("Ya hay un experimento en ejecución") y
  debe esperar unos segundos.
- **Límite de 10 s por llamada** (plan Hobby): los 8 casos tardan 3 s o
  menos, pero un escenario mucho más grande podría pasarse. Si eso pasa,
  el experimento queda como "interrumpido" y se puede reintentar.

## El front lo sirven las propias funciones

No hay despliegue aparte del front: es el mismo proyecto y el mismo
despliegue. Pero ojo: en este proyecto Vercel invoca una función para
cualquier ruta (`/`, `/app.js`, incluso `/noexiste`), así que los
`rewrites` de `vercel.json` nunca sirvieron el estático — todo llegaba
a `core.handle` y la puerta de sesión devolvía 401 con el JSON de
"Inicia sesión para continuar." Por eso `app/vercel_adapter.py` sirve
el front él mismo (`/`, `/app.js`, `/styles.css`, igual que el
servidor local) y `vercel.json` ya no trae `rewrites`. Si la interfaz
no carga en la web, revisa primero que el adaptador sirva esos tres
archivos (probar en local con `make_handler()` en un puerto aparte).

El 2026-12-02 el primer despliegue falló con `Error:
[invalid_function_runtime] Function Runtimes must have a valid version`:
el `"runtime": "python3.12"` en `vercel.json` no es un formato válido
para Vercel. Se quitó de `vercel.json` (Vercel detecta solo los `.py`
de `api/`) y la versión quedó fijada en `runtime.txt` (`3.12.x`). Si
Vercel se volviera a quejar, quita también `runtime.txt` y deja que use
su versión por defecto (el código no usa nada de 3.13, solo stdlib).

## Desarrollo local (sin cambios)

```
PORT=8090 OPTIMEZCLAS_DATA=/tmp/om-copia-2026-11-30 python3 -m app.server
```

Sigue usando SQLite y las ejecuciones en segundo plano, como siempre.
