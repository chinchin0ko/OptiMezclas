# Propuesta de proyecto: OptiMezclas

**Materia:** Fundamentos de Inteligencia Artificial  
**Enfoque:** Optimización con algoritmo genético  
**Versión:** Actualizada con las observaciones de revisión

## CONTEXTO DE LA PROBLEMÁTICA

En una obra de albañilería, los trabajos no se ejecutan de manera aislada. Un edificio se organiza en **módulos constructivos** (por ejemplo, áreas, niveles o conjuntos de muros), y cada módulo contiene actividades relacionadas por un orden de ejecución. Antes de levantar un muro deben haberse completado los elementos de soporte previstos en el proyecto; antes de aplicar ciertos acabados pueden existir tiempos mínimos de espera o condiciones de avance que deben cumplirse.

La preparación del mortero también requiere coordinación. Una misma mezcladora puede atender varios módulos, pero cada actividad demanda una cantidad, un tipo de mortero compatible y un momento de entrega. La selección del mortero modifica el costo, el tiempo de preparación, el tiempo de aplicación y los tiempos de espera antes de continuar con otras actividades, según las especificaciones definidas para el escenario.

Si una tanda deja mortero fresco sin asignar, puede ser conveniente utilizarlo en otro trabajo compatible en vez de desecharlo y preparar una tanda nueva. Esa decisión puede elevar el costo unitario del mortero empleado en el segundo trabajo, pero disminuir el gasto total al evitar producción adicional. La compatibilidad y la ventana de uso deben verificarse: un mortero de mayor precio o resistencia no es automáticamente apropiado para cualquier aplicación.

## PROBLEMÁTICA

¿Cómo seleccionar los **tipos y dosificaciones permitidos de mortero** y programar las tandas de preparación para abastecer las actividades de un edificio dividido en módulos, **respetando las precedencias constructivas, las esperas entre intervenciones y la disponibilidad de una mezcladora**, a la vez que se aprovechan sobrantes compatibles y se minimizan el costo, el desperdicio y el retraso del proyecto?

El sistema deberá evaluar los planes de preparación dentro de un cronograma de construcción. El retraso se medirá a partir de la fecha de finalización calculada considerando la **ruta crítica**, las restricciones de recursos y una fecha objetivo común para comparar alternativas.

## NOMBRE LARGO

Sistema de optimización de morteros y programación de actividades de albañilería por módulos constructivos mediante algoritmos genéticos y análisis de ruta crítica.

## NOMBRE CORTO

**OptiMezclas**

## DESCRIPCIÓN DEL PROYECTO

Se desarrollará una aplicación que permita representar **un edificio como un conjunto de módulos**. Cada módulo incluirá actividades con características predefinidas: tipo de intervención, dimensiones, demanda de mortero, duración estimada, actividades precedentes, tiempo mínimo para comenzar la siguiente intervención y fecha límite, cuando corresponda.

El alcance inicial del mortero se concentrará en tres actividades: **pega de block, pega de ladrillo y aplanado de paredes**. Las cimentaciones y otros elementos estructurales se incorporarán en la red de precedencias como actividades previas con duración y tiempos de habilitación conocidos; **no se dosificarán como mortero de pega**. En obras reales, la cimentación debe atender a su diseño y a sus especificaciones de concreto u otros materiales estructurales.

El sistema consultará un catálogo de **tipos de mortero y dosificaciones previamente permitidas** para cada actividad. El algoritmo genético podrá seleccionar entre esas opciones y planificar cuándo y cuánto producir por tanda. El tipo elegido influirá en parámetros del modelo, como costo, preparación, aplicación, ventana de utilización y espera a la siguiente intervención. No se inventarán proporciones ni se predecirán propiedades físicas a partir de la genética.

Para cada alternativa, un planificador validará primero las precedencias entre actividades y la ocupación de la mezcladora. Posteriormente, calculará la terminación de cada actividad y del edificio, identificará la ruta crítica y cuantificará el retraso respecto a una fecha objetivo fijada para el escenario.

Se permitirá el **aprovechamiento de sobrantes de mortero fresco** entre diferentes actividades cuando una matriz de compatibilidad lo autorice, exista volumen disponible y el traslado y la aplicación ocurran dentro de su tiempo permitido de uso. Los materiales ya preparados se contabilizarán una sola vez: la reutilización evita nuevas preparaciones, no duplica compras ni crea material adicional.

El algoritmo comparará individuos que representan planes completos, aplicará selección, cruzamiento y mutación, y presentará **los tres mejores planes factibles y distintos**, junto con su costo, desperdicio, retraso y ruta crítica.

