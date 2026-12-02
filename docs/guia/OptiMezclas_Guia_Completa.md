# OptiMezclas — Guía completa

> Optimización de mortero por módulos con algoritmo genético.
> Esta guía explica qué hace la app, cómo se usa paso a paso y, sobre todo,
> cómo calcula la aptitud (fitness) de cada plan — la fórmula que decide cuál
> plan gana.

---

## 1. Qué es OptiMezclas

OptiMezclas ayuda a planear la preparación y distribución de mortero en una
obra dividida en **módulos** (partes del edificio: planta baja, nivel 1, ala
norte…). Para cada módulo se describen las actividades (soportes y trabajos
con mortero: pega de block, pega de ladrillo, aplanado), y la app busca
**hasta 3 planes factibles y distintos** que minimicen tres cosas a la vez:

1. **Costo total** — materiales consumidos + costo de operación por tanda.
2. **Desperdicio** — mortero producido que sobra y no se usa.
3. **Retraso** — minutos por encima del objetivo de terminación del edificio.

No hay un solo “mejor plan” obvio: un plan barato puede terminar tarde, y
uno rápido puede costar más. La app muestra los tres y deja que el usuario
elija con los números en la mano.

![La pantalla principal: resumen del edificio (fecha objetivo, demanda, módulos y actividades) y acceso a las secciones.](guia-imagenes/fig-contexto.png){width=100%}

### Datos del caso base (para orientarse)

- 4 módulos, 6 actividades con mortero, **335 L** de demanda (según la propuesta).
- Catálogo de **4 recetas** (3 tipos: M-A, M-B, M-C).
- Mezcladora de **20 a 100 L por tanda, en pasos de 10 L**.
- Hasta **3 planes** por experimento.

---

## 2. Arquitectura y stack

| Capa | Tecnología |
|---|---|
| Lenguaje | Python 3.13, **solo biblioteca estándar** (sin frameworks) |
| Servidor | `http.server` de la biblioteca estándar (`app/server.py`) |
| Datos | **SQLite**, un solo archivo (`optimezclas.sqlite3`) en `/data` |
| Front | JavaScript y CSS “vanilla”, sin framework (`app/static/`) |
| Pruebas | 29 pruebas Python (`tests/`), más 7 guiones de navegador (Playwright) |

Archivos principales:

- `app/model.py` — `default_scenario()` (el caso base) y `validate()` (reglas de un escenario válido).
- `app/optimizer.py` — el algoritmo genético, el decodificador que construye un plan factible, el CPM (ruta crítica) y la auditoría de 11 comprobaciones.
- `app/server.py` — API HTTP, base de datos y el trabajador que corre el optimizador en segundo plano.
- `app/static/index.html` — cascarón de la página.
- `app/static/app.js` — toda la lógica del front (un solo archivo).
- `app/static/styles.css` — estilos.

**No hay login ni usuarios**: quien tenga la dirección puede ver y editar todo.
El servidor escucha en `127.0.0.1:8080` (solo la misma máquina); para exponerlo
habría que poner `HOST=0.0.0.0` y un HTTPS por delante.

### Base de datos

- Tabla `scenarios`: `id`, `name`, `updated`, `data` (el escenario completo en JSON). Al arrancar vacía, inserta el caso base con id `'base'`.
- Tabla `runs`: cada experimento guarda **su propia copia del escenario** (foto instantánea), su estado (`running`/`completed`/`cancelled`/`failed`) y el resultado en JSON. No hay ruta para borrar experimentos desde la API: se borran directo en SQLite.
- Solo puede haber **un experimento activo** a la vez (si hay uno corriendo, el siguiente recibe 409).
- **Anti-duplicados**: si se ejecuta un escenario idéntico a uno ya completado, el servidor no crea otro experimento: devuelve el existente (`200 {duplicate: true}`) y el front abre su resultado.

