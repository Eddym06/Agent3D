# Herramientas

Generado con `agent3d skill`; no lo edites a mano. 44 herramientas.

Los parámetros marcados con * son obligatorios. Unidades: mm, grados, kg, N, N·m, MPa y s, salvo que se indique otra.

## Proyecto e historial

### project_checkpoint
*Guardar punto de control* · acción sobre archivos o el historial

Recuerda el estado actual con un nombre para poder volver a él. Dura mientras el proyecto siga abierto.

- `name`* (texto): Nombre corto, por ejemplo «antes de engrosar la base»


### project_get_state
*Leer el proyecto* · consulta

Lee el proyecto abierto: piezas, juntas, pasos, materiales y vista. Empieza por aquí.

- `include` (lista de texto; por defecto `["parts", "joints", "steps"]`): Secciones: parts, groups, joints, steps, materials, geometries, annotations, session, ext
- `parts` (lista de texto): Limitar a estas piezas
- `faces` (sí/no; por defecto `false`): Incluir las caras de cada geometría; úsalo con `parts` acotado

`project_get_state({})`  
`project_get_state({"include": ["parts"], "parts": ["p_1a2b3c4d"], "faces": true})`  

### project_list_files
*Listar archivos* · consulta

Lista los proyectos .a3d y los STEP que se pueden abrir, los más recientes primero.


### project_new
*Nuevo proyecto* · acción sobre archivos o el historial

Crea un proyecto vacío y cierra el actual.

- `name` (texto; por defecto `"Sin título"`)
- `discard` (sí/no; por defecto `false`): Descartar los cambios sin guardar del proyecto abierto


### project_open
*Abrir proyecto* · acción sobre archivos o el historial

Abre un proyecto .a3d. Devuelve un resumen de lo que contiene.

- `path`* (texto): Archivo .a3d; relativo a la carpeta de proyectos o absoluto dentro de lo permitido
- `discard` (sí/no; por defecto `false`): Descartar los cambios sin guardar del proyecto abierto

`project_open({"path": "prensa.a3d"})`  

### project_redo
*Rehacer* · acción sobre archivos o el historial

Rehace el último cambio deshecho.


### project_rename
*Renombrar proyecto* · modifica el proyecto; se deshace con project_undo

Cambia el nombre del proyecto.

- `name`* (texto)


### project_restore
*Volver a un punto de control* · acción sobre archivos o el historial

Vuelve a un punto de control. Se puede deshacer, así que sirve para comparar dos variantes.

- `name`* (texto): Nombre corto, por ejemplo «antes de engrosar la base»


### project_save
*Guardar proyecto* · acción sobre archivos o el historial

Guarda el proyecto en un archivo .a3d.

- `path` (texto): Destino .a3d; si falta, usa la ruta actual o el nombre del proyecto
- `overwrite` (sí/no; por defecto `false`): Permite reemplazar otro archivo que ya existe


### project_undo
*Deshacer* · acción sobre archivos o el historial

Deshace el último cambio del documento.


## Importar

### import_step
*Importar STEP* · acción sobre archivos o el historial; cálculo largo (trabajo)

Importa un ensamble STEP conservando jerarquía, nombres, colores, posiciones e instancias repetidas. Las unidades del archivo se convierten a mm y las coordenadas no se tocan: usa parts.drop_to_plane si quieres apoyarlo sobre el plano. Lo que el JSON pida y no exista en el STEP llega en `warnings`; léelos siempre. Una pieza con varios cuerpos se separa en una pieza por cuerpo.

- `path`* (texto): Archivo .step o .stp dentro de las carpetas permitidas
- `manifest` (texto): JSON de entrada con materiales, juntas y pasos (contracts/input.schema.json)
- `discard` (sí/no; por defecto `false`): Con mode=replace, descartar los cambios sin guardar del proyecto abierto
- `mode` (`replace` / `merge`; por defecto `"replace"`): replace abre un proyecto nuevo; merge añade las piezas al proyecto abierto

