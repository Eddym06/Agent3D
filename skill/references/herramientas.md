# Herramientas

Generado con `agent3d skill`; no lo edites a mano. 93 herramientas.

Los parámetros marcados con * son obligatorios. Unidades: mm, grados, kg, N, N·m, MPa y s, salvo que se indique otra.

## Proyecto e historial

### project_checkpoint
*Guardar punto de control* · acción sobre archivos o el historial

Recuerda el estado actual con un nombre para poder volver a él. Dura mientras el proyecto siga abierto; para conservarlo usa versions.save.

- `name`* (texto): Nombre corto, por ejemplo «antes de engrosar la base»


### project_get_state
*Leer el proyecto* · consulta

Lee el proyecto abierto: piezas, juntas, pasos, materiales y vista. Empieza por aquí.

- `include` (lista de texto; por defecto `["parts", "joints", "steps"]`): Secciones: parts, groups, joints, steps, materials, geometries, annotations, cables, session, ext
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

### parts_check_collisions
*Buscar choques* · consulta; cálculo largo (trabajo)

Busca piezas que se meten unas en otras en su posición actual. Sin `parts` revisa todas las visibles entre sí. Cada par de `pairs`, del más grave al más leve, trae `kind`: overlap = choque: comparten `volume` (mm³) y se meten `depth` (mm), más que `tolerance`. `depth` es lo que habría que separarlas en línea recta; si una encaja dentro de otra, como un eje en su anillo, el grosor del solape. contact = se tocan o casi: separación `gap` (mm) o solape dentro de la tolerancia. Es lo normal entre piezas apoyadas. touching_surface = se cruzan, pero una no es un sólido cerrado y no se puede medir cuánto. `joined` indica que las une una junta; un solape ahí suele ser un ajuste o una rosca simplificada. `point` es dónde mirar (mm, mundo). Se calcula sobre mallas: `accuracy` es el error posible en mm. Es una comprobación geométrica aproximada, no una certificación. Devuelve un trabajo: espera a que termine para leer el resultado.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `against` (lista de texto): Contra qué piezas comprobar `parts`; vacío = contra todas las demás
- `tolerance` (número; de 0 a 10; por defecto `0.05`): mm. Hasta esta separación o profundidad es contacto; más hondo es choque
- `include_hidden` (sí/no; por defecto `false`): Incluir las piezas ocultas
- `contacts` (sí/no; por defecto `true`): Devolver también los pares que solo se tocan

`parts_check_collisions({})`  
`parts_check_collisions({"parts": ["p_1a2b3c4d"], "tolerance": 0.02})`  
`parts_check_collisions({"parts": ["p_1a2b3c4d"], "against": ["p_5e6f7a8b"], "contacts": false})`  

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

### parts_move
*Mover piezas* · modifica el proyecto; se deshace con project_undo

Mueve y gira piezas como un bloque rígido: primero gira alrededor de `pivot` y después desplaza. Todo es un solo paso de deshacer. No comprueba choques (usa parts.check_collisions) ni respeta juntas: para mover un mecanismo usa joints.set_value. `separated_joints` lista las juntas cuyas dos piezas ya no se movieron juntas. La posición de montaje no cambia: parts.reset_pose vuelve a ella y parts.set_home la sustituye por la actual. Para apoyar una cara en otra o meter un eje en un agujero usa parts.snap, que calcula la posición exacta.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `translate` (3 × número; por defecto `[0.0, 0.0, 0.0]`): Desplazamiento en mm, en los ejes de `space`
- `rotate_axis` (3 × número): Eje de giro, en los ejes de `space`; se normaliza
- `rotate_deg` (número; por defecto `0.0`): Giro en grados alrededor de `rotate_axis`, regla de la mano derecha
- `pivot` (3 × número): Punto del mundo por el que pasa el eje (mm); por defecto, el centro de la caja de lo movido
- `space` (`world` / `local`; por defecto `"world"`): world = ejes X, Y, Z del mundo; local = ejes propios de la primera pieza
- `poses` (objeto): Alternativa a todo lo anterior: pose absoluta final de cada pieza, {id: {position, quat}}

`parts_move({"parts": ["p_1a2b3c4d"], "translate": [0, 0, 12.5]})`  
`parts_move({"parts": ["p_1a2b3c4d", "p_5e6f7a8b"], "rotate_axis": [0, 0, 1], "rotate_deg": 90, "pivot": [0, 0, 0]})`  
`parts_move({"poses": {"p_1a2b3c4d": {"position": [10, 0, 0], "quat": [0, 0, 0, 1]}}})`  

### parts_rename
*Renombrar pieza* · modifica el proyecto; se deshace con project_undo

Cambia el nombre de una pieza. Si ya lo tiene otra, se numera para que siga siendo único.

