# Modelo de OptiMezclas

## Representación y genes

El cromosoma es un vector de reales en `[0,1]`. Cada actividad tiene una prioridad `p`. Cada actividad pendiente con mortero reserva `ceil(2 × demanda / capacidad_mínima) + 2` ranuras de cinco genes; las ranuras no utilizadas no producen tandas.

| Gen | Decodificación |
| --- | --- |
| `p[j]` | Menor valor = mayor prioridad entre actividades cuyas predecesoras ya se programaron. Los tiempos efectivos respetan las precedencias. |
| `m[k]` | Selecciona un tipo entre los tipos compatibles ordenados: `min(n−1, floor(g × n))`. |
| `r[k]` | Selecciona una receta compatible dentro del tipo mediante la misma regla, en el orden del catálogo. |
| `q[k]` | Selecciona `mínimo + floor(g × niveles) × incremento`, saturado al nivel máximo. Se limita al volumen cuantizado necesario para la demanda pendiente. |
| `x[k,j]` | Preferencia de asignación: aplica una fracción `0.5 + 0.5g` del menor entre volumen disponible y demanda pendiente. El fragmento final se completa; las asignaciones efectivas son volúmenes reales derivados. |
| `t[k]` | Demora de preparación `g × demora_máxima` desde la habilitación de la actividad, ajustada por disponibilidad y secuencia de mezcladora. |

Antes de producir se intenta aprovechar el sobrante compatible con vencimiento más próximo. Una reutilización toma el volumen disponible requerido, reemplaza la elección de receta de esa ranura y no genera una nueva tanda. Los sobrantes de la misma actividad pueden completarla incluso cuando la transferencia entre actividades está desactivada. Las ranuras no constituyen una matriz densa de todas las asignaciones: son una representación acotada y reparada de planes completos, con `x` y `t` efectivos exportados en el resultado.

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

Antes de devolver los planes, un verificador vuelve a comprobar demandas, precedencias, capacidades, incrementos, horarios, exclusión de mezcladoras y cuadrillas, compatibilidad, ventanas de utilización, duraciones, inventario, balance por tanda y global, costo único y retraso. Una falla aborta el experimento; no se muestra un plan inválido como resultado.

Los experimentos guardan una instantánea completa del escenario. Editar un escenario o recuperar uno desde el historial no cambia los resultados de experimentos anteriores.
