# Pasos de armado

**Cuándo:** hay que explicar en qué orden y por dónde entra cada pieza. Para las hojas que se imprimen, sigue con la [guía de construcción](construccion.md).

## Pasos
1. `steps(do="list")`. Si no hay, `steps(do="propose")` con `apply: false` para ver la propuesta. Si ya hay pasos, `apply: true` los **sustituye**: pregunta antes.
2. **Todo lo que se aprieta lleva su herramienta** en `tool`, y sale sola: la pieza se pone en su sitio, llega la herramienta, trabaja a tirones y se aparta.

   | Pieza | `tool` |
   |---|---|
   | Tornillo Allen | «Llave Allen de 2,5 mm»: la clásica en ele, no un destornillador |
   | Tornillo Torx | «Llave Torx T10» |
   | Tornillo de estrella o plano | «Destornillador PH1», «Destornillador plano de 3 mm» |
   | Tuerca | «Llave fija de 5,5 mm» |
   | Inserto metálico | «Soldador con punta para insertos», con `action: "press"` y sin `turns` |

   Sin `tool`, la llave y su medida salen del nombre («Tornillo M3x8», «Tuerca M4»): ponlo bien.
   - **Tuerca suelta detrás:** si está puesta antes que el tornillo, aparece otra llave sujetándola. Si va encajada en su hueco no hace falta y no sale.
   - **Insertos:** todos los de una pieza, justo después de ella y antes de lo que los tapa; los tornillos, al final. El que entra de lado lo lleva una pinza con la cara plana hacia fuera, y después lo empuja el soldador hasta que queda al ras. `steps(do="propose")` ya lo ordena así si se llaman «Inserto M3».
3. Repasa lo que la máquina no sabe: orden lógico, si algo se queda sin apoyo, si cabe la herramienta, títulos en imperativo («Atornilla la tapa»).
4. Corrige con `steps(do="update")`, `steps(do="create")` y `steps(do="reorder")`. En `path`, las posiciones son desplazamientos respecto al sitio montado: `[{"position": [0, 0, 80]}]` la baja 80 mm. Un tornillo lleva además `turns` y `axis`.
5. `steps(do="verify")`: dice qué pieza choca al entrar, dónde y a qué distancia del final.
6. Las manos son opcionales y vienen apagadas. `hands(do="plan")` sin parámetros resume todos los pasos: por encima de 8 mm de `clash_mm` seguramente hace falta una llave o cambiar el orden. Con `step` da el detalle. `hands(do="show")` las muestra.
7. `steps(do="show")` lo enseña al usuario. `steps(do="bom")` da la lista de materiales.

## Errores comunes
- **Piezas en `stuck`:** no encontraron salida recta. Hay que darles un `path` con varios puntos o cambiar el orden.
- **Creer que la animación aprieta de verdad:** no calcula par ni si la llave gira completa. `gestures(do="plan")` da `clash_mm`, aproximado.
- **Creer que las manos comprueban fuerza o ergonomía:** son una animación guiada.
- **Montar primero lo que tapa el tornillo siguiente:** `steps(do="verify")` no mira el acceso de la llave. Míralo tú.

## Comprobar
`steps(do="verify")` sin choques, todas las piezas aparecen en algún paso y `agent_look` a mitad de los pasos difíciles.