- `part`* (texto)
- `name`* (texto)


### parts_reset_pose
*Volver al montaje* · modifica el proyecto; se deshace con project_undo

Devuelve piezas a su posición de montaje; sin argumentos, todo el ensamble. El visor lo anima. Es la posición con la que se importaron, salvo que parts.set_home la cambiara. No afecta a la vista explosionada: para armar o desarmar en pantalla usa view.set con explode = 0 o 1.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen

`parts_reset_pose({})`  
`parts_reset_pose({"parts": ["p_1a2b3c4d"]})`  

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


### parts_set_home
*Fijar como montaje* · modifica el proyecto; se deshace con project_undo

Toma la posición actual como posición de montaje; sin argumentos, la de todas las piezas. De ella parten la explosión, los pasos y las juntas. Las juntas entre piezas que se movieron juntas las acompañan; si una junta uniría dos piezas ya separadas se rechaza y no cambia nada.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen

`parts_set_home({"parts": ["p_1a2b3c4d"]})`  
`parts_set_home({})`  

### parts_set_locked
*Bloquear piezas* · modifica el proyecto; se deshace con project_undo

Bloquea piezas para que parts.move y parts.snap no puedan moverlas por accidente, o las desbloquea.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `locked` (sí/no; por defecto `true`)

`parts_set_locked({"parts": ["p_1a2b3c4d"], "locked": true})`  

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


### parts_snap
*Encajar piezas* · modifica el proyecto; se deshace con project_undo

Encaja una pieza en otra a partir de una cara de cada una. Mueve solo la primera (y `along`), lo mínimo necesario. Plana con plana: quedan en el mismo plano y enfrentadas; la pieza no se desliza de lado salvo con center=true. Cilindro con cilindro (también conos y toros): los ejes coinciden; la pieza no avanza por el eje salvo con center=true u `offset`. Los encajes se suman: para un tornillo, primero vástago con agujero y después la cara de apoyo, que conserva el eje. Los ids de cara salen de project.get_state con parts=[...] y faces=true; ahí están tipo, centro, normal, eje y radio. `diameters.difference` positivo es holgura (mm) si el destino es un agujero. Comprueba el resultado con parts.check_collisions.

- `moving`* (objeto {part, face}): Cara de la pieza que se mueve
- `target`* (objeto {part, face}): Cara de otra pieza, que se queda quieta
- `along` (lista de texto): Otras piezas que se mueven con ella, por ejemplo lo que ya lleva montado
- `flip` (sí/no; por defecto `false`): Da la vuelta: caras planas mirando al mismo lado, o eje en sentido contrario
- `center` (sí/no; por defecto `false`): Además hace coincidir los centros de las dos caras
- `offset` (número; por defecto `0.0`): Separación en mm: hacia fuera de la cara de destino, o a lo largo del eje de destino
- `angle` (número; por defecto `0.0`): Giro extra en grados alrededor de la normal o del eje de destino

`parts_snap({"moving": {"part": "p_1a2b3c4d", "face": "f_11aa22bb"}, "target": {"part": "p_5e6f7a8b", "face": "f_33cc44dd"}})`  
`parts_snap({"moving": {"part": "p_1a2b3c4d", "face": "f_11aa22bb"}, "target": {"part": "p_5e6f7a8b", "face": "f_33cc44dd"}, "center": true, "offset": 0.2})`  

### parts_snap_preview
*Previsualizar encaje* · consulta

Calcula dónde quedaría la pieza con parts.snap, sin mover nada. Mismos parámetros y resultado.

- `moving`* (objeto {part, face}): Cara de la pieza que se mueve
- `target`* (objeto {part, face}): Cara de otra pieza, que se queda quieta
- `along` (lista de texto): Otras piezas que se mueven con ella, por ejemplo lo que ya lleva montado
- `flip` (sí/no; por defecto `false`): Da la vuelta: caras planas mirando al mismo lado, o eje en sentido contrario
- `center` (sí/no; por defecto `false`): Además hace coincidir los centros de las dos caras
- `offset` (número; por defecto `0.0`): Separación en mm: hacia fuera de la cara de destino, o a lo largo del eje de destino
- `angle` (número; por defecto `0.0`): Giro extra en grados alrededor de la normal o del eje de destino

`parts_snap_preview({"moving": {"part": "p_1a2b3c4d", "face": "f_11aa22bb"}, "target": {"part": "p_5e6f7a8b", "face": "f_33cc44dd"}})`  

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


## Juntas

### joints_create
*Crear junta* · modifica el proyecto; se deshace con project_undo

Crea una junta entre dos piezas, o entre una pieza y el suelo, tal como están colocadas ahora: esa posición es el cero. Origen y ejes en coordenadas del mundo (mm). Lo más fiable es indicar `face` con el agujero o eje real. Para que un ensamble no caiga al simular, une una pieza al suelo con una junta fixed sin `parent`.

