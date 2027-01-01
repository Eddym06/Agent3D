# Errores y cómo salir de ellos

Una respuesta con `ok: false` trae `error.code` (estable), `message`, `hint` (qué probar) y a veces `details` (ids válidos, medidas, registro). Regla general: lee `details`, corrige **una** cosa y reintenta una vez. Si vuelve a fallar igual, cuéntaselo al usuario con el mensaje original; no pruebes valores al azar.

Aquí están los que piden algo más que leer el mensaje. Hay muchos otros: cada uno trae su salida en `hint`.

Una edición rechazada no deja nada a medias: el proyecto queda como estaba.

## Antes de reintentar

| Código | Qué pasó | Qué hacer |
|---|---|---|
| `params_invalid` | Falta un parámetro o tiene mal tipo o rango | El mensaje dice cuál. Mira [herramientas.md](../references/herramientas.md) |
| `confirmation_required` | La acción necesita permiso | Enseña `message` al usuario. Repite con `confirmed: true` solo si acepta |
| `not_for_agents` | Esa acción es solo de la persona | Pídesela al usuario |
| `nothing_to_undo`, `nothing_to_redo` | No hay más cambios en esa dirección | No insistas |
| `process_timeout` | Tardó demasiado | Repite con `draft: true` o con menos piezas |
| `offline` | Agent3D no está abierto | Pide al usuario que lo abra |
| `internal` | Fallo del programa | Mira en `details` qué dato lo causó y prueba con otro; repetirlo igual da lo mismo. Informa |

## Proyecto y archivos

| Código | Qué hacer |
|---|---|
| `unsaved_changes` | Ofrece guardar con `project_file(do="save")`. `discard: true` solo si el usuario acepta perderlos |
| `file_exists` | Usa otro nombre. `overwrite: true` solo con permiso |
| `file_not_found` | Mira `details` o `project_file(do="list_files")` |
| `path_forbidden` | El archivo está fuera de las carpetas permitidas: hay que subirlo o añadir su carpeta a `AGENT3D_ROOTS` |
| `a3d_corrupt`, `a3d_invalid`, `a3d_unsafe` | El proyecto está dañado o no es de fiar. Pide otra copia o el STEP original |
| `a3d_newer` | El proyecto está bien y este Agent3D es más viejo: hay que actualizarlo. No pidas otra copia |
| `checkpoint_not_found` | Los puntos de control se pierden al cerrar el proyecto. Usa `project_history(do="undo")` |

## Importar

| Código | Qué hacer |
|---|---|
| `step_empty`, `geometry_empty`, `mesh_empty` | El archivo no trae sólidos. Pide que lo exporten de nuevo con cuerpos sólidos |
| `step_crashed` | La geometría está incompleta. Pide otra exportación (AP214 o AP242) |
| `unit_needed` | Un STL no dice su unidad. Pregunta cuánto mide la pieza y repite con `unit` |
| `mesh_too_large` | Pide el STEP o una malla más ligera |
| `brep_missing` | Esa operación necesita superficies exactas: pide el STEP |
| `file_type`, `file_too_large` | Solo STEP, STL, 3MF, JSON, URDF y .a3d, hasta 600 MB |
| `manifest_invalid`, `json_invalid`, `urdf_invalid` | El archivo de datos está mal escrito. `message` dice dónde |
| `project_changed` | Alguien abrió otro proyecto mientras se calculaba. Comprueba cuál está abierto y repite |

## Diseñar con ForgeDown

| Código | Qué hacer |
|---|---|
| `forge_syntax` | El texto no se entiende. `details.lines` da la línea; mira esa operación con `forge(do="learn", topic=…)` |
| `forge_failed` | Se entiende, pero no sale ninguna pieza. No se ha cambiado nada: corrige las líneas de `details.lines` |
| `incomplete` en la respuesta | No es un error: el conjunto se creó a medias. Corrige `failed` y `overlaps` con un solo forge.edit; lo de `omitted` sale solo |
| `topic_unknown` | `hint` lista los temas que hay |
| `design_drifted` | Alguien la retocó por otro lado. Cuéntalo antes de usar `drift` |

## Vista

