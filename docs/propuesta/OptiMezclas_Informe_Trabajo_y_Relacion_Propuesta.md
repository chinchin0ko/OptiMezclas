# OptiMezclas: trabajo realizado, relación con la propuesta y dudas resueltas

**Fecha de corte:** 30 de noviembre de 2026.  
**Propósito:** servir como documento de estudio y revisión de lo implementado, explicar cómo responde a la propuesta y registrar las decisiones tomadas durante el desarrollo.  
**Aplicación local:** <http://localhost:8080>.

Este informe describe el estado actual. Cuando se explica una alternativa descartada o una limitación, no debe interpretarse como una función ya implementada. Los resultados DEMO son simulaciones académicas, no especificaciones para ejecutar una obra.

## 1. Documentos y archivos de referencia

- [Propuesta de OptiMezclas](OptiMezclas_Propuesta_Actualizada_Modulos.md).
- [Guía detallada de flujo y revisión](OptiMezclas_Guia_Flujo_y_Revision.md).
- [Instrucciones de ejecución y límites del sistema](OptiMezclas/README.md).
- [Modelo matemático y programación](OptiMezclas/docs/MODELO.md).
- [Guía de escenarios DEMO](OptiMezclas/examples/LEEME.md).
- [Escenario DEMO completo, importable](OptiMezclas/examples/completo.json).
- [Escenario DEMO sin reaprovechamiento, importable](OptiMezclas/examples/sin-reuso.json).

La guía de flujo contiene actualizaciones acumuladas. Para las decisiones discutidas durante las revisiones de interfaz, este informe reúne la explicación vigente en un solo lugar.

## 2. Qué problema resuelve la aplicación

OptiMezclas busca cómo **preparar y repartir mortero para atender las actividades de un edificio**, respetando sus condiciones de trabajo y comparando costo, desperdicio y retraso.

El usuario aporta la información de la obra: áreas, actividades, litros requeridos, duraciones, esperas, dependencias, recetas permitidas, inventario y recursos. El algoritmo busca combinaciones de recetas, volúmenes, asignaciones y programación de tandas. El resultado es un plan calculado, no seguimiento en vivo de la construcción.

Ejemplo: dos planes pueden atender los mismos 335 L, pero uno producir más tandas pequeñas y otro compartir sobrantes de tandas compatibles. Eso cambia materiales, operación, desperdicio y horarios. La aplicación permite comparar esas consecuencias.

**No diseña mezclas nuevas ni determina resistencias estructurales.** Selecciona entre las alternativas previamente registradas como permitidas. Tampoco deduce automáticamente el secado de un material a partir del clima.

## 3. Relación entre la propuesta y la implementación

| Lo que solicita la propuesta | Cómo se atiende en la app | Alcance o precisión importante |
|---|---|---|
| Nombre corto OptiMezclas | Nombre utilizado en documento y aplicación | Sustituye el nombre inicial del proyecto. |
| Aplicación para representar un edificio por módulos | Escenario general con áreas, actividades y recursos | Un escenario representa una versión del edificio que se va a evaluar. |
| Actividades con tipo, dimensiones, demanda y duración | Editor de actividades con identificador, nombre, área, tipo, observaciones, litros, tiempos y estado | Las dimensiones se guardan como descripción; no generan la demanda automáticamente. |
| Soportes o cimentaciones como precedencias externas | Tipo Soporte / cimentación con duración y espera | Su demanda de mortero debe ser cero. No se optimiza concreto estructural. |
| Orden constructivo obligatorio | Lista de predecesoras y validación de ciclos | Se permiten dependencias entre áreas distintas. |
| Espera antes de habilitar la siguiente intervención | Espera base por actividad, ajustada por las recetas utilizadas | Una misma espera efectiva afecta a todos los sucesores de esa actividad. |
| Catálogo autorizado y compatibilidad | Recetas con ingredientes, costos, preparación, vida útil, factores y usos permitidos | Compatibilidad por tipo de trabajo; no constituye una certificación técnica de las recetas DEMO. |
| Algoritmo genético con genes reales | Prioridad, selección de tipo/receta, volumen, asignación y demora de preparación | Los genes se traducen a decisiones válidas del catálogo y del equipo. |
| Recursos compartidos | Capacidad, incrementos y disponibilidad de mezcladoras; número de cuadrillas | El caso base usa una mezcladora; la implementación admite de una a cuatro. |
| Minimizar costo, desperdicio y retraso | Evaluación ponderada de tres indicadores normalizados | Una infracción de una restricción dura no se compensa con menor costo. |
| Aprovechar mortero fresco sobrante | Reasignación cuando hay compatibilidad, volumen y tiempo de uso suficiente | No se reutiliza mortero vencido ni se cobran nuevamente materiales ya producidos. |
| Tres mejores planes factibles y diferentes | Archivo de hasta tres alternativas distintas encontradas durante la búsqueda | No se inventan tres planes si solo se encuentra uno o ninguno. No hay garantía de óptimo global. |
| Cronograma y ruta crítica | Cronograma interactivo, detalle de actividades, CPM básico y red ampliada con recursos | La ruta crítica con recursos corresponde al plan concreto obtenido. |
| Desglose de tandas, costos y materiales | Vistas de preparación y uso, materiales y costos | Se incluye el material producido que termina sobrando. |
| Comparación de escenarios | Selección de experimentos y gráficas comparativas | Se muestran indicadores; no conviene comparar aptitudes con escalas distintas. |
| Evolución de aptitud | Gráfica de mejor resultado histórico y promedio de opciones factibles | Describe la búsqueda; no demuestra que se haya alcanzado el óptimo global. |
| Reporte de restricciones y exportación | Auditoría independiente, exportaciones JSON/CSV e impresión | Los resultados se verifican antes de presentarse como planes válidos. |
| Uso local | Docker, servidor Python y persistencia SQLite | Los escenarios y experimentos se conservan en almacenamiento local de Docker. |