`import_step({"path": "subidas/u_1a2b3c4d/soporte.step", "manifest": "subidas/u_1a2b3c4d/soporte.json"})`  
`import_step({"path": "tornillo.step", "mode": "merge"})`  

## Piezas

### parts_delete
*Eliminar piezas* · modifica el proyecto; se deshace con project_undo

Elimina piezas y lo que dependía de ellas: juntas, notas y su presencia en los pasos. Se puede deshacer.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen

`parts_delete({"parts": ["p_1a2b3c4d"]})`  

### parts_drop_to_plane
*Posar sobre el plano* · modifica el proyecto; se deshace con project_undo

Sube o baja piezas hasta que su punto más bajo toque el plano de trabajo (Z = 0). No las gira. Con todo el ensamble a la vez se mueve también la posición de montaje y las juntas, así que nada se descuadra. Con algunas piezas, o con each=true, solo cambia su pose actual.

- `parts` (lista de texto): Piezas que apoyar; vacío = todo el ensamble
- `each` (sí/no; por defecto `false`): true apoya cada pieza por separado; false las baja juntas, sin cambiar cómo encajan
- `center` (sí/no; por defecto `false`): Además, centra en X e Y sobre el origen

`parts_drop_to_plane({})`  
`parts_drop_to_plane({"parts": ["p_1a2b3c4d"], "each": true})`  

### parts_inspect
*Medir piezas* · consulta

Volumen (mm³), masa (kg), área (mm²), centro de masa y caja en el mundo (mm) de cada pieza y del conjunto. Sin argumentos mide todo el ensamble. La masa es null si a la pieza le falta material.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen

`parts_inspect({"parts": ["p_1a2b3c4d"]})`  
`parts_inspect({})`  

### parts_isolate
*Aislar piezas* · modifica el proyecto; se deshace con project_undo

Deja visibles solo estas piezas y oculta el resto. Se deshace con parts.show_all.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen

`parts_isolate({"parts": ["p_1a2b3c4d"]})`  

### parts_rename
*Renombrar pieza* · modifica el proyecto; se deshace con project_undo

Cambia el nombre de una pieza. Si ya lo tiene otra, se numera para que siga siendo único.

- `part`* (texto)
- `name`* (texto)


### parts_set_color
*Cambiar color* · modifica el proyecto; se deshace con project_undo

Cambia el color de unas piezas sin tocar su material.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `color`* (texto): #rrggbb; null vuelve al color del material

`parts_set_color({"parts": ["p_1a2b3c4d"], "color": "#c2a14d"})`  

### parts_set_density
*Cambiar densidad* · modifica el proyecto; se deshace con project_undo

Fija una densidad propia, por ejemplo para una pieza impresa con relleno parcial. Sustituye a la del material.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `density`* (número; de 0 a 30000): kg/m³; null vuelve a la del material


### parts_set_material
*Asignar material* · modifica el proyecto; se deshace con project_undo

Asigna un material: decide la masa, la fricción, la resistencia y, salvo keep_color, el aspecto.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `material`* (texto): Id de un material del proyecto (project.get_state include=materials); null lo quita
- `keep_color` (sí/no; por defecto `false`): Conservar el color propio de la pieza en vez de usar el del material

`parts_set_material({"parts": ["p_1a2b3c4d"], "material": "aluminum"})`  

### parts_set_visible
*Mostrar u ocultar* · modifica el proyecto; se deshace con project_undo

Muestra u oculta piezas. Las ocultas siguen en el ensamble.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `visible` (sí/no; por defecto `true`)

`parts_set_visible({"parts": ["p_1a2b3c4d"], "visible": false})`  

### parts_show_all
*Mostrar todas las piezas* · modifica el proyecto; se deshace con project_undo

Vuelve a mostrar todas las piezas ocultas.


## Grupos

### groups_create
*Agrupar* · modifica el proyecto; se deshace con project_undo