### Endpoints de la API

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/api/health` | Estado del servidor |
| GET | `/api/default` | El escenario base |
| POST | `/api/validate` | Valida un escenario y devuelve errores |
| GET/POST | `/api/scenarios` | Lista / crea escenarios |
| GET/PUT/DELETE | `/api/scenarios/{id}` | Lee / actualiza / borra un escenario |
| GET/POST | `/api/runs` | Lista experimentos / ejecuta uno nuevo |
| GET | `/api/runs/{id}` | Detalle de un experimento (planes, historial, escalas) |
| POST | `/api/runs/{id}/cancel` | Cancela un experimento en curso |
| GET | `/api/export.json`, `/api/export.csv` | Exporta el experimento actual |

---

## 3. Modelo de datos: qué describe un escenario

Un escenario es un edificio completo con todo lo necesario para optimizar.
Estos son sus bloques:

### Módulos
Cada módulo tiene `id` (M1, M2…), `name` (“Planta baja · norte”) y una
`deadline` opcional (minutos desde el inicio). La fecha de inicio del proyecto
(`calendar_start`) convierte los minutos en horas reales del Gantt.

### Actividades
Cada actividad tiene:

- `kind`: `soporte` (trabajo sin mortero, p. ej. “Soporte habilitado 1”) o `block` / `ladrillo` / `aplanado` (trabajos con mortero).
- `demand`: litros de mortero que necesita (0 en soportes).
- `duration`: minutos que toma aplicarla completa.
- `wait`: espera obligatoria **después** de terminarla, antes de que empiece la siguiente que depende de ella (p. ej. 45 min de fraguado).
- `predecessors`: actividades que deben terminar (y esperar) antes de esta.
- `status`: `pendiente` o `terminada` (una actividad terminada ya no consume mortero ni tiempo, y su espera es 0).
- `dimensions`: texto libre con la medida del trabajo (p. ej. “Muro 19 m² · junta 1 cm”).
- `deadline` opcional por actividad.

### Recetas
El catálogo tiene 4 recetas (la propuesta pide 3 tipos). Cada receta tiene:

- `type`: `M-A` (multiuso), `M-B` (económica) o `M-C` (acabado).
- `allowed`: a qué tipos de trabajo se le puede aplicar (p. ej. MB-1 solo block/ladrillo; MC-1 solo aplanado).
- `ingredients`: kg de cemento, arena y agua **por litro producido**.
- `prep`: minutos de preparación de cada tanda.
- `application`: factor que multiplica la duración de aplicación (1 = normal; 0.85 = más rápida; 1.12 = más lenta).
- `wait`: factor que multiplica la espera posterior (0.8 = fragua antes; 1.15 = tarda más).
- `life`: vida útil de la mezcla en minutos (si no se usa antes, se pierde).
- `operation`: costo fijo en $ por cada tanda preparada con esa receta.

Recetas del caso base:

| Receta | Tipo | Para | Cemento | Arena | Agua | Prep | Aplic. | Espera | Vida | Oper. |
|---|---|---|---|---|---|---|---|---|---|---|
| MA-1 Multiuso estándar | M-A | todo | 0.24 | 1.45 | 0.22 | 8 min | 1.00 | 1.0 | 100 min | $12 |
| MA-2 Multiuso rápida | M-A | todo | 0.28 | 1.38 | 0.24 | 6 min | 0.85 | 0.8 | 80 min | $15 |
| MB-1 Económica | M-B | block, ladrillo | 0.20 | 1.50 | 0.22 | 10 min | 1.12 | 1.15 | 90 min | $10 |
| MC-1 Acabado estándar | M-C | aplanado | 0.18 | 1.35 | 0.25 | 7 min | 0.95 | 1.0 | 75 min | $11 |

La tensión entre recetas es el corazón del problema: **MA-2 es la más rápida
pero la más cara por litro; MB-1 es la más barata pero la más lenta; MC-1 es
la más ahorradora de cemento**. Ninguna domina a las demás en todo.

### Materiales
Cemento, arena y agua, cada uno con `stock` (existencia disponible) y `price`
($ por kg o por litro). El inventario es una restricción dura: si un plan
necesita más cemento del que hay, es inviable y se descarta.

### Mezcladora
`min` / `max` / `step` (20 / 100 / 10 L por tanda), `count` (cuántas mezcladoras
hay), `start` / `end` (horario disponible, por defecto 0–1440 min) y `delay`
(minutos de arranque entre tandas).

### Cuadrillas
`crews` = número de cuadrillas que trabajan en paralelo (0 = sin límite).
Con 2 cuadrillas, como máximo 2 actividades con mortero se hacen a la vez;
las demás esperan cuadrilla libre.

### Reaprovechamiento (`reuse`)
Si está activo, el sobrante de una tanda puede usarse en otra actividad
(siempre que la receta sirva para ese trabajo y la mezcla siga dentro de su
vida útil). Si está apagado, cada sobrante es desperdicio.

![¿Se reusa el sobrante de una tanda? Solo si la receta sirve para el trabajo que sigue y la mezcla llega antes de caducar.](guia-imagenes/fig-reuso.png){width=90%}

### Parámetros del algoritmo genético (`ga`)
`population` (40), `generations` (50), `crossover` (0.85), `mutation` (0.12),
`seed` (42) y `weights` (pesos de la aptitud, ver sección 6). La validación
exige `population × generations ≤ 30000`.

---

## 4. Flujo de trabajo: cómo se usa la app

La app tiene seis secciones (pestañas). El recorrido normal es este:

![El recorrido completo: Inicio → Escenario → Catálogo → Optimizar → Comparar → Historial. Si el resultado no convence, se ajusta el escenario y se vuelve a correr.](guia-imagenes/fig-flujo-trabajo.png){width=100%}

### 1. Inicio
Resumen del proyecto: fecha objetivo, demanda total, módulos y actividades,
y una guía de 3 pasos. Desde aquí se entra a describir el edificio o a
optimizar.

### 2. Escenario — “describe tu edificio”
- **Módulos**: se crean con nombre y fecha límite opcional.
- **Actividades**: se agregan por módulo. El editor es un **modal por pasos**
  (1 Datos, 2 Tiempos, 3 Orden) que conserva los tiempos sugeridos: el
  editor de tiempos muestra referencias (aplanado 1–3 días, soportes al menos
  28 días, según la norma) con un botón para aplicar la referencia
  (“Usar 3 días” llena 4320 min).

![El editor de actividades por pasos: en “Tiempos” aparece la referencia documentada (1–3 días) con el botón para aplicarla.](guia-imagenes/modal-paso-tiempos.png){width=90%}

- **Materiales**: existencias y precios.
- **Mezcladora y cuadrillas**: capacidad, cantidad, horario.
- **Objetivo y reaprovechamiento**: minutos objetivo y si se permite reusar.
- Todo cambio marca el escenario como “sin guardar” y se guarda con el botón
  Guardar. El botón **Validar** revisa el escenario antes de optimizar.

### 3. Catálogo — “las recetas”
Tabla de las 4 recetas con sus ingredientes, factores y costos. Se pueden
editar (precios, vidas útiles, factores) para probar “¿y si la rápida fuera
más barata?”.

### 4. Optimizar — “corre la búsqueda”
- **Parámetros del algoritmo genético**: población, generaciones, cruce,
  mutación, **pesos** (qué tanto importa costo, desperdicio y retraso) y
  **semilla**. El botón **Aleatoria** pone una semilla al azar; la semilla se
  guarda con el experimento, así que el resultado es reproducible.
- Al pulsar **Ejecutar**, aparece una pantalla con desenfoque (blur), un
  círculo de carga y el progreso en vivo (“Ronda X de 50”) con botón
  **Cancelar**. Al terminar, un botón **Ver mis planes** baja hasta los
  resultados.

![Mientras corre la búsqueda: pantalla con desenfoque, círculo de carga y progreso en vivo (“Ronda X de 50”).](guia-imagenes/overlay-cargando.png){width=90%}
- **Resultados** (los 3 planes como tarjetas de colores: Plan 1 verde,
  Plan 2 oliva, Plan 3 naranja). Cada tarjeta muestra costo y tres métricas
  (desperdicio, retraso, terminación) y una etiqueta solo cuando ese plan es
  el mejor en algo: **Más barato**, **Menos desperdicio**, **Termina antes**.

![Los 3 planes como tarjetas de colores (Plan 1 verde, Plan 2 oliva, Plan 3 naranja) con costo y métricas.](guia-imagenes/fig-base-tarjetas.png){width=100%}

- Debajo: el **cronograma (Gantt)** con las horas reales, conectores de
  precedencia (flechas de una actividad a la siguiente), la **ruta crítica**
  diagramada como flujo de nodos numerados con su leyenda de colores
  (gris Soporte, naranja Tramo crítico, verde oscuro Preparación), el panel
  de **cuellos de botella por recurso** (cuánto retrasa la falta de equipos y
  qué mezcladora está más saturada), la **gráfica de evolución** (mejor y
  promedio por ronda), el **plan de tandas**, el **desglose de materiales**
  (sin contar dos veces el mortero reusado) y el **reporte de restricciones**
  con las 11 comprobaciones de la auditoría.
- Se puede **exportar** el experimento en JSON o CSV.

### 5. Comparar — “cambia una decisión y mide su efecto”
- Arriba, las tarjetas **“¿Qué pasaría si…?”**: 5 cambiadores de una sola
  variable (sin reaprovechamiento, inventario al 40 %, esperas 50 % más
  largas, dos mezcladoras, objetivo 25 % más amplio). Cada uno crea una copia
  del escenario con ese único cambio y la ejecuta.

![Comparar: arriba las 5 tarjetas “¿Qué pasaría si…?”; abajo, los experimentos agrupados por configuración con sus 3 planes cada uno.](guia-imagenes/comparar-5casos-recorte.png){width=85%}

- Abajo, los experimentos se muestran **agrupados por configuración**: cada
  grupo trae su configuración escrita (mezcladoras, cuadrillas, reuso,
  objetivo, semilla) y sus 3 planes. Se eligen **hasta 6 planes** y la app
  muestra la gráfica de comparación (costo, sobrante, tiempo total o retraso)
  y una tabla con todos los indicadores, **incluidas las filas de
  configuración** (Mezcladoras, Cuadrillas, Reaprovechamiento, Fecha
  objetivo) y la **ruta crítica de cada plan**.
- Cuando se usa un cambiador, los planes llevan una **píldora azul** con el
  cambio aplicado (p. ej. “Sin reaprovechamiento”), para que nunca se confunda
  un plan con otro.
- Regla de oro de esta sección: **para aislar un cambio, todo lo demás se
  mantiene igual** (misma demanda, catálogo, precios, semilla, parámetros y
  objetivo).

### 6. Historial
Lista de experimentos con su fecha, objetivo, semilla y resumen. Desde aquí
se abre cualquier resultado anterior o se borra.

### Para qué sirve cada sección, en una frase
- **Optimizar** te dice **qué plan** elegir dentro de un mismo edificio.
- **Comparar** te dice **qué decisión** vale la pena (reusar o no, comprar más cemento, rentar otra mezcladora…).

---

## 5. El optimizador: cómo se construye un plan

### El cromosoma (genoma)
Cada individuo de la población es un vector de números entre 0 y 1. Por
cada actividad con mortero guarda:

- 1 gen de **prioridad** (qué actividad se atiende antes cuando varias están listas).
- Por cada “hueco” de tanda (hasta `2 × demanda / tanda_mín + 2` huecos):
  - gen de **tipo de receta** (M-A, M-B o M-C),
  - gen de **receta** dentro del tipo,
  - gen de **tamaño de tanda** (20, 30, …, 100 L),
  - gen de **fracción** (qué parte de la tanda se asigna: 50–100 %),
  - gen de **retraso** (cuánto se espera antes de preparar la tanda).

Las actividades de soporte y las terminadas no tienen huecos: no usan mortero.

### La decodificación (de genes a plan)
El decodificador recorre las actividades en orden de prioridad, respetando
precedencias, y para cada una:

1. Espera a que sus predecesoras terminen **y** pase su espera (multiplicada por el factor `wait` de la receta usada).
2. Si hay cuadrillas limitadas, toma la cuadrilla que se libera antes.
3. Para cubrir su demanda, primero busca **sobrante de tandas ya hechas** (el que caduca antes primero) que sirva para su tipo de trabajo y que alcance a usarse dentro de su vida útil — eso es el reaprovechamiento.
4. Si no hay sobrante útil, prepara una **tanda nueva**: elige la mezcladora libre antes, respeta su horario, descuenta los materiales del inventario (**si no alcanza, el individuo es inviable y se descarta**) y anota su costo de operación.
5. La duración de cada aplicación se calcula como:

```
duración = duración_base × (volumen / demanda) × factor_aplicación_receta
```

6. Al final, un **CPM sobre el grafo de recursos** (nodos: liberación, soporte, preparación, aplicación y fin) calcula la terminación total, las holguras y la ruta crítica. También se calcula un **CPM básico** solo con precedencias (sin esperas por equipos): la diferencia entre ambos es el **retraso por recursos** que muestra el panel de cuellos de botella.

![Del genoma al plan: los genes se decodifican en tandas y asignaciones, el CPM calcula la terminación y la auditoría decide si el plan se entrega.](guia-imagenes/fig-decodificador.png){width=100%}

### El algoritmo genético
- **Población** 40, **50 generaciones** (2000 evaluaciones por experimento).
- **Torneo de 3**: para elegir padres se sortean 3 individuos y gana el de mejor aptitud.
- **Cruce uniforme** (probabilidad 0.85): cada gen del hijo viene de un padre o del otro con 50 % de probabilidad.
- **Mutación uniforme** (probabilidad 0.12 por gen): el gen se reemplaza por un número al azar.
- **Elitismo**: el 10 % mejor (mínimo 2) pasa intacto a la siguiente generación.
- **Individuos constructivos**: el primer tercio de la población inicial lleva genes sesgados (recetas baratas, tandas grandes, fracción completa), para que la búsqueda no parta de cero.
- **Semilla**: con la misma semilla, el mismo escenario produce exactamente el mismo resultado. Cambiar la semilla cambia el sorteo y puede dar planes distintos.

![El ciclo del algoritmo genético: 50 rondas de evaluar, torneo, cruza, mutación y elitismo; al final quedan 3 planes.](guia-imagenes/fig-ciclo-ag.png){width=95%}

### El archivo de planes (por qué salen 3 y no 30)
Durante la búsqueda, cada plan factible se guarda en un archivo de **máximo
3 planes distintos**. Dos planes son “distintos” solo si cambian las
**decisiones**: recetas por actividad, receta y volumen por tanda, volumen
asignado por tanda y actividad (redondeado a 1 L) y las métricas redondeadas
(terminación en bloques de 5 min). Si dos planes solo se diferencian en
segundos de horario, se consideran el mismo y se queda el de mejor aptitud.
Al final, los 3 se ordenan por (aptitud, terminación) y reciben su rango
1, 2 y 3.

### La auditoría (11 comprobaciones)
Antes de entregar un plan, `audit()` verifica de forma independiente (sin
usar la aptitud): precedencias y esperas, demanda completa, compatibilidad
de recetas, vida útil hasta el fin de la aplicación, capacidad e incrementos
de tanda, horario y exclusión de mezcladora, disponibilidad de cuadrillas,
inventario, conservación de volumen, sobrantes contabilizados una sola vez y
retraso respecto al objetivo. **Si un plan falla la auditoría, el optimizador
se niega a entregarlo** (lanza un error en lugar de guardar un plan inválido).

### Qué NO garantiza
El algoritmo genético **no garantiza el óptimo global**: es una búsqueda
heurística. Con otra semilla o más generaciones puede encontrar un plan
mejor. Lo que sí garantiza es que todo plan entregado es factible (pasó la
auditoría) y reproducible (misma semilla → mismo resultado).

---

## 6. La aptitud (fitness): la fórmula que decide cuál plan gana

Esta es la parte central. La aptitud es un solo número: **mientras más bajo,
mejor**. Se calcula en `optimizer.py` (función `decode`, al final, y
`optimize` para las escalas).

### 6.1 Las tres métricas

```
costo      = Σ (material usado × precio) + Σ (operación por tanda)
desperdicio = Σ (sobrante de cada tanda)          [litros producidos y no usados]
retraso    = máx(0, terminación − objetivo)       [minutos por encima del objetivo]
```

- **Costo**: el material se cobra por lo **producido** (cada tanda descuenta `volumen × tasa` del inventario), no solo por lo aplicado. El sobrante también se paga. La operación se cobra **por tanda** ($12 con MA-1, $15 con MA-2, $10 con MB-1, $11 con MC-1), así que hacer muchas tandas pequeñas sale más caro que pocas grandes.
- **Desperdicio**: litros que quedaron en las tandas al final del plan.
- **Retraso**: solo cuenta lo que se pasa del objetivo. Terminar antes no da puntos extra (el retraso es 0, no negativo). La terminación sí se usa como desempate (ver 6.4).

### 6.2 Las escalas (para que dólares, litros y minutos se puedan sumar)

Cada métrica se divide entre una **escala** propia, para que las tres queden
en una magnitud comparable (cerca de 0 a 1):

```
escala_costo      = demanda_total × precio_máx_por_litro
escala_desperdicio = demanda_total
escala_retraso    = objetivo
```

donde:

```
precio_máx_por_litro = máx sobre recetas de ( Σ tasa_ingrediente × precio
                                              + operación / tanda_mínima )
