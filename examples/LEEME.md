# Datos de prueba de OptiMezclas

Datos ficticios para probar la app, sin valor como especificación constructiva.

Ya están guardados en la instancia local y sus búsquedas figuran en Experimentos:

- **DEMO completo · edificio de prueba**: reaprovechamiento permitido.
- **DEMO comparación · sin reaprovechamiento**: mismos datos, reaprovechamiento entre actividades desactivado.

Cada escenario tiene 4 áreas, 10 actividades de los cuatro tipos, 335 L pendientes, 4 recetas, 3 materiales con precio e inventario, 2 cuadrillas y 1 mezcladora. Todos los objetivos opcionales de áreas y actividades están llenos. C1 está terminada para probar ese estado; las otras actividades están pendientes.

Inicio del edificio: 1 de diciembre de 2026, 08:00 AM, UTC−06:00. Objetivo del edificio: 6 de diciembre, 08:00 AM. Disponibilidad continua de mezcladora hasta el 15 de diciembre, 08:00 AM. El navegador muestra las fechas en su zona horaria.

Los ceros de demanda en soportes, las esperas nulas al final y las listas vacías de predecesoras en actividades iniciales son intencionales: no son datos faltantes. Las dimensiones son observaciones ficticias; la demanda se introdujo directamente, no se calculó a partir de geometría.

## Recorrido sugerido

1. Recarga la app y elige el escenario DEMO completo en Edificio y actividades.
2. Revisa Recursos y objetivo, Áreas del edificio y Trabajos y orden.
3. Revisa recetas, compatibilidad e inventario en Catálogo de mezclas.
4. Abre el experimento DEMO completo ya terminado, o pulsa Encontrar mis planes para repetirlo.
5. Explora las tres opciones, reproducción, materiales, costos y auditoría.
6. En Comparar escenarios, selecciona los dos experimentos DEMO.
7. Prueba las exportaciones JSON/CSV desde los resultados disponibles.

Las dos búsquedas iniciales generaron tres planes cada una. En el primero del caso con reaprovechamiento se produjeron 340 L, con 5 L sobrantes y 27 L reaprovechados. Sin reaprovechamiento, el primer plan produjo 360 L y dejó 25 L sobrantes. Son resultados de estas búsquedas, no una garantía para otros casos.

Los archivos `completo.json` y `sin-reuso.json` permiten importar nuevamente los datos desde la app. Los experimentos quedan guardados en la base de datos local de Docker.