Crea un grupo y mete dentro las piezas o grupos indicados. Solo organiza: no une ni mueve nada.

- `name`* (texto)
- `parts` (lista de texto): Piezas que pasan a este grupo
- `groups` (lista de texto): Grupos que pasan a este grupo
- `parent` (texto): Grupo que lo contendrá; null = raíz

`groups_create({"name": "Tapa", "parts": ["p_1a2b3c4d", "p_5e6f7a8b"]})`  

### groups_dissolve
*Desagrupar* · modifica el proyecto; se deshace con project_undo

Quita el grupo y deja su contenido en el nivel superior. No elimina piezas.

- `group`* (texto)


### groups_move
*Mover a un grupo* · modifica el proyecto; se deshace con project_undo

Cambia de grupo piezas o grupos enteros. No cambia su posición en el espacio.

- `parts` (lista de texto)
- `groups` (lista de texto)
- `parent` (texto): Grupo de destino; null = raíz


### groups_rename
*Renombrar grupo* · modifica el proyecto; se deshace con project_undo

Cambia el nombre de un grupo.

- `group`* (texto)
- `name`* (texto)


## Vista del usuario

### view_look
*Encuadrar* · cambia la vista; no entra en el historial

Mueve la cámara que ve el usuario: encuadra unas piezas o todo, desde una vista estándar o la dirección actual. Para mirar tú sin mover la cámara del usuario usa agent.look.

- `view` (`iso` / `iso_back` / `front` / `back` / `right` / `left` / `top` / `bottom`): Vista con nombre; si falta, se conserva la dirección actual
- `parts` (lista de texto): Piezas que encuadrar; vacío = todas las visibles
- `projection` (`perspective` / `orthographic`)

`view_look({"view": "iso"})`  
`view_look({"parts": ["p_1a2b3c4d"]})`  
`view_look({"view": "top", "projection": "orthographic"})`  

### view_section
*Cortar la vista* · cambia la vista; no entra en el historial

Corta la vista con un plano para mirar dentro. Se oculta el lado hacia el que apunta la normal. No modifica las piezas.

- `enabled` (sí/no; por defecto `true`)
- `axis` (`x` / `y` / `z`): Eje perpendicular al corte
- `normal` (3 × número): Normal de un corte inclinado; tiene prioridad sobre `axis`
- `position` (número; de 0 a 1): Lugar del corte a lo largo del ensamble visible: 0.5 = por la mitad
- `offset` (número): Distancia exacta al origen a lo largo de la normal, mm; tiene prioridad sobre `position`
- `flip` (sí/no; por defecto `false`): Ver el otro lado
- `cap` (sí/no): Rellenar las piezas cortadas

`view_section({"axis": "y", "position": 0.5})`  
`view_section({"axis": "x", "offset": 12.5})`  
`view_section({"enabled": false})`  

### view_select
*Seleccionar* · cambia la vista; no entra en el historial

Selecciona piezas o caras. Sin argumentos, limpia la selección.

- `parts` (lista de texto)
- `faces` (lista de objeto {part, face})
- `op` (`set` / `add` / `remove` / `toggle`; por defecto `"set"`)

`view_select({"parts": ["p_1a2b3c4d"]})`  
`view_select({})`  

### view_set
*Cambiar la vista* · cambia la vista; no entra en el historial

Cambia cualquier aspecto de la vista. Solo se modifican los campos enviados.

- `mode` (texto): Banco: assemble, motion, steps, strength o print
- `camera` (objeto {position, target, up, fov, projection})
- `environment` (`studio` / `granite` / `workshop` / `blueprint` / `night`): studio = fotografía neutra; granite = mesa de metrología; workshop = luz cálida de taller; blueprint = plano técnico; night = oscuro con contraluz
- `finish` (`solid` / `color`): solid = gris uniforme; color = materiales
- `edges` (sí/no)
- `shadows` (sí/no)
- `grid` (sí/no): Cuadrícula del plano de trabajo (Z = 0)
- `explode` (número; de 0 a 1): 0 = armado, 1 = separado del todo
- `section` (objeto {enabled, normal, offset, cap}): Para cortar es más cómodo view.section

