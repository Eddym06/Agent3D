# Investigación previa (23-12-2026)

Solo inspiración de experiencia y arquitectura. No se copió código, recursos ni marca de terceros.

## Claude 3D Builds
Fuentes: [ayuda oficial](https://support.claude.com/en/articles/19151300-get-started-with-claude-3d-builds), [anuncio](https://claude.com/resources/articles/claude-3d-builds), [DataCamp](https://www.datacamp.com/blog/claude-3d-builds), [Glitchwright](https://glitchwright.com/claude-3d-builds/), [AI World Today](https://www.aiworldtoday.net/p/claude-3d-builds-how-it-works). All3DP devolvió 403.

- Beta desde el 21-12-2026. Tres vistas por intención: diseñar, probar, construir. Cada edición crea una versión recuperable.
- Se señala un punto o una pieza y se describe el cambio. Hay sección, explosión, medir y edición a mano.
- Pruebas: escena física y estimación de resistencia **de una pieza cada vez**, sin uniones ni impactos.
- La guía de armado puede quedar desfasada tras editar a mano, hasta que se actualiza.
- Un STEP exportado puede conservar datos de piezas borradas.
- **No confirmado por ninguna página:** presentación sólida y luego a color, entornos, cursor del agente, prueba de caída. En Agent3D son decisiones propias a partir del encargo.
- Las reseñas encontradas repiten el anuncio; dos autores dicen no haber usado el producto.

**Qué tomamos:** organizar por tarea; versiones baratas; señalar para hablar. **Qué mejoramos:** ensambles con uniones reales, trayectorias verificadas, pasos que avisan si quedan desfasados, límites visibles junto a cada resultado, guardar solo las geometrías en uso.

## Herramientas CAD para agentes
| Proyecto | Licencia | Idea que nos sirve | Debilidad observada |
|---|---|---|---|
| [text-to-cad](https://github.com/earthtojake/text-to-cad) | MIT | Skills pequeñas por tarea; el visor aparece tras cada cambio | Sin esquema claro para referirse a caras; telemetría activada por defecto |
| [CAD/CAE Copilot](https://github.com/armpro24-blip/cad-cae-copilot) | MIT | Punteros estables a caras; cada resultado lleva su nivel de credibilidad y estudio de convergencia | Instalación pesada; validación mayormente propia |
| [agentcad](https://github.com/jdilla1277/agentcad) | Apache-2.0 | Comentarios anclados a piezas con nombre que sobreviven a revisiones | Sin simulación estructural |
| [open-cad-fea](https://github.com/YXDLBB/open-cad-fea) | Apache-2.0 | Solvers GPL en procesos aparte con intercambio por archivos; casos analíticos con umbral del 5 % | Sin visor |
| [SolidCraft](https://github.com/tangency-labs/solidcraft) | no revisada | CAD con automatización por MCP | Solo vimos la descripción en el buscador |

## Ensambles en SolidWorks y Fusion
Fusion une componentes con juntas que definen a la vez posición y movimiento: rígida, giratoria, deslizante, cilíndrica, ranura-pasador, plana y esférica ([guía](https://www.nobledesktop.com/learn/cad/understanding-joints-in-fusion-360)). SolidWorks quita grados de libertad con relaciones de posición, normalmente tres. Las páginas de ayuda de SolidWorks sobre vistas explosionadas e interferencias no entregaron contenido legible, así que el diseño de esas funciones se apoya en conocimiento general y no en esa fuente.

**Qué tomamos:** el vocabulario de siete juntas de Fusion, porque describe directamente un mecanismo y se traduce bien a MuJoCo.

## 3D Builds, usado de verdad (23-12-2026)
La misma prensa de `examples/prensa` en los dos programas. En 3D Builds se usaron su línea de comandos y sus herramientas; su página pide iniciar sesión y **no se vio funcionando**, ni se probaron sus guías de armado.

| | 3D Builds | Agent3D antes | Agent3D ahora |
|---|---|---|---|
| Mandíbula fija con 3000 N: flecha | 0,0029 mm | 0,0029 mm | 0,0029 mm |
| Tensión máxima | 7,5 MPa | 15,5 MPa en el borde fijo, 5,3 fuera de él | igual |
| Tiempo de ese cálculo | unos 3 s | 48 s | 20 s |
| Física que se toca | sí | no, calcular y reproducir | sí |
| Criterios escritos antes, con cumple / no cumple | sí | no | sí |
| Choques en todo el recorrido | sí | posición a posición | sí |
| Actualizar desde un archivo nuevo | sí | no | sí, conservando juntas, estudios y notas |
| Juntas y materiales al importar | hubo que rehacerlos | con el JSON | con el JSON |
| Dibujar la pieza (CAD paramétrico) | sí | no, es de otra herramienta | no |
| Laminado con OrcaSlicer y visor de G-code | no visto | sí | sí |
| Revisión de riesgos, cables, ajustes con probetas | no visto | sí | sí |

Se tomaron ideas, no código, textos ni imágenes. Siguen siendo mejores allí: la rapidez del cálculo, el motivo escrito en cada versión y las escenas con muebles y manos.