```

Es decir, la escala de costo es lo que costaría producir **toda** la demanda
con la receta más cara por litro (la más cara en materiales más su operación
repartida en la tanda mínima). La escala de desperdicio es la demanda total
(el peor desperdicio posible es producir todo y no usar nada). La escala de
retraso es el objetivo mismo (retrasarse un objetivo completo = 1.0).

### 6.3 La fórmula

```
aptitud = Σ  (peso_k / Σ pesos) × (métrica_k / escala_k)
          k ∈ {costo, desperdicio, retraso}
```

Los pesos se normalizan dividiéndolos entre su suma, así que no importa si
suman 1 o 10: lo que cuenta es su proporción. Los pesos por defecto son
**costo 0.5, desperdicio 0.3, retraso 0.2**.

### 6.4 Desempate y orden final

Los planes se ordenan por **(aptitud, terminación)**: a igual aptitud, gana
el que termina antes. Por eso dos planes con el mismo costo y desperdicio
pueden quedar en distinto rango solo por terminar unos minutos antes.

### 6.5 Ejemplo numérico real: Edificio UD3, Plan 1

Datos del experimento (verificados en la app):

- Demanda total: **326 L**. Objetivo: **300 min**. Pesos: 0.5 / 0.3 / 0.2.
- Precios UD3: cemento $5.10/kg, arena $0.38/kg, agua $0.04/L. Tanda mínima: 20 L.

**Paso 1 — precio máximo por litro** (la receta más cara es MA-2):

```
MA-2 = 0.28×5.10 + 1.38×0.38 + 0.24×0.04 + 15/20
     = 1.428 + 0.5244 + 0.0096 + 0.75
     = 2.712 $/L