La tabla es una relación funcional revisada contra la propuesta y el código, no una certificación de comportamiento constructivo en obra real.

## 4. Flujo de uso y función de cada apartado

### 4.1 Vista general

Permite orientarse: cantidad de áreas, actividades con mortero, demanda pendiente y acceso al último experimento. Presenta el recorrido para configurar el edificio, revisar materiales y buscar un plan.

Responde a la necesidad de comprender el escenario antes de optimizarlo. Es una ayuda de presentación; no agrega decisiones al algoritmo.

### 4.2 Edificio y actividades

**Recursos y objetivo:** nombre del escenario, inicio del edificio, fecha objetivo, cuadrillas, traslado, reaprovechamiento y configuración de mezcladoras.

**Áreas del edificio:** módulos con identificador, nombre y objetivo particular opcional.

**Trabajos y orden:** tarjetas para editar actividades completas y tabla por etapas para comprender dependencias. El botón «Cambiar orden» abre solamente la edición de predecesoras. La vista previa muestra cómo quedarían las etapas y señala ciclos.

Aplicar un cambio actualiza el escenario en pantalla. Guardar el escenario conserva esa versión para volver a abrirla.

### 4.3 Catálogo de mezclas

Contiene materiales e inventario, recetas y usos permitidos. Una receta determina consumos por litro y parámetros de preparación, aplicación, espera y vida útil.

La receta se elige entre opciones del catálogo. El algoritmo no inventa proporciones ni decide que un producto más fuerte o más caro es automáticamente compatible.

### 4.4 Optimización

Es el apartado para preguntar: **«Con estos datos, ¿cómo conviene preparar y distribuir el mortero?»**

El botón «Encontrar mis planes» inicia la búsqueda. Quedó ubicado en una franja verde oscura antes de la explicación, con un botón verde claro más grande, el nombre del escenario y un resumen de su demanda y objetivo. «Ajustes avanzados» permanece como una acción secundaria.

La explicación de combinar opciones, revisar reglas y comparar planes resume lo que sucede al ejecutar; no representa resultados ya calculados.

Ejemplo de los ajustes mostrados:

| Dato | Interpretación |
|---|---|
| 40 opciones por ronda | Población de 40 planes candidatos. |
| 50 rondas de búsqueda | Generaciones usadas para buscar mejores combinaciones. |
| Pesos 0.5 / 0.3 / 0.2 | Importancia relativa de costo, desperdicio y retraso en la evaluación normalizada. No porcentajes de ahorro. |
| Objetivo 300 min | Terminar el edificio en cinco horas desde la referencia de inicio. No duración de la ejecución del programa. |
| 335 L pendientes | Demanda de mortero de las actividades aún pendientes. |

Las tres alternativas no equivalen necesariamente a «la más barata», «la más rápida» y «la de menos desperdicio». Se ordenan por la evaluación conjunta configurada.

