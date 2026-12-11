# Modelo de OptiMezclas

## Representación y genes

El cromosoma es un vector de reales en `[0,1]`. Cada actividad tiene una prioridad `p`. Cada actividad pendiente con mortero reserva `ceil(2 × demanda / capacidad_mínima) + 2` ranuras de seis genes; las ranuras no utilizadas no producen tandas. El genoma del caso base tiene 298 genes (4 soportes + 6 prioridades + 48 ranuras × 6).

| Gen | Decodificación |
| --- | --- |
| `p[j]` | Menor valor = mayor prioridad entre actividades cuyas predecesoras ya se programaron. Los tiempos efectivos respetan las precedencias. |
| `m[k]` | Selecciona un tipo entre los tipos compatibles ordenados: `min(n−1, floor(g × n))`. |
| `r[k]` | Selecciona una receta compatible dentro del tipo mediante la misma regla, en el orden del catálogo. |
| `q[k]` | Selecciona `mínimo + floor(g × niveles) × incremento`, saturado al nivel máximo. Se limita al volumen cuantizado necesario para la demanda pendiente. |
| `gx` | Preferencia de fracción de asignación: aplica una fracción `0.5 + 0.5g` del menor entre volumen disponible y demanda pendiente. El fragmento final se completa. **No es la variable `x[k,j]` del formulario**: los litros asignados por actividad y tanda (`x[k,j]` efectivos) son **salidas derivadas** del decodificador, no variables que el AG controle directamente. |
| `gt` | Preferencia de demora de preparación: `g × demora_máxima` desde la habilitación de la actividad, ajustada por disponibilidad y secuencia de mezcladora. **No es el instante `t[k]` del formulario**: la hora efectiva de inicio de cada preparación es una **salida derivada** (precedencias, recursos y demora), no una variable libre. |
| `gu` | Preferencia de reuso: si `g ≥ 0.5`, la ranura intenta reutilizar primero el sobrante compatible con vencimiento más próximo; si `g < 0.5`, salta el reuso y produce una tanda nueva. Si la tanda nueva es inviable (inventario u horario), el individuo se descarta: la decisión del gen se respeta y no se vuelve al reuso. |

Antes de producir, y solo si `gu ≥ 0.5`, se intenta aprovechar el sobrante compatible con vencimiento más próximo. Una reutilización toma el volumen disponible requerido, reemplaza la elección de receta de esa ranura y no genera una nueva tanda. Los sobrantes de la misma actividad pueden completarla incluso cuando la transferencia entre actividades está desactivada. Las ranuras no constituyen una matriz densa de todas las asignaciones: son una representación acotada y reparada de planes completos, con `x` y `t` efectivos exportados en el resultado.

El reaprovechamiento es una **decisión del AG** (vía `gu`), no una política voraz obligatoria: el algoritmo decide en cada ranura si conviene reutilizar un sobrante compatible o preparar una tanda nueva, y esa decisión afecta los tres objetivos (costo, desperdicio y retraso). La compatibilidad técnica y la caducidad siguen siendo restricciones duras: solo se reutiliza un sobrante compatible con la actividad y cuya ventana de utilización alcance. En una ranura que reutiliza, los genes `gm`, `gr`, `gq`, `gx` y `gt` son condicionalmente neutros: no cambian la decisión de esa ranura (la receta y el volumen vienen de la tanda reutilizada).

### Una sola receta por actividad

Cada actividad con mortero usa **una sola receta** (una dosificación consistente por frente, como exige el formulario). La receta la fija el primer fragmento de la actividad: si es una tanda nueva, la eligen `gm`/`gr` entre las autorizadas; si es un reuso, es la receta de la tanda sobrante. En las ranuras siguientes, `gm` y `gr` son condicionalmente neutros: la tanda nueva se prepara obligatoriamente con la receta fijada, y el reuso solo admite sobrantes cuya receta sea exactamente la fijada (un sobrante de otra receta, aunque venza antes, se salta). La receta fijada siempre es compatible con el tipo de la actividad, porque el primer fragmento la elige entre las autorizadas o de un sobrante compatible. La auditoría independiente verifica que las asignaciones de cada actividad tengan una sola receta.

### Módulos y precedencias