- `type`* (`fixed` / `revolute` / `slider` / `cylindrical` / `ball` / `planar` / `pin_slot`): fixed une sin movimiento; revolute gira; slider avanza; cylindrical gira y avanza; ball gira en todas direcciones; planar se desliza sobre un plano; pin_slot gira y corre por una ranura
- `child`* (texto): Pieza que se mueve
- `parent` (texto): Pieza base; null = suelo
- `origin` (3 × número): Punto de la junta en el mundo, mm, con las piezas donde están ahora. Si falta se toma de `face`
- `axis` (3 × número): Eje de giro o avance en el mundo; en planar, la normal. Si falta se toma de `face` o es Z
- `axis2` (3 × número): pin_slot: dirección de la ranura. planar: primera dirección de avance
- `face` (objeto {part, face}): Cara de la que tomar origen y eje: agujero, cilindro o plano
- `name` (texto)
- `limits` (objeto {lower, upper}): Del primer grado de libertad: grados en giros, mm en avances; 0 es la posición actual
- `limits2` (objeto {lower, upper}): Del segundo: mm en cylindrical, pin_slot y planar
- `damping` (número; mín. 0; por defecto `0.0`): N·m·s/rad en giros, N·s/m en avances
- `friction` (número; mín. 0; por defecto `0.0`): N·m en giros, N en avances
- `motor` (objeto {kind, target, max_force, stiffness, damping, enabled})

`joints_create({"type": "revolute", "parent": "p_base", "child": "p_puerta", "face": {"part": "p_base", "face": "f_1a2b3c4d"}})`  
`joints_create({"type": "slider", "parent": "p_guia", "child": "p_carro", "origin": [0, 0, 24], "axis": [1, 0, 0], "limits": {"lower": 0, "upper": 80}})`  

### joints_delete
*Borrar juntas* · modifica el proyecto; se deshace con project_undo

Borra juntas. Las piezas se quedan donde están y quedan sueltas entre sí.

- `joints`* (lista de texto)

`joints_delete({"joints": ["j_1a2b3c4d"]})`  

### joints_import
*Importar juntas* · modifica el proyecto; se deshace con project_undo

Añade al ensamble abierto las juntas de un URDF (metros y radianes; se convierten) o de un JSON de juntas (mm y grados). Las piezas se buscan por su nombre, sin distinguir mayúsculas, acentos ni guiones; las que no aparezcan se devuelven en `skipped` para que repitas la llamada con `map`. Las posiciones se toman con el ensamble en su posición de montaje. No importa geometría, masas ni sensores. Revisa después el resultado con joints.list.

- `path`* (texto): Archivo .urdf, .xml o .json ya subido, o dentro de una carpeta permitida
- `map` (objeto): Qué pieza (id) es cada nombre del archivo; null = suelo. Solo hace falta para los que no coinciden
- `base` (objeto {position, quat}): URDF: dónde está el marco raíz del robot en el mundo. Por defecto, el origen
- `replace` (sí/no; por defecto `false`): Borra antes las juntas que ya hubiera

`joints_import({"path": "brazo.urdf"})`  
`joints_import({"path": "juntas.json", "replace": true})`  
`joints_import({"path": "brazo.urdf", "map": {"link_2_v1": "p_1a2b3c4d", "base_link": null}})`  

### joints_list
*Listar juntas* · consulta

Juntas con sus valores actuales (grados o mm, según `units`), si alguna pieza está separada de su junta (`detached`), si forma parte de un lazo cerrado y qué piezas no están unidas a nada.


### joints_reset
*Volver a la posición de montaje* · modifica el proyecto; se deshace con project_undo

Devuelve a cero todas las juntas: cada pieza unida por juntas vuelve a su posición de montaje.


### joints_set_value
*Mover junta* · modifica el proyecto; se deshace con project_undo

Coloca una junta en un valor y mueve con ella todas las piezas que dependen, también en mecanismos de lazo cerrado. Respeta los límites. No simula fuerzas ni choques: para eso usa motion.simulate.

- `joint`* (texto)
- `value`* (número): Grados en giros, mm en avances; 0 es la posición de montaje
- `others` (lista de número): Demás grados de libertad: avance en mm (cylindrical, pin_slot); segundo avance y giro (planar); si faltan, no cambian

`joints_set_value({"joint": "j_jaw", "value": -20})`  

### joints_suggest
*Proponer ejes* · consulta

Busca dónde podría ir una junta entre dos piezas mirando su geometría: cilindros con el mismo eje (un perno en su agujero) y caras planas apoyadas. Devuelve hasta 8 opciones, la más probable primero, con el `origin` (mm, mundo) y el `axis` listos para joints.create. Es una propuesta geométrica: no sabe qué movimiento quieres.