### 4.5 Comparar escenarios

Permite contrastar experimentos guardados: costo, desperdicio, terminación y retraso. Existen variantes de escenario para explorar reaprovechamiento, inventario, esperas, mezcladoras y objetivo.

Comparar dos resultados exige revisar qué cambió. Un plan con menos desperdicio no necesariamente termina antes. Si cambió la fecha objetivo, también cambió la referencia con que se mide el retraso.

### 4.6 Experimentos

Conserva las ejecuciones y sus resultados. Cada experimento guarda una instantánea del escenario utilizado.

Modificar los datos actuales no cambia el pasado: para evaluar los cambios hay que ejecutar nuevamente. Abrir un experimento previo sí permite visualizarlo con las mejoras actuales del frontend, sin recalcularlo.

## 5. Qué se cambió para hacer la app más entendible

| Cambio trabajado | Problema que atendió | Relación con la propuesta |
|---|---|---|
| Lenguaje más sencillo y guía rápida | Términos técnicos difíciles de interpretar | Facilita el uso del modelo existente. |
| Conservación de las seis secciones y colores verdes | Mantener navegación e identidad visual | Cambio de presentación. |
| Tarjetas por área y botones de edición destacados | Los botones se perdían visualmente | Facilita capturar entradas. |
| Modal organizado por secciones | Campos desalineados y explicaciones largas que estiraban las filas | Mejora del editor sin cambiar las reglas. |
| Duración inicialmente en horas | El responsable estima el trabajo en unidades más familiares | Se convierte a minutos internamente. |
| Unidades de tiempo seleccionables | Evitar conversiones manuales entre minutos, horas y días | Un día equivale a 24 horas continuas. |
| Fecha y hora objetivo mediante calendario | Una «fecha» expresada solo como minutos resultaba confusa | Representación del mismo objetivo temporal. |
| Fecha separada de hora y AM/PM | El control combinado mostraba segundos y milisegundos innecesarios | Nuevas capturas con precisión de minutos; valores existentes conservados si no se editan. |
| Inicio del edificio fuera del editor de actividad | Confusión entre fecha global e inicio de cada trabajo | Una referencia global, objetivos individuales separados. |
| Editor exclusivo de orden y etapas | La tabla de orden abría todo el formulario | Las dependencias siguen siendo las mismas entradas del modelo. |
| Referencias de espera documentadas | El mensaje «sin referencia» no ayudaba a elegir un valor | Apoyo contextual; no predicción física automática. |
| Reproducción del plan y gráficas | Los resultados eran difíciles de comprender | Visualización de resultados ya calculados. |
| Cronograma con zoom, fechas y detalles | Barras casi invisibles y escala excesivamente larga | Mejor presentación del plan, sin recalcular sus horarios. |
| Botón de búsqueda destacado | Competía con una explicación visualmente más grande | Mejora de la acción principal. |

**No se implementó arrastre de actividades.** Se eligió la alternativa de edición de dependencias mediante botón, con actualización de las etapas al aplicar.

## 6. Dudas sobre los tiempos: qué significa cada uno

### 6.1 Duración del trabajo

Es la estimación de cuánto tarda la ejecución, proporcionada por el albañil, ingeniero, arquitecto o responsable de obra.

Las actividades nuevas muestran el campo vacío y la unidad inicial en horas. No se propone una duración genérica por tipo. **El formulario puede estar incompleto mientras se llena, pero para aplicar la actividad se exige una duración válida.** El modelo actual no admite guardar una actividad pendiente con mortero sin duración y luego calcular un cronograma.

El tiempo de aplicación efectivo puede variar por el factor de la receta y por el reparto en fragmentos. Además, las esperas por suministro pueden hacer que el tiempo entre inicio y fin sea mayor que el tiempo de ejecución.

### 6.2 Espera después de terminar

Es el tiempo que se añade después de terminar una actividad antes de habilitar sus sucesoras.

Ejemplo ilustrativo: si B1 termina a las 10:00 y su espera efectiva es dos horas, A1 no puede habilitarse antes de las 12:00. Ese ejemplo explica la regla, no recomienda dos horas para construir un muro.

La espera capturada es base. El modelo la ajusta con los factores de espera de las recetas realmente utilizadas; si hay varias, toma el mayor. No debe confundirse una referencia del fabricante con un plazo garantizado si el catálogo conserva factores simulados que la modifican.

### 6.3 Vida útil del mortero