Los módulos son sectores constructivos independientes: el modelo **no infiere** precedencias a partir de los nombres o niveles (por ejemplo, un módulo llamado «Nivel 1» no depende automáticamente de los de planta baja). Toda precedencia debe declararse explícitamente en el escenario (`predecessors` de cada actividad). Los nombres de los módulos del caso base («Planta baja», «Nivel 1») son etiquetas del ejemplo, no dependencias estructurales.

## Geometría y demanda estimada

Cada actividad con mortero puede llevar un campo opcional `geometry` con las dimensiones del muro, para estimar su demanda en lugar de escribirla directamente. El soporte no lleva geometría. La demanda (`demand`) sigue siendo el valor autoritativo para el optimizador: la estimación es solo una ayuda para calcularla y siempre se puede sobrescribir.

Campos comunes (metros y m²): `largo` (> 0), `alto` (> 0), `vanos` (≥ 0, por defecto 0: puertas y ventanas que se descuentan). Para block y ladrillo, además (centímetros): `pieza_largo`, `pieza_alto`, `junta` y `espesor` del muro. Para aplanado, además: `espesor` del aplanado en cm.

Fórmulas (`estimate_demand`, en `app/model/estimate.py`; `POST /api/estimate`):

- Área bruta = `largo × alto`; área neta = `máx(0, área bruta − vanos)`, que debe ser > 0.
- **Aplanado:** rendimiento = `espesor × 10` L/m²; demanda = `área neta × rendimiento`.
- **Block / ladrillo:** paso = `(pieza + junta) / 100` m por lado; piezas por m² = `1 / (paso_largo × paso_alto)`; mortero por pieza = `((pieza_largo + pieza_alto) × junta × espesor) / 1000` L; rendimiento = `piezas por m² × mortero por pieza`; demanda = `área neta × rendimiento`. La demanda se redondea a 1 decimal.

Ejemplo de control: muro de 5 × 3 m con 2 m² de vanos, block de 40 × 20 cm, junta de 1 cm y espesor de 15 cm → área neta 13 m², rendimiento ≈ 10.45 L/m², demanda ≈ 135.9 L.

Estas estimaciones son aproximaciones académicas simplificadas (juntas rectangulares uniformes, sin desperdicio por corte ni rendimientos de obra reales) y **no son especificaciones constructivas**. Los escenarios existentes conservan sus volúmenes de prueba (la geometría es opcional y no cambia ninguna demanda guardada).

## Programación y material fresco

1. Se elige una actividad topológicamente disponible mediante `p`.
2. Su habilitación depende del fin de cada predecesora más la espera efectiva de esa predecesora. Cuando hay cuadrillas, depende también del fin del trabajo anterior de la cuadrilla elegida.
3. Los soportes duran el tiempo externo indicado y no requieren mortero ni cuadrilla de aplicación.
4. Las tandas nuevas se preparan en la mezcladora que pueda estar disponible antes. No se superponen preparaciones en el mismo equipo. Se permite preparar siguientes tandas mientras se aplica una tanda anterior.
5. Un fragmento de aplicación comienza después de terminar el fragmento anterior de la actividad y de disponer del mortero más su traslado. Si se reutiliza una tanda, comienza después de su última asignación programada más el traslado. Esta regla conservadora evita transferir un sobrante antes de que se haya atendido la asignación precedente.
6. La duración de un fragmento es `duración_referencia × litros_fragmento / demanda × factor_aplicación_receta`. Su aplicación completa debe terminar antes del vencimiento de la tanda.
7. La espera de habilitación para una sucesora es la espera base multiplicada por el mayor factor de espera de las recetas realmente utilizadas en la actividad.
8. La actividad termina después del último fragmento. Los huecos por suministro forman parte de su duración de calendario. No hay interrupciones arbitrarias dentro de cada fragmento.

Todas las preparaciones consumen inventario, incluso la parte que termina como desperdicio. El volumen final sin asignar se cuenta como desperdicio del plan, aunque no haya vencido al terminar el proyecto: no existe demanda adicional fuera del escenario.

## Objetivos y aptitud

- `costo_materiales = Σ(tandas, ingredientes) litros_producidos × consumo_por_litro × precio_unitario`.
- `costo_operación = Σ(tandas) costo_operación_receta`.
- `costo = costo_materiales + costo_operación`.
- `desperdicio = litros_producidos − litros_aplicados`.
- `retraso = max(0, fin_edificio − objetivo_edificio)`.
- `reaprovechado = Σ asignaciones a una actividad distinta de la actividad de origen de la tanda`.