- `child`* (texto): Pieza que se movería
- `parent` (texto): Pieza base; null = suelo

`joints_suggest({"child": "p_puerta", "parent": "p_marco"})`  

### joints_update
*Editar junta* · modifica el proyecto; se deshace con project_undo

Cambia los campos enviados de una junta. `limits`, `limits2`, `motor`, `axis2` y `parent` aceptan null para quitarlos.

- `joint`* (texto)
- `name` (texto)
- `type` (`fixed` / `revolute` / `slider` / `cylindrical` / `ball` / `planar` / `pin_slot`)
- `parent` (texto): Envía null para unirla al suelo
- `child` (texto)
- `origin` (3 × número): mm, en el mundo con las piezas en su posición de montaje
- `axis` (3 × número)
- `axis2` (3 × número)
- `face` (objeto {part, face}): Toma origen y eje de esta cara, tal como está ahora la pieza
- `limits` (objeto {lower, upper}): Envía null para quitarlos
- `limits2` (objeto {lower, upper})
- `damping` (número; mín. 0)
- `friction` (número; mín. 0)
- `motor` (objeto {kind, target, max_force, stiffness, damping, enabled}): Envía null para quitarlo

`joints_update({"joint": "j_1a2b3c4d", "limits": {"lower": -90, "upper": 90}})`  
`joints_update({"joint": "j_1a2b3c4d", "motor": {"kind": "velocity", "target": 360, "max_force": 2}})`  

## Simular movimiento

### motion_apply
*Dejar las piezas como en la simulación* · modifica el proyecto; se deshace con project_undo

Coloca las piezas como estaban en un instante de la simulación. Se puede deshacer.

- `run` (texto): Id de la simulación; si falta, la última
- `time` (número): s; si falta, el final


### motion_delete_run
*Borrar simulación* · acción sobre archivos o el historial

Quita del proyecto una simulación guardada. Se puede volver a calcular.

- `run`* (texto)


### motion_get_poses
*Poses en un instante* · consulta

Dónde está cada pieza en un instante de la simulación: posición en mm y cuaternión [x, y, z, w].

- `run` (texto): Id de la simulación; si falta, la última
- `time`* (número): s
- `parts` (lista de texto): Limitar a estas piezas


### motion_get_result
*Leer simulación* · consulta

Resumen de una simulación: el mismo que devolvió motion.simulate, y los datos disponibles para motion.get_series.

- `run` (texto): Id de la simulación; si falta, la última


### motion_get_series
*Consultar una serie* · consulta

Evolución de un dato de la simulación, reducida a pocos puntos [t, valor] sin perder los picos.

- `run` (texto): Id de la simulación; si falta, la última
- `joint` (texto): Id de la junta; null para la energía total
- `channel` (texto; por defecto `"value"`): value, velocity, force, torque, motor, value2, velocity2 o energy
- `points` (entero; de 5 a 400; por defecto `40`): Puntos como máximo; se conservan los picos
- `start` (número; mín. 0; por defecto `0`): s
- `end` (número): s

`motion_get_series({"joint": "j_jaw", "channel": "force", "points": 30})`  

### motion_list_runs
*Listar simulaciones* · consulta

Simulaciones guardadas en el proyecto, la más reciente primero. `stale` indica que el diseño cambió después.


### motion_playback
*Reproducir simulación* · cambia la vista; no entra en el historial

Enseña una simulación al usuario en el visor: reproducir, pausar o ir a un instante. Cambia al banco Mover.

- `run` (texto): Id de la simulación; si falta, la última
- `action` (`play` / `pause` / `seek`; por defecto `"play"`)
- `time` (número; mín. 0): s; con play, desde dónde empieza
- `speed` (número; de 0 a 8; por defecto `1.0`): 1 = tiempo real, 0.25 = cámara lenta

`motion_playback({"action": "play", "speed": 0.5})`  
`motion_playback({"action": "seek", "time": 1.2})`  

### motion_simulate
*Simular movimiento* · acción sobre archivos o el historial; cálculo largo (trabajo)

Simula el ensamble con física real desde la posición actual: gravedad, masas, choques, fricción, límites y motores. Las piezas sin junta caen libres y lo que no esté unido al suelo puede moverse; usa `anchors` para sujetar la base. Devuelve un resumen: valores finales, picos de fuerza (N) y par (N·m) por junta, contactos y avisos. El documento no cambia: para dejar las piezas donde acabaron usa motion.apply. Para ver cómo evoluciona un dato, motion.get_series. Es una estimación con cuerpos rígidos: orienta el diseño, no lo certifica.