## ESTRUCTURA DEL EDIFICIO Y REGLAS DE PRECEDENCIA

- **Edificio:** escenario general que contiene módulos, recursos compartidos y fecha objetivo.
- **Módulo:** unidad de planificación, como un área o sector, que reúne actividades constructivas relacionadas.
- **Actividad:** trabajo con identificador, tipo, dimensiones, duración, requisitos materiales, lista de predecesoras y tiempo de espera antes de habilitar una sucesora.
- **Precedencia:** una actividad no podrá iniciar hasta que sus predecesoras terminen y se cumpla el tiempo mínimo de espera aplicable.
- **Recurso compartido:** una mezcladora inicial que no puede preparar dos tandas a la vez; la aplicación también se sujetará a las cuadrillas disponibles si el escenario las modela.

**Ejemplo de secuencia por módulo:**

```text
Cimentación o soporte habilitado (actividad previa, no optimizada como mortero)
                              │
                              ▼
                  Pega de block o ladrillo
                              │
                  Espera mínima permitida
                              │
                              ▼
                         Aplanado
```

La ruta crítica se obtiene de las duraciones y dependencias, incluidos los tiempos de espera. La programación real puede diferir de la ruta crítica básica al considerar la competencia por una única mezcladora; por ello, el sistema identificará también las restricciones de recursos que causen esperas.

## VARIABLES DE DECISIÓN

El cromosoma utilizará **genes numéricos reales**. Cuando una elección sea categórica, el gen se traducirá mediante una regla documentada a una opción válida del catálogo.

- **`m[k]` — Tipo de mortero de la tanda k.** Gen real que selecciona una categoría de mortero permitida. Afecta costo unitario, preparación, aplicación, ventana de uso y tiempos de espera definidos en el modelo.
- **`r[k]` — Dosificación autorizada de la tanda k.** Gen real que selecciona una receta específica dentro del tipo elegido; siempre debe estar autorizada para las actividades que abastecerá.
- **`q[k]` — Volumen producido en la tanda k (L).** Número real no negativo, sujeto a volumen mínimo, máximo e incrementos configurados.
- **`x[k,j]` — Volumen fresco de la tanda k asignado a la actividad j (L).** Número real no negativo; puede incluir la reasignación de un sobrante compatible de esa tanda antes de su vencimiento.
- **`t[k]` — Inicio de preparación de la tanda k (min).** Tiempo desde el inicio del horizonte de planificación; se ajustará para evitar solapamientos de mezcladora.
- **`p[j]` — Prioridad de programación de la actividad j.** Gen real empleado para desempatar y ordenar actividades ya habilitadas por sus precedencias. No permite saltarse requisitos constructivos.

Las fechas efectivas de inicio y finalización de las actividades **son resultados calculados** a partir del cromosoma, las dependencias, las esperas y los recursos; no se consideran libres de restricciones.

## VARIABLES A OPTIMIZAR

- **Costo total del plan (MXN).** Materiales efectivamente consumidos en las tandas, costos operativos y costos adicionales explícitos de preparación o manejo. Un sobrante reasignado no se vuelve a cobrar como una compra nueva.
- **Desperdicio de mortero (L).** Volumen producido que no se asigna a una actividad compatible antes de agotar su ventana de uso.
- **Retraso de finalización del edificio (min u horas).** Diferencia positiva entre la terminación proyectada del edificio y la fecha objetivo fijada. Se determina a partir del cronograma completo, su ruta crítica y las restricciones de recursos.

**Indicadores complementarios (no sustituyen los tres objetivos):** duración total del proyecto, ruta crítica y actividades con holgura cero, litros de mortero reaprovechados, número de tandas y ocupación de mezcladora.

## OBJETIVOS DE OPTIMIZACIÓN

1. **Minimizar el costo total** de las tandas y sus operaciones.
2. **Minimizar el desperdicio** de mortero fresco no aprovechado.
3. **Minimizar el retraso de terminación** del edificio con respecto a la fecha objetivo, respetando la ruta de precedencias.

Para un plan `P`, se define:

- `T_fin(P)`: momento calculado de terminación del edificio.
- `T_objetivo`: fecha u hora objetivo común para comparar planes de un mismo escenario.
- `Retraso(P) = max(0, T_fin(P) - T_objetivo)`.

El cálculo del tiempo de terminación utiliza la secuencia de actividades, su duración bajo el mortero elegido, los tiempos mínimos de espera entre intervenciones y las demoras por disponibilidad de la mezcladora. **La ruta crítica identifica las actividades que condicionan esa terminación; no es, por sí sola, una cantidad de retraso.** Si varios planes cumplen la fecha objetivo, se podrá utilizar la menor duración total como criterio de desempate.