Es el tiempo disponible para utilizar una tanda una vez terminada su preparación, conforme a la convención del modelo. La aplicación debe terminar antes de su vencimiento, incluyendo el efecto del traslado.

No es la espera de precedencia. Una corresponde al material fresco que se va a utilizar; la otra corresponde a la habilitación del trabajo posterior después de una actividad terminada.

### 6.4 Tiempo de preparación

Es lo que ocupa la mezcladora para producir una tanda, según la receta. No equivale al horario durante el que la máquina está disponible.

### 6.5 Margen para iniciar una preparación

Es la demora máxima que el gen de tiempo puede introducir desde la habilitación de una actividad, antes de considerar también la disponibilidad de equipo. Permite explorar distintas programaciones. No es secado, duración de mezcla ni jornada laboral.

### 6.6 Tiempo de traslado

Representa el traslado del mortero desde su preparación o desde su última asignación al siguiente tramo de aplicación. Consume parte de la ventana útil del material. No es el traslado de trabajadores.

## 7. Dudas sobre calendario y disponibilidad de mezcladoras

### ¿El inicio del proyecto es de la actividad o de todo el edificio?

Es de **todo el escenario del edificio**. Se configura en Recursos y objetivo y funciona como referencia temporal común.

Cada actividad y área puede tener su propia fecha objetivo de terminación. El inicio efectivo de una actividad es resultado del planificador, no el inicio del edificio repetido como si todos los trabajos comenzaran juntos.

### ¿Qué significaban originalmente inicio y fin de disponibilidad?

Eran minutos desde el inicio de la planificación que delimitaban cuándo se podía usar la mezcladora.

Si el edificio comienza el lunes a las 8:00, inicio 0 y fin 1440 representan disponibilidad desde el lunes a las 8:00 hasta el martes a las 8:00. Es un intervalo continuo de 24 horas, no una obligación de trabajar 24 horas ni un horario repetido diariamente.

### ¿Disponibilidad equivale a tiempo de uso?

No. Una máquina disponible durante nueve horas puede preparar seis tandas de diez minutos: su ocupación total sería una hora dentro de una ventana de nueve horas.

El horario es la oportunidad de uso; la ocupación es la suma del tiempo de preparación que el plan asigna efectivamente. Con varias mezcladoras, la ocupación total suma el uso de todos los equipos.

### ¿Por qué dejamos calendario en lugar de minutos?

Porque permite indicar directamente cuándo se cuenta con el recurso, sin calcular a mano la diferencia respecto al inicio del edificio. La app realiza la conversión internamente.

Inicio y fin de disponibilidad se capturan como fecha, hora HH:MM y AM/PM. El fin debe ser posterior al inicio; la disponibilidad no puede empezar antes de la referencia del edificio.

### ¿Es un horario laboral de 8:00 a 17:00 todos los días?

**No.** La implementación actual admite un solo intervalo continuo, común a todas las mezcladoras. No excluye noches, fines de semana ni feriados. Tampoco representa horarios legales de trabajo.

### ¿Añadir horarios repetidos rompería la propuesta?

Sería una ampliación compatible con la idea de disponibilidad, pero requeriría modificar el planificador y documentar jornadas, ventanas y sus efectos. No sería solo un cambio visual. Si se quisiera representar la jornada de toda la obra, también habría que resolver el calendario de cuadrillas.

**Decisión final del usuario: no añadir esa ampliación.** Se conserva el periodo general de disponibilidad con calendario. Los turnos recurrentes fueron discutidos, no implementados.

### ¿Qué pasa si cambio el inicio del edificio?

Se conservan los minutos relativos y se desplazan las fechas mostradas. El navegador usa su zona horaria. No se recalculan resultados de experimentos anteriores.

Si todavía no existe inicio de calendario, los controles dependientes se deshabilitan, conservando los valores relativos previamente guardados. Esto evita inventar una fecha de referencia.

## 8. ¿La app prepara mezcla mientras todavía falta la espera de una predecesora?

La coordinación básica ya está implementada. Para una actividad pendiente:

1. Se toma el fin de las predecesoras y sus esperas efectivas.
2. Se considera la cuadrilla asignada, cuando el escenario limita cuadrillas.
3. Se obtiene la habilitación de la actividad.
4. Se intentan aprovechar sobrantes compatibles aún utilizables.
5. Si hace falta producción, se programan tandas nuevas respetando esa habilitación, su demora y la mezcladora.
6. Se verifica que la aplicación completa de cada fragmento termine antes de vencer el mortero.