`view_set({"explode": 0.6})`  
`view_set({"finish": "solid", "edges": true})`  

## Ver la escena

### agent_look
*Mirar la escena* · consulta

Captura una imagen de la escena para que la veas. No mueve la cámara del usuario. Úsala después de cada cambio importante: comprueba con los ojos lo que dicen los números. `source` indica si la imagen es del visor (incluye explosión, sección y mapas de resultados) o del servidor (solo piezas en su pose guardada).

- `view` (`current` / `iso` / `iso_back` / `front` / `back` / `right` / `left` / `top` / `bottom`; por defecto `"current"`): current = lo que ve el usuario. Las demás encuadran `parts`, o todo
- `parts` (lista de texto): Piezas que encuadrar en una vista con nombre
- `camera` (objeto {position, target, up, fov, projection}): Cámara exacta, en mm; tiene prioridad sobre `view`
- `highlight` (lista de texto): Piezas que resaltar en azul; solo en capturas sin navegador
- `width` (entero; de 128 a 2048; por defecto `1024`)
- `height` (entero; de 128 a 2048; por defecto `768`)
- `annotations` (sí/no; por defecto `true`): Incluir ejes, notas y otros elementos dibujados sobre la escena

`agent_look({})`  
`agent_look({"view": "iso", "parts": ["p_1a2b3c4d"]})`  
`agent_look({"view": "top", "width": 800, "height": 800})`  

## Notas

### annotations_add
*Añadir nota* · modifica el proyecto; se deshace con project_undo

Deja una nota visible sobre una pieza o una cara. Úsala para señalar un problema o una propuesta.

- `text`* (texto)
- `anchor`* (objeto {part, face, point}): Pieza, y si quieres cara o punto local en mm

`annotations_add({"text": "Esta pared mide 0,8 mm: engrósala.", "anchor": {"part": "p_1a2b3c4d", "face": "f_9c8b7a6d"}})`  

### annotations_delete
*Borrar nota* · modifica el proyecto; se deshace con project_undo

Borra una nota. Se puede deshacer.

- `note`* (texto)


### annotations_edit
*Editar nota* · modifica el proyecto; se deshace con project_undo

Cambia el texto de una nota o la marca como resuelta.

- `note`* (texto)
- `text` (texto)
- `resolved` (sí/no)


## Impresión 3D

### print_check
*Revisar para imprimir* · consulta; cálculo largo (trabajo)

Busca problemas antes de laminar, sin necesidad de OrcaSlicer: voladizos, paredes delgadas, poco apoyo, vuelco, tamaño y riesgo de que se despeguen las esquinas (warping). Cada aviso trae las caras afectadas y cómo arreglarlo.

- `parts` (lista de texto): Vacío = todas las visibles
- `material` (texto): Uno de pla, petg, abs, nylon, tpu. Vacío = el de cada pieza, o PLA
- `nozzle` (número; de 0.1 a 1.2; por defecto `0.4`): Boquilla en mm
- `layer_height` (número; de 0.04 a 0.8; por defecto `0.2`): Altura de capa en mm
- `overhang_angle` (número; de 10 a 80; por defecto `45`): Grados desde la vertical
- `bed` (3 × número; por defecto `[256, 256, 256]`): Volumen de impresión en mm

`print_check({})`  
`print_check({"parts": ["p_1a2b3c4d"], "material": "abs"})`  

### print_install_slicer
*Descargar OrcaSlicer* · acción sobre archivos o el historial; cálculo largo (trabajo); **pide permiso antes**: Descarga OrcaSlicer 2.5.4 (192 MB) desde su GitHub oficial.