- `duration` (número; de 0 a 120; por defecto `3.0`): s de tiempo simulado
- `gravity` (3 × número; por defecto `[0.0, 0.0, -9.81]`): m/s² en el mundo; Z apunta hacia arriba
- `floor` (sí/no; por defecto `true`): Suelo horizontal con fricción
- `floor_z` (número): Altura del suelo, mm. Si falta: 0, o la pieza más baja si está por debajo
- `anchors` (lista de texto): Piezas clavadas en el sitio durante esta simulación, sin crear juntas
- `motors` (sí/no; por defecto `true`): Usar los motores activados de las juntas
- `targets` (lista de objeto {joint, kind, value, points, max_force}): Objetivos para esta simulación; mandan sobre los motores de las juntas
- `ramp` (número; de 0 a 10; por defecto `0.4`): s que tarda un objetivo constante en alcanzarse
- `loads` (lista de objeto {part, force, torque, start, end}): Fuerzas externas sobre piezas
- `initial` (lista de objeto {joint, velocity}): Velocidades iniciales; las posiciones iniciales son las actuales
- `stop_when` (lista de objeto {joint, channel, above, below}): Termina antes si se cumple cualquiera
- `draft` (sí/no; por defecto `false`): Borrador: formas de choque simplificadas y paso doble. Más rápido y menos exacto
- `fps` (entero; de 10 a 240; por defecto `60`): Fotogramas guardados por segundo
- `timestep_ms` (número; de 0.05 a 5): Paso de cálculo; por defecto 0,5 ms; 1 en borrador
- `title` (texto)

`motion_simulate({"duration": 2})`  
`motion_simulate({"duration": 3, "anchors": ["p_base"], "targets": [{"joint": "j_jaw", "kind": "position", "points": [{"t": 0, "value": 0}, {"t": 2, "value": -30}]}]})`  

## Pasos de armado

### steps_bom
*Lista de materiales* · acción sobre archivos o el historial

Lista de materiales en orden de montaje: las piezas con la misma forma y material van en una sola fila, con cantidad, material, medidas de su caja (mm) y masa (g). `assumed` marca las masas estimadas porque falta el material o el sólido no es cerrado. Con `csv` devuelve también `url` para descargar el archivo.

- `csv` (sí/no; por defecto `false`): Guarda además un archivo CSV en la carpeta de exportes
- `separator` (`;` / `,`; por defecto `";"`): ; con coma decimal, como Excel en español; , con punto decimal
- `parts` (lista de texto): Limitar a estas piezas

`steps_bom({})`  
`steps_bom({"csv": true})`  

### steps_create
*Crear paso* · modifica el proyecto; se deshace con project_undo

Añade un paso de armado: qué piezas se colocan, por dónde entran y con qué herramienta. No comprueba choques: ejecuta steps.verify después. Para generar todos los pasos de una vez usa steps.propose.

- `title`* (texto): Qué se hace, en imperativo: «Atornilla la tapa»
- `parts`* (lista de texto): Piezas que se colocan. Las iguales pueden ir juntas
- `description` (texto; por defecto `""`)
- `action` (`place` / `insert` / `screw` / `snap` / `press` / `glue` / `other`; por defecto `"place"`): screw, press y snap colocan sus piezas de una en una; las demás, a la vez
- `path` (lista de objeto {position, quat}): Recorrido de entrada: desplazamientos respecto a la posición montada, del punto de partida al final. Posición en mm en los ejes del mundo y giro [x,y,z,w] alrededor del centro de la pieza. [{'position':[0,0,80]}] la baja 80 mm. Vacío = aparece en su sitio
- `turns` (número; de 0 a 200; por defecto `0.0`): Vueltas alrededor de `axis` al final del recorrido, como una rosca a derechas
- `axis` (3 × número): Dirección del tornillo en el mundo; el sentido se deduce del recorrido
- `tool` (texto): Herramienta, con su medida
- `gesture` (`none` / `pinch` / `grip` / `twist` / `uncap` / `press`; por defecto `"none"`): Gesto de las manos animadas
- `duration` (número; de 0 a 60; por defecto `1.2`): s que dura la animación de cada pieza
- `index` (entero; mín. 0): Posición en la lista, desde 0; si falta, al final

`steps_create({"title": "Coloca la tapa", "parts": ["p_1a2b3c4d"], "path": [{"position": [0, 0, 60]}], "gesture": "grip"})`  
`steps_create({"title": "Atornilla la tapa", "parts": ["p_5e6f7a8b", "p_9c0d1e2f"], "action": "screw", "path": [{"position": [0, 0, 40]}], "turns": 8, "axis": [0, 0, 1], "tool": "Llave Allen de 4 mm", "gesture": "twist"})`  