| Código | Qué hacer |
|---|---|
| `nothing_visible` | Todo está oculto: `parts_edit(do="show_all")` |
| `render_failed` | No se pudo dibujar sin navegador. Sigue con los datos (`parts_check_collisions`, `measure(do="take")`) y pide al usuario que abra Agent3D en el navegador |

## Colocar, juntas y simular

| Código | Qué hacer |
|---|---|
| `part_locked` | El usuario la bloqueó a propósito. Pregunta antes de `parts_edit(do="lock")` |
| `snap_mismatch`, `snap_unsupported`, `snap_same_part` | Plana con plana o cilindro con cilindro, de piezas distintas. Mira los tipos con `measure(do="entities")` |
| `joint_would_break` | Usa `parts_place(do="reset")` o incluye las dos piezas. No borres la junta para salir del paso |
| `joint_not_home` | `joints(do="reset")` y repite |
| `joint_locked`, `joint_exists` | Ya están unidas. Mira `joints(do="list")` |
| `joint_origin`, `face_no_axis` | Indica `face` con un agujero, un eje o una cara plana |
| `joint_unreachable`, `joint_out_of_limits` | El mecanismo no llega. `hint` o `message` dan el valor posible |
| `loop_open` | El lazo no cierra: `joints(do="reset")`, y si sigue, revisa origen y eje |
| `floor_overlap` | Hay piezas bajo el suelo: `parts_place(do="drop")`, o `floor_z` |
| `nothing_moves` | Todo está fijo. Quita un anclaje o cambia una junta `fixed` |
| `too_many_pairs` | Une con juntas fijas lo que no se mueve entre sí, o usa `draft` |
| `simulation_diverged` | Suele ser por piezas metidas unas en otras: `parts_check_collisions` |
| `run_not_home`, `run_stale` | La simulación no sirve de prueba: vuelve las piezas a su montaje con `parts_place(do="reset")` y repítela |

## Pasos, guía, cables y escenas

| Código | Qué hacer |
|---|---|
| `no_steps` | Créalos con `steps(do="propose")` |
| `step_axis` | Una rosca necesita `axis`, la dirección del tornillo |
| `no_grasp` | Prueba otro gesto; puede que no quepan los dedos, y eso también es un dato |
| `file_busy` | El archivo está abierto en otro programa, casi siempre Excel. Pide que lo cierren |
| `cable_through_part` | Atravesaría una parte sólida. Rodéala con más puntos, usa un hueco o ábrelo en el diseño |
| `cable_overlap` | Se metería dentro de otro cable. Sepáralos, o haz que compartan la punta si es un empalme |
| `point_missing`, `point_lost`, `cable_short` | A un punto le falta su sitio o su pieza. Mira `cables(do="list")` |
| `example_unfit` | Ese ejemplo no va con este objeto: `scenes(do="create")` |
| `joint_limit`, `joint_fixed` | La animación pide un movimiento que la junta no permite |

## Resistencia

| Código | Qué hacer |
|---|---|
| `fea_tools_missing` | Falta Gmsh o CalculiX: `fea_install(do="install")`, con permiso |
| `checksum`, `download_failed` | Repite una vez. Si sigue, que el usuario los instale a mano |
| `study_incomplete` | Falta una fijación, una carga o el material: el mensaje lo dice |
| `not_held` | La pieza se escapa hacia donde indica el mensaje. Añade una fijación ahí |
| `not_one_solid` | Se estudia una pieza de un solo sólido cerrado. Se arregla en el CAD |
| `material_incomplete` | Elige un material con módulo de Young de `project_get_state` con `include: ["materials"]` |
| `mesh_failed` | Otra `quality`. Si sigue, hay caras diminutas o abiertas en el CAD |
| `no_normal` | Da una dirección o usa `pressure` |
| `solver_failed` | Lee `details`. Vuelve al borrador con un planteamiento más simple |
| `out_of_memory` | Al equipo le faltó memoria. Repite con `quality: "draft"`, o pide a la persona que cierre programas |
| `which_hole` | La pieza tiene varios agujeros o tramos: `details.holes` los lista. Repite con la `face` del que toque |
| `no_holes` | Esa pieza no tiene agujeros. Si te pidieron cambiar uno, pregunta cuál en vez de adivinar |

## Medir, notas y paneles