```

(Las demás: MA-1 = 2.384, MB-1 = 2.099, MC-1 = 1.991 $/L.)

**Paso 2 — escalas:**

```
escala_costo       = 326 × 2.712 = 884.11
escala_desperdicio = 326
escala_retraso     = 300
```

**Paso 3 — métricas del Plan 1:** costo $588.23, desperdicio 4.0 L, retraso 0 min.

**Paso 4 — aptitud término a término:**

```
término costo       = 0.5 × 588.23 / 884.11 = 0.3327
término desperdicio = 0.3 × 4.0 / 326       = 0.0037
término retraso     = 0.2 × 0 / 300         = 0.0000
aptitud             = 0.3327 + 0.0037 + 0   = 0.3364
```

**Comparación con el mismo edificio sin reuso** (Plan 1: $591.39, 14 L, 0 min):

```
aptitud = 0.5 × 591.39/884.11 + 0.3 × 14/326 + 0
        = 0.3345 + 0.0129 + 0 = 0.3473
```

Peor aptitud (0.3473 > 0.3364): por eso el plan con reuso gana. El reuso
ahorra $3.16 y 10 L de desperdicio, pero termina ~63 min después (272 min
frente a 209.2 min) — y como ambos terminan antes del objetivo, el retraso
es 0 en los dos y no castiga al plan con reuso.

**Cuánto “cuesta” un retraso:** con los pesos por defecto, retrasarse 30 min
sobre un objetivo de 300 suma `0.2 × 30/300 = 0.02` a la aptitud — más que
todo el término de desperdicio de UD3 (0.0037). Por eso, cuando el objetivo
aprieta, el optimizador está dispuesto a pagar más dinero por terminar a
tiempo (ver el caso Torre Mirador en la sección 8).

![La aptitud del ejemplo, paso a paso: cada métrica se divide entre su escala, se multiplica por su peso y se suma.](guia-imagenes/fig-aptitud.png){width=90%}

### 6.6 Qué significan los pesos (y cómo moverlos)

- **Peso de costo alto** → prefiere recetas baratas (MB-1, MC-1) aunque sean lentas.
- **Peso de desperdicio alto** → prefiere tandas exactas y reuso, aunque cueste más operación.
- **Peso de retraso alto** → prefiere recetas rápidas (MA-2) aunque cuesten más.
- Los pesos **no** cambian lo que es factible (eso lo deciden inventario, vida útil, mezcladoras y cuadrillas): solo cambian **qué plan factible se considera mejor**.

### 6.7 Dos matices honestos

1. **El costo domina con los pesos por defecto.** El término de costo suele ser ~0.33 de una aptitud total de ~0.34: el desperdicio y el retraso solo pesan cuando son grandes frente a sus escalas. Por eso los 3 planes de un experimento a menudo empatan en costo y desperdicio y solo se diferencian en minutos de terminación.
2. **Las fechas límite por módulo no entran en la aptitud.** Cada actividad calcula su `lateness` (cuánto se pasa de su fecha límite), y se muestra en los resultados, pero la fórmula solo usa el **retraso del edificio completo** frente al objetivo. Las fechas límite por módulo son informativas, no optimizan nada.

### 6.8 Por qué los planes se parecen (y cuándo no)

Costo y desperdicio **están alineados**: producir menos sobrante también
cuesta menos material. Por eso el plan más barato suele ser también el de
menos desperdicio, y los 3 planes del archivo tienden a compartir la misma
mezcla de recetas. Las diferencias reales aparecen cuando hay un conflicto
**costo ↔ tiempo**: recetas baratas pero lentas contra recetas rápidas pero
caras, con un objetivo que aprieta. Ahí el archivo guarda planes distintos
de verdad (uno barato y tarde, otro caro y a tiempo, uno intermedio). Los
5 casos de la sección 8 están diseñados justo para eso.

---

## 7. Leer los resultados

- **Tarjetas de planes**: el color distingue el plan (verde / oliva / naranja). La etiqueta aparece solo si ese plan es el mejor en algo. Si dos tarjetas empatan en todo salvo minutos, el rango lo decide la terminación.
- **Gantt**: cada barra es una actividad o una tanda, con su hora real. Las flechas muestran las precedencias. Las filas de mezcladora dicen cuántas tandas hizo y su ocupación.
- **Ruta crítica**: el flujo de nodos numerados es la cadena que manda en la terminación: si un paso de esa cadena se atrasa, todo el edificio se atrasa. La versión pequeña (“Sin esperas por equipos”) es lo que tardaría el edificio si las mezcladoras y cuadrillas no estorbaran.
- **Cuellos de botella**: “retraso por recursos” = terminación real − terminación del CPM básico. Si es grande, el problema no son las actividades sino los equipos.
- **Gráfica de evolución**: la curva del mejor por ronda (baja y se estabiliza) y la del promedio. Si el promedio no baja, la búsqueda está estancada.
- **Reporte de restricciones**: las 11 comprobaciones en verde significan que el plan pasó la auditoría; cualquier error en rojo significa que ese plan no debió entregarse.
- **Aviso “Se encontraron N planes”**: si salen menos de 3, no es un error de la app: con esas restricciones solo hay N planes distintos. Revisa inventario, vida útil o espera de mezcladora.

![El cronograma (Gantt) del caso base: cada barra es una actividad o una tanda, con su hora real y las flechas de precedencia.](guia-imagenes/fig-base-gantt.png){width=100%}

![La ruta crítica diagramada como flujo de nodos numerados, con su leyenda de colores (Soporte, Tramo crítico, Preparación).](guia-imagenes/ruta-critica.png){width=95%}

![El panel de cuellos de botella: cuánto retrasa la falta de equipos y qué mezcladora está más saturada.](guia-imagenes/cuellos.png){width=95%}

![La gráfica de evolución: la curva del mejor por ronda (baja y se estabiliza) y la del promedio.](guia-imagenes/fig-base-evolucion.png){width=100%}

---

## 8. Los 5 casos de la app

Además de los edificios de Juan (Edificio UD3 y Edificio UD4), la app trae
5 casos diseñados para que sus 3 planes **difieran de verdad**. Cada caso
cambia una palanca distinta: objetivo apretado, inventario justo, una sola
mezcladora, cuadrillas limitadas o sin reuso. Para cada caso se probaron
6 semillas y se quedó la que dio las diferencias más grandes entre planes
(misma semilla → mismo resultado, así que todo es reproducible).

### Tabla general

| Caso | Mód. | Act. | Demanda | Objetivo | Mezcl. | Cuadrillas | Reuso | Pesos C / D / R | Semilla | Inicio |
|---|---|---|---|---|---|---|---|---|---|---|
| Torre Mirador · contra reloj | 5 | 13 | 520 L | 240 min | 2 | 2 | sí | 0.3 / 0.2 / 0.5 | 311 | 4 dic 08:00 |
| Bodega Norte · cemento justo | 3 | 8 | 285 L | 210 min | 1 | sin límite | sí | 0.5 / 0.2 / 0.3 | 23 | 5 dic 08:00 |
| Casa Loma · una mezcladora | 4 | 10 | 430 L | 300 min | 1 | sin límite | sí | 0.5 / 0.3 / 0.2 | 237 | 6 dic 08:00 |
| Edificio Coral · dos cuadrillas | 4 | 11 | 400 L | 250 min | 2 | 2 | no | 0.3 / 0.2 / 0.5 | 451 | 7 dic 08:00 |
| Nave Industrial · tanda exacta | 4 | 10 | 383 L | 195 min | 2 | 2 | no | 0.3 / 0.4 / 0.3 | 67 | 8 dic 08:00 |

### 8.1 Torre Mirador · contra reloj — el objetivo aprieta

5 módulos (Torre A y B, más azotea), 13 actividades, 520 L. Objetivo de
240 min con un peso de retraso de 0.5: lo barato llega tarde y lo rápido
cuesta más.

| Plan | Costo | Desperdicio | Terminación | Retraso | Tandas | Aptitud |
|---|---|---|---|---|---|---|
| 1 | $943.63 | 10 L | 327.9 min | 87.9 min | 11 | 0.3966 |
| 2 | $933.82 | 10 L | 335.8 min | 95.8 min | 10 | 0.4108 |
| 3 | $896.57 | 10 L | 340.2 min | 100.2 min | 10 | 0.4117 |

**Qué se ve**: el Plan 1 paga $47.06 más que el Plan 3 y a cambio termina
12.3 min antes (87.9 min de retraso en vez de 100.2). Es el caso que mejor
muestra el conflicto costo ↔ tiempo: con el peso de retraso en 0.5, pagar
por recetas rápidas sí compensa. Ningún plan cumple el objetivo de 240 min:
el edificio, con estos datos, no llega a tiempo ni con la receta más rápida.

### 8.2 Bodega Norte · cemento justo — el inventario manda

3 módulos, 8 actividades, 285 L, una sola mezcladora. El cemento está en
**78 kg**: alcanza para la mezcla estándar (MA-1: 285 L × 0.24 ≈ 68 kg) pero
**no** para la rápida (MA-2: 285 L × 0.28 ≈ 80 kg). El optimizador no puede
comprar velocidad con cemento que no hay.

| Plan | Costo | Desperdicio | Terminación | Retraso | Tandas | Aptitud |
|---|---|---|---|---|---|---|
| 1 | $544.76 | 5 L | 208.8 min | 0 min | 5 | 0.3559 |
| 2 | $544.76 | 5 L | 209.1 min | 0 min | 5 | 0.3559 |
| 3 | $529.79 | 5 L | 217.0 min | 7.0 min | 5 | 0.3562 |

**Qué se ve**: el Plan 3 es $14.97 más barato pero se pasa del objetivo
por 7 min; los Planes 1 y 2 cuestan lo mismo y terminan a tiempo. La
lección: un inventario demasiado justo no genera variedad (con 66 kg todos
los planes salían idénticos, porque solo quedaba una mezcla posible); el
punto está en que alcance para dos mezclas pero no para la más cara.

### 8.3 Casa Loma · una mezcladora — el cuello de botella

4 módulos, 10 actividades, 430 L, todo por **una sola mezcladora** y con
reuso. Objetivo 300 min, pesos por defecto.

| Plan | Costo | Desperdicio | Terminación | Retraso | Tandas | Aptitud |
|---|---|---|---|---|---|---|
| 1 | $719.00 | 0 L | 304.2 min | 4.2 min | 8 | 0.3263 |
| 2 | $726.13 | 0 L | 281.1 min | 0 min | 7 | 0.3267 |
| 3 | $726.13 | 0 L | 281.1 min | 0 min | 7 | 0.3267 |

**Qué se ve**: el plan más barato ($719.00) se pasa del objetivo por 4.2
min; pagar $7.13 más termina 23 min antes y sin retraso. **Desperdicio 0**
en los tres: con reuso y tandas bien organizadas no sobra nada. El panel de
cuellos de botella de este caso muestra el retraso por recursos más claro de
los cinco (todo espera a la única mezcladora).

### 8.4 Edificio Coral · dos cuadrillas — el orden manda

4 módulos, 11 actividades, 400 L, **2 mezcladoras, 2 cuadrillas, sin
reuso**. Objetivo 250 min, peso de retraso 0.5.

| Plan | Costo | Desperdicio | Terminación | Retraso | Tandas | Aptitud |
|---|---|---|---|---|---|---|
| 1 | $731.76 | 30 L | 249.6 min | 0 min | 7 | 0.2251 |
| 2 | $731.76 | 30 L | 250.9 min | 0.9 min | 7 | 0.2269 |
| 3 | $741.76 | 30 L | 245.1 min | 0 min | 8 | 0.2279 |

**Qué se ve**: el Plan 3 paga $10.00 más (una tanda extra) y termina 4.5
min antes; el Plan 2 es el único que se retrasa (0.9 min). Sin reuso, el
desperdicio es alto (30 L) en los tres: cada sobrante de tanda se pierde.
Aquí lo que cambia entre planes es sobre todo el **orden** de las
actividades (el gen de prioridad), porque con solo 2 cuadrillas el orden en
que se atienden los trabajos mueve la terminación.

### 8.5 Nave Industrial · tanda exacta — sin reuso y a contrarreloj

4 módulos, 10 actividades, 383 L, **2 mezcladoras, 2 cuadrillas, sin
reuso**, peso de desperdicio 0.4. Objetivo 195 min.

| Plan | Costo | Desperdicio | Terminación | Retraso | Tandas | Aptitud |
|---|---|---|---|---|---|---|
| 1 | $760.91 | 27 L | 195.3 min | 0.3 min | 6 | 0.2606 |
| 2 | $744.84 | 27 L | 201.0 min | 6.0 min | 6 | 0.2644 |
| 3 | $744.84 | 27 L | 201.5 min | 6.5 min | 6 | 0.2652 |

**Qué se ve**: el Plan 1 paga $16.07 más y termina 6 min antes, casi sin
retraso (0.3 min). Este caso costó diferenciarlo: con cuadrillas sin límite
los 3 planes salían idénticos (0 puntos de diferencia); al limitar a
2 cuadrillas y apretar el objetivo a 195 min, aparecieron las diferencias.
El desperdicio (27 L) es el mismo en los tres: es el mínimo estructural
que dejan los redondeos de tanda (pasos de 10 L) contra demandas como 68,
74 o 79 L.

### 8.6 Qué tienen en común los 5 casos

- **El desperdicio no varía dentro de cada caso** (10, 5, 0, 30 y 27 L
  constantes). No es un error: costo y desperdicio están alineados (ver
  6.8), así que el plan más barato también es el de menos desperdicio y el
  archivo no guarda variantes peores en ambas cosas a la vez.
- **Las diferencias reales son costo ↔ terminación/retraso.** En los 5
  casos el plan más barato es el que más tarda, y el que termina antes es
  el que más cuesta. Esa es la decisión que la app pone sobre la mesa.
- **Todos terminan cerca de su objetivo** (o pasándolo por poco), porque
  los objetivos se pusieron a propósito cerca de la terminación natural:
  con el objetivo holgado, el retraso es 0 en todos y deja de separar
  planes.

---

## 9. Límites y notas honestas

- **No garantiza el óptimo global.** Es un algoritmo genético: con otra semilla o más generaciones puede aparecer un plan mejor. Los 3 planes son “los mejores que encontró”, no “los mejores posibles”.
- **La verificación es plan contra escenario guardado**, no contra la obra real: si los datos capturados (demandas, duraciones, esperas) están mal, el plan será coherente con datos malos.
- **Sin login**: cualquiera con la dirección ve y edita todo. No usarlo expuesto a internet sin poner autenticación por delante.
- **Un experimento a la vez**: mientras uno corre, los demás esperan.
- **Las esperas largas dominan el cronograma**: una espera de 28 días (40320 min) entre soporte y mortero hace que la terminación se mida en días, no en horas. En los casos de esta guía las esperas son de minutos para que los resultados se lean en una jornada.
- **El preset “inventario limitado” puede dejar un escenario sin planes**: si el 40 % de existencia no alcanza ni con la receta más ahorradora, el experimento termina con 0 planes y un aviso. Eso es un resultado válido (el escenario es inviable), no un fallo de la app.

---

## 10. El reporte (qué contiene y cómo se relaciona con esta guía)

El reporte formal de la app está en LaTeX (37 páginas): `OptiMezclas_Reporte.pdf`
y el zip de fuentes `2026_C3_FIA_AG_OptiMezclas.zip`, en la misma carpeta que
esta guía. Usa la plantilla de la materia sin cambiar su diseño: resumen,
abstract, capítulo (introducción, problema, variables de decisión, individuo,
variables a optimizar, función de aptitud con el ejemplo numérico verificado
del caso base, implementación con código real, 3 escenarios con figuras),
conclusiones, anexos y 7 referencias.

Los números del reporte son los mismos de esta guía, verificados en la app:
caso base, Torre Mirador y Bodega Norte en el capítulo, y Casa Loma, Edificio
Coral y Nave Industrial en los anexos. Un matiz para no tropezar al
presentar: la tabla de comparación del reporte usa el **costo del mejor plan
por aptitud (Plan 1)** — por eso Torre muestra $943.63 y no $896.57. Al
presentarla, decir “costo del Plan 1”, no “mejor costo”: el más barato de
Torre es el Plan 3 ($896.57), pero el Plan 1 es el que gana por aptitud
porque termina antes.

---

## 11. Defensa: preguntas probables y respuestas cortas

**¿Por qué solo 3 planes?**
El archivo guarda como máximo 3 planes distintos por firma de decisiones
(ver sección 5). Más planes serían copias con segundos de diferencia, no
decisiones distintas.

**¿Por qué el desperdicio no cambia entre los planes de un caso?**
Costo y desperdicio están alineados (sección 6.8): producir menos sobrante
también cuesta menos material. El plan más barato suele ser también el de
menos desperdicio, así que el archivo no guarda variantes peores en ambas
cosas a la vez.

**¿Por qué ningún plan de Torre Mirador cumple el objetivo de 240 min?**
Porque con estos datos el objetivo es inalcanzable, ni con la receta más
rápida. Eso es un resultado válido: el sistema lo evidencia en vez de
inventar un plan que lo cumpla.

**¿El algoritmo garantiza el mejor plan posible?**
No. Es una búsqueda heurística: con otra semilla o más generaciones puede
aparecer uno mejor. Lo que garantiza es que todo plan entregado es factible
(pasó la auditoría de 11 comprobaciones) y reproducible (misma semilla →
mismo resultado).

**¿Por qué dos planes empatan en aptitud?**
Porque la aptitud redondea las métricas y dos decisiones distintas pueden
dar los mismos números. El desempate es la terminación: a igual aptitud,
gana el que termina antes (sección 6.4). Por eso los Planes 1 y 2 de Bodega
Norte tienen la misma aptitud (0.3559) y se ordenan por minutos.

**¿Qué pasa si el inventario no alcanza?**
El experimento termina con 0 planes y un aviso. Eso es un resultado válido
(el escenario es inviable), no un fallo de la app. Ejemplo real: UD4 ·
inventario limitado, 0 planes por falta de arena.

**¿Por qué el costo domina tanto la aptitud?**
Con los pesos por defecto (0.5 / 0.3 / 0.2), el término de costo suele ser
~0.33 de una aptitud total de ~0.34 (sección 6.7). El desperdicio y el
retraso solo pesan cuando son grandes frente a sus escalas. Si el objetivo
aprieta, el peso de retraso se sube y el orden cambia (ver Torre Mirador).

**¿Las fechas límite por módulo afectan la aptitud?**
No. Cada actividad calcula su tardanza y se muestra, pero la fórmula solo
usa el retraso del edificio completo frente al objetivo (sección 6.7). Es
un límite conocido del modelo, no un error de cálculo.

**¿Cómo sé que un plan es correcto?**
Dos capas: la auditoría interna de 11 comprobaciones (si un plan falla, el
optimizador se niega a entregarlo) y una verificación independiente del
cronograma del Plan 1 del caso base, recomprobada fuera de la app contra el
escenario guardado: **0 fallos** (reporte, Anexo C). La verificación cubre
que el plan sea correcto frente al escenario guardado; no verifica que los
datos capturados correspondan a una obra real.

**¿Por qué importa la semilla?**
Porque hace el resultado reproducible: mismo escenario + misma semilla =
mismo resultado exacto. Para los 5 casos se probaron 6 semillas y se quedó
la que dio las diferencias más grandes entre planes.

**¿Qué pasa si ejecuto el mismo escenario dos veces?**
El servidor no crea otro experimento: devuelve el existente
(`200 {duplicate: true}`) y el front abre su resultado. Es la regla
anti-duplicados (sección 2).

**¿Se puede usar en una obra real?**
Con los datos correctos, sí para planear; con matices: las recetas y precios
de esta guía son parámetros simulados (las especificaciones reales se rigen
por normas como la ASTM C270), la app no tiene login (cualquiera con la
dirección ve y edita todo) y la verificación es plan contra escenario
guardado, no contra la obra real (sección 9).

---

## 12. Presentación: cómo mostrar la app

- **Todos los casos ya están cargados en la copia de trabajo** (puerto 8090):
  caso base, Edificio UD3, Edificio UD4, los 5 casos de la sección 8 y los
  experimentos de los cambiadores (UD3 sin reaprovechamiento, UD4 mayor
  espera, UD4 inventario limitado). Cada número del reporte está a un clic
  en Comparar: no hay que crear nada en vivo para mostrar resultados.
- **Si quieres mostrar cómo se crea un caso**, haz uno chiquito y nuevo al
  inicio (2 módulos, 2 actividades). No repitas los datos de uno que ya
  existe: el anti-duplicados devolvería el experimento viejo en vez de
  correrlo.
- **Antes de presentar, revisa que la copia siga corriendo en 8090 con los
  casos.** Los datos de la copia viven en `/tmp` y un reinicio de la PC los
  borra; si la copia no está, hay que volver a levantarla y recrear los
  casos.
- **El orden que mejor funciona**: crear el caso chiquito (si lo haces) →
  abrir el caso base y mostrar sus 3 tarjetas y su Gantt → Comparar con
  Torre Mirador (el conflicto costo ↔ tiempo) → cerrar con Bodega Norte
  (el inventario manda). Los 3 escenarios del reporte, en ese orden, cubren
  las 3 palancas del problema.

---

*Documento generado a partir del código real de la app (revisión 2026-12-01) y de
los resultados verificados en la copia de trabajo. Los números de la sección 6.5
son del experimento “Edificio UD3” tal como quedó guardado en la app. Actualizado
2026-12-01 con el reporte entregado (37 páginas, `OptiMezclas_Reporte.pdf`) y las
secciones 10–12 de defensa y presentación.*