### steps_delete
*Borrar pasos* · modifica el proyecto; se deshace con project_undo

Borra pasos. Las piezas no se tocan.

- `steps`* (lista de texto)

`steps_delete({"steps": ["s_1a2b3c4d"]})`  

### steps_list
*Listar pasos* · consulta

Pasos en orden, con el estado de su última comprobación: ok, collides, stale (el diseño, el paso o lo colocado antes cambió desde entonces; `why` dice qué) o unverified. También las piezas que ningún paso coloca.


### steps_propose
*Proponer pasos* · acción sobre archivos o el historial; cálculo largo (trabajo)

Genera el orden de armado y la entrada de cada pieza a partir de la geometría: desmonta el conjunto pieza a pieza buscando salidas rectas sin choques, y lo invierte. Agrupa tornillos iguales que entran a la vez en la misma zona. Reconoce los tornillos por su nombre. Límites: solo prueba salidas en línea recta (ejes del mundo y de sus cilindros) y no piensa en estabilidad, piezas flexibles ni acceso de la herramienta; revisa los títulos y el orden. Las piezas que no encuentran salida van en `stuck`, sin trayectoria.

- `parts` (lista de texto): Limitar a estas piezas; si falta, todas las visibles
- `tolerance_mm` (número; de 0 a 5; por defecto `0.3`): Solape medio admitido como ajuste
- `step_mm` (número; de 0.2 a 20; por defecto `2.0`): Avance entre comprobaciones
- `apply` (sí/no; por defecto `true`): Sustituye los pasos actuales (se puede deshacer); false = solo devuelve la propuesta

`steps_propose({})`  
`steps_propose({"apply": false})`  

### steps_reorder
*Reordenar pasos* · modifica el proyecto; se deshace con project_undo

Mueve un paso a otra posición de la lista. El orden importa: cada pieza se comprueba contra las colocadas antes.

- `step`* (texto)
- `index`* (entero; mín. 0): Posición nueva, desde 0

`steps_reorder({"step": "s_1a2b3c4d", "index": 0})`  

### steps_show
*Enseñar un paso* · cambia la vista; no entra en el historial

Lleva al usuario al banco Armar y le enseña un paso animado, o todos seguidos desde el primero.

- `step` (texto): Paso; si falta, el primero
- `play` (sí/no; por defecto `true`): Reproduce desde ese paso; false = lo enseña terminado y quieto

`steps_show({"step": "s_1a2b3c4d"})`  
`steps_show({})`  

### steps_update
*Editar paso* · modifica el proyecto; se deshace con project_undo

Cambia solo los campos enviados de un paso.

- `step`* (texto)
- `title` (texto)
- `parts` (lista de texto)
- `description` (texto)
- `action` (`place` / `insert` / `screw` / `snap` / `press` / `glue` / `other`)
- `path` (lista de objeto {position, quat}): Recorrido de entrada: desplazamientos respecto a la posición montada, del punto de partida al final. Posición en mm en los ejes del mundo y giro [x,y,z,w] alrededor del centro de la pieza. [{'position':[0,0,80]}] la baja 80 mm. Vacío = aparece en su sitio
- `turns` (número; de 0 a 200): Vueltas alrededor de `axis` al final del recorrido, como una rosca a derechas
- `axis` (3 × número): Envía null para quitarlo
- `tool` (texto): Envía null para quitarla
- `gesture` (`none` / `pinch` / `grip` / `twist` / `uncap` / `press`)
- `duration` (número; de 0 a 60): s

`steps_update({"step": "s_1a2b3c4d", "path": [{"position": [0, 0, 120]}, {"position": [0, 0, 40]}]})`  
`steps_update({"step": "s_1a2b3c4d", "tool": null})`  

### steps_verify
*Comprobar pasos* · acción sobre archivos o el historial; cálculo largo (trabajo)

Recorre la trayectoria de cada paso contra las piezas colocadas antes y dice cuáles chocan, dónde (`at`, mm en el mundo), cuánto (`depth_mm`, `volume_mm3`) y a qué distancia del final. El solape que las piezas ya tienen montadas (roscas sin dibujar, ajustes a presión) se descuenta y se lista en `assembled_overlaps`. Límites: mira posiciones cada `step_mm`, usa mallas con error de décimas y no comprueba si caben la mano o la herramienta. No modifica los pasos.

- `steps` (lista de texto): Pasos que comprobar; si falta, todos
- `tolerance_mm` (número; de 0 a 5; por defecto `0.3`): Solape medio que se admite como ajuste u holgura de la malla
- `step_mm` (número; de 0.2 a 20; por defecto `1.5`): Avance entre comprobaciones; lo más fino que eso puede escaparse

`steps_verify({})`  
`steps_verify({"steps": ["s_1a2b3c4d"], "step_mm": 0.5})`  