Descarga la versión portátil fijada, comprueba su sha256 y la guarda en la carpeta de Agent3D. No instala nada en Windows.



### print_layout
*Repartir en la cama* · consulta

Coloca las piezas en filas sobre la cama, centrada en el origen. Es una vista previa: al laminar, OrcaSlicer reparte a su manera.

- `parts` (lista de texto): Vacío = todas las visibles
- `bed` (3 × número; por defecto `[256, 256, 256]`): Volumen de impresión en mm


### print_orient
*Orientar para imprimir* · modifica el proyecto; se deshace con project_undo

Elige cómo se apoya cada pieza en la cama. Sin `face` ni `quat` busca la mejor: menos soporte, más apoyo y menos altura. No mueve la pieza en el ensamble. Las capas son más débiles entre sí: si la pieza sufre tracción vertical, elige tú.

- `parts`* (lista de texto)
- `face` (texto): Cara que va sobre la cama; exige una sola pieza
- `quat` (4 × número): Orientación exacta [x, y, z, w]
- `overhang_angle` (número; de 10 a 80; por defecto `45`): Grados desde la vertical a partir de los que hace falta soporte

`print_orient({"parts": ["p_1a2b3c4d"]})`  
`print_orient({"parts": ["p_1a2b3c4d"], "face": "f_9c8b7a6d"})`  

### print_profiles
*Perfiles de impresión* · consulta

Lista impresoras o, para una impresora, sus calidades (process) y filamentos compatibles.

- `search` (texto; por defecto `""`): Filtra impresoras por marca o modelo, por ejemplo «bambu a1 0.4»
- `printer` (texto): Nombre exacto: devuelve sus calidades y filamentos

`print_profiles({"search": "ender 3"})`  
`print_profiles({"printer": "Bambu Lab A1 0.4 nozzle"})`  

### print_slice
*Laminar* · consulta; cálculo largo (trabajo)

Lamina con OrcaSlicer. Devuelve tiempo, gramos y el archivo listo para la impresora, con el detalle de cada placa (`plates`): si las piezas no caben juntas, OrcaSlicer usa varias. El tiempo y el material son la estimación del laminador. No envía nada a la impresora.

- `printer`* (texto): Nombre exacto de print.profiles
- `process` (texto): Calidad; vacío = la predeterminada de la impresora
- `filament` (texto): Filamento; vacío = el predeterminado de la impresora
- `parts` (lista de texto): Vacío = todas las visibles
- `supports` (sí/no): Vacío = lo que diga el perfil
- `infill` (entero; de 0 a 100): Relleno en %
- `layer_height` (número; de 0.04 a 0.8): mm
- `walls` (entero; de 1 a 20)
- `brim` (sí/no)

`print_slice({"printer": "Bambu Lab A1 0.4 nozzle", "supports": true, "infill": 20})`  

### print_slicer
*Estado del laminador* · consulta

Dice si OrcaSlicer está disponible y, si no, qué se descargaría.


## Trabajos en segundo plano

### jobs_cancel
*Cancelar trabajo* · acción sobre archivos o el historial

Pide a un trabajo que se detenga.

- `job`* (texto): Id del trabajo, por ejemplo job_1a2b3c4d5e


### jobs_get
*Consultar trabajo* · consulta

Estado, progreso y resultado de un trabajo en segundo plano.

- `job`* (texto): Id del trabajo, por ejemplo job_1a2b3c4d5e


### jobs_list
*Listar trabajos* · consulta

Trabajos recientes y su estado, sin resultados.


### jobs_wait
*Esperar trabajo* · consulta

Espera a que termine un trabajo, hasta `timeout` segundos. Si sigue en curso devuelve su progreso.

- `job`* (texto): Id del trabajo, por ejemplo job_1a2b3c4d5e
- `timeout` (número; de 0 a 120; por defecto `30`): Segundos máximos de espera

`jobs_wait({"job": "job_1a2b3c4d5e", "timeout": 60})`
