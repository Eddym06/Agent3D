# Errores y cómo salir de ellos

Una respuesta con `ok: false` trae `error.code` (estable), `message`, `hint` (qué probar) y a veces `details` (ids válidos, medidas, registro). Regla general: lee `details`, corrige **una** cosa y reintenta una vez. Si vuelve a fallar igual, cuéntaselo al usuario con el mensaje original; no pruebes valores al azar.

Una edición rechazada no deja nada a medias: el proyecto queda como estaba.

## Antes de reintentar

| Código | Qué pasó | Qué hacer |
|---|---|---|
| `params_invalid` | Falta un parámetro o tiene mal tipo o rango | El mensaje dice cuál. Mira [herramientas.md](herramientas.md) |
| `confirmation_required` | La acción necesita permiso | Enseña `message` al usuario. Repite con `confirmed: true` solo si acepta |
| `not_for_agents` | Esa acción es solo de la persona | Pídesela al usuario |
| `result_too_large` | Se hizo, pero la respuesta no cabe | **No la repitas.** Consulta una parte más pequeña |
| `offline` | Agent3D no está abierto | Pide al usuario que lo abra |
| `internal` | Fallo del programa | Reintenta una vez; si sigue, informa |

## Proyecto y archivos

| Código | Qué hacer |
|---|---|
| `unsaved_changes` | Ofrece guardar con `project_save`. `discard: true` solo si el usuario acepta perderlos |
| `file_exists` | Usa otro nombre. `overwrite: true` solo con permiso |
| `file_not_found` | Mira `details` o `project_list_files` |
| `path_forbidden` | El archivo está fuera de las carpetas permitidas: hay que subirlo o añadir su carpeta a `AGENT3D_ROOTS` |
| `a3d_corrupt`, `a3d_invalid`, `a3d_unsafe` | El proyecto está dañado o no es de fiar. Pide otra copia o el STEP original |
| `a3d_newer` | Hace falta actualizar Agent3D |
| `checkpoint_not_found` | Los puntos de control se pierden al cerrar el proyecto. Usa `project_undo` |

## Importar

| Código | Qué hacer |
|---|---|
| `step_empty`, `geometry_empty`, `mesh_empty` | El archivo no trae sólidos. Pide que lo exporten de nuevo con cuerpos sólidos |
| `step_crashed` | La geometría está incompleta. Pide otra exportación (AP214 o AP242) |
| `project_changed` | Alguien abrió otro proyecto durante la importación. Comprueba cuál está abierto y repite |

## Vista

| Código | Qué hacer |
|---|---|
| `nothing_visible` | Todo está oculto: `parts_show_all` |
| `render_failed` | Pide al usuario que abra Agent3D en el navegador |

## Impresión

| Código | Qué hacer |
|---|---|
| `slicer_missing` | Falta OrcaSlicer. Propón `print_install_slicer`; pide permiso porque descarga un programa |
| `profile_not_found` | Los nombres son exactos: búscalos con `print_profiles` |
| `too_big` | `details.parts` dice cuáles y cuánto miden. Prueba otra orientación o impresora; si no, hay que dividirlas en el CAD |
| `not_solid` | La pieza tiene huecos en la superficie: se repara en el CAD |
| `face_not_flat` | Elige una cara plana para apoyar |
| `slice_failed` | Lee `details.log`. Suele ser una combinación de perfiles incompatible |
| `slice_empty` | La pieza es más fina que una línea de impresión |