## Revisión de riesgos

### safety_get_report
*Leer la revisión de riesgos* · consulta

Última revisión de safety.review, guardada con el proyecto, y el contexto de uso declarado. `stale` = el diseño o el contexto cambiaron después. `report` es null si nunca se ha revisado.


### safety_note
*Anotar un riesgo* · modifica el proyecto; se deshace con project_undo

Anota qué se hizo con un riesgo y lo pasa a atendidos. Atendido no es seguro: el riesgo sigue en el informe con la nota. La IA solo debe usarlo con lo que el usuario haya dicho o hecho, nunca para vaciar la lista.

- `risk`* (texto): Id del riesgo
- `note` (texto; por defecto `""`): Qué se hizo o se decidió, por ejemplo «Probado con 300 N sin deformarse»
- `handled` (sí/no; por defecto `true`): false lo vuelve a poner pendiente

`safety_note({"risk": "r_1a2b3c4d5e", "note": "Se añadió una tapa sobre la bisagra"})`  

### safety_review
*Revisar riesgos* · acción sobre archivos o el historial; cálculo largo (trabajo)

Busca riesgos para las personas en el diseño: piezas que un niño puede tragar, dedos atrapados al mover una junta, vuelcos, filos, piezas impresas que cargan, calor, alimentos, falta de cálculos. Cada uno trae `why`, en qué se basa (`basis`), qué falta por saber (`unknown`), qué prueba física haría falta (`test`) y qué hacer (`action`). `questions` es lo que conviene preguntar al usuario y guardar con safety.set_context; `not_checked`, lo que no se pudo mirar. Nunca digas que el diseño es seguro, tampoco si la lista sale vacía: di qué se miró y qué falta.


### safety_set_context
*Contar cómo se usará* · modifica el proyecto; se deshace con project_undo

Guarda cómo se usará el objeto: es lo que decide qué riesgos importan. Solo cambia lo que envíes; null vuelve a «no se sabe». Pregúntaselo al usuario y escribe lo que él diga: no lo supongas. Devuelve lo que sabes y lo que falta preguntar.

- `use` (texto): Para qué es y quién lo usa, en una frase
- `carries_load` (sí/no): ¿Aguanta peso o fuerza?
- `load_n` (número; de 0 a 10000000.0): Carga prevista, N
- `holds_people` (sí/no): ¿Sostiene a una persona, o alguien queda debajo?
- `children` (sí/no): ¿Lo usan niños o está a su alcance?
- `min_age` (número; de 0 a 99): Edad mínima prevista, años
- `fixed` (sí/no): ¿Va atornillado o fijado a algo?
- `food` (sí/no): ¿Toca alimentos?
- `outdoors` (sí/no): ¿Está a la intemperie?
- `max_temp` (número; de -60 a 2000): Temperatura máxima, °C

`safety_set_context({"use": "Soporte de pared para una bici", "carries_load": true, "load_n": 150, "children": false})`  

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


## Versiones

### versions_compare
*Comparar versiones* · consulta

Diferencias de `base` a `against`: piezas añadidas, quitadas y cambiadas (forma, posición, material…), juntas, pasos y masa total. Las piezas se emparejan por id. Si se reimportó un STEP como proyecto nuevo, los ids cambian y todo saldrá como añadido y quitado. `mass_kg` es [base, against] y no cuenta las piezas sin material (`parts_without_mass`). Para verlo en 3D usa versions.show.

- `base`* (texto): Versión de partida
- `against` (texto; por defecto `"actual"`): Versión con la que se compara; «actual» = el proyecto como está ahora

`versions_compare({"base": "v_1a2b3c4d"})`  
`versions_compare({"base": "v_1a2b3c4d", "against": "v_5e6f7a8b"})`  

### versions_delete
*Borrar versión* · acción sobre archivos o el historial; **pide permiso antes**: Borrar una versión no se puede deshacer. ¿La borro?

Borra una versión para siempre. No afecta al proyecto actual.

- `version`* (texto): Id de versión, por ejemplo v_1a2b3c4d


### versions_edit
*Editar versión* · acción sobre archivos o el historial

Cambia el nombre o la nota de una versión. Ponerle nombre a una automática hace que se conserve.

- `version`* (texto): Id de versión, por ejemplo v_1a2b3c4d
- `name` (texto)
- `note` (texto)


### versions_list
*Listar versiones* · consulta

Versiones guardadas, la más reciente primero. `auto` = creada sola al guardar el proyecto; de esas se conservan las 20 últimas.


### versions_restore
*Restaurar versión* · modifica el proyecto; se deshace con project_undo

Devuelve el proyecto al contenido de una versión. Es un cambio más: project.undo lo revierte y el resto de versiones se conservan.