La regla actual es conservadora: una tanda nueva destinada a esa actividad no empieza antes de su habilitación. Si se habilita a las 12:00, la preparación puede empezar a partir de entonces; todavía falta preparar y trasladar para comenzar a aplicar.

Eso no significa que toda tanda se produzca exactamente en el último minuto posible. Pueden prepararse tandas mientras se aplica una anterior, y la búsqueda evalúa planes dentro de las restricciones.

La app no necesita mantener preparada la mezcla de una actividad durante toda la espera constructiva de su predecesora.

## 9. Dudas sobre merma y reaprovechamiento

### ¿La intención es que no sobre mezcla?

La intención es **minimizar** el sobrante. No siempre es posible eliminarlo: existen mínimos de tanda, incrementos, compatibilidades y ventanas útiles.

En el ejemplo, 335 L de demanda y tandas en múltiplos de 10 L requieren por lo menos 340 L producidos. Eso deja un mínimo teórico de 5 L, si el resto de condiciones permite alcanzar ese volumen.

### ¿La merma significa mezcla que queda físicamente dentro de la mezcladora?

No necesariamente. El modelo registra volumen producido que no termina aplicado. No simula residuos adheridos al equipo, limpieza ni la ubicación física de cada sobrante.

### ¿Todo sobrante se puede pasar a otro trabajo?

Solo si existe volumen fresco, la receta es compatible y el traslado y la aplicación terminan a tiempo. Desactivar reaprovechamiento impide transferencias entre actividades; no impide terminar la misma actividad con material de su propia tanda.

### ¿La reutilización siempre hace que todo mejore?

No. Puede reducir costo o desperdicio y producir otro cronograma. Hay que comparar los tres objetivos y revisar si el resultado sirve para el escenario.

## 10. Referencias para la espera: qué se buscó y qué se añadió

Se pidió que las recomendaciones fueran reales, no rangos deducidos de los ejemplos simulados. Inicialmente se consultó CEMEX Mortero, pero su información de fraguado no justificaba una espera universal entre nuestras actividades. Repetir «sin referencia» en todos los casos no resolvía la necesidad de ayuda; posteriormente se investigaron otros fabricantes.

Ahora hay una referencia visible por tipo, con caso de aplicación, fuente y botón de uso explícito. Cambiar de tipo **no sobrescribe** el valor capturado. Por eso, si había 15 minutos, esos 15 permanecen hasta editarlos o usar una referencia.

| Referencia documentada | Cuándo corresponde | Lo que no permite concluir |
|---|---|---|
| Al menos 28 días, orientación CEMIX | Concreto colado antes de aplicar revestimiento | No autoriza cargas sobre cimentaciones ni descimbrado. |
| Sustrato con mínimo 28 días de fraguado, Bexel Chuleador | Preparación del soporte para ese acabado; la ficha trata también mampostería | No es un plazo universal para continuar hiladas o cualquier aplanado. |
| 1–3 días, Bexel Chuleador | Plomeado con Mortero Mezcla Seca Bexel antes de recibir Chuleador | No se extrapola a todos los morteros ni a pintura. |
| 3–7 días, Mayaxel 220 | Empastes Mayaxel Textura Gruesa antes de Mayaxel 220, según espesor y temperatura | No es una recomendación genérica independiente del producto. |

**Fuentes consultadas el 29/11/2026:**