La aptitud se minimizará combinando costo, desperdicio y retraso **normalizados**, con pesos configurables pero constantes al comparar planes del mismo experimento. Se aplicarán restricciones duras: ninguna solución puede incumplir el orden de construcción, las dosificaciones autorizadas, la demanda, el inventario o la capacidad de mezclado para compensarlo con un mejor puntaje.

## BASE DE CONOCIMIENTO

El algoritmo consultará los siguientes datos sin modificarlos durante una ejecución:

- **Catálogo de módulos y actividades:** identificadores, tipo de trabajo, dimensiones, demandas, predecesoras, duraciones de referencia y estados de avance.
- **Red de precedencias:** relaciones entre actividades del edificio y tiempos mínimos de espera o habilitación entre una intervención y la siguiente.
- **Catálogo de tipos de mortero:** identificadores, usos permitidos y características de preparación y aplicación.
- **Catálogo de dosificaciones autorizadas:** ingredientes, rendimientos, costo por litro, tiempo de preparación, tiempo de aplicación cuando corresponda y ventana máxima de utilización.
- **Matriz de compatibilidad y sustitución:** indica si el mortero `m` puede emplearse para la actividad `j`, incluso como reemplazo de otra opción originalmente prevista; la decisión depende de una validación técnica previa, no solamente de que el mortero parezca «más fuerte».
- **Costos e inventarios:** precios de materiales y existencias disponibles.
- **Recursos de producción:** capacidad mínima y máxima por tanda, incrementos permitidos, horario de la mezcladora y tiempo de ocupación.
- **Reglas de costos, desperdicio, calendario y ruta crítica:** fórmulas que permiten evaluar de forma reproducible un plan.

Los tiempos de espera y rendimiento pueden ser parámetros simulados para pruebas académicas. No deben interpretarse como recomendaciones constructivas sin respaldo de especificaciones reales.

## ENTRADAS AL SISTEMA

- Edificio y módulos a evaluar; actividades de cada módulo con sus dimensiones y estado inicial.
- Precedencias y tiempos mínimos de espera hasta la siguiente intervención.
- Fecha objetivo de terminación del edificio y, opcionalmente, fechas objetivo por módulo.
- Demanda estimada de mortero por actividad y alternativas autorizadas del catálogo.
- Precios, inventario, disponibilidad de la mezcladora y, si aplica, disponibilidad de cuadrillas.
- Parámetros de preparación, aplicación y vida útil de las mezclas.
- Activación o desactivación del aprovechamiento de sobrantes compatibles para comparar escenarios.
- Parámetros del algoritmo genético: población, generaciones, cruzamiento, mutación, pesos de aptitud y semilla pseudoaleatoria.

## SALIDAS ESPERADAS DEL SISTEMA

- **Los tres mejores planes factibles y distintos**, ordenados según su aptitud, con tipos de mortero, dosificaciones, costos, desperdicio y retrasos.
- **Cronograma por edificio y módulo**, con inicio, finalización, precedencias respetadas y tiempos de espera.
- **Diagrama de Gantt y ruta crítica**, destacando actividades críticas, holguras y cuellos de botella por recurso.
- **Plan de tandas**, con tipo de mortero, receta, litros producidos, horario de preparación, vigencia, actividad receptora y litros reaprovechados.
- **Desglose de materiales y costos**, sin duplicar la contabilización de sobrantes reaprovechados.
- **Comparación de escenarios**, indicando costo, desperdicio, fecha de finalización, retraso y posibles cambios en la ruta crítica.
- **Gráficas de evolución de aptitud**, con mejor y promedio o mediana por generación.
- **Reporte de restricciones** y exportación de los resultados.

## ESCENARIO BASE DE COMPROBACIÓN (DATOS SIMULADOS)

Para conservar el caso de prueba original se utilizará **un edificio con cuatro módulos y seis actividades que requieren mortero**. Además, cada módulo tiene una actividad previa de cimentación/soporte cuya finalización y tiempo de habilitación se consideran datos del escenario, sin optimizar su mezcla estructural.

| Módulo | Actividad con mortero | Predecesora | Demanda de ejemplo |
|---|---|---|---:|
| M1 | B1 — Pega de block | Soporte C1 habilitado | 53 L |
| M1 | A1 — Aplanado | B1 + espera requerida | 39 L |
| M2 | L1 — Pega de ladrillo | Soporte C2 habilitado | 46 L |
| M2 | A2 — Aplanado | L1 + espera requerida | 72 L |
| M3 | B2 — Pega de block | Soporte C3 habilitado | 67 L |
| M4 | L2 — Pega de ladrillo | Soporte C4 habilitado | 58 L |