Escalas fijadas antes de evolucionar:

- Costo: `max(1, demanda_pendiente × máximo_costo_unitario_del_catálogo)`, incluyendo operación por capacidad mínima.
- Desperdicio: `max(1, demanda_pendiente)`.
- Retraso: `max(1, objetivo_edificio)`.

La aptitud minimizada es `Σ peso_i / suma_pesos × objetivo_i / escala_i`. Las escalas no cambian entre generaciones y no se ajustan a los individuos encontrados. No son necesariamente cotas superiores; un valor normalizado puede superar uno. No se comparan aptitudes entre experimentos con distinta definición de escala. En igualdad de aptitud desempata la menor terminación.

El algoritmo usa torneo de tres individuos, cruce uniforme con probabilidad configurable por descendiente, mutación uniforme con probabilidad por gen y elitismo de `max(2, población // 10)`. La población inicial combina genes aleatorios e individuos constructivos. Los individuos no factibles tienen aptitud infinita internamente y se registran por su primera causa de rechazo; no aparecen como planes válidos.

Se retienen los tres mejores planes distintos encontrados a lo largo de toda la búsqueda. La distinción considera horarios, recetas, tandas y asignaciones agregadas por tanda y actividad, no solo los tres valores objetivo. Cambiar únicamente subdivisiones internas con el mismo volumen e intervalo total no crea una alternativa distinta. Dos planes diferentes pueden tener métricas iguales. Solo se archivan alternativas factibles; escenarios sin decisiones pueden producir una sola alternativa distinta.

## Ruta crítica

Se producen dos análisis diferentes:

- **CPM básico:** actividades con duración efectiva de aplicación y soportes, arcos de precedencia y espera de habilitación. Omite producción, traslados y restricciones de recursos.
- **Red ampliada:** nodos de habilitación, soporte, preparación, fragmentos de aplicación y fin de actividad. Los arcos incluyen precedencias, esperas, disponibilidad de material, orden de mezcladora, orden de cuadrilla y orden de transferencia de cada tanda. Las demoras de los genes y el inicio de disponibilidad actúan como liberaciones temporales.

Un pase hacia adelante calcula el inicio temprano; un pase inverso desde la terminación del edificio calcula holguras. La holgura de actividad mostrada es la mínima entre sus tramos y su nodo de fin; se marca crítica si al menos uno tiene holgura cero. La holgura del nodo de fin también se exporta como `completion_slack`. El Gantt colorea cada tramo según su propia holgura. Se exportan todos los nodos y arcos críticos, y se muestra una cadena representativa de arcos ajustados; puede haber rutas críticas paralelas.

La suma de esperas de mezcladora por actividad compara el inicio de cada preparación con su habilitación y demora programada. Puede sumar esperas simultáneas y no equivale a minutos de retraso del proyecto. Se informa como diagnóstico de recursos.

## Auditoría independiente

Antes de devolver los planes, un verificador vuelve a comprobar demandas, precedencias, capacidades, incrementos, horarios, exclusión de mezcladoras y cuadrillas, compatibilidad, ventanas de utilización, duraciones, inventario, balance por tanda y global, costo único y retraso. Además recomputa de forma independiente: la terminación (máximo fin entre actividades y tandas), el fin de cada actividad (máximo fin de sus asignaciones; soporte: habilitación + duración), el desperdicio y la producción (suma por tanda de volumen menos asignado), la receta de cada asignación (debe ser la de su tanda), el orden y los traslados por tanda (la primera asignación empieza después del fin de la tanda + traslado; cada siguiente después del fin de la anterior + traslado), la precedencia por fragmento (cada asignación empieza después de la habilitación de su actividad), la coherencia con el grafo exportado (los nodos de cada asignación y de cada tanda coinciden con sus inicios y fines) y que cada actividad use una sola receta en todas sus asignaciones. Una falla aborta el experimento; no se muestra un plan inválido como resultado.

Los experimentos guardan una instantánea completa del escenario. Editar un escenario o recuperar uno desde el historial no cambia los resultados de experimentos anteriores.