- `version`* (texto): Id de versión, por ejemplo v_1a2b3c4d

`versions_restore({"version": "v_1a2b3c4d"})`  

### versions_save
*Guardar versión* · acción sobre archivos o el historial

Guarda una copia con nombre del proyecto entero. No se pierde al deshacer ni al cerrar, siempre que después se guarde el proyecto con project.save. Úsala antes de un cambio importante y al alcanzar un resultado que merezca la pena. Para una prueba rápida basta project.checkpoint.

- `name`* (texto): Qué tiene de particular, por ejemplo «Base de 14 mm»
- `note` (texto; por defecto `""`): Por qué se guarda o qué se probó

`versions_save({"name": "Base de 14 mm", "note": "Antes de aligerar"})`  

### versions_show
*Comparar en 3D* · cambia la vista; no entra en el historial

Superpone una versión al proyecto actual en el visor. Las piezas iguales se atenúan; lo quitado, lo añadido y lo cambiado se distingue por color. Rojo: solo estaba en la versión. Verde: es nuevo. Ámbar: dónde o cómo era lo que cambió. Cambia al banco Ensamblar. Mira el resultado con agent.look y ciérralo con version = null al terminar.

- `version`* (texto): Versión que se superpone a la actual; null cierra la comparación
- `blend` (número; de 0 a 1; por defecto `0.5`): 0 = solo la versión, 1 = solo lo actual, 0.5 = ambas

`versions_show({"version": "v_1a2b3c4d"})`  
`versions_show({"version": null})`  

## Paneles

### panels_create
*Crear panel* · modifica el proyecto; se deshace con project_undo

Crea un panel a medida para el usuario: deslizadores, números, interruptores, listas y botones que ejecutan un comando existente, y cifras que salen de una consulta. Úsalo cuando vaya a repetir el mismo ajuste muchas veces. Los controles solo admiten comandos edit o session que no pidan permiso; las cifras, comandos query. En `source` pon de dónde sale el valor actual de cada control. Se comprueba entero al crearlo y `readings` te devuelve las cifras ya leídas: si alguna trae `error`, corrígela con panels.update. No admite código, HTML ni direcciones. Se guarda con el proyecto y se puede deshacer.

- `title`* (texto)
- `note` (texto; por defecto `""`): Para qué sirve, en una frase
- `items`* (lista de objeto {kind, label, text, unit, digits, command, params, slot, min, max, step, options, source})

`panels_create({"title": "Mordaza", "note": "Abre y cierra para ver cuánto cabe.", "items": [{"kind": "slider", "label": "Apertura", "unit": "mm", "min": -30, "max": 30, "step": 0.5, "command": "joints.set_value", "params": {"joint": "j_jaw"}, "slot": "value", "source": {"command": "joints.list", "path": "joints.id=j_jaw.value"}}, {"kind": "button", "label": "Volver al montaje", "command": "joints.reset"}]})`  

### panels_delete
*Quitar panel* · modifica el proyecto; se deshace con project_undo

Quita un panel. Lo que se cambió con él se queda como está. Se puede deshacer.

- `panel`* (texto): Id del panel, por ejemplo panel_1a2b3c4d


### panels_list
*Listar paneles* · consulta

Paneles del proyecto con sus elementos. El número de elemento que piden panels.set y panels.read es su posición, desde 0.


### panels_read
*Leer panel* · consulta

Valores actuales de un panel: cada cifra y la posición de cada control que declare `source`.

- `panel`* (texto): Id del panel, por ejemplo panel_1a2b3c4d

`panels_read({"panel": "panel_1a2b3c4d"})`  

### panels_set
*Usar un control* · acción sobre archivos o el historial

Mueve un control de un panel o pulsa un botón: ejecuta su comando con ese valor. Es lo mismo que hace la persona con el ratón. El cambio queda en el historial con el nombre del comando y se puede deshacer.

- `panel`* (texto): Id del panel, por ejemplo panel_1a2b3c4d
- `item`* (entero; mín. 0): Posición del control en el panel, desde 0
- `value` (número o sí/no o texto): Valor nuevo; no hace falta en un botón

`panels_set({"panel": "panel_1a2b3c4d", "item": 0, "value": 12.5})`  

### panels_update
*Editar panel* · modifica el proyecto; se deshace con project_undo

Cambia el título, la nota o los elementos de un panel. Solo toca lo que envíes.

- `panel`* (texto): Id del panel, por ejemplo panel_1a2b3c4d
- `title` (texto)
- `note` (texto)
- `items` (lista de objeto {kind, label, text, unit, digits, command, params, slot, min, max, step, options, source}): Sustituye todos los elementos

`panels_update({"panel": "panel_1a2b3c4d", "title": "Apertura de la mordaza"})`  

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
