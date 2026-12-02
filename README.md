# OptiMezclas

Aplicación local en español para optimizar morteros y programar actividades de albañilería por módulos constructivos mediante un algoritmo genético. Incluye el escenario académico de cuatro módulos y 335 L de demanda descrito en la [propuesta actualizada](docs/propuesta/OptiMezclas_Propuesta_Actualizada_Modulos.md).

## Ejecutar con Docker

Requiere Docker Engine o Docker Desktop con Docker Compose.

```bash
cd /home/chinchin/Documents/ITIID/IA/OptiMezclas
docker compose up -d --build
```

Abre **http://localhost:8080**. La aplicación se enlaza únicamente a la interfaz local del equipo. No necesita claves, servicios de IA, bases de datos externas ni conexión a internet después de descargar y construir la imagen. La imagen incluye Python; el equipo anfitrión no necesita instalarlo.

Si el puerto está ocupado:

```bash
OPTIMEZCLAS_PORT=8090 docker compose up -d --build
```

Abre entonces `http://localhost:8090`.

```bash
docker compose ps                 # Estado y comprobación de salud
docker compose logs --tail=100    # Registros
docker compose stop              # Detener
docker compose start             # Volver a iniciar
docker compose down              # Retirar contenedor; conserva los datos
```

Los escenarios y experimentos se conservan en el volumen `optimezclas_optimezclas-data`, en una base SQLite. `docker compose down -v` también elimina ese volumen y sus datos. Los archivos JSON exportados permiten conservar escenarios y resultados fuera de Docker.

## Uso

1. **Edificio y actividades:** configura módulos, demanda explícita en litros, duraciones, soportes, precedencias, esperas, cuadrillas y disponibilidad de mezcladoras. Guarda el escenario.
2. **Catálogo de mezclas:** edita materiales, precios, inventario, recetas y usos autorizados. La matriz muestra compatibilidades explícitas.
3. **Optimización:** revisa población, generaciones, probabilidades, pesos y semilla. Ejecuta la búsqueda.
4. Selecciona uno de los tres mejores planes encontrados. Consulta Gantt, ruta crítica, holguras, evolución de aptitud, tandas, asignaciones, materiales y auditoría.
5. **Comparar escenarios:** prepara variantes sin reaprovechamiento, con inventario reducido, mayores esperas, dos mezcladoras u otra fecha objetivo. Ejecuta cada variante y selecciona hasta cuatro experimentos.
6. **Experimentos:** consulta resultados guardados o recupera su escenario como un borrador nuevo.

La exportación **JSON** contiene el escenario exacto y los resultados completos, incluidos grafos, métricas, evolución y verificaciones. **CSV** incluye los tres planes, actividades, tandas y asignaciones. **Imprimir / PDF** imprime la vista de resultados seleccionada, mediante el diálogo de impresión del navegador.

La importación acepta un escenario JSON o un JSON de experimento exportado; en este último caso recupera su escenario. Los ejemplos están en `examples/`.

## Una interfaz para entender el plan

Se conservan los seis apartados y la paleta verde. La presentación incluye una guía de términos, accesos por pasos, tarjetas de trabajos con sus dependencias, selección con casillas y ajustes avanzados desplegables.

Los resultados se explican con un resumen en palabras sencillas, una gráfica de mezcla aplicada y sobrante, y un desglose visual de costos. El recorrido del cronograma permite reproducir, pausar o arrastrar el tiempo para ver trabajos terminados, aplicaciones activas y preparaciones en marcha. Esta reproducción representa el plan calculado; no es información de una obra en vivo. Los litros aplicados durante cada tramo se muestran proporcionalmente a su duración.

En comparación se puede alternar entre gráficas de costo, sobrante, tiempo y retraso. Las animaciones decorativas respetan la preferencia de movimiento reducido del sistema. Todas estas funciones leen los datos existentes: no cambian el algoritmo, sus pesos, sus restricciones ni los resultados guardados.

## Qué implementa

