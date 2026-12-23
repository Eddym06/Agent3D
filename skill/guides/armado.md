# Pasos de armado y manos

**Cuándo:** hay que explicar en qué orden y por dónde entra cada pieza. Para las hojas que se imprimen, sigue con la [guía de construcción](construccion.md).

## Pasos
1. `steps_list`. Si no hay, `steps_propose` con `apply: false` para ver la propuesta. Si ya hay pasos, `apply: true` los **sustituye**: pregunta antes.
2. Repasa lo que la máquina no sabe: orden lógico, si algo se queda sin apoyo, si cabe la herramienta, títulos en imperativo («Atornilla la tapa»).
3. Corrige con `steps_update`, `steps_create` y `steps_reorder`. En `path`, las posiciones son desplazamientos respecto al sitio montado: `[{"position": [0, 0, 80]}]` la baja 80 mm. Un tornillo lleva además `turns` y `axis`.
4. `steps_verify`: dice qué pieza choca al entrar, dónde y a qué distancia del final.
5. `hands_plan` sin parámetros resume todos los pasos: por encima de 8 mm de `clash_mm` seguramente hace falta una llave o cambiar el orden. Con `step` da el detalle. `hands_set_visible` las muestra.
6. `steps_show` lo enseña al usuario. `steps_bom` da la lista de materiales.

## Errores comunes
- **Piezas en `stuck`:** no encontraron salida recta. Hay que darles un `path` con varios puntos o cambiar el orden.
- **Creer que las manos comprueban fuerza o ergonomía:** son una animación guiada.
- **Montar primero lo que tapa el tornillo siguiente:** `steps_verify` no mira el acceso de la llave. Míralo tú.

## Comprobar
`steps_verify` sin choques, todas las piezas aparecen en algún paso y `agent_look` a mitad de los pasos difíciles.