- [CEMIX: colado de concreto y espera antes de recubrimientos](https://www.cemix.com/colado-de-concreto/).
- [Ficha Bexel Chuleador, enero de 2025, página 3](https://mex.sika.com/dam/dms/mx01/5/bexel-chuleador.pdf).
- [Ficha Bexel Mayaxel 220, enero de 2025, página 2](https://mex.sika.com/dam/dms/mx01/h/bexel-mayaxel-220.pdf).

Son referencias publicadas por fabricantes, no ensayos realizados por OptiMezclas. La recomendación seleccionada debe corresponder al material y a la operación siguiente. Block y ladrillo pueden compartir una referencia si ambos van a recibir el mismo acabado; no hay que inventar números diferentes solo para diferenciarlos visualmente.

El botón de aplanado utiliza 3 días, extremo superior del intervalo 1–3; la referencia adicional de 3–7 días se puede consultar, pero no sustituye automáticamente ese botón. Usar una referencia tampoco transforma las recetas del catálogo en productos de esa marca.

Se amplió el máximo permitido de **espera** de 10 000 a 1 000 000 minutos para admitir plazos como 28 días. Fue un cambio de validación de entrada; no se cambiaron los operadores del algoritmo ni la programación de precedencias. Una espera de semanas puede requerir ampliar la disponibilidad y revisar la fecha objetivo del escenario.

## 11. Cómo leer el cronograma rediseñado

El cronograma inicial usaba una escala que podía extenderse hasta una fecha objetivo mucho más lejana que el fin real. Eso comprimía las barras y dejaba grandes espacios vacíos.

El rediseño:

- Ajusta la escala al fin calculado del plan, con un pequeño margen visual.
- Muestra inicio, terminación y tiempo transcurrido.
- Usa fechas y horas cuando existe referencia de calendario; en caso contrario, tiempos relativos.
- Mantiene los nombres visibles al desplazar horizontalmente.
- Permite filtrar por área y usar vista general, zoom 4×, 12× o 48×.
- Abre detalles al pulsar una actividad o una barra.
- Distingue tramos críticos, aplicación con holgura, soportes y preparación.

La franja tenue que une el inicio y fin de un trabajo puede contener esperas: no significa aplicación continua. Las marcas demasiado pequeñas reciben ancho mínimo para poder seleccionarlas. Ese ancho visual no expresa una duración exacta; el detalle sí la muestra.

La reproducción animada recorre el plan calculado. No es telemetría, control de la mezcladora ni avance real de obra. Un cronograma puede tener huecos extensos porque los datos contienen esperas extensas; mejorar su aspecto no debe esconder esas esperas.

## 12. Qué es la ruta crítica y qué no es

La ruta crítica identifica pasos sin holgura que pueden condicionar la terminación. **No es una cantidad de retraso.**

El retraso del edificio es:

```text
retraso = máximo(0, terminación calculada − objetivo del edificio)
```

La app presenta un CPM básico y una red ampliada que incorpora preparación, traslados, asignaciones y recursos. La diferencia permite observar por qué las dependencias constructivas por sí solas no explican todo el horario.

Puede haber más de una cadena crítica; la interfaz presenta una representativa. Las fechas objetivo de áreas y actividades sirven para información de cumplimiento particular. La aptitud del algoritmo utiliza el retraso respecto al objetivo del edificio.

## 13. Datos completos cargados para comprobar la app

Se crearon dos escenarios adicionales, sin reemplazar los escenarios del usuario:

1. **DEMO completo · edificio de prueba:** reaprovechamiento permitido.
2. **DEMO comparación · sin reaprovechamiento:** mismos datos, transferencias entre actividades desactivadas.

Ambos incluyen cuatro áreas, diez actividades —cuatro soportes y seis con mortero—, 335 L pendientes, cuatro recetas, tres materiales, dos cuadrillas, una mezcladora y fechas objetivo particulares llenas. C1 está terminada para comprobar ese estado.

Inicio: 1/12/2026 a las 08:00 AM, UTC−06:00. Objetivo: 6/12/2026 a las 08:00 AM. Fin de disponibilidad continua de mezcladora: 15/12/2026 a las 08:00 AM.

Los ceros válidos y las predecesoras vacías de trabajos iniciales son intencionales. «Todos los campos llenos» no significa inventar una dependencia para el primer trabajo ni asignar mortero a un soporte.

### Resultado de las búsquedas iniciales

| Indicador del primer plan | DEMO con reaprovechamiento | DEMO sin reaprovechamiento |
|---|---:|---:|
| Demanda atendida | 335 L | 335 L |
| Producción | 340 L | 360 L |
| Sobrante | 5 L | 25 L |
| Volumen transferido entre actividades | 27 L | 0 L |
| Costo total aproximado | $568.40 | $581.26 |
| Terminación aproximada | 3667.53 min | 1867.68 min |
| Retraso respecto al objetivo DEMO | 0 min | 0 min |
| Tandas | 7 | 6 |

Cada búsqueda generó tres planes. Los seis se revisaron mediante la auditoría independiente. El ejemplo muestra que menor desperdicio no implica necesariamente menor duración; ambos planes terminaron antes del objetivo configurado.

Estos son resultados de ejecuciones específicas, no promesas para otras obras. Las esperas, cantidades, precios y recetas DEMO son estimados ficticios. No se convirtieron en datos reales por agregar referencias documentales a la interfaz.

## 14. Qué permanece y qué se amplió realmente

### Se conserva el núcleo de la propuesta

- Genes reales, selección, cruzamiento, mutación, elitismo y semilla.
- Catálogo limitado a recetas permitidas.
- Precedencias, esperas, inventario, demanda y capacidad como restricciones.
- Producción por tandas y aprovechamiento compatible de sobrantes.
- Costo, desperdicio y retraso como objetivos.
- Ruta crítica y auditoría del plan.

Los cambios de calendario, zoom, textos y botones no alteran los resultados de un experimento ya calculado.

### Cambios de interfaz, datos o validación

- Conversión de unidades y referencia de calendario en el escenario.
- Campos separados de fecha, hora y AM/PM.
- Editor específico de dependencias, tarjetas y etapas.
- Referencias documentales de espera, aplicables por decisión del usuario.
- Aumento del límite de espera para representar varios días.
- Escenarios DEMO adicionales y sus experimentos.
- Gráficas, reproducción, cronograma y ubicación del botón de búsqueda.

Por ello, la afirmación precisa es «se preservó la lógica del optimizador durante estas mejoras». No sería correcto afirmar que ningún archivo del backend cambió: sí se amplió una validación de espera.

### Opciones discutidas pero no implementadas

- Jornadas laborales recurrentes, feriados o turnos nocturnos configurables.
- Disponibilidad independiente de cada mezcladora.
- Arrastrar actividades para editar dependencias.
- Cálculo de demanda desde geometría.
- Predicción de curado o rendimiento por clima.
- Guardado de actividades pendientes con mortero sin duración válida.
- Una espera diferente para cada relación entre dos actividades.

Estas opciones requerirían definir alcance y comportamiento antes de agregarlas. No son fallos ocultos que el frontend ya resuelva.

## 15. Comprobaciones realizadas durante el trabajo

Se verificaron conversiones entre unidades, fechas y minutos; guardado; objetivos independientes; rechazo de dependencias circulares; edición exclusiva del orden; conservación de fechas existentes; manejo de 12 AM y 12 PM; disponibilidad de mezcladoras y aplicación explícita de referencias.

También se probaron zoom, detalle y filtros del cronograma, ausencia de desbordamiento general en móvil y que las interacciones visuales no modificaran los resultados guardados. La reubicación del botón se revisó en escritorio y móvil.

Al incorporar las referencias de espera pasaron las **29 pruebas Python existentes** y una comprobación de navegador para tipos, unidades y aplicación de 28 días. Posteriormente se hicieron comprobaciones focalizadas de los cambios de presentación. Esto no equivale a afirmar que toda la suite se volvió a ejecutar después de cada cambio de texto.

Las pruebas verifican el comportamiento programado y la consistencia del modelo. No certifican tiempos constructivos reales ni el óptimo matemático global.

## 16. Recorrido para estudiar y revisar el proyecto

1. Leer las secciones de problemática, variables, entradas y salidas de la propuesta.
2. Abrir el escenario DEMO completo y ubicar cada entrada en la interfaz.
3. Explicar la diferencia entre duración, espera, preparación, vida útil y disponibilidad usando la sección 6 de este informe.
4. Revisar las dependencias y explicar por qué una etapa no equivale a una hora de inicio.
5. Abrir un experimento DEMO y seguir una tanda desde preparación hasta aplicación.
6. Revisar el cronograma y abrir una actividad con más de un tramo para observar sus huecos.
7. Comparar ambos DEMO, explicando por qué se comparan tres objetivos y no solo desperdicio.
8. Revisar la auditoría, las fuentes de espera y los límites del sistema.
9. Anotar cualquier cambio solicitado como presentación, entrada/validación o ampliación del modelo; esa distinción evita modificar el algoritmo sin darse cuenta.

## 17. Explicación breve para presentar el proyecto

> OptiMezclas representa un edificio por áreas y actividades. El usuario proporciona las demandas, dependencias, tiempos, materiales y recursos. Un algoritmo genético busca planes de producción y asignación de mortero que respeten esas restricciones y compara costo, desperdicio y retraso. La aplicación muestra hasta tres alternativas factibles, sus tandas, cronogramas, costos y ruta crítica. Las mejoras de interfaz permiten capturar fechas y entender los resultados sin hacer conversiones manuales. El modelo utiliza datos parametrizados: no diseña concreto estructural ni predice las propiedades físicas del material.