| Código | Qué hacer |
|---|---|
| `entity_invalid`, `measure_refs` | Da la pieza y **una** cosa suya: `face`, `edge` o `point` |
| `no_axis`, `no_radius`, `no_direction` | Esa cara no sirve para eso. Elige otra en `measure(do="entities")` |
| `view_missing` | Un dibujo necesita `view.camera`: la `camera` que devolvió `agent_look` |
| `panel_command` | Ese comando no puede ir en un panel: solo ediciones y vista, sin permiso ni cálculos largos |
| `panel_path`, `panel_slot`, `panel_params` | Ejecuta el comando a mano, mira su forma y corrige el camino |

## Impresión

| Código | Qué hacer |
|---|---|
| `nothing_to_print` | No hay piezas elegidas: `print_prepare(do="include")`. Lo comprado, los tornillos y lo de metal empiezan fuera |
| `material_unknown` | Usa un material de impresión: pla, petg, abs, nylon, tpu… |
| `slicer_missing` | Falta OrcaSlicer. Propón `print_prepare(do="install_slicer")`; pide permiso porque descarga un programa |
| `profile_not_found` | Los nombres son exactos: búscalos con `print_prepare(do="profiles")` |
| `too_big` | `details.parts` dice cuáles y cuánto miden. Prueba otra orientación o impresora; si no, hay que dividirlas en el CAD |
| `not_solid` | La pieza tiene huecos en la superficie: se repara en el CAD |
| `face_not_flat` | Elige una cara plana para apoyar |
| `plate_unsupported` | Ese filamento no se imprime en esa cama. `details.plates` dice en cuáles sí: pregunta cuál tiene el usuario y pásala en `plate` |
| `slice_failed` | Lee `details.log`. Suele ser una combinación de perfiles incompatible |
| `slice_empty` | La pieza es más fina que una línea de impresión |

## Revisión y versiones

| Código | Qué hacer |
|---|---|
| `risk_not_found`, `finding_not_found` | El informe cambió. Léelo otra vez |
| `note_needed` | Escribe lo que decidió el usuario. Si no ha decidido, no anotes nada |
| `too_many_versions` | Enseña la lista al usuario y que elija cuáles borrar |

## Electrónica

| Código | Qué hacer |
|---|---|
| `spice_forbidden` | Una línea que no es componente, modelo ni análisis, o que lee un archivo. Escríbelo todo en `netlist` y pide las curvas con `probes` |
| `component_not_found`, `component_type`, `pin_not_found` | Mira `details.known`. Un extremo es `componente.PIN`, con el nombre impreso en la placa |
| `electronics_empty`, `no_program`, `program_empty` | Falta el circuito (`electronics(do="apply")`) o el programa (`firmware(do="set_program")`) |
| `electronics_off` | Enciende con `electronics(do="start")` |
| `electronics_invalid` | La electrónica del archivo es de una versión más nueva o está dañada. Dilo; no la sobrescribas |
| `compile_failed` | El programa tiene errores: archivo, línea y mensaje van en `details.errors` |
| `compiler_missing` | Falta arduino-cli. `firmware(do="install")`, con permiso. Para STM32, `stm32: true` |
| `esp32_missing`, `esp32_emulator_missing` | Falta lo de ese chip. Di al usuario los MB de `details.download` y, si acepta, `firmware(do="install", ...)` con sus `params` (`esp32` y `chip`) |
| `esp32_compiler_missing` | Ese chip no lo baja Agent3D, o el equipo no es Windows: la persona pone el soporte «esp32» desde Arduino IDE |
| `trimmed_unavailable` | No se pudo bajar el compilador recortado. Di al usuario cuánto pesa el oficial (`details.mb`) y, si acepta, `firmware(do="install", ...)` con `details.retry_with` |
| `compiler_failed` | El compilador no arrancó. Enseña `details` al usuario |
| `node_missing`, `emulator_missing` | Falta Node.js o las dependencias de la interfaz. Lo instala el usuario |
| `board_failed` | La placa no pudo arrancar. Vuelve a compilar; si sigue, informa |
| `joint_led` | Esa junta la mueve ahora un servo. Tira de la pieza con `motion_live(do="pull")` |

## Varias IA

`changed_meanwhile`, `not_yours`, `reserved`, `built_on_top`, `module_accepted`, `bench_off`, `benches_full`, `paused`, `team_unknown`: en [equipo](equipo.md).