- Algoritmo genético de genes reales, selección por torneo, cruce uniforme, mutación, elitismo y semilla reproducible.
- Hasta tres planes factibles y distintos, ordenados por aptitud y duración. Si no se encuentran tres, lo informa sin fabricar resultados.
- Recetas autorizadas, inventario, demanda, precedencias, tiempos de habilitación, capacidades e incrementos obligatorios.
- Una a cuatro mezcladoras y cuadrillas opcionales. Los soportes se programan como actividades previas externas.
- Producción por tandas, asignación fraccionada y aprovechamiento de sobrantes frescos compatibles.
- Vida útil verificada hasta el final de cada tramo de aplicación, incluido el traslado.
- Costo de materiales producidos más costo de operación de cada tanda; no duplica compras por reutilización.
- CPM básico y ruta crítica de una red ampliada que incorpora recursos, producción y tramos de aplicación.
- Restricciones auditadas de forma independiente después de la búsqueda.
- Persistencia SQLite, ejecución en segundo plano, progreso, cancelación y recuperación de historial.

## Modelo y límites explícitos

El caso base y sus recetas son **datos simulados para uso académico**, no recomendaciones de dosificación ni especificaciones de obra. La cimentación nunca se dosifica como mortero de pega.

La demanda se introduce en litros; las dimensiones se conservan como información descriptiva. No se estiman automáticamente rendimientos a partir de dimensiones ni propiedades físicas de una mezcla. Una actividad terminada se considera habilitada en el instante cero y no vuelve a consumir inventario. El inventario ingresado es el disponible para el trabajo pendiente.

El planificador es un esquema serial de generación de cronogramas con aplicación por fragmentos. Permite varios morteros en una actividad solo si cada uno está autorizado para su tipo. La compatibilidad se configura por tipo de actividad; pueden crearse escenarios separados o extender el catálogo si se necesitan aprobaciones específicas por soporte o actividad.

Se modela un intervalo continuo de disponibilidad por mezcladora, común a todas; no hay calendarios por turnos, feriados ni disponibilidad distinta por equipo. Las cuadrillas son homogéneas y se reservan para la actividad completa, incluidas sus esperas de suministro. Los soportes usan recursos externos. Los objetivos por módulo y actividad se informan como fechas objetivo, sin convertirlos en restricciones duras. El retraso de aptitud usa siempre la fecha objetivo del edificio.

El algoritmo es heurístico: no garantiza el óptimo global. No encontrar planes en una ejecución tampoco demuestra imposibilidad matemática. La ruta crítica con recursos corresponde al grafo del plan concreto y a su secuencia de recursos; no es una prueba de optimalidad de programación.

Consulta [el detalle del modelo](docs/MODELO.md) para genes, fórmulas y programación.

## Desarrollo y pruebas

Servidor y motor: Python 3.13+ con biblioteca estándar, sin dependencias de ejecución adicionales. Interfaz: HTML, CSS y JavaScript sin bibliotecas remotas.

```bash
python3 -m app.server
python3 -m unittest discover -s tests -v
node --check app/static/app.js
```

Fuera de Docker los datos se guardan en `data/` y el servidor escucha en `127.0.0.1:8080`. Variables: `PORT`, `HOST` y `OPTIMEZCLAS_DATA`.

Las pruebas verifican reproducibilidad, conservación de volumen, costo, precedencias, caducidad, inventario, capacidad, recursos, CPM, cancelación, validación de entradas y API. El script de navegador `tests/browser.cjs` necesita Playwright y Chromium solo para desarrollo; no forman parte de la aplicación.

## Estructura

```text
app/model.py          Escenario base y validación
app/optimizer.py      Algoritmo genético, programación, CPM y auditoría
app/server.py         API HTTP, tareas en segundo plano y SQLite
app/static/           Interfaz en español
examples/             Escenarios listos para importar
tests/                Pruebas automatizadas
docs/MODELO.md        Reglas y decisiones de implementación
Dockerfile            Imagen sin privilegios de administrador
compose.yaml          Puerto local y volumen persistente
```