**Demanda total:** 335 L de mortero. Estos volúmenes son de prueba, no rendimientos verificados de obra.

**Condiciones del caso base:**

- Una mezcladora compartida por todos los módulos.
- Volumen por tanda entre 20 y 100 L, en incrementos de 10 L, como regla del simulador.
- Al menos dos opciones de dosificación autorizadas para cada actividad; algunos tipos podrán compartirse entre actividades si el catálogo declara esa compatibilidad.
- Duración y tiempos mínimos de espera entre actividades establecidos en el escenario; las actividades de cimentación/soporte aparecen como predecesoras obligatorias.
- Un tiempo de uso del mortero por receta, que impide asignar o reutilizar mortero fuera de su ventana válida.
- Una fecha objetivo fija para evaluar el retraso y comparar alternativas.
- Como los lotes se producen en incrementos de 10 L, una demanda total de 335 L requiere **al menos 340 L producidos** si no existe inventario inicial de mortero; el sobrante mínimo teórico sería 5 L. Restricciones de compatibilidad y tiempo podrían ocasionar un excedente mayor.

**Ejemplo de reaprovechamiento:** si una tanda de mortero de tipo `M-A` deja 15 L frescos después de atender B1, la aplicación podrá asignar esos 15 L a L2 solamente si `M-A` está autorizado también para la pega de ladrillo y si la asignación ocurre antes de que expire su ventana de uso. Aunque `M-A` resulte más costoso por litro que la receta inicialmente prevista para L2, evitar otra tanda puede reducir el costo total. Es una regla de simulación: la compatibilidad debe encontrarse explícitamente en la matriz técnica.

## ESCENARIOS DE COMPARACIÓN

Todos los escenarios conservarán una misma definición de costo, desperdicio y retraso; el sistema recalculará cronograma y ruta crítica para cada uno:

1. **Base:** inventario suficiente, una mezcladora, dosificaciones compatibles y aprovechamiento de sobrantes permitido.
2. **Sin reaprovechamiento:** las mezclas sobrantes no pueden transferirse entre actividades; permite medir el beneficio de la reasignación.
3. **Inventario limitado:** se restringen cemento, arena u otros materiales y se observa cómo cambian costo, calendario y ruta crítica.
4. **Mayor espera entre intervenciones:** se incrementan los tiempos de habilitación de determinadas actividades para analizar el efecto sobre la secuencia crítica.
5. **Recursos de mezclado limitados o ampliados:** se compara una mezcladora con un caso de mayor disponibilidad, si el alcance de implementación lo permite.
6. **Cambio de fecha objetivo:** se evalúa la sensibilidad del indicador de retraso frente a distintos compromisos de terminación, manteniendo explícita la fecha de referencia de cada experimento.

## ACLARACIONES TÉCNICAS Y ALCANCE

- **Mortero no equivale a concreto de cimentación.** La cimentación se modela como dependencia con requisitos estructurales externos, no como un uso libre del mortero de pega.
- **«Mejor mortero» no significa «sustituto universal».** La sustitución solo es válida cuando el catálogo técnico la aprueba para la aplicación y el soporte.
- **Sobrante significa mortero fresco y utilizable**, no mortero endurecido o fuera de su vida de trabajo.
- Los tiempos de secado, fraguado y habilitación de etapas siguientes se **parametrizan**, no se predicen a partir de temperatura, humedad ni del comportamiento real de materiales.
- La ruta crítica se calcula a partir de dependencias y duraciones. Debido a la mezcladora compartida, también deben considerarse las restricciones de recursos, que pueden cambiar la fecha real de terminación y las actividades que la condicionan.
- Los datos de prueba no deben utilizarse para ejecutar una obra real sin revisión profesional y especificaciones aplicables.

## REFERENCIAS PARA FUNDAMENTAR EL ALCANCE (NO SON RECETAS DE MEZCLA)

- ASTM International. *ASTM C270-26 — Standard Specification for Mortar for Unit Masonry*. https://store.astm.org/standards/c270
- Project Management Institute. *Practice Standard for Scheduling* (conceptos de precedencias, esperas y ruta crítica con recursos). https://www.pmi.org/-/media/pmi/documents/public/pdf/certifications/practice-standard-scheduling.pdf
- Concrete Masonry and Hardscapes Association. *Concrete Masonry Foundation Wall Details* (distinción entre zapatas de concreto y mampostería con mortero). https://www.cmha.org/resource/tek-05-03a/
