# Archivos para el taller: STL, 3MF, DXF y SVG

Plugin `exports`. Los comandos son `export.model` y `export.outline`; la IA los ve juntos en la herramienta `export`
(`do="model"` y `do="outline"`). Todos los archivos van a la carpeta `exportes`, en milímetros y sin pisar ningún archivo:
si el nombre ya existe se añade ` (2)`, ` (3)`… y el resultado da la ruta, el enlace `/api/files/…` y el tamaño.

## `export.model` — STL y 3MF

- **`format`**: `3mf` (por defecto) o `stl`.
- **`parts`**: piezas a exportar; vacío = todas.
- **`in_place`**: `true` = cada pieza en su sitio del montaje (`home`); `false` = en los ejes de su geometría.
- **`on_bed`**: `true` = listas para imprimir: tumbadas como dejó `print.orient` y apoyadas en z = 0. Un STL por pieza sale centrado; en un solo archivo, repartidas. Avisa de las que no tienen postura elegida.
- **`merge`**: solo STL; `true` = todas en un archivo, `false` = un archivo por pieza. En 3MF se niega con `params_conflict`.
- **`tolerance_mm`**: cota de la malla en mm; 0,05 mm es buena para imprimir (por defecto).
- **`name`**: nombre o prefijo; vacío = el de la pieza o el proyecto.

En **3MF** hay una malla por forma distinta (las copias con el mismo color comparten la malla), con nombre, color y unidad
`millimeter`; las copias son objetos con componentes que apuntan a esa malla. En **STL** no caben nombres ni unidades: la
cabecera dice `UNITS=mm` y el resultado lo repite. Vale para piezas de STEP y de malla; las de malla se exportan con su
malla guardada, sin volver a mallar. Una malla abierta se escribe igual y se avisa (`closed: false`, `warnings`).

El resultado trae `files` (cada uno con `file`, `url`, `bytes`, piezas y triángulos), `file`/`url`/`bytes` si solo hay uno,
`skipped` con el motivo de lo que no se pudo escribir, `tolerance_mm`, `volume_mm3` de la malla y, si todas vienen de STEP,
`volume_model_mm3` y `volume_error_mm3` para decir cuánto se aparta.

## `export.outline` — DXF y SVG

- **`part`**: pieza de la que sale el contorno.
- **`face`**: id de una cara plana; vacío = se elige la plana más grande (`face_auto: true` y el resultado dice cuál).
- **`format`**: `dxf` (por defecto) o `svg`, siempre a 1:1 en mm (`$INSUNITS = 4` en DXF; `width`/`height` en mm en SVG).
- **`curve_tolerance_mm`**: cota para aproximar curvas que no son rectas ni arcos (0,02 mm por defecto).

El contorno se ve **desde fuera de la pieza, sin espejo**. Las capas son `corte` (contorno y huecos), `plegado` (líneas
de pliegue) y `grabado` (vacía si no hay marcas). Las rectas y los arcos circulares salen exactos; otras curvas se dan como
polilínea y el resultado lo dice en `approximated` (`curves`, `tolerance_mm`, `max_deviation_mm`), `draft: true` y `warnings`.

Una **chapa de ForgeDown** exporta su desplegado con sus pliegues, no una cara. Si el proyecto no guarda el desplegado se
rehace desde el texto del diseño (`forge`); si es una pieza suelta y no trae `unfold`, se añade al vuelo. Se marca
`draft: true`, `note` con el aviso de borrador y `cut_bends`/`skipped` si un corte atraviesa un pliegue. Con `face` se
exporta solo esa cara, como en cualquier pieza. Si la pieza cambió por otro lado, se niega con `design_drifted`.

Si la pieza no es una placa recta, `warnings` dice que el archivo lleva solo el contorno de esa cara.

## Errores que conviene conocer

| Código | Cuándo |
|---|---|
| `nothing_to_export` | No hay piezas o ninguna se pudo convertir en malla |
| `params_conflict` | `merge` pedido con 3MF |
| `mesh_empty` | La geometría no produce triángulos |
| `mesh_has_no_face` | Se pide contorno de una pieza que viene de malla |
| `no_planar_face` · `face_not_planar` · `face_not_found` | La pieza o la cara elegida no sirven para un contorno plano |
| `design_drifted` | La chapa se retocó después de su diseño y su desplegado ya no vale |
| `no_unfold` | El diseño de chapa no da desplegado y no se pudo añadir `unfold` |
| `outline_open` · `outline_empty` | El contorno de la cara no cierra o no tiene área |

## En la pantalla

«Archivo → Descargar piezas…» (`frontend/src/plugins/exports`) pregunta para qué es el archivo y usa estos mismos comandos, más `shape.export` para STEP. Baja las piezas elegidas o todas; un contorno sale siempre de una sola. Si hay `warnings` o `skipped`, la ventana se queda abierta y los dice.

**Sin probar:** ninguna máquina ni programa de taller real ha abierto todavía estos archivos.
