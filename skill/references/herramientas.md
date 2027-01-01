# Herramientas

Generado con `agent3d skill`; no lo edites a mano. 55 herramientas para 297 acciones.

Los parámetros marcados con * son obligatorios. Unidades: mm, grados, kg, N, N·m, MPa y s, salvo que se indique otra.

## Proyecto e historial

### project_history(do="checkpoint")
*Guardar punto de control* · acción sobre archivos o el historial

Recuerda el estado actual con un nombre para poder volver a él. Dura mientras el proyecto siga abierto; para conservarlo usa versions(do="save").

- `name`* (texto): Nombre corto, por ejemplo «antes de engrosar la base»


### project_get_state
*Leer el proyecto* · consulta

Lee el proyecto abierto: piezas, juntas, pasos, materiales y vista. Empieza por aquí.

- `include` (lista de texto; por defecto `["parts", "joints", "steps"]`): Secciones: parts, groups, joints, steps, materials, geometries, annotations, cables, session, ext
- `parts` (lista de texto): Limitar a estas piezas
- `faces` (sí/no; por defecto `false`): Incluir las caras de cada geometría; úsalo con `parts` acotado

`project_get_state({})`  
`project_get_state({"include": ["parts"], "parts": ["p_1a2b3c4d"], "faces": true})`  

### project_file(do="list_files")
*Listar archivos* · consulta

Lista los proyectos .a3d, los STEP y las mallas STL y 3MF que se pueden abrir, los más recientes primero. `kind` dice cómo: project con project_file(do="open"), step con import_file(do="step") y mesh con import_file(do="mesh").


### project_file(do="new")
*Nuevo proyecto* · acción sobre archivos o el historial

Crea un proyecto vacío y cierra el actual.

- `name` (texto; por defecto `"Sin título"`)
- `discard` (sí/no; por defecto `false`): Descartar los cambios sin guardar del proyecto abierto


### project_file(do="open")
*Abrir proyecto* · acción sobre archivos o el historial

Abre un proyecto .a3d. Devuelve un resumen de lo que contiene.

- `path`* (texto): Archivo .a3d; relativo a la carpeta de proyectos o absoluto dentro de lo permitido
- `discard` (sí/no; por defecto `false`): Descartar los cambios sin guardar del proyecto abierto

`project_file({"do": "open", "path": "prensa.a3d"})`  

### project_file(do="recover")
*Recuperar trabajo* · acción sobre archivos o el historial

Lo que quedó sin guardar cuando Agent3D se cerró de golpe. Se abre como proyecto sin archivo: `original` es el suyo y no se toca; guárdalo con project_file(do="save").

- `id` (texto): Qué copia. Vacío = solo ver las que hay
- `drop` (sí/no; por defecto `false`): Borrarla en vez de abrirla. Pregunta antes al usuario
- `discard` (sí/no; por defecto `false`): Descartar los cambios sin guardar del proyecto abierto

`project_file({"do": "recover"})`  
`project_file({"do": "recover", "id": "r_1a2b3c4d"})`  

### project_history(do="redo")
*Rehacer* · acción sobre archivos o el historial

Rehace el último cambio deshecho.


### project_file(do="rename")
*Renombrar proyecto* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia el nombre del proyecto.

- `name`* (texto)


### project_history(do="restore")
*Volver a un punto de control* · acción sobre archivos o el historial

Vuelve a un punto de control. Se puede deshacer, así que sirve para comparar dos variantes.

- `name`* (texto): Nombre corto, por ejemplo «antes de engrosar la base»


### project_file(do="save")
*Guardar proyecto* · acción sobre archivos o el historial

Guarda el proyecto en un archivo .a3d. Sin `path` usa el suyo; un ejemplo de Agent3D o un proyecto nuevo se guarda como copia en la carpeta del usuario.

- `path` (texto): Destino .a3d; si falta, usa la ruta actual o el nombre del proyecto
- `overwrite` (sí/no; por defecto `false`): Permite reemplazar otro archivo que ya existe


### project_history(do="undo")
*Deshacer* · acción sobre archivos o el historial

Deshace el último cambio del documento. Con varias IA a la vez, solo el último tuyo.

- `of` (texto): Con un equipo de IA: deshacer lo último de esa IA


## Importar

### import_file(do="mesh")
*Importar STL o 3MF* · acción sobre archivos o el historial; cálculo largo (trabajo)

Importa mallas STL o 3MF como piezas. Prefiere import_file(do="step") cuando haya STEP: una malla no tiene superficies exactas. Se unen los vértices y se giran las caras del revés; los huecos no se tapan. Las caras se deducen (planas, cilíndricas, cónicas, esféricas y curvas), así que se pueden señalar y medir con error de malla. Lee siempre `warnings`: dice qué falta y qué está mal. Después suele hacer falta parts_edit(do="material"), porque sin material no hay masa. Si el proyecto ya tiene piezas, lo nuevo queda al lado y no dentro del conjunto (`place`, `position`); lo importado a la vez conserva su posición entre sí. `offset` dice cuánto se movió respecto al archivo.

- `paths`* (lista de texto): Archivos .stl o .3mf dentro de las carpetas permitidas. Varios STL a la vez conservan su posición entre sí: así se trae un conjunto exportado pieza a pieza
- `unit` (`mm` / `cm` / `m` / `in` / `ft` / `um`): Unidad del archivo. Obligatoria en STL, que no la guarda: mira import_file(do="mesh_info") y confírmala con el usuario si hay duda. En 3MF se usa la del archivo salvo que la cambies aquí
- `mode` (`merge` / `replace`; por defecto `"merge"`): merge añade las piezas al proyecto abierto; replace abre un proyecto nuevo
- `place` (`beside` / `file`; por defecto `"beside"`): Con mode=merge y piezas ya en el proyecto: beside deja lo importado al lado del conjunto, separado en X y apoyado en Z = 0; file respeta las coordenadas del archivo, para una malla que ya viene en su sitio
- `position` (3 × número): Dónde dejarlo, en mm: X e Y del centro y Z del punto más bajo de lo importado. Manda sobre `place`
- `split` (sí/no; por defecto `false`): Separar en una pieza cada cuerpo suelto, para un conjunto exportado en un solo STL
- `discard` (sí/no; por defecto `false`): Con mode=replace, descartar los cambios sin guardar del proyecto abierto

`import_file({"do": "mesh", "paths": ["subidas/u_1a2b3c4d/soporte.stl"], "unit": "mm"})`  
`import_file({"do": "mesh", "paths": ["subidas/u_1a2b3c4d/conjunto.3mf"], "split": true})`  
`import_file({"do": "mesh", "paths": ["subidas/u_1a2b3c4d/tapa.stl"], "unit": "mm", "position": [0, 0, 40]})`  

### import_file(do="mesh_info")
*Mirar un STL o 3MF* · consulta

Mira un STL o 3MF sin importarlo: tamaño, unidades, triángulos, cuerpos y si está abierto. Úsalo antes de import_file(do="mesh"). Un STL no dice sus unidades. `size` son las medidas tal como vienen y `options` lo que serían en cada unidad, de más a menos verosímil; `suggested` es solo una propuesta por tamaño. Con `sure` = false pregunta al usuario cuánto mide de verdad la pieza.

- `paths`* (lista de texto): Archivos .stl o .3mf dentro de las carpetas permitidas. Varios STL a la vez conservan su posición entre sí: así se trae un conjunto exportado pieza a pieza

`import_file({"do": "mesh_info", "paths": ["subidas/u_1a2b3c4d/soporte.stl"]})`  

### import_file(do="step")
*Importar STEP* · acción sobre archivos o el historial; cálculo largo (trabajo)

Importa un ensamble STEP conservando jerarquía, nombres, colores, posiciones e instancias repetidas. Las unidades del archivo se convierten a mm y las coordenadas no se tocan: usa parts_place(do="drop") si quieres apoyarlo sobre el plano. Lo que el JSON pida y no exista en el STEP llega en `warnings`; léelos siempre. Una pieza con varios cuerpos se separa en una pieza por cuerpo. Con `mode: revise` el CAD manda en la forma y la posición, y el proyecto en todo lo demás. `revision` dice qué cambió: lee siempre `missing`, `suspect_joints` y `faces_lost`, porque ahí hay algo que decidir. Los resultados de resistencia y las comprobaciones de antes quedan desfasados. Se deshace de un solo paso.

- `path`* (texto): Archivo .step o .stp dentro de las carpetas permitidas
- `manifest` (texto): JSON de entrada con materiales, juntas y pasos (contracts/input.schema.json)
- `discard` (sí/no; por defecto `false`): Con mode=replace, descartar los cambios sin guardar del proyecto abierto
- `mode` (`replace` / `merge` / `revise`; por defecto `"replace"`): replace abre un proyecto nuevo; merge añade las piezas al proyecto abierto; revise actualiza las piezas del proyecto abierto con otra versión del mismo diseño, sin perder materiales, juntas, pasos ni estudios
- `up` (`x` / `y` / `z`): Eje que apunta hacia arriba en el STEP: lo pone de pie, porque aquí es z. Vacío = el del JSON, o z
- `drop_missing` (sí/no; por defecto `false`): Con mode=revise, borrar las piezas que ya no vienen en el archivo. Por defecto se quedan y se listan

`import_file({"do": "step", "path": "subidas/u_1a2b3c4d/soporte.step", "manifest": "subidas/u_1a2b3c4d/soporte.json"})`  
`import_file({"do": "step", "path": "tornillo.step", "mode": "merge"})`  
`import_file({"do": "step", "path": "subidas/u_9f8e7d6c/soporte_v2.step", "mode": "revise"})`  

## Piezas

### parts_check_collisions
*Buscar choques* · consulta; cálculo largo (trabajo)

Busca piezas que se meten unas en otras en su posición actual. Sin `parts` revisa todas las visibles entre sí. Para saber si algo abre, cierra o gira sin chocar usa `travel` = true: no pruebes posiciones una a una. Cada par de `pairs`, del más grave al más leve, trae `kind`: overlap = choque: comparten `volume` (mm³) y se meten `depth` (mm), más que `tolerance`. `depth` es lo que habría que separarlas en línea recta; si una encaja dentro de otra, como un eje en su anillo, el grosor del solape. contact = se tocan o casi (`gap`, mm): lo normal entre piezas apoyadas. touching_surface = se cruzan, pero una no es un sólido cerrado y no se puede medir cuánto. `joined` indica que las une una junta; un solape ahí suele ser un ajuste o una rosca simplificada. `point` es dónde mirar (mm, mundo). Se calcula sobre mallas: es aproximado, con `accuracy` mm de error posible, y no certifica nada. Con `travel`, `travel.clashes` dice qué choca, con qué junta y desde qué valor (`at`; `depth`, lo que se mete ahí; `also`, otras juntas que llevan al mismo choque). Las juntas se mueven una a una, en 17 posiciones, y nada queda movido ni guardado. `travel.ranges` = hasta dónde llegó cada una. `travel.clear` = null si algo no se pudo recorrer. Devuelve un trabajo: espera a que termine para leer el resultado.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `against` (lista de texto): Contra qué piezas comprobar `parts`; vacío = contra todas las demás
- `tolerance` (número; de 0 a 10; por defecto `0.05`): mm. Hasta esta separación o profundidad es contacto; más hondo es choque
- `include_hidden` (sí/no; por defecto `false`): Incluir las piezas ocultas
- `contacts` (sí/no; por defecto `true`): Devolver también los pares que solo se tocan
- `travel` (sí/no; por defecto `false`): Mover además cada junta de tope a tope, sin tocar el proyecto, y decir desde qué valor choca

`parts_check_collisions({})`  
`parts_check_collisions({"parts": ["p_1a2b3c4d"], "tolerance": 0.02})`  
`parts_check_collisions({"parts": ["p_1a2b3c4d"], "against": ["p_5e6f7a8b"], "contacts": false})`  

### parts_delete
*Eliminar piezas* · modifica el proyecto; se deshace con project_history(do="undo")

Elimina piezas y lo que dependía de ellas: juntas, notas y su presencia en los pasos. Se puede deshacer.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen

`parts_delete({"parts": ["p_1a2b3c4d"]})`  

### parts_place(do="drop")
*Posar sobre el plano* · modifica el proyecto; se deshace con project_history(do="undo")

Sube o baja piezas hasta que su punto más bajo toque el plano de trabajo (Z = 0). No las gira. Con todo el ensamble a la vez se mueve también la posición de montaje y las juntas, así que nada se descuadra. Con algunas piezas, o con each=true, solo cambia su pose actual.

- `parts` (lista de texto): Piezas que apoyar; vacío = todo el ensamble
- `each` (sí/no; por defecto `false`): true apoya cada pieza por separado; false las baja juntas, sin cambiar cómo encajan
- `center` (sí/no; por defecto `false`): Además, centra en X e Y sobre el origen

`parts_place({"do": "drop"})`  
`parts_place({"do": "drop", "parts": ["p_1a2b3c4d"], "each": true})`  

### parts_inspect
*Datos de piezas* · consulta

Volumen (mm³), masa (kg), área (mm²), centro de masa y caja en el mundo (mm) de cada pieza y del conjunto. Sin argumentos mide todo el ensamble. La masa es null si a la pieza le falta material. `round` son sus tramos redondos: ejes (shaft) y agujeros (hole) con su diámetro y su largo. Para saber si un eje entra en un agujero compara esos diámetros, no la caja: una cabeza ancha la agranda. Con más de 40 piezas solo sale si las pides en `parts`.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen

`parts_inspect({"parts": ["p_1a2b3c4d"]})`  
`parts_inspect({})`  

### parts_edit(do="isolate")
*Aislar piezas* · modifica el proyecto; se deshace con project_history(do="undo")

Deja visibles solo estas piezas y oculta el resto. Se deshace con parts_edit(do="show_all").

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen

`parts_edit({"do": "isolate", "parts": ["p_1a2b3c4d"]})`  

### parts_place(do="move")
*Mover piezas* · modifica el proyecto; se deshace con project_history(do="undo")

Mueve y gira piezas como un bloque rígido: primero gira alrededor de `pivot` y después desplaza. Todo es un solo paso de deshacer. No comprueba choques (usa parts_check_collisions) ni respeta juntas: para mover un mecanismo usa joints(do="set_value"). `separated_joints` lista las juntas cuyas dos piezas ya no se movieron juntas. La posición de montaje no cambia: parts_place(do="reset") vuelve a ella y parts_place(do="set_home") la sustituye por la actual. Para apoyar una cara en otra o meter un eje en un agujero usa parts_place(do="snap"), que calcula la posición exacta.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `translate` (3 × número; por defecto `[0.0, 0.0, 0.0]`): Desplazamiento en mm, en los ejes de `space`
- `rotate_axis` (3 × número): Eje de giro, en los ejes de `space`; se normaliza
- `rotate_deg` (número; por defecto `0.0`): Giro en grados alrededor de `rotate_axis`, regla de la mano derecha
- `pivot` (3 × número): Punto del mundo por el que pasa el eje (mm); por defecto, el centro de la caja de lo movido
- `space` (`world` / `local`; por defecto `"world"`): world = ejes X, Y, Z del mundo; local = ejes propios de la primera pieza
- `poses` (objeto): Alternativa a todo lo anterior: pose absoluta final de cada pieza, {id: {position, quat}}

`parts_place({"do": "move", "parts": ["p_1a2b3c4d"], "translate": [0, 0, 12.5]})`  
`parts_place({"do": "move", "parts": ["p_1a2b3c4d", "p_5e6f7a8b"], "rotate_axis": [0, 0, 1], "rotate_deg": 90, "pivot": [0, 0, 0]})`  
`parts_place({"do": "move", "poses": {"p_1a2b3c4d": {"position": [10, 0, 0], "quat": [0, 0, 0, 1]}}})`  

### parts_edit(do="rename")
*Renombrar pieza* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia el nombre de una pieza. Si ya lo tiene otra, se numera para que siga siendo único.

- `part`* (texto)
- `name`* (texto)


### parts_place(do="reset")
*Volver al montaje* · modifica el proyecto; se deshace con project_history(do="undo")

Devuelve piezas a su posición de montaje; sin argumentos, todo el ensamble. El visor lo anima. Es la posición con la que se importaron, salvo que parts_place(do="set_home") la cambiara. No afecta a la vista explosionada: para armar o desarmar en pantalla usa view(do="set") con explode = 0 o 1.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen

`parts_place({"do": "reset"})`  
`parts_place({"do": "reset", "parts": ["p_1a2b3c4d"]})`  

### parts_edit(do="color")
*Cambiar color* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia el color de unas piezas sin tocar su material.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `color`* (texto): #rrggbb; null vuelve al color del material

`parts_edit({"do": "color", "parts": ["p_1a2b3c4d"], "color": "#c2a14d"})`  

### parts_edit(do="density")
*Cambiar densidad* · modifica el proyecto; se deshace con project_history(do="undo")

Fija una densidad propia, por ejemplo para una pieza impresa con relleno parcial. Sustituye a la del material.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `density`* (número; de 0 a 30000): kg/m³; null vuelve a la del material


### parts_edit(do="finish")
*Cambiar acabado* · modifica el proyecto; se deshace con project_history(do="undo")

Cómo se ve la superficie: espejo, goma, translúcida… Solo el aspecto: ni la masa ni la resistencia cambian, y el material sigue siendo el suyo.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `finish`* (`matte` / `satin` / `gloss` / `mirror` / `rubber` / `translucent`): null = el de su material

`parts_edit({"do": "finish", "parts": ["p_1a2b3c4d"], "finish": "mirror"})`  

### parts_place(do="set_home")
*Fijar como montaje* · modifica el proyecto; se deshace con project_history(do="undo")

Toma la posición actual como posición de montaje; sin argumentos, la de todas las piezas. De ella parten la explosión, los pasos y las juntas. Las juntas entre piezas que se movieron juntas las acompañan; si una junta uniría dos piezas ya separadas se rechaza y no cambia nada.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen

`parts_place({"do": "set_home", "parts": ["p_1a2b3c4d"]})`  
`parts_place({"do": "set_home"})`  

### parts_edit(do="lock")
*Bloquear piezas* · modifica el proyecto; se deshace con project_history(do="undo")

Bloquea piezas para que parts_place(do="move") y parts_place(do="snap") no puedan moverlas por accidente, o las desbloquea.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `locked` (sí/no; por defecto `true`)

`parts_edit({"do": "lock", "parts": ["p_1a2b3c4d"], "locked": true})`  

### parts_edit(do="material")
*Asignar material* · modifica el proyecto; se deshace con project_history(do="undo")

Asigna un material: decide la masa, la fricción, la resistencia y, salvo keep_color, el aspecto. Una pieza cuyo diseño dice cuánto pesa (`weighs`) sigue pesando eso.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `material`* (texto): Id de un material del proyecto (project_get_state include=materials); null lo quita
- `keep_color` (sí/no; por defecto `false`): Conservar el color propio de la pieza en vez de usar el del material

`parts_edit({"do": "material", "parts": ["p_1a2b3c4d"], "material": "aluminum"})`  

### parts_edit(do="visible")
*Mostrar u ocultar* · modifica el proyecto; se deshace con project_history(do="undo")

Muestra u oculta piezas. Las ocultas siguen en el ensamble.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `visible` (sí/no; por defecto `true`)

`parts_edit({"do": "visible", "parts": ["p_1a2b3c4d"], "visible": false})`  

### parts_edit(do="show_all")
*Mostrar todas las piezas* · modifica el proyecto; se deshace con project_history(do="undo")

Vuelve a mostrar todas las piezas ocultas.


### parts_place(do="snap")
*Encajar piezas* · modifica el proyecto; se deshace con project_history(do="undo")

Encaja una pieza en otra a partir de una cara de cada una. Mueve solo la primera (y `along`), lo mínimo necesario. Plana con plana: quedan en el mismo plano y enfrentadas; la pieza no se desliza de lado salvo con center=true. Cilindro con cilindro (también conos y toros): los ejes coinciden; la pieza no avanza por el eje salvo con center=true u `offset`. Los encajes se suman: para un tornillo, primero vástago con agujero y después la cara de apoyo, que conserva el eje. Los ids de cara salen de project_get_state con parts=[...] y faces=true; ahí están tipo, centro, normal, eje y radio. `diameters.difference` positivo es holgura (mm) si el destino es un agujero. Comprueba el resultado con parts_check_collisions.

- `moving`* (objeto): Cara de la pieza que se mueve
  - `part`* (texto)
  - `face`* (texto)
- `target`* (objeto): Cara de otra pieza, que se queda quieta
  - `part`* (texto)
  - `face`* (texto)
- `along` (lista de texto): Otras piezas que se mueven con ella, por ejemplo lo que ya lleva montado
- `flip` (sí/no; por defecto `false`): Da la vuelta: caras planas mirando al mismo lado, o eje en sentido contrario
- `center` (sí/no; por defecto `false`): Además hace coincidir los centros de las dos caras
- `offset` (número; por defecto `0.0`): Separación en mm: hacia fuera de la cara de destino, o a lo largo del eje de destino
- `angle` (número; por defecto `0.0`): Giro extra en grados alrededor de la normal o del eje de destino

`parts_place({"do": "snap", "moving": {"part": "p_1a2b3c4d", "face": "f_11aa22bb"}, "target": {"part": "p_5e6f7a8b", "face": "f_33cc44dd"}})`  
`parts_place({"do": "snap", "moving": {"part": "p_1a2b3c4d", "face": "f_11aa22bb"}, "target": {"part": "p_5e6f7a8b", "face": "f_33cc44dd"}, "center": true, "offset": 0.2})`  

### parts_place(do="snap_preview")
*Previsualizar encaje* · consulta

Calcula dónde quedaría la pieza con parts_place(do="snap"), sin mover nada. Mismos parámetros y resultado.

- `moving`* (objeto): Cara de la pieza que se mueve
  - `part`* (texto)
  - `face`* (texto)
- `target`* (objeto): Cara de otra pieza, que se queda quieta
  - `part`* (texto)
  - `face`* (texto)
- `along` (lista de texto): Otras piezas que se mueven con ella, por ejemplo lo que ya lleva montado
- `flip` (sí/no; por defecto `false`): Da la vuelta: caras planas mirando al mismo lado, o eje en sentido contrario
- `center` (sí/no; por defecto `false`): Además hace coincidir los centros de las dos caras
- `offset` (número; por defecto `0.0`): Separación en mm: hacia fuera de la cara de destino, o a lo largo del eje de destino
- `angle` (número; por defecto `0.0`): Giro extra en grados alrededor de la normal o del eje de destino

`parts_place({"do": "snap_preview", "moving": {"part": "p_1a2b3c4d", "face": "f_11aa22bb"}, "target": {"part": "p_5e6f7a8b", "face": "f_33cc44dd"}})`  

## Grupos

### groups(do="create")
*Agrupar* · modifica el proyecto; se deshace con project_history(do="undo")

Crea un grupo y mete dentro las piezas o grupos indicados. Solo organiza: no une ni mueve nada.

- `name`* (texto)
- `parts` (lista de texto): Piezas que pasan a este grupo
- `groups` (lista de texto): Grupos que pasan a este grupo
- `parent` (texto): Grupo que lo contendrá; null = raíz

`groups({"do": "create", "name": "Tapa", "parts": ["p_1a2b3c4d", "p_5e6f7a8b"]})`  

### groups(do="dissolve")
*Desagrupar* · modifica el proyecto; se deshace con project_history(do="undo")

Quita el grupo y deja su contenido en el nivel superior. No elimina piezas.

- `group`* (texto)


### groups(do="move")
*Mover a un grupo* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia de grupo piezas o grupos enteros. No cambia su posición en el espacio.

- `parts` (lista de texto)
- `groups` (lista de texto)
- `parent` (texto): Grupo de destino; null = raíz


### groups(do="rename")
*Renombrar grupo* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia el nombre de un grupo.

- `group`* (texto)
- `name`* (texto)


## Vista del usuario

### view(do="look")
*Encuadrar* · cambia la vista; no entra en el historial

Mueve la cámara que ve el usuario: encuadra unas piezas o todo, desde una vista estándar o la dirección actual. Para mirar tú sin mover la cámara del usuario usa agent_look.

- `view` (`iso` / `iso_back` / `front` / `back` / `right` / `left` / `top` / `bottom`): Vista con nombre; si falta, se conserva la dirección actual
- `parts` (lista de texto): Piezas que encuadrar; vacío = todas las visibles
- `projection` (`perspective` / `orthographic`)

`view({"do": "look", "view": "iso"})`  
`view({"do": "look", "parts": ["p_1a2b3c4d"]})`  
`view({"do": "look", "view": "top", "projection": "orthographic"})`  

### view(do="section")
*Cortar la vista* · cambia la vista; no entra en el historial

Corta la vista con un plano para mirar dentro. Se oculta el lado hacia el que apunta la normal. No modifica las piezas.

- `enabled` (sí/no; por defecto `true`)
- `axis` (`x` / `y` / `z`): Eje perpendicular al corte
- `normal` (3 × número): Normal de un corte inclinado; tiene prioridad sobre `axis`
- `position` (número; de 0 a 1): Lugar del corte a lo largo del ensamble visible: 0.5 = por la mitad
- `offset` (número): Distancia exacta al origen a lo largo de la normal, mm; tiene prioridad sobre `position`
- `flip` (sí/no; por defecto `false`): Ver el otro lado
- `cap` (sí/no): Rellenar las piezas cortadas

`view({"do": "section", "axis": "y", "position": 0.5})`  
`view({"do": "section", "axis": "x", "offset": 12.5})`  
`view({"do": "section", "enabled": false})`  

### view(do="select")
*Seleccionar* · cambia la vista; no entra en el historial

Selecciona piezas o caras. Sin argumentos, limpia la selección.

- `parts` (lista de texto)
- `faces` (lista de objeto)
  - `part`* (texto)
  - `face`* (texto)
- `op` (`set` / `add` / `remove` / `toggle`; por defecto `"set"`)

`view({"do": "select", "parts": ["p_1a2b3c4d"]})`  
`view({"do": "select"})`  

### view(do="set")
*Cambiar la vista* · cambia la vista; no entra en el historial

Cambia cualquier aspecto de la vista. Solo se modifican los campos enviados.

- `mode` (texto): Banco: assemble, motion, making, steps, strength, review, electronics, demo o produce (preparar los archivos para la máquina)
- `camera` (objeto)
  - `position` (3 × número)
  - `target` (3 × número)
  - `up` (3 × número)
  - `fov` (número; de 1 a 120)
  - `projection` (`perspective` / `orthographic`)
- `environment` (`studio` / `granite` / `workshop` / `blueprint` / `night`): studio = fotografía neutra; granite = mesa de metrología; workshop = luz cálida de taller; blueprint = plano técnico; night = oscuro con contraluz
- `finish` (`solid` / `color`): solid = gris uniforme; color = materiales
- `edges` (sí/no)
- `shadows` (sí/no)
- `grid` (sí/no): Cuadrícula del plano de trabajo (Z = 0)
- `explode` (número; de 0 a 1): 0 = armado, 1 = separado del todo
- `section` (objeto): Para cortar es más cómodo view(do="section")
  - `enabled` (sí/no)
  - `normal` (3 × número)
  - `offset` (número): Distancia del plano al origen a lo largo de la normal, mm
  - `cap` (sí/no)

`view({"do": "set", "explode": 0.6})`  
`view({"do": "set", "finish": "solid", "edges": true})`  

## Ver la escena

### agent_look
*Mirar la escena* · consulta

Captura una imagen de la escena para que la veas. No mueve la cámara del usuario. Úsala después de cada cambio importante: comprueba con los ojos lo que dicen los números. `source` indica si la imagen es del visor (incluye explosión, sección y mapas de resultados) o del servidor (solo piezas en su pose guardada: sin cables, objetos ni manos de una escena, notas, mapas ni explosión). En ese caso `note` lo recuerda.

- `view` (`current` / `iso` / `iso_back` / `front` / `back` / `right` / `left` / `top` / `bottom`; por defecto `"current"`): current = lo que ve el usuario. Las demás encuadran `parts`, o todo
- `parts` (lista de texto): Piezas que encuadrar en una vista con nombre
- `camera` (objeto): Cámara exacta, en mm; tiene prioridad sobre `view` y `parts`
  - `position` (3 × número)
  - `target` (3 × número)
  - `up` (3 × número)
  - `fov` (número; de 1 a 120)
  - `projection` (`perspective` / `orthographic`)
- `highlight` (lista de texto): Piezas que resaltar en azul; solo en capturas sin navegador
- `width` (entero; de 128 a 2048; por defecto `1024`)
- `height` (entero; de 128 a 2048; por defecto `768`)
- `annotations` (sí/no; por defecto `true`): Incluir ejes, notas y otros elementos dibujados sobre la escena

`agent_look({})`  
`agent_look({"view": "iso", "parts": ["p_1a2b3c4d"]})`  
`agent_look({"view": "top", "width": 800, "height": 800})`  

### view(do="say")
*Decir qué estás preparando* · consulta

Con el proyecto vacío la persona ve una pantalla de espera: pon ahí qué estás pensando. Desaparece con tu primer cambio.

- `text`* (texto): Corto y concreto: «Pensando cómo giran las ruedas»

`view({"do": "say", "text": "Eligiendo el servo"})`  

## Notas

### annotations(do="add")
*Añadir nota* · modifica el proyecto; se deshace con project_history(do="undo")

Deja una nota en una pieza, una cara o un punto (un pedido de la persona puede ir sin sitio). Puede llevar la vista desde la que se mira y un dibujo encima, para señalar un problema o una propuesta. Para dibujar: mira con agent_look, usa su `image.id` en `capture` y su `camera` en `view.camera`, y da los puntos como fracción de esa imagen. Sin `view` y con dibujo se usa la vista actual del usuario. Comprueba el resultado con annotations(do="read").

- `text` (texto; por defecto `""`): Puede ir vacío si hay dibujo
- `anchor` (objeto): Pieza, y si quieres cara o punto local en mm. Puede faltar si hay `view`
  - `part` (texto)
  - `face` (texto)
  - `point` (3 × número): Local a la pieza si hay `part`; si no, mundo
- `view` (objeto): Desde dónde se mira, para poder volver. Si vas a dibujar sobre una imagen de agent_look, pon aquí su `camera`
  - `camera` (objeto)
    - `position` (3 × número)
    - `target` (3 × número)
    - `up` (3 × número)
    - `fov` (número; de 1 a 120)
    - `projection` (`perspective` / `orthographic`)
  - `aspect` (número; de 0.1 a 10): Ancho entre alto del visor al guardar
  - `section` (objeto)
    - `enabled` (sí/no)
    - `normal` (3 × número)
    - `offset` (número): Distancia del plano al origen a lo largo de la normal, mm
    - `cap` (sí/no)
  - `explode` (número; de 0 a 1)
  - `hidden` (lista de texto): Piezas ocultas en ese momento
  - `capture` (texto): Imagen guardada, clave dentro de resultados/
- `strokes` (lista de objeto): Trazos a mano
  - `points`* (lista de 2 × número): Fracción del ancho y alto de la vista, [0,0] arriba a la izquierda
  - `color` (texto)
  - `width` (número; de 0 a 40): px sobre una vista de 1000 px de ancho
- `marks` (lista de objeto): Flechas, círculos y recuadros: lo más cómodo para señalar
  - `shape` (`arrow` / `circle` / `box` / `line`): arrow = de donde sale a lo que señala; circle y box = las dos esquinas opuestas; line = trazo libre por todos los puntos
  - `points`* (lista de 2 × número): Fracción del ancho y del alto de la imagen: [0,0] arriba a la izquierda, [1,1] abajo a la derecha
  - `color` (texto)
- `capture` (texto): Id de la imagen sobre la que se dibuja: `image.id` de agent_look
- `request` (sí/no; por defecto `false`): Pedido de la persona a la IA. Solo lo puede poner una persona

`annotations({"do": "add", "text": "Esta pared mide 0,8 mm: engrósala.", "anchor": {"part": "p_1a2b3c4d", "face": "f_9c8b7a6d"}})`  
`annotations({"do": "add", "text": "Aquí falta sitio para la llave.", "anchor": {"part": "p_1a2b3c4d"}, "capture": "cap_0123456789", "view": {"camera": {"position": [260, -320, 220], "target": [0, 0, 20]}}, "marks": [{"shape": "arrow", "points": [[0.8, 0.2], [0.62, 0.41]]}]})`  

### annotations(do="delete")
*Borrar nota* · modifica el proyecto; se deshace con project_history(do="undo")

Borra una nota. Se puede deshacer.

- `note`* (texto): El `id` de la nota o del pedido


### annotations(do="draw")
*Dibujar en una nota* · modifica el proyecto; se deshace con project_history(do="undo")

Añade trazos al dibujo de una nota, sobre su misma imagen, por ejemplo para contestar. Léela antes con annotations(do="read"): los puntos son fracciones de esa imagen.

- `note`* (texto): El `id` de la nota o del pedido
- `strokes` (lista de objeto): Trazos a mano
  - `points`* (lista de 2 × número): Fracción del ancho y alto de la vista, [0,0] arriba a la izquierda
  - `color` (texto)
  - `width` (número; de 0 a 40): px sobre una vista de 1000 px de ancho
- `marks` (lista de objeto)
  - `shape` (`arrow` / `circle` / `box` / `line`): arrow = de donde sale a lo que señala; circle y box = las dos esquinas opuestas; line = trazo libre por todos los puntos
  - `points`* (lista de 2 × número): Fracción del ancho y del alto de la imagen: [0,0] arriba a la izquierda, [1,1] abajo a la derecha
  - `color` (texto)

`annotations({"do": "draw", "note": "n_1a2b3c4d", "marks": [{"shape": "circle", "points": [[0.4, 0.4], [0.55, 0.6]]}]})`  

### annotations(do="edit")
*Editar nota* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia el texto de una nota o la marca como resuelta. Para cerrar un pedido de la persona: `resolved` = true y `reply` con lo que hiciste.

- `note`* (texto): El `id` de la nota o del pedido
- `text` (texto)
- `resolved` (sí/no)
- `reply` (texto): Contestación a un pedido: qué se hizo o por qué no. La persona la ve


### annotations(do="list")
*Ver notas* · consulta

Notas del proyecto. `since` dice qué piezas se han movido, cambiado o borrado desde que se escribió cada una: si hay alguna, puede que lo señalado ya no esté ahí. Las que tienen dibujo hay que verlas con annotations(do="read").

- `resolved` (sí/no; por defecto `true`): Incluir las ya resueltas


### annotations(do="read")
*Leer nota* · consulta

Una nota completa y, si guardó una vista, su imagen con el dibujo encima, tal como la vio quien la escribió. `since` avisa de lo que se ha movido desde entonces: compárala con agent_look usando `view.camera`. `image_source` = now si no se guardó imagen y se ha dibujado con las piezas donde están ahora. Si no se puede dibujar, llega todo lo demás y `image_error` dice por qué.

- `note`* (texto): El `id` de la nota o del pedido

`annotations({"do": "read", "note": "n_1a2b3c4d"})`  

### annotations_requests
*Ver pedidos de la persona* · consulta

Lo que la persona ha pedido cambiar desde la interfaz (botón «Cambiar») y sigue pendiente. Cada uno dice qué pieza señaló; míralo con annotations(do="read") para ver su imagen y lo que rodeó. Cuando lo hagas, ciérralo con annotations(do="edit") (`resolved` = true, `reply` = qué hiciste). Si lo que dice no cuadra con la pieza señalada, no elijas por la persona: pregunta en `reply` y déjalo sin resolver. Para quedarte a la escucha, llama con `wait` y repite.

- `wait` (número; de 0 a 40; por defecto `0`): Segundos que esperar a que llegue uno si no hay ninguno pendiente

`annotations_requests({})`  
`annotations_requests({"wait": 30})`  

### annotations(do="show")
*Volver a la vista de una nota* · cambia la vista; no entra en el historial

Lleva al usuario a la vista en la que se escribió una nota, con su corte, su separación y su dibujo. No mueve piezas.

- `note`* (texto): El `id` de la nota o del pedido

`annotations({"do": "show", "note": "n_1a2b3c4d"})`  

### annotations_suggest
*Sugerir qué probar* · modifica el proyecto; se deshace con project_history(do="undo")

Pone en el menú «+» de la persona hasta cuatro cosas concretas que valdría la pena probar o preparar en ESTE diseño. No calcula nada: si elige una, llega como pedido (annotations_requests). Ofrece solo lo que puedas cumplir, y cambia la lista cuando el diseño cambie.

- `suggestions`* (lista de objeto): Sustituyen a las anteriores; lista vacía = quitarlas
  - `title`* (texto): Lo que se lee en el menú: «¿Aguanta la mandíbula el apriete?»
  - `why` (texto): Una línea: por qué vale la pena en este diseño
  - `ask` (texto): El pedido que recibirás si la persona la elige; vacío = el título

`annotations_suggest({"suggestions": [{"title": "¿Aguanta la mandíbula el apriete?", "why": "Es la pieza que recibe toda la fuerza del husillo.", "ask": "Haz una prueba de resistencia de la mandíbula móvil con la fuerza de apriete."}]})`  

## Juntas

### joints(do="clutch")
*Embrague o freno* · modifica el proyecto; se deshace con project_history(do="undo")

Crea, cambia o quita un embrague o un freno de fricción entre dos piezas que giran sobre el mismo eje, sin junta entre ellas. En motion_simulate se aprieta y suelta en marcha con `clutches`, o como caja automática con `shift`. Fuera de la física no mueve nada.

- `clutch` (texto): El que se cambia; vacío = uno nuevo
- `a` (texto): Pieza
- `b` (texto): La otra pieza; en un freno, la carcasa. Vacío = suelo
- `torque` (número; mín. 0): N·m que aguanta sin resbalar: caras × rozamiento × fuerza × radio medio
- `name` (texto)
- `on` (sí/no): Apretado al empezar
- `remove` (sí/no; por defecto `false`)

`joints({"do": "clutch", "a": "p_volante", "b": "p_disco", "torque": 2.5, "name": "Embrague"})`  
`joints({"do": "clutch", "clutch": "c_1a2b3c4d", "on": true})`  

### joints(do="couple")
*Acoplar juntas* · modifica el proyecto; se deshace con project_history(do="undo")

Liga dos juntas: mover una mueve la otra, también en la física. Ruedas de 20 y 40 dientes: -0.5; husillo de paso 2 mm: 2/360.

- `first`* (texto)
- `second`* (texto)
- `ratio` (número): Avance de second por cada grado o mm de first; negativo = al revés. null las suelta
- `kind` (`gear` / `rack` / `screw` / `belt` / `ratio`; por defecto `"ratio"`)
- `radius` (número; mín. 0): mm, polea de first; solo belt
- `backlash` (número; mín. 0): Juego total, en lo que mide second; 0 lo quita
- `loss` (número; de 0 a 0.9): Parte del esfuerzo que se pierde rozando; 0 la quita

`joints({"do": "couple", "first": "j_1a2b3c4d", "second": "j_5e6f7a8b", "ratio": -0.5, "kind": "gear"})`  

### joints(do="create")
*Crear junta* · modifica el proyecto; se deshace con project_history(do="undo")

Crea una junta entre dos piezas, o entre una pieza y el suelo, tal como están colocadas ahora: esa posición es el cero. Origen y ejes en coordenadas del mundo (mm). Lo más fiable es indicar `face` con el agujero o eje real. Para que un ensamble no caiga al simular, une una pieza al suelo con una junta fixed sin `parent`.

- `type`* (`fixed` / `revolute` / `slider` / `cylindrical` / `ball` / `planar` / `pin_slot`): fixed une sin movimiento; revolute gira; slider avanza; cylindrical gira y avanza; ball gira en todas direcciones; planar se desliza sobre un plano; pin_slot gira y corre por una ranura
- `child`* (texto): Pieza que se mueve
- `parent` (texto): Pieza base; null = suelo
- `origin` (3 × número): Punto de la junta en el mundo, mm, con las piezas donde están ahora. Si falta se toma de `face`
- `axis` (3 × número): Eje de giro o avance en el mundo; en planar, la normal. Si falta se toma de `face` o es Z
- `axis2` (3 × número): pin_slot: dirección de la ranura. planar: primera dirección de avance
- `face` (objeto): Cara de la que tomar origen y eje: agujero, cilindro o plano
  - `part`* (texto)
  - `face`* (texto)
- `name` (texto)
- `limits` (objeto): Del primer grado de libertad: grados en giros, mm en avances; 0 es la posición actual
  - `lower`* (número)
  - `upper`* (número)
- `limits2` (objeto): Del segundo: mm en cylindrical, pin_slot y planar
  - `lower`* (número)
  - `upper`* (número)
- `damping` (número; mín. 0; por defecto `0.0`): N·m·s/rad en giros, N·s/m en avances
- `friction` (número; mín. 0; por defecto `0.0`): N·m en giros, N en avances
- `motor` (objeto)
  - `kind` (`position` / `velocity` / `torque`)
  - `target` (número): grados o mm; grados/s o mm/s; N·m o N, según `kind`
  - `max_force` (número; mín. 0): N·m en giros, N en deslizamientos
  - `stiffness` (número; mín. 0): Ganancia proporcional
  - `damping` (número; mín. 0): Ganancia derivativa
  - `enabled` (sí/no)
- `spring` (objeto): Muelle: gatillos, pinzas, retornos
  - `stiffness`* (número; mín. 0): N·m por grado en giros, N/mm en avances
  - `rest` (número): Posición de la junta donde no empuja, grados o mm. Si queda fuera de los topes, el muelle va precargado: a 5 mm del tope con 2 N/mm, ya empuja con 10 N

`joints({"do": "create", "type": "revolute", "parent": "p_base", "child": "p_puerta", "face": {"part": "p_base", "face": "f_1a2b3c4d"}})`  
`joints({"do": "create", "type": "slider", "parent": "p_guia", "child": "p_carro", "origin": [0, 0, 24], "axis": [1, 0, 0], "limits": {"lower": 0, "upper": 80}})`  

### joints(do="delete")
*Borrar juntas* · modifica el proyecto; se deshace con project_history(do="undo")

Borra juntas. Las piezas se quedan donde están y quedan sueltas entre sí.

- `joints`* (lista de texto)

`joints({"do": "delete", "joints": ["j_1a2b3c4d"]})`  

### joints(do="fix_hardware")
*Fijar la tornillería* · modifica el proyecto; se deshace con project_history(do="undo")

Fija las juntas de tornillos, tuercas, arandelas, pasadores y rodamientos cuyo giro no mueve nada más, como las que llegan de muchos CAD. El mecanismo se mueve igual. No toca juntas con motor, límites o en uso. `doubtful` = piezas pequeñas que también giran sueltas: míralas y, si son tornillería, repite con `parts`.

- `parts` (lista de texto): Qué piezas son tornillería. Vacío = las que lo dicen en su nombre

`joints({"do": "fix_hardware"})`  
`joints({"do": "fix_hardware", "parts": ["p_1a2b3c4d"]})`  

### joints(do="hold")
*Esfuerzo para sostenerse* · consulta

Par (N·m) o fuerza (N) que pide cada junta para sostener quieto lo que cuelga de ella, con las masas reales, sus muelles y las cargas de `loads`. Sirve para elegir motores sin simular. `now` es la postura actual; `worst`, la peor entre los topes, y `worst_at`, cuál. `margin`: cuántas veces le sobra al motor ahí. No cuenta aceleraciones ni rozamiento.

- `loads` (lista de objeto): Lo que lleva encima, además de su peso
  - `part`* (texto): Pieza que la lleva
  - `mass`* (número; mín. 0): kg
  - `point` (3 × número): mm del mundo, en la postura actual; vacío = su centro de masas
- `worst` (sí/no; por defecto `true`): Busca también la peor postura

`joints({"do": "hold"})`  
`joints({"do": "hold", "loads": [{"part": "p_dedo", "mass": 0.1}]})`  

### joints(do="import")
*Importar juntas* · modifica el proyecto; se deshace con project_history(do="undo")

Añade al ensamble abierto las juntas de un URDF (metros y radianes; se convierten) o de un JSON de juntas (mm y grados). Las piezas se buscan por su nombre, sin distinguir mayúsculas, acentos ni guiones; las que no aparezcan se devuelven en `skipped` para que repitas la llamada con `map`. Las posiciones se toman con el ensamble en su posición de montaje. No importa geometría, masas ni sensores. Revisa después el resultado con joints(do="list").

- `path`* (texto): Archivo .urdf, .xml o .json ya subido, o dentro de una carpeta permitida
- `map` (objeto): Qué pieza (id) es cada nombre del archivo; null = suelo. Solo hace falta para los que no coinciden
- `base` (objeto): URDF: dónde está el marco raíz del robot en el mundo. Por defecto, el origen
  - `position` (3 × número)
  - `quat` (4 × número): Cuaternión unitario [x, y, z, w]
- `replace` (sí/no; por defecto `false`): Borra antes las juntas que ya hubiera

`joints({"do": "import", "path": "brazo.urdf"})`  
`joints({"do": "import", "path": "juntas.json", "replace": true})`  
`joints({"do": "import", "path": "brazo.urdf", "map": {"link_2_v1": "p_1a2b3c4d", "base_link": null}})`  

### joints(do="list")
*Listar juntas* · consulta

Juntas con sus valores actuales (grados o mm, según `units`), si alguna pieza está separada de su junta (`detached`), si forma parte de un lazo cerrado y qué piezas no están unidas a nada. Como IA, las uniones fijas sin problemas vienen aparte y resumidas, en `fixed`, y `count` dice cuántas hay en total.


### joints(do="reach")
*Llevar un punto a un sitio* · modifica el proyecto; se deshace con project_history(do="undo")

Lleva un punto o el centro de una cara de una pieza a un destino del mundo moviendo las juntas. Respeta topes, acoples y lazos y prueba posiciones de partida deterministas. Devuelve `values` (valor principal por junta, grados o mm), `joints`, `error_mm`, `error_deg`, `solutions` y `chosen` (la más cercana a la actual). Si no llega, falla con `reach_unreachable` (422) y da el punto más cercano y el tope en `details`. Con `path` encadena destinos y dice en `jumps` dónde salta; con `avoid` mira choques en la solución y el camino (aproximado sobre mallas: no encontrar uno no demuestra que no lo haya). `preview` no mueve nada; sin él queda como un paso deshacible.

- `part` (texto): Pieza que se sigue
- `point` (3 × número): Punto a seguir, mm, en ejes de la pieza
- `face` (texto o objeto): Cara cuyo centro se sigue: id o {part, face}
  - `part`* (texto)
  - `face`* (texto)
- `target` (3 × número): Destino en el mundo, mm; o usa `path`
- `orientation` (4 × número): Orientación en el mundo, [x, y, z, w]
- `path` (lista de objeto): Varios destinos seguidos, sin saltos
  - `target`* (3 × número): Destino en el mundo, mm
  - `orientation` (4 × número): Orientación en el mundo, [x, y, z, w]
- `tolerance_mm` (número; de 0 a 1000; por defecto `0.05`): Error admitido, mm
- `tolerance_deg` (número; de 0 a 180; por defecto `0.05`): Error admitido, grados
- `avoid` (sí/no; por defecto `false`): Mirar choques; aproximado
- `collision_tolerance_mm` (número; de 0 a 100; por defecto `0.05`): Solape admitido, mm
- `preview` (sí/no; por defecto `false`): true = no mueve nada

`joints({"do": "reach", "part": "p_brazo", "point": [120, 0, 0], "target": [80, 60, 0]})`  
`joints({"do": "reach", "part": "p_brazo", "point": [120, 0, 0], "path": [[80, 0, 0], [40, 40, 0]], "avoid": true, "preview": true})`  

### joints(do="reset")
*Volver a la posición de montaje* · modifica el proyecto; se deshace con project_history(do="undo")

Devuelve a cero todas las juntas: cada pieza unida por juntas vuelve a su posición de montaje.


### joints(do="set_value")
*Mover junta* · modifica el proyecto; se deshace con project_history(do="undo")

Coloca una junta en un valor y mueve con ella todas las piezas que dependen, también en mecanismos de lazo cerrado. Respeta los límites. No simula fuerzas ni choques: para eso usa motion_simulate.

- `joint`* (texto)
- `value`* (número): Grados en giros, mm en avances; 0 es la posición de montaje
- `others` (lista de número): Demás grados de libertad: avance en mm (cylindrical, pin_slot); segundo avance y giro (planar); si faltan, no cambian

`joints({"do": "set_value", "joint": "j_jaw", "value": -20})`  

### joints(do="suggest")
*Proponer ejes* · consulta

Busca en la geometría dónde podría ir una junta entre dos piezas: cilindros con el mismo eje y caras planas apoyadas. Hasta 8 opciones, la más probable primero, con `origin` y `axis` listos para joints(do="create").

- `child`* (texto): Pieza que se movería
- `parent` (texto): Pieza base; null = suelo

`joints({"do": "suggest", "child": "p_puerta", "parent": "p_marco"})`  

### joints(do="update")
*Editar junta* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia los campos enviados de una junta. `limits`, `limits2`, `motor`, `spring`, `axis2` y `parent` aceptan null para quitarlos.

- `joint`* (texto)
- `name` (texto)
- `type` (`fixed` / `revolute` / `slider` / `cylindrical` / `ball` / `planar` / `pin_slot`)
- `parent` (texto): Envía null para unirla al suelo
- `child` (texto)
- `origin` (3 × número): mm, en el mundo con las piezas en su posición de montaje
- `axis` (3 × número)
- `axis2` (3 × número)
- `face` (objeto): Toma origen y eje de esta cara, tal como está ahora la pieza
  - `part`* (texto)
  - `face`* (texto)
- `limits` (objeto): Envía null para quitarlos
  - `lower`* (número)
  - `upper`* (número)
- `limits2` (objeto)
  - `lower`* (número)
  - `upper`* (número)
- `damping` (número; mín. 0)
- `friction` (número; mín. 0)
- `motor` (objeto): Envía null para quitarlo
  - `kind` (`position` / `velocity` / `torque`)
  - `target` (número): grados o mm; grados/s o mm/s; N·m o N, según `kind`
  - `max_force` (número; mín. 0): N·m en giros, N en deslizamientos
  - `stiffness` (número; mín. 0): Ganancia proporcional
  - `damping` (número; mín. 0): Ganancia derivativa
  - `enabled` (sí/no)
- `spring` (objeto): Envía null para quitarlo
  - `stiffness`* (número; mín. 0): N·m por grado en giros, N/mm en avances
  - `rest` (número): Posición de la junta donde no empuja, grados o mm. Si queda fuera de los topes, el muelle va precargado: a 5 mm del tope con 2 N/mm, ya empuja con 10 N

`joints({"do": "update", "joint": "j_1a2b3c4d", "limits": {"lower": -90, "upper": 90}})`  
`joints({"do": "update", "joint": "j_1a2b3c4d", "motor": {"kind": "velocity", "target": 360, "max_force": 2}})`  
`joints({"do": "update", "joint": "j_1a2b3c4d", "spring": {"stiffness": 0.5, "rest": -8}})`  

## Simular movimiento

### motion_results(do="apply")
*Dejar las piezas como en la simulación* · modifica el proyecto; se deshace con project_history(do="undo")

Coloca las piezas como estaban en un instante de la simulación. Se puede deshacer.

- `run` (texto): Id de la simulación; si falta, la última
- `time` (número): s; si falta, el final


### motion_results(do="delete")
*Borrar simulación* · acción sobre archivos o el historial

Quita del proyecto una simulación guardada. Se puede volver a calcular.

- `run`* (texto)


### motion_results(do="poses")
*Poses en un instante* · consulta

Dónde está cada pieza en un instante de la simulación: posición en mm y cuaternión [x, y, z, w].

- `run` (texto): Id de la simulación; si falta, la última
- `time`* (número): s
- `parts` (lista de texto): Limitar a estas piezas


### motion_results(do="get")
*Leer simulación* · consulta

Resumen de una simulación: el mismo que devolvió motion_simulate, y los datos disponibles para motion_results(do="series").

- `run` (texto): Id de la simulación; si falta, la última


### motion_results(do="series")
*Consultar una serie* · consulta

Evolución de un dato de la simulación, reducida a pocos puntos [t, valor] sin perder los picos.

- `run` (texto): Id de la simulación; si falta, la última
- `joint` (texto): Id de la junta; null para la energía total
- `channel` (texto; por defecto `"value"`): value, velocity, force, torque, motor, value2, velocity2 o energy
- `points` (entero; de 5 a 400; por defecto `40`): Puntos como máximo; se conservan los picos
- `start` (número; mín. 0; por defecto `0`): s
- `end` (número): s

`motion_results({"do": "series", "joint": "j_jaw", "channel": "force", "points": 30})`  

### motion_results(do="list")
*Listar simulaciones* · consulta

Simulaciones guardadas en el proyecto, la más reciente primero. `stale` indica que el diseño cambió después.


### motion_live(do="apply")
*Dejar las piezas como en vivo* · modifica el proyecto; se deshace con project_history(do="undo")

Deja las piezas donde están ahora en la física en vivo y la cierra. Se puede deshacer.


### motion_live(do="control")
*Pausar, reiniciar o cerrar la física en vivo* · acción sobre archivos o el historial

pause y resume detienen y reanudan el tiempo; reset vuelve al punto de partida con todo suelto; stop la cierra y las piezas vuelven a verse como en el documento. Para conservar donde están, antes motion_live(do="apply").

- `action`* (`pause` / `resume` / `reset` / `stop`)

`motion_live({"do": "control", "action": "reset"})`  

### motion_live(do="drive")
*Accionar una junta en vivo* · acción sobre archivos o el historial

Lleva una junta a un valor con esfuerzo limitado en la física en vivo, y la mantiene ahí apretando: sirve para cerrar una mordaza sobre una pieza y luego tirar de ella. Si choca antes de llegar se queda empujando (`saturated`). Responde como motion_live(do="pull").

- `joint`* (texto)
- `value` (número): Adónde llevarla: grados o mm. null la deja libre
- `seconds` (número; de 0 a 20; por defecto `1.0`): s que tarda; con 0 responde al instante y sigue moviéndose
- `max_force` (número; mín. 0): Tope de esfuerzo, N·m en giros o N en avances. Por defecto el de su motor, o 5 N·m y 300 N

`motion_live({"do": "drive", "joint": "j_jaw", "value": -20, "seconds": 2, "max_force": 400})`  

### motion_live(do="pull")
*Tirar de una pieza* · acción sobre archivos o el historial

Agarra una pieza en la física en vivo y tira de ella, como haría una mano: hacia un punto (`to`), un desplazamiento (`by`) o con una fuerza constante (`force`); da solo uno. Devuelve cuánto se movió cada pieza, los contactos con su pico de fuerza, las juntas y la fuerza que hizo falta. Si `pulling` dice `at_limit`, la mano no pudo más: algo la frena. `passed_through` son piezas que se atraviesan: en la realidad el movimiento acabaría ahí.

- `part`* (texto)
- `point` (3 × número): Por dónde se agarra: punto en el mundo, mm. Si falta, su centro de masa (o donde ya estaba agarrada)
- `to` (3 × número): Llevar ese punto hasta aquí, mm en el mundo
- `by` (3 × número): O desplazarlo esto, mm
- `force` (3 × número): O empujar con esta fuerza constante, N en el mundo
- `strength` (número; de 0 a 20000; por defecto `150.0`): Fuerza máxima de la mano al llevarla, N
- `seconds` (número; de 0 a 20; por defecto `1.0`): s que dura. La respuesta llega al terminar; con 0, al instante
- `hold` (sí/no; por defecto `false`): Seguir sujetando después, hasta motion_live(do="release")
- `steady` (sí/no; por defecto `false`): Conservar además el giro que tenía al agarrarla, como con los dedos alrededor. Solo en objetos y piezas sueltas

`motion_live({"do": "pull", "part": "p_jaw", "by": [-20, 0, 0], "seconds": 1})`  
`motion_live({"do": "pull", "part": "p_block", "force": [0, 0, 30], "seconds": 2})`  

### motion_live(do="read")
*Leer la física en vivo* · consulta

Cómo está el conjunto ahora mismo en la física en vivo: juntas con su esfuerzo, contactos y piezas agarradas. Con `seconds` deja correr el tiempo antes, por ejemplo para ver si algo se cae al soltarlo.

- `seconds` (número; de 0 a 20; por defecto `0`): Deja pasar antes este tiempo simulado, s


### motion_live(do="release")
*Soltar la pieza* · acción sobre archivos o el historial

Suelta la pieza que estabas sujetando en la física en vivo.


### motion_live(do="start")
*Probar en vivo* · acción sobre archivos o el historial; cálculo largo (trabajo)

Arranca la física en vivo desde la posición actual: el conjunto queda «encendido» y se le puede tirar de las piezas (motion_live(do="pull")) o accionar sus juntas (motion_live(do="drive")) y ver qué pasa, sin planear antes toda la simulación. Úsala para explorar: si algo agarra, se cae, se atasca o vuelve a su sitio. Para medir un pico, guardar gráficas o comparar, usa motion_simulate. El documento no cambia y se cierra sola si se edita el diseño. Sin nadie mirando, el tiempo solo avanza con tus órdenes. Es una estimación con cuerpos rígidos: nada se dobla ni se rompe, así que no demuestra resistencia.

- `gravity` (sí/no; por defecto `true`)
- `floor` (sí/no; por defecto `true`): Suelo horizontal con fricción, bajo la pieza más baja o en 0
- `motors` (sí/no; por defecto `true`): Usar los motores activados de las juntas
- `anchors` (lista de texto): Piezas clavadas en el sitio, sin crear juntas
- `draft` (sí/no; por defecto `false`): Formas de choque simplificadas: más fluido y menos exacto

`motion_live({"do": "start"})`  
`motion_live({"do": "start", "anchors": ["p_base"]})`  

### motion_results(do="playback")
*Reproducir simulación* · cambia la vista; no entra en el historial

Enseña una simulación al usuario en el visor: reproducir, pausar o ir a un instante. Cambia al banco Mover.

- `run` (texto): Id de la simulación; si falta, la última
- `action` (`play` / `pause` / `seek`; por defecto `"play"`)
- `time` (número; mín. 0): s; con play, desde dónde empieza
- `speed` (número; de 0 a 8; por defecto `1.0`): 1 = tiempo real, 0.25 = cámara lenta

`motion_results({"do": "playback", "action": "play", "speed": 0.5})`  
`motion_results({"do": "playback", "action": "seek", "time": 1.2})`  

### motion_simulate
*Simular movimiento* · acción sobre archivos o el historial; cálculo largo (trabajo)

Simula el ensamble con física real desde la posición actual: gravedad, masas, choques, fricción, límites y motores. Las piezas sin junta caen libres; `anchors` sujeta la base. Da valores finales, picos de fuerza (N) y par (N·m) por junta, contactos y avisos. `passed_through`: parejas que se atravesaron sin frenarse; si hay, el recorrido real acaba ahí. El documento no cambia: para dejar las piezas donde acabaron, motion_results(do="apply"). Cómo evoluciona un dato: motion_results(do="series"). `ignored_contacts`: parejas que ya se tocan en su junta y guía ella. `contact_error_mm`: error de las formas de choque exactas; `approximate_contacts`: piezas sin esa cota. `teeth`: lo que aguantan los dientes. Son cuerpos rígidos: orienta, no certifica.

- `duration` (número; de 0 a 120; por defecto `3.0`): s de tiempo simulado
- `gravity` (3 × número; por defecto `[0.0, 0.0, -9.81]`): m/s² en el mundo; Z apunta hacia arriba
- `floor` (sí/no; por defecto `true`): Suelo horizontal con fricción
- `floor_z` (número): Altura del suelo, mm. Si falta: 0, o la pieza más baja si está por debajo
- `anchors` (lista de texto): Piezas clavadas en el sitio durante esta simulación, sin crear juntas
- `motors` (sí/no; por defecto `true`): Usar los motores activados de las juntas
- `targets` (lista de objeto): Objetivos para esta simulación; mandan sobre los motores de las juntas
  - `joint`* (texto)
  - `kind` (`position` / `velocity` / `torque`): Si falta, el del motor de la junta, o position
  - `value` (número): Objetivo constante: grados o mm; grados/s o mm/s; N·m o N. Se alcanza con una rampa suave
  - `points` (lista de objeto): Objetivo en el tiempo; entre puntos se interpola en línea recta
    - `t`* (número; mín. 0): s
    - `value`* (número)
  - `max_force` (número; mín. 0): Esfuerzo máximo, N·m o N
- `ramp` (número; de 0 a 10; por defecto `0.4`): s que tarda un objetivo constante en alcanzarse
- `loads` (lista de objeto): Fuerzas externas sobre piezas
  - `part`* (texto)
  - `force` (3 × número): N, en el mundo, aplicada en `point`
  - `point` (3 × número): Dónde empuja la fuerza: punto del mundo con las piezas como están ahora, mm. Sigue a la pieza. Vacío = su centro de masas
  - `torque` (3 × número): N·m, en el mundo
  - `start` (número; mín. 0): s
  - `end` (número): s
- `initial` (lista de objeto): Velocidades iniciales; las posiciones iniciales son las actuales
  - `joint`* (texto)
  - `velocity`* (número): Velocidad inicial, grados/s o mm/s
- `clutches` (lista de objeto): Embragues de joints(do="clutch") que se aprietan o sueltan en marcha; los demás siguen como están
  - `clutch`* (texto)
  - `points`* (lista de objeto): Cuánto se aprieta en el tiempo, de 0 a 1
    - `t`* (número; mín. 0): s
    - `value`* (número; de 0 a 1)
- `shift` (objeto): Caja automática: qué embragues lleva cada marcha y cuándo cambia
  - `joint`* (texto): Junta cuya velocidad decide el cambio: la salida
  - `input` (texto): Junta de entrada: con ella se mide la relación de cada marcha
  - `gears`* (lista de objeto): En orden. Una sola = marcha fija
    - `name`* (texto)
    - `clutches` (lista de texto): Los que van apretados; los demás, sueltos
    - `up` (número; mín. 0): Pasa a la siguiente desde esta velocidad de `joint`, grados/s
    - `down` (número; mín. 0): Vuelve a la anterior por debajo de esta; menor que el `up` de la anterior
  - `seconds` (número; de 0 a 5): Lo que tarda en apretar del todo
  - `release` (número; de 0 a 5): Lo que tarda en soltar; vacío = la cuarta parte
  - `start` (número; mín. 0): s que se queda en la primera de la lista
- `stop_when` (lista de objeto): Termina antes si se cumple cualquiera
  - `joint`* (texto)
  - `channel` (`value` / `velocity` / `force` / `torque` / `motor`)
  - `above` (número)
  - `below` (número)
- `draft` (sí/no; por defecto `false`): Borrador: formas de choque simplificadas y paso doble. Más rápido y menos exacto
- `fps` (entero; de 10 a 240; por defecto `60`): Fotogramas guardados por segundo
- `timestep_ms` (número; de 0.05 a 5): Paso de cálculo; por defecto 0,5 ms; 1 en borrador
- `title` (texto)

`motion_simulate({"duration": 2})`  
`motion_simulate({"duration": 3, "anchors": ["p_base"], "targets": [{"joint": "j_jaw", "kind": "position", "points": [{"t": 0, "value": 0}, {"t": 2, "value": -30}]}]})`  

## Pasos de armado

### steps(do="bom")
*Lista de materiales* · acción sobre archivos o el historial

Lista de materiales en orden de montaje: las piezas con la misma forma y material van en una sola fila, con cantidad, material, medidas de su caja (mm), masa (g) y cómo se consigue (`supply`: buy, print, cut, make o null si no se ha decidido). `assumed` marca las masas estimadas porque falta el material o el sólido no es cerrado. `cables` son los cables y mangueras, con su largo de corte (mm, holgura incluida). Con `csv` devuelve también `url` para descargar el archivo.

- `csv` (sí/no; por defecto `false`): Guarda además un archivo CSV en la carpeta de exportes
- `separator` (`;` / `,`; por defecto `";"`): ; con coma decimal, como Excel en español; , con punto decimal
- `parts` (lista de texto): Limitar a estas piezas

`steps({"do": "bom"})`  
`steps({"do": "bom", "csv": true})`  

### steps(do="create")
*Crear paso* · modifica el proyecto; se deshace con project_history(do="undo")

Añade un paso de armado: qué piezas se colocan, por dónde entran y con qué herramienta. No comprueba choques: ejecuta steps(do="verify") después. Para generar todos los pasos de una vez usa steps(do="propose").

- `title`* (texto): Qué se hace, en imperativo: «Atornilla la tapa»
- `parts` (lista de texto): Piezas que se colocan. Las iguales pueden ir juntas. Vacío solo si el paso tiende cables
- `description` (texto; por defecto `""`)
- `action` (`place` / `insert` / `screw` / `snap` / `press` / `glue` / `other`; por defecto `"place"`): screw, press y snap colocan sus piezas de una en una; las demás, a la vez
- `path` (lista de objeto): Recorrido de entrada: desplazamientos respecto a la posición montada, del punto de partida al final. Posición en mm en los ejes del mundo y giro [x,y,z,w] alrededor del centro de la pieza. [{'position':[0,0,80]}] la baja 80 mm. Vacío = aparece en su sitio
  - `position` (3 × número)
  - `quat` (4 × número): Cuaternión unitario [x, y, z, w]
- `turns` (número; de 0 a 200; por defecto `0.0`): Vueltas alrededor de `axis` al final del recorrido, como una rosca a derechas
- `axis` (3 × número): Dirección del tornillo en el mundo; el sentido se deduce del recorrido
- `tool` (texto): Herramienta, con su medida
- `gesture` (`none` / `pinch` / `grip` / `twist` / `uncap` / `press`; por defecto `"none"`): Gesto de las manos animadas
- `duration` (número; de 0 a 60; por defecto `1.2`): s que dura la animación de cada pieza
- `cables` (lista de texto): Cables o mangueras que se tienden en este paso
- `index` (entero; mín. 0): Posición en la lista, desde 0; si falta, al final

`steps({"do": "create", "title": "Coloca la tapa", "parts": ["p_1a2b3c4d"], "path": [{"position": [0, 0, 60]}], "gesture": "grip"})`  
`steps({"do": "create", "title": "Atornilla la tapa", "parts": ["p_5e6f7a8b", "p_9c0d1e2f"], "action": "screw", "path": [{"position": [0, 0, 40]}], "turns": 8, "axis": [0, 0, 1], "tool": "Llave Allen de 4 mm", "gesture": "twist"})`  

### steps(do="delete")
*Borrar pasos* · modifica el proyecto; se deshace con project_history(do="undo")

Borra pasos. Las piezas no se tocan.

- `steps`* (lista de texto)

`steps({"do": "delete", "steps": ["s_1a2b3c4d"]})`  

### steps(do="list")
*Listar pasos* · consulta

Pasos en orden, con sus piezas, sus cables y el estado de su última comprobación: ok, collides, stale (el diseño, el paso o lo colocado antes cambió desde entonces; `why` dice qué) o unverified. También las piezas que ningún paso coloca.


### steps(do="propose")
*Proponer pasos* · acción sobre archivos o el historial; cálculo largo (trabajo)

Genera el orden de armado y la entrada de cada pieza a partir de la geometría: desmonta el conjunto pieza a pieza buscando salidas rectas sin choques, y lo invierte. Agrupa tornillos iguales que entran a la vez en la misma zona. Reconoce los tornillos por su nombre. Lo que no entra pieza a pieza va como conjunto, con su orden de mesa en la descripción. Límites: solo prueba salidas en línea recta (ejes del mundo y de sus cilindros) y no piensa en estabilidad, piezas flexibles ni acceso de la herramienta; revisa los títulos y el orden. Las piezas que no encuentran salida van en `stuck`, sin trayectoria.

- `parts` (lista de texto): Limitar a estas piezas; si falta, todas las visibles
- `tolerance_mm` (número; de 0 a 5; por defecto `0.3`): Solape medio admitido como ajuste
- `step_mm` (número; de 0.2 a 20; por defecto `2.0`): Avance entre comprobaciones
- `apply` (sí/no; por defecto `true`): Sustituye los pasos actuales (se puede deshacer); false = solo devuelve la propuesta

`steps({"do": "propose"})`  
`steps({"do": "propose", "apply": false})`  

### steps(do="reorder")
*Reordenar pasos* · modifica el proyecto; se deshace con project_history(do="undo")

Mueve un paso a otra posición de la lista. El orden importa: cada pieza se comprueba contra las colocadas antes.

- `step`* (texto)
- `index`* (entero; mín. 0): Posición nueva, desde 0

`steps({"do": "reorder", "step": "s_1a2b3c4d", "index": 0})`  

### steps(do="show")
*Enseñar un paso* · cambia la vista; no entra en el historial

Lleva al usuario al banco Armar y le enseña un paso animado, o todos seguidos desde el primero.

- `step` (texto): Paso; si falta, el primero
- `play` (sí/no; por defecto `true`): Reproduce desde ese paso; false = lo enseña terminado y quieto

`steps({"do": "show", "step": "s_1a2b3c4d"})`  
`steps({"do": "show"})`  

### steps(do="update")
*Editar paso* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia solo los campos enviados de un paso.

- `step`* (texto)
- `title` (texto)
- `parts` (lista de texto)
- `cables` (lista de texto): Cables que se tienden en este paso
- `description` (texto)
- `action` (`place` / `insert` / `screw` / `snap` / `press` / `glue` / `other`)
- `path` (lista de objeto): Recorrido de entrada: desplazamientos respecto a la posición montada, del punto de partida al final. Posición en mm en los ejes del mundo y giro [x,y,z,w] alrededor del centro de la pieza. [{'position':[0,0,80]}] la baja 80 mm. Vacío = aparece en su sitio
  - `position` (3 × número)
  - `quat` (4 × número): Cuaternión unitario [x, y, z, w]
- `turns` (número; de 0 a 200): Vueltas alrededor de `axis` al final del recorrido, como una rosca a derechas
- `axis` (3 × número): Envía null para quitarlo
- `tool` (texto): Envía null para quitarla
- `gesture` (`none` / `pinch` / `grip` / `twist` / `uncap` / `press`)
- `duration` (número; de 0 a 60): s

`steps({"do": "update", "step": "s_1a2b3c4d", "path": [{"position": [0, 0, 120]}, {"position": [0, 0, 40]}]})`  
`steps({"do": "update", "step": "s_1a2b3c4d", "tool": null})`  

### steps(do="verify")
*Comprobar pasos* · acción sobre archivos o el historial; cálculo largo (trabajo)

Recorre la trayectoria de cada paso contra las piezas colocadas antes y dice cuáles chocan, dónde (`at`, mm en el mundo), cuánto (`depth_mm`, `volume_mm3`) y a qué distancia del final. El solape que las piezas ya tienen montadas (roscas sin dibujar, ajustes a presión) se descuenta y se lista en `assembled_overlaps`. Un anillo elástico con acción snap se prueba cerrado o abierto lo que admiten su corte y su material: `elastic_rings` dice cuánto y con qué tensión. Límites: mira posiciones cada `step_mm`, usa mallas con error de décimas y no comprueba si caben la mano o la herramienta. No modifica los pasos.

- `steps` (lista de texto): Pasos que comprobar; si falta, todos
- `tolerance_mm` (número; de 0 a 5; por defecto `0.3`): Solape medio que se admite como ajuste u holgura de la malla
- `step_mm` (número; de 0.2 a 20; por defecto `1.5`): Avance entre comprobaciones; lo más fino que eso puede escaparse

`steps({"do": "verify"})`  
`steps({"do": "verify", "steps": ["s_1a2b3c4d"], "step_mm": 0.5})`  

## Manos

### hands(do="plan")
*Cómo cogen las manos* · consulta

Dónde pone la animación las manos en un paso: cuántas, por qué lado llegan, qué abertura hace falta (`width_mm`) y qué toca cada dedo, en mm del mundo y con la pieza en su sitio. Es animación guiada, no agarre físico: no calcula fuerza ni estabilidad. `clash_mm` es cuánto se metería la mano dibujada en lo ya montado (aproximado): hasta 8 mm es un roce normal del dibujo; por encima hay aviso y puede que tampoco quepa una mano de verdad. `scale` es el tamaño con que se dibuja la mano frente a una de adulto (menos de 1 en conjuntos pequeños): si es menor que 1, una mano real ocupa más. Sin parámetros devuelve `steps`, un resumen de cada paso con su peor `clash_mm`. Para cambiar el gesto de un paso usa steps(do="update") con `gesture`.

- `step` (texto): Paso de armado; si falta, usa `parts` tal como están montadas. Sin ninguno de los dos, resumen de todos los pasos
- `parts` (lista de texto): Limitar a estas piezas; vacío = todas las del paso
- `gesture` (`none` / `pinch` / `grip` / `twist` / `uncap` / `press`): Probar otro gesto sin cambiar el paso. pinch = pinzar con dos dedos; grip = sujetar; twist = girar entre los dedos; press = presionar; uncap = destapar; none = se elige según la pieza

`hands({"do": "plan"})`  
`hands({"do": "plan", "step": "s_1a2b3c4d"})`  
`hands({"do": "plan", "parts": ["p_1a2b3c4d"], "gesture": "pinch"})`  

### hands(do="preview")
*Enseñar un gesto* · cambia la vista; no entra en el historial

Enseña una vez, sobre una pieza donde está montada, cómo la coge una mano con ese gesto. No mueve la pieza ni cambia el proyecto. Es animación guiada, no agarre físico. Sirve para elegir el `gesture` de un paso antes de guardarlo.

- `part`* (texto)
- `gesture` (`none` / `pinch` / `grip` / `twist` / `uncap` / `press`; por defecto `"none"`): pinch = pinzar con dos dedos; grip = sujetar; twist = girar entre los dedos; press = presionar; uncap = destapar; none = se elige según la pieza

`hands({"do": "preview", "part": "p_1a2b3c4d", "gesture": "twist"})`  

### hands(do="show")
*Mostrar u ocultar las manos* · cambia la vista; no entra en el historial

Enseña u oculta las manos animadas del banco Armar. Son una guía visual sincronizada con los pasos, no una simulación de agarre.

- `visible`* (sí/no)

`hands({"do": "show", "visible": false})`  

## Guía de construcción

### guide(do="accept")
*Aceptar las propuestas* · modifica el proyecto; se deshace con project_history(do="undo")

Convierte en decisión las propuestas de guide(do="propose"): todas, o solo las de `parts`. Las piezas ya decididas no cambian. Se puede deshacer.

- `parts` (lista de texto): Vacío = todas las que no se han decidido

`guide({"do": "accept"})`  
`guide({"do": "accept", "parts": ["p_1a2b3c4d"]})`  

### guide(do="assign")
*Decidir cómo se consigue* · modifica el proyecto; se deshace con project_history(do="undo")

Decide si unas piezas se compran, se imprimen, se cortan o se hacen de otro modo. Acepta muchas a la vez. Con «buy» no hace falta material.

- `parts`* (lista de texto): Una o varias piezas
- `supply`* (`buy` / `print` / `cut` / `make`): buy = comprar hecha, print = imprimir, cut = cortar de plancha, barra o tubo, make = otro proceso (mecanizar, doblar, encargar); null = volver a «sin decidir»

`guide({"do": "assign", "parts": ["p_1a2b3c4d", "p_5e6f7a8b"], "supply": "buy"})`  
`guide({"do": "assign", "parts": ["p_9c0d1e2f"], "supply": "print"})`  

### guide(do="get")
*Leer la guía de construcción* · consulta

La guía de construcción en datos: `groups` (buy, print, cut, make, undecided) con cantidades, material, medidas de la caja (mm) y masa (g); `cables`; `tools`; `steps` en orden; `fits` y `findings` que ya constan; `missing`, lo que falta por saber; y `edition`, si la copia impresa quedó desfasada. Se calcula en el momento con lo que hay en el proyecto. `proposal` es una propuesta automática sin confirmar: dilo así. Para leerla de corrido usa guide(do="read").


### guide(do="illustrate")
*Crear las imágenes de los pasos* · acción sobre archivos o el historial; cálculo largo (trabajo)

Dibuja una imagen por paso para la guía: la pieza que entra, en color, y lo ya montado, en gris. La hace el visor si hay una ventana abierta en el banco Armar; si no, el servidor. Se guardan con el proyecto y la guía avisa cuando dejan de corresponder al diseño.

- `steps` (lista de texto): Pasos que redibujar aunque estén al día; vacío = los que no tienen imagen o cambiaron
- `again` (sí/no; por defecto `false`): Redibuja todos

`guide({"do": "illustrate"})`  
`guide({"do": "illustrate", "again": true})`  

### guide(do="issue")
*Registrar la copia impresa* · acción sobre archivos o el historial

Anota que se imprimió o entregó la guía tal como está ahora. Desde entonces, guide(do="get") dice en `edition` si el diseño cambió y qué, para no construir con un papel viejo. El código de edición sale también en el papel.


### guide(do="mark")
*Marcar como hecho* · modifica el proyecto; se deshace con project_history(do="undo")

Marca lo que ya está en la mesa: piezas conseguidas, cables cortados o pasos montados. Se guarda cómo era en ese momento, así que si el diseño cambia después la guía avisa («changed») de que quizá haya que repetirlo. Márcalo solo si la persona dice que está hecho.

- `parts` (lista de texto): Piezas ya compradas, impresas o cortadas
- `steps` (lista de texto): Pasos ya montados
- `cables` (lista de texto): Cables ya cortados
- `done` (sí/no; por defecto `true`): false quita la marca

`guide({"do": "mark", "parts": ["p_1a2b3c4d"]})`  
`guide({"do": "mark", "steps": ["s_1a2b3c4d"], "done": false})`  

### guide(do="propose")
*Proponer cómo se consigue* · consulta

Propone cómo conseguir las piezas sin decidir, con su motivo: por el nombre (tornillos = comprar), el material (plásticos = imprimir) o la forma (grosor constante = cortar). No cambia nada. `without_proposal` son las que no dan pistas. Se aplican con guide(do="accept"), o con guide(do="assign") si no estás de acuerdo.

- `parts` (lista de texto): Vacío = todas las que no se han decidido

`guide({"do": "propose"})`  

### guide(do="read")
*Leer la guía en texto* · consulta

La guía entera como un texto en Markdown: compra, impresión, corte, herramientas, pasos, avisos y lo que falta por decidir. Es la forma más corta de saber cómo se fabrica y se monta el proyecto. Casillas: [x] hecho, [-] en parte, [!] cambió después de marcarlo.


### guide(do="set_intro")
*Escribir la introducción* · modifica el proyecto; se deshace con project_history(do="undo")

Texto libre al principio de la guía: qué es, precauciones, preparativos.

- `text`* (texto): Lo que hay que saber antes de empezar. Vacío lo quita

`guide({"do": "set_intro", "text": "Lima los bordes de las piezas cortadas antes de montar."})`  

### guide(do="set_purchase")
*Datos de compra* · modifica el proyecto; se deshace con project_history(do="undo")

Anota cómo comprar unas piezas y las marca como «comprar». Cambia solo los campos enviados; un texto vacío lo borra. Escribe únicamente datos que consten: nunca precios, existencias ni tiendas supuestas.

- `parts`* (lista de texto): Piezas iguales que se compran con el mismo dato
- `spec` (texto): Lo que basta para comprarla: «Tornillo ISO 4762 M6×40, 8.8, cincado»
- `supplier` (texto): Solo si alguien lo ha dicho; no lo inventes
- `reference` (texto): Referencia del proveedor o del fabricante
- `url` (texto): Enlace http o https. Texto vacío lo quita

`guide({"do": "set_purchase", "parts": ["p_1a2b3c4d", "p_5e6f7a8b"], "spec": "Tornillo ISO 4762 M6×40, 8.8, cincado"})`  

### guide(do="show")
*Enseñar la guía* · cambia la vista; no entra en el historial

Abre la guía de construcción en la pantalla del usuario, en el banco Armar, lista para leer o imprimir.


## Fabricación

### making(do="get")
*Leer cómo se fabrica* · consulta

Plan de fabricación de cada pieza, deducido de su forma: `process` (print, mill, turn, laser, saw o buy) y por qué; `stock`, el material de partida (mm); `operations` en orden, con herramienta, lado por el que se entra y agujeros con diámetro y profundidad; `options`, qué otros procesos sirven; y `warnings`: caras a las que no llega la herramienta, rincones vivos, agujeros muy hondos. `proposal` es una propuesta sin confirmar: dilo así. Es orientativo: no conoce tolerancias, roscas ni la máquina, y no da tiempos ni precios.

- `parts` (lista de texto): Vacío = todas; las iguales van juntas

`making({"do": "get"})`  
`making({"do": "get", "parts": ["p_1a2b3c4d"]})`  

### making(do="set_operations")
*Escribir las operaciones* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia la lista de operaciones de una pieza: sus textos, el orden o pasos a mano que el plan no puede deducir (roscas, acabados). Parte de making(do="get"). Los agujeros de cada operación «drill» se rellenan solos con los que se abren por ese lado. Escribe solo lo que conste.

- `parts`* (lista de texto): Piezas iguales
- `operations`* (lista de objeto): La lista entera, en orden. Vacía = volver a la propuesta automática
  - `op`* (`mill` / `drill` / `turn` / `print` / `laser` / `saw` / `hand`): hand = trabajo a mano: roscar, lijar, pintar, pegar
  - `from` (`+x` / `-x` / `+y` / `-y` / `+z` / `-z`): Lado por el que entra la herramienta, en los ejes de `frame`
  - `title`* (texto)
  - `note` (texto): Qué hacer, en frases cortas
  - `tool` (texto)

`making({"do": "set_operations", "parts": ["p_1a2b3c4d"], "operations": [{"op": "mill", "from": "+z", "title": "Fresar por arriba"}, {"op": "hand", "title": "Roscar M6", "tool": "Macho M6", "note": "Con aceite, media vuelta adelante y un cuarto atrás."}]})`  

### making(do="set_process")
*Decidir el proceso* · modifica el proyecto; se deshace con project_history(do="undo")

Decide cómo se fabrican unas piezas y rehace sus operaciones. También actualiza la guía de construcción (imprimir, cortar o fabricar). Si la forma no sale con ese proceso, se niega y explica por qué: mira `options` en making(do="get").

- `parts`* (lista de texto): Una o varias piezas
- `process`* (`print` / `mill` / `turn` / `laser` / `saw`): print = imprimir, mill = fresar de un bloque, turn = tornear de barra, laser = cortar de plancha, saw = cortar de barra. Para comprarla usa guide(do="assign") con buy

`making({"do": "set_process", "parts": ["p_1a2b3c4d"], "process": "turn"})`  

### making(do="show")
*Enseñar la fabricación* · cambia la vista; no entra en el historial

Abre el banco Fabricación en la pantalla del usuario y reproduce cómo se hace una pieza, desde el bloque en bruto. La animación es ilustrada.

- `part` (texto): Vacío = la primera que se fabrica
- `operation` (entero; mín. 1; por defecto `1`): Número de operación
- `play` (sí/no; por defecto `true`): Reproducir la animación
- `all` (sí/no; por defecto `false`): Todo seguido: cada pieza y, al acabar, el ensamblado ahí mismo

`making({"do": "show"})`  
`making({"do": "show", "part": "p_1a2b3c4d", "operation": 2})`  
`making({"do": "show", "all": true})`  

## Cableado físico

### cables(do="add_point")
*Añadir punto al cable* · modifica el proyecto; se deshace con project_history(do="undo")

Añade un punto por el que pasa el cable, por ejemplo para rodear una pieza o apoyarlo en ella.

- `part` (texto): Pieza a la que va pegado; vacío = fijo en el mundo
- `point` (3 × número): mm, en los ejes propios de la pieza. Alternativa: `at`, o solo `face` para usar su centro
- `at` (3 × número): mm, en el mundo, con la pieza donde está ahora
- `face` (texto): Cara sobre la que está
- `rest` (sí/no; por defecto `false`): El punto está sobre la superficie: se levanta medio diámetro para que el cable quede apoyado y no enterrado
- `clamp` (sí/no; por defecto `false`): Hay una sujeción: por ahí el cable no corre
- `name` (texto; por defecto `""`)
- `cable`* (texto)
- `index` (entero; mín. 0): Posición que ocupará, desde 0. Vacío = entre los dos puntos más cercanos

`cables({"do": "add_point", "cable": "c_1a2b3c4d", "part": "p_5e6f7a8b", "at": [20, 10, 62], "rest": true})`  

### cables(do="check")
*Comprobar cables* · consulta

Avisos de cada cable, del más grave al más leve, con dónde mirar (`at`, mm) y qué hacer (`fix`): lost = se borró la pieza de un punto; bend = se dobla por debajo de su radio mínimo; crosses = atraviesa una pieza (postura actual); overlaps = se mete dentro de otro cable; stretch = una junta lo estira en algún punto de su recorrido (`missing_mm`); slack = lo afloja mucho; bend_moving = una junta lo dobla de más. `slack_needed` es la holgura mínima para que ninguna junta lo estire (0.08 = 8 %). Que no haya avisos no garantiza que el cable aguante.

- `cables` (lista de texto): Vacío = todos

`cables({"do": "check"})`  
`cables({"do": "check", "cables": ["c_1a2b3c4d"]})`  

### cables(do="create")
*Trazar cable* · modifica el proyecto; se deshace con project_history(do="undo")

Traza un cable, una manguera o un tubo por puntos pegados a las piezas: las sigue cuando se mueven. Es solo el recorrido físico, sin conexiones eléctricas. No puede atravesar una parte sólida: rodéala o pásalo por un hueco. Tampoco meterse en otro cable: van lado a lado o comparten la punta. Los ids de cara están en project_get_state con faces=true. Devuelve longitud y radio menor (mm), calculados, y el largo de corte con holgura. Después usa cables(do="check"): dice si se dobla de más, atraviesa una pieza o alguna junta lo estira.

- `points`* (lista de objeto): Del origen al destino. El cable pasa por todos con una curva suave
  - `part` (texto): Pieza a la que va pegado; vacío = fijo en el mundo
  - `point` (3 × número): mm, en los ejes propios de la pieza. Alternativa: `at`, o solo `face` para usar su centro
  - `at` (3 × número): mm, en el mundo, con la pieza donde está ahora
  - `face` (texto): Cara sobre la que está
  - `rest` (sí/no): El punto está sobre la superficie: se levanta medio diámetro para que el cable quede apoyado y no enterrado
  - `clamp` (sí/no): Hay una sujeción: por ahí el cable no corre
  - `name` (texto)
- `diameter`* (número; de 0 a 500): Diámetro exterior, mm
- `name` (texto; por defecto `""`)
- `kind` (`cable` / `hose` / `tube`; por defecto `"cable"`): cable, hose = manguera, tube = tubo
- `min_bend_radius` (número; de 0 a 5000): Radio mínimo de curvatura al eje, mm, de la hoja del fabricante. Vacío = se supone (4 diámetros en cables, 6 en mangueras y tubos) y queda marcado como supuesto
- `slack` (número; de 0 a 1; por defecto `0.05`): Holgura que se añade a la longitud: 0.05 = 5 %
- `color` (texto; por defecto `"#2b2f33"`)
- `spec` (texto; por defecto `""`): Tipo o referencia para comprarlo. No lo inventes
- `step` (texto): Paso de armado en que se tiende

`cables({"do": "create", "name": "Cable del motor", "diameter": 5, "min_bend_radius": 25, "points": [{"part": "p_1a2b3c4d", "face": "f_11aa22bb"}, {"part": "p_5e6f7a8b", "at": [40, 0, 62], "rest": true, "clamp": true}, {"part": "p_9c0d1e2f", "point": [0, 0, 8]}]})`  

### cables(do="delete")
*Borrar cable* · modifica el proyecto; se deshace con project_history(do="undo")

Borra cables y los quita de sus pasos. Un paso que solo tendía ese cable también se borra. Se puede deshacer.

- `cables`* (lista de texto)

`cables({"do": "delete", "cables": ["c_1a2b3c4d"]})`  

### cables(do="lay_circuit")
*Cablear el circuito* · modifica el proyecto; se deshace con project_history(do="undo"); cálculo largo (trabajo)

Tiende los cables de verdad de las conexiones del circuito: salen de cada pin con su color, rodean las piezas, pasan por los huecos y van por lo más escondido. Los componentes tienen que ser piezas del montaje. Es un recorrido propuesto: míralo y arréglalo con set_point. `warnings` son los avisos de cables(do="check"); `alone`, las que no tienen por dónde pasar: ábreles un hueco y repite.

- `wires` (lista de texto): Conexiones del circuito que se tienden. Vacío = todas las que no tienen cable
- `diameter` (número; de 0.3 a 10; por defecto `1.5`): Diámetro exterior, mm
- `slack` (número; de 0 a 1; por defecto `0.08`): Holgura mínima; donde una junta lo estira, se sube sola
- `steps` (sí/no; por defecto `true`): Los reparte en pasos de armado, uno por cada par de componentes
- `after` (texto): Paso tras el que van. Vacío = cuando ya están todos los componentes atornillados
- `redo` (sí/no; por defecto `false`): Rehace también los que ya estaban tendidos

`cables({"do": "lay_circuit"})`  
`cables({"do": "lay_circuit", "wires": ["w1", "w2"]})`  

### cables(do="list")
*Listar cables* · consulta

Cables con sus puntos (`at` = mm en el mundo ahora mismo), longitud actual, radio menor, largo de corte (`cut_mm`: longitud montado más holgura) y puntos perdidos porque se borró su pieza. Para los avisos usa cables(do="check").


### cables(do="remove_point")
*Quitar punto del cable* · modifica el proyecto; se deshace con project_history(do="undo")

Quita un punto del recorrido. Tienen que quedar al menos dos.

- `cable`* (texto)
- `index`* (entero; mín. 0): Punto, desde 0

`cables({"do": "remove_point", "cable": "c_1a2b3c4d", "index": 2})`  

### cables(do="set_point")
*Mover punto del cable* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia un punto: lo lleva a otro sitio (`at`, `point` o `face`), a otra pieza (`part`), o solo pone o quita su sujeción (`clamp`) o su nombre. Lo que no se envía no cambia; sin `part`, sigue en la suya. `part` null con `at` lo deja fijo en el mundo.

- `part` (texto): Pieza a la que va pegado; vacío = fijo en el mundo
- `point` (3 × número): mm, en los ejes propios de la pieza. Alternativa: `at`, o solo `face` para usar su centro
- `at` (3 × número): mm, en el mundo, con la pieza donde está ahora
- `face` (texto): Cara sobre la que está
- `rest` (sí/no; por defecto `false`): El punto está sobre la superficie: se levanta medio diámetro para que el cable quede apoyado y no enterrado
- `clamp` (sí/no; por defecto `false`): Hay una sujeción: por ahí el cable no corre
- `name` (texto; por defecto `""`)
- `cable`* (texto)
- `index`* (entero; mín. 0): Punto, desde 0

`cables({"do": "set_point", "cable": "c_1a2b3c4d", "index": 1, "at": [40, 0, 70]})`  
`cables({"do": "set_point", "cable": "c_1a2b3c4d", "index": 1, "clamp": true})`  

### cables(do="set_step")
*Poner el cable en un paso* · modifica el proyecto; se deshace con project_history(do="undo")

Dice en qué paso de armado se tiende un cable: aparece en ese paso, en la animación y en la guía. Un cable está en un solo paso.

- `cable`* (texto)
- `step` (texto): Paso existente en que se tiende. Vacío = crea un paso propio al final
- `remove` (sí/no; por defecto `false`): Solo lo quita del paso en que está

`cables({"do": "set_step", "cable": "c_1a2b3c4d", "step": "s_1a2b3c4d"})`  
`cables({"do": "set_step", "cable": "c_1a2b3c4d"})`  

### cables(do="show")
*Enseñar un cable* · cambia la vista; no entra en el historial

Lleva al usuario al banco Ensamblar y le abre un cable, resaltado y encuadrado.

- `cable`* (texto)

`cables({"do": "show", "cable": "c_1a2b3c4d"})`  

### cables(do="update")
*Editar cable* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia solo los campos enviados de un cable. Para tocar un punto suelto usa cables(do="set_point").

- `cable`* (texto)
- `name` (texto)
- `kind` (`cable` / `hose` / `tube`)
- `diameter` (número; de 0 a 500): mm
- `min_bend_radius` (número; de 0 a 5000): mm
- `slack` (número; de 0 a 1): 0.05 = 5 %
- `color` (texto)
- `spec` (texto)
- `points` (lista de objeto): Sustituye el recorrido entero
  - `part` (texto): Pieza a la que va pegado; vacío = fijo en el mundo
  - `point` (3 × número): mm, en los ejes propios de la pieza. Alternativa: `at`, o solo `face` para usar su centro
  - `at` (3 × número): mm, en el mundo, con la pieza donde está ahora
  - `face` (texto): Cara sobre la que está
  - `rest` (sí/no): El punto está sobre la superficie: se levanta medio diámetro para que el cable quede apoyado y no enterrado
  - `clamp` (sí/no): Hay una sujeción: por ahí el cable no corre
  - `name` (texto)

`cables({"do": "update", "cable": "c_1a2b3c4d", "min_bend_radius": 30, "slack": 0.1})`  

## Electrónica

### electronics(do="apply")
*Montar el circuito* · modifica el proyecto; se deshace con project_history(do="undo")

Pone, cambia o quita componentes, conexiones y programas en un solo paso de deshacer. Devuelve los avisos de montaje: arréglalos antes de encender. Vale también con la simulación en marcha: quitar un cable es soltarlo. Después: firmware(do="compile") para ver errores, electronics(do="start") para encender y electronics(do="read") para comprobar qué hace.

- `components` (objeto): Identificador → componente. Los que ya existen se cambian
- `wires` (objeto): Identificador → {from, to}. Cada extremo es componente.PIN
- `programs` (objeto): Identificador de la placa → programa
- `types` (objeto): Tipos propios: identificador → ficha como las del catálogo. `kind`: servo, motor, battery, driver o sensor
- `remove` (lista de texto): Componentes, cables o tipos que se quitan
- `replace` (sí/no; por defecto `false`): Empezar de cero

`electronics({"do": "apply", "components": {"uno": {"type": "arduino_uno"}, "servo": {"type": "servo_sg90", "drives": {"joint": "j_arm", "offset": -90}}}, "wires": {"w1": {"from": "uno.5V", "to": "servo.VCC"}, "w2": {"from": "uno.GND", "to": "servo.GND"}, "w3": {"from": "uno.D9", "to": "servo.SIG"}}})`  
`electronics({"do": "apply", "remove": ["w3"]})`  

### electronics(do="board_check")
*Comprobar pistas y cobre* · consulta; cálculo largo (trabajo)

Caída de tensión y calor del cobre de la placa importada, o sus señales rápidas (`rise_ns`), con avisos. Los avisos dicen red, sitio y ancho necesario. Con `rise_ns`: impedancia, retardo, rebote y desajuste de pares. Borrador: IPC-2221, sin interferencias. Sin corrientes no hay caídas ni calor.

- `copper_oz` (número; de 0 a 20; por defecto `1.0`): Cobre, onzas
- `temperature_C` (número; de -40 a 200; por defecto `20.0`): Cobre, °C
- `supply_V` (número; de 0 a 1000; por defecto `5.0`): Alimentación, V
- `max_rise_C` (número; de 0 a 200; por defecto `20.0`): Subida admitida, °C
- `currents` (objeto): A por componente.PIN o red. Vacío = los de la simulación
- `mesh_mm` (número; de 0 a 20): Celda de las zonas, mm
- `refine` (sí/no; por defecto `true`): Repite con media celda
- `rise_ns` (número; de 0.005 a 1000): Flanco, ns: mira solo señales rápidas
- `nets` (lista de texto): Redes rápidas; vacío, todas
- `driver_ohm` (número; de 0 a 10000; por defecto `25.0`): Resistencia de quien manda

`electronics({"do": "board_check", "currents": {"VCC": 1.0}})`  

### electronics(do="catalog")
*Catálogo de componentes* · consulta

Los componentes que se pueden simular. Sin `types`, la lista: nombre, clase y pines. Antes de cablear, pide la ficha de los que uses: dice qué es cada pin, dónde está el origen, hacia dónde mira y qué cifras son supuestas (`assumed`). `devices` son las piezas sueltas de electronics(do="transient"), con sus cifras.

- `types` (lista de texto): Fichas enteras de estos: pines, propiedades, medidas y fuentes. Vacío = la lista

`electronics({"do": "catalog"})`  
`electronics({"do": "catalog", "types": ["servo_sg90", "hc_sr04"]})`  

### electronics(do="figures")
*Cifras de las piezas* · modifica el proyecto; se deshace con project_history(do="undo")

Sin parámetros, lista las cifras supuestas y su hoja. Con `part`, `figures`, `url` y `page`: solo lo leído, nunca de memoria; vale para las iguales y se recuerda para otras placas.

- `part` (texto)
- `figures` (objeto): Cifra → valor sin prefijos (V, A, F)
- `url` (texto)
- `page` (texto)
- `package` (texto; por defecto `""`)

`electronics({"do": "figures"})`  
`electronics({"do": "figures", "part": "BC547C", "figures": {"hfe": 520}, "url": "https://www.onsemi.com/pdf/datasheet/bc546-d.pdf", "page": "p. 2"})`  

### electronics(do="get")
*Ver el circuito* · consulta

El circuito entero: componentes, conexiones, programas, avisos y última compilación.


### electronics(do="import_board")
*Importar placa de KiCad* · modifica el proyecto; se deshace con project_history(do="undo")

Trae una placa .kicad_pcb y su .kicad_sch: contorno y agujeros como pieza; componentes, redes y pistas al circuito. Repetirlo actualiza sin perder programas ni añadidos. `unmodeled`: lo que entra conectado pero no se simula; `assumed`: lo supuesto. Para encenderla sin Arduino, une una fuente (`supply`) a sus redes y usa electronics(do="start").

- `path`* (texto): Archivo .kicad_pcb de KiCad
- `schematic` (texto): Esquema, si no está al lado con el mismo nombre

`electronics({"do": "import_board", "path": "placa.kicad_pcb"})`  

### electronics(do="read")
*Leer el montaje encendido* · consulta

Qué hace el montaje: pines, monitor serie, pantallas, servos, sensores, tensiones, corrientes, °C y avisos. Un LiDAR da lo más cercano en `sectors_mm`: 12 trozos de 30° desde su cero, hacia la derecha. Con `seconds` deja correr ese tiempo y `during` cuenta lo que pasó desde la lectura anterior: por dónde anduvo cada servo, los textos de cada pantalla y lo que salió por serie. Úsala para comprobar el programa.

- `seconds` (número; de 0 a 20; por defecto `0`): Deja pasar antes este tiempo simulado, s

`electronics({"do": "read", "seconds": 3})`  

### electronics(do="spice")
*Simular un circuito con ngspice* · consulta; cálculo largo (trabajo)

Curvas de un circuito SPICE calculadas con ngspice: op, tran, dc o ac. Necesita KiCad instalado. No certifica el montaje real.

- `netlist`* (texto): Título, componentes y una orden .op, .tran, .dc o .ac. Sin .control, .include ni .lib
- `probes` (lista de texto): v(out), i(v1), @r1[i]. Vacío = todo
- `timeout` (número; de 0 a 120; por defecto `20`): Tiempo máximo, s

`electronics({"do": "spice", "netlist": "divisor\nV1 in 0 DC 10\nR1 in out 1k\nR2 out 0 1k\n.op\n.end", "probes": ["v(out)", "i(v1)"]})`  

### electronics(do="start")
*Encender* · acción sobre archivos o el historial; cálculo largo (trabajo)

Enciende el montaje: compila lo que falte y arranca el programa y la física en vivo. Sin nadie mirando, el tiempo solo avanza con electronics(do="read") o las órdenes de motion.live_*, que también valen aquí (motion_live(do="pull") para estorbar a un servo). Se pausa, reinicia y apaga con motion_live(do="control"). Si el programa cambia, vuelve a encender.

- `gravity` (sí/no; por defecto `true`)
- `floor` (sí/no; por defecto `true`): Suelo horizontal con fricción, bajo la pieza más baja o en 0
- `motors` (sí/no; por defecto `true`): Usar los motores activados de las juntas
- `anchors` (lista de texto): Piezas clavadas en el sitio, sin crear juntas
- `draft` (sí/no; por defecto `false`): Formas de choque simplificadas: más fluido y menos exacto

`electronics({"do": "start"})`  
`electronics({"do": "start", "anchors": ["p_base"]})`  

### electronics(do="thermal")
*Cámara térmica* · cambia la vista; no entra en el historial

Pinta piezas y placa por su temperatura. `hottest`: °C ahora; `settled`: a cuánto acabarán.

- `on` (sí/no; por defecto `true`)
- `speed` (número; de 1 a 100): Acelera solo el calor

`electronics({"do": "thermal"})`  
`electronics({"do": "thermal", "speed": 20})`  
`electronics({"do": "thermal", "on": false})`  

### electronics(do="transient")
*Simular piezas sueltas* · consulta; cálculo largo (trabajo)

Referencia lenta: un circuito en el tiempo, de piezas sueltas (`devices` de electronics(do="catalog")) y fuentes vsource e isource (dc, pulse, sine o pwl). Devuelve curvas, estado y avisos de cada pieza. Aproximado.

- `circuit`* (objeto): `elements` (id, kind, pins, props) y `options` (duration, dt_max). Nudo 0 = masa
- `probes` (lista de texto): Nudos o i:ID. Vacío = todos

`electronics({"do": "transient", "circuit": {"elements": [{"id": "v1", "kind": "vsource", "pins": {"+": "in", "-": "0"}, "props": {"dc": 10}}, {"id": "r1", "kind": "resistor", "pins": {"1": "in", "2": "out"}, "props": {"ohms": 1000}}, {"id": "c1", "kind": "capacitor", "pins": {"1": "out", "2": "0"}, "props": {"farads": 1e-06}}], "options": {"duration": 0.005}}, "probes": ["out"]})`  

## Programas de las placas

### firmware(do="compile")
*Compilar* · acción sobre archivos o el historial; cálculo largo (trabajo)

Compila el programa de una placa. `ok: false` no es un fallo del comando: `errors` dice archivo, línea, columna, el mensaje del compilador y qué suele querer decir. Corrige con firmware(do="set_program") y repite. `size` es lo que ocupa. No arranca nada.

- `component` (texto; por defecto `""`): Placa; vacío = la única con programa

`firmware({"do": "compile", "component": "uno"})`  

### firmware(do="install")
*Descargar el compilador de Arduino* · acción sobre archivos o el historial; cálculo largo (trabajo); **pide permiso antes**: Descarga arduino-cli 1.6.1 de su GitHub oficial y, desde los servidores de Arduino, el compilador para Arduino Uno y las bibliotecas de los componentes (unos 96 MB en total, 395 MB en disco). Con `esp32`, lo que falte para su `chip`: el compilador recortado del GitHub de Agent3D y las bibliotecas y el emulador del GitHub de Espressif (unos 140 a 170 MB, 0,7 GB en disco). Con `stm32`, el compilador de STM32 recortado del GitHub de Agent3D, el soporte oficial de stm32duino y su emulador (unos 104 MB, 450 MB en disco). Con `pico`, el compilador y el soporte de Raspberry Pi Pico, del GitHub de su autor, y su emulador (unos 272 MB, 520 MB en disco). Con `official`, el compilador es el oficial entero: 323 MB el de STM32, 414 el de ESP32 y S3 y 706 el de C3 y P4, y se recorta al instalarlo.

Descarga el compilador de Arduino a la carpeta de Agent3D, si no hay ya uno, con las bibliotecas de los componentes. No toca Arduino IDE. Con `esp32`, `stm32` o `pico`, en su lugar, el compilador y el emulador de esa familia.

- `esp32` (sí/no; por defecto `false`)
- `chip` (`esp32` / `esp32s3` / `esp32c3` / `esp32p4`; por defecto `"esp32"`): Con `esp32`: el de la placa; CAM y DevKit son esp32
- `stm32` (sí/no; por defecto `false`)
- `pico` (sí/no; por defecto `false`)
- `official` (sí/no; por defecto `false`): El compilador oficial de STM32 o ESP32 entero, si no se pudo bajar el recortado


### firmware(do="send")
*Escribir por serie* · acción sobre archivos o el historial

Escribe en el puerto serie de una placa encendida. Lo que conteste sale en electronics(do="read").

- `component` (texto; por defecto `""`): Placa; vacío = la única en marcha
- `text` (texto; por defecto `""`)
- `newline` (sí/no; por defecto `true`): Añadir un salto de línea al final
- `http` (texto): ESP32: pide su página, «GET /servo?a=90»
- `ble` (texto): ESP32 por Bluetooth: vacío lista, «UUID» lee, «UUID 5a» escribe en hexadecimal

`firmware({"do": "send", "component": "uno", "text": "abrir"})`  

### firmware(do="set_program")
*Cambiar el programa* · modifica el proyecto; se deshace con project_history(do="undo")

Escribe el programa de una placa. El archivo principal es main.ino; se pueden añadir .h y .cpp propios. No compila ni arranca nada: sigue con firmware(do="compile"). Si el montaje está encendido, sigue con el programa anterior hasta electronics(do="start").

- `component`* (texto): Placa, por ejemplo uno
- `files`* (objeto): Nombre → texto completo. Los que no se nombran se quedan como están; null borra uno

`firmware({"do": "set_program", "component": "uno", "files": {"main.ino": "void setup() {}\nvoid loop() {}\n"}})`  

### firmware(do="status")
*Estado del compilador* · consulta

Dice si hay compilador y, si no, qué se descargaría. `esp32`: su compilador y su emulador.


## Escenas de uso

### scenes(do="create")
*Crear escena de uso* · modifica el proyecto; se deshace con project_history(do="undo")

Crea una escena corta que enseña el objeto usándose: dónde está puesto (`place`), qué objetos sencillos entran en juego (`props`), qué se mueve y cuándo (`actions`), rótulos y cámara. Tiempos en segundos, medidas en mm, Z arriba. Todo parte del ensamble montado y no cambia el proyecto: los objetos no son piezas. Solo las acciones `simulation` cuentan como simuladas; el resto se marca como ilustrado. Para un movimiento con física, lanza antes motion_simulate. Lee `warnings`: dice si algo se atraviesa. Después, scenes(do="play") y agent_look.

- `title`* (texto)
- `description` (texto; por defecto `""`): Qué enseña, para quien la vea
- `duration` (número; de 0.5 a 60; por defecto `6`): s
- `place` (objeto): Dónde está puesto el objeto.
  - `kind` (`none` / `table` / `wall` / `floor` / `hand`): table = sobre una mesa, a la altura de lo más bajo del ensamble; wall = pared justo detrás; floor = suelo; hand = lo sostiene una mano por `part`; none = nada
  - `size` (3 × número): mm: [ancho X, fondo Y, grosor]. En una pared, [ancho, alto, grosor]. Si falta, según el ensamble
  - `offset` (3 × número): mm: mueve el apoyo respecto a su sitio automático (centrado bajo el ensamble). Sirve para dejar algo al borde de la mesa
  - `side` (`back` / `front` / `left` / `right`): En una pared, a qué lado queda
  - `part` (texto): En hand, la pieza por la que se coge
- `props` (lista de objeto): Objetos que entran en juego
  - `id` (texto): Para nombrarlo en las acciones; vacío = se pone solo
  - `name` (texto)
  - `shape` (`box` / `cylinder` / `sphere` / `bar` / `person`): box; cylinder (eje Z); sphere; bar = barra redonda a lo largo de X; person = maniquí de pie para dar escala
  - `size` (3 × número): mm, su caja: [X, Y, Z]. En cylinder [diámetro, diámetro, alto]; en bar [largo, diámetro, diámetro]; en person manda el alto (1700)
  - `position` (3 × número): mm del mundo: centro de su base
  - `rotation` (3 × número): grados alrededor de X, Y y Z del mundo, en ese orden, girando sobre `position`
  - `color` (texto): Si falta, gris de maqueta, para que destaque el objeto
  - `start` (número; mín. 0): s: cuándo aparece
  - `end` (número; mín. 0): s: cuándo desaparece; si falta, se queda
- `actions` (lista de objeto): Qué se mueve o actúa y cuándo
  - `id` (texto)
  - `kind`* (`joint` / `simulation` / `parts` / `prop` / `hand`): simulation = reproduce una simulación guardada de motion_simulate (lo único que cuenta como simulado). Todo lo demás es animación ilustrada: joint = mueve una junta según `keys`; parts = desplaza piezas según `keys`; prop = mueve un objeto, según `keys` o acompañando a `part`; hand = una mano llega, sujeta y se va
  - `name` (texto): Qué está pasando, en pocas palabras
  - `start` (número; mín. 0): s
  - `end`* (número; mín. 0): s. Lo que se movió se queda donde acabó
  - `ease` (`smooth` / `linear`): Entre puntos: arranca y frena con suavidad, o a ritmo constante
  - `keys` (lista de objeto): Puntos en el tiempo, para joint, parts y prop
    - `t`* (número; mín. 0): s de la escena
    - `value` (número): En joint: posición absoluta de la junta, grados o mm; 0 = montado
    - `offset` (3 × número): En parts y prop: desplazamiento en mm respecto a su sitio
    - `turn` (número): En parts y prop: giro en grados alrededor de `axis`, sobre su centro
  - `joint` (texto)
  - `run` (texto): En simulation: id de motion_results(do="list"); si falta, la última
  - `run_start` (número; mín. 0): s de la simulación por donde empieza
  - `run_end` (número; mín. 0): s de la simulación donde acaba; si dura distinto que end - start, se ve más rápida o más lenta
  - `parts` (lista de texto): En parts: piezas que se desplazan juntas
  - `part` (texto): En hand: pieza que sujeta. En prop: pieza a la que acompaña, como si fuera pegado
  - `prop` (texto): En prop: objeto que se mueve. En hand: objeto que sujeta, en lugar de una pieza
  - `axis` (3 × número): Eje de `turn`
  - `gesture` (`pinch` / `grip` / `press`): En hand: pinch = con dos dedos; grip = con toda la mano; press = empuja con el índice
  - `approach` (3 × número): En hand: hacia dónde avanza al llegar, por ejemplo [0, 0, -1] desde arriba. Si falta, se elige
  - `across` (3 × número): En hand: dirección del pulgar a los dedos; si falta, el lado más estrecho
  - `turns` (sí/no): En hand: true = gira con lo que sujeta; false = lo acompaña sin girar la muñeca, como al dar vueltas a una manivela
- `labels` (lista de objeto)
  - `id` (texto)
  - `text`* (texto)
  - `start` (número; mín. 0): s
  - `end` (número; mín. 0): s; si falta, hasta el final
  - `part` (texto): Pieza a la que señala y acompaña
  - `prop` (texto): Objeto al que señala y acompaña
  - `at` (3 × número): Punto señalado, mm del mundo al empezar la escena. Si falta, lo alto de la pieza u objeto. Sin nada de esto, el rótulo va al pie
- `shots` (lista de objeto): Recorrido de cámara; vacío = todo el ensamble desde una esquina
  - `t` (número; mín. 0): s
  - `camera` (objeto): Cámara exacta; manda sobre lo demás
    - `position` (3 × número)
    - `target` (3 × número)
    - `up` (3 × número)
    - `fov` (número; de 1 a 120)
    - `projection` (`perspective` / `orthographic`)
  - `toward` (3 × número): Hacia dónde está la cámara vista desde el objeto. X derecha, -Y frente, Z arriba
  - `focus` (lista de texto): Ids de piezas u objetos que encuadrar; vacío = todo el ensamble
  - `zoom` (número; de 0.05 a 20): 1 = lo justo para que quepa; 2 = el doble de cerca
- `assumptions` (lista de texto): Lo que se ha supuesto y no sale del diseño, por ejemplo un paso de rosca. Se enseña junto a la escena

`scenes({"do": "create", "title": "Cerrar la mordaza", "duration": 5, "place": {"kind": "table"}, "props": [{"id": "taco", "name": "Taco de aluminio", "shape": "box", "size": [26, 44, 34], "position": [-25, 0, 24]}], "actions": [{"kind": "joint", "joint": "j_jaw", "name": "La mandíbula avanza", "start": 1, "end": 4, "keys": [{"t": 1, "value": 0}, {"t": 4, "value": -6}]}], "labels": [{"text": "Pieza sujeta", "prop": "taco", "start": 4}]})`  

### scenes(do="delete")
*Borrar escena* · modifica el proyecto; se deshace con project_history(do="undo")

Borra una escena. No toca las piezas ni las simulaciones. Se puede deshacer.

- `scene`* (texto)

`scenes({"do": "delete", "scene": "sc_1a2b3c4d"})`  

### demo(do="open")
*Abrir la demo en vivo* · acción sobre archivos o el historial; cálculo largo (trabajo)

Pone el conjunto abierto en su entorno, a su escala y funcionando con física de verdad: objetos sueltos que se cogen, botones que accionan sus juntas con esfuerzo limitado y cifras en vivo. Sirve para cualquier conjunto: si no hay demo guardada, la propone a partir de las juntas, la guarda (se deshace) y la abre. Lo que no sale del diseño queda en `assumptions`. Después: demo(do="press") para pulsar un botón, motion_live(do="pull") para coger algo (`part` admite el id de un objeto), motion_live(do="read") para leer y agent_look para verla. Para cambiarla, demo(do="edit"). El movimiento es simulado con cuerpos rígidos; el entorno y las manos, dibujados.

- `actors` (lista de objeto)
  - `id`* (texto)
  - `model`* (texto): Personaje de demo(do="get")(catalog=true)
  - `position`* (3 × número)
  - `rotation` (número; de -360 a 360): Grados alrededor de Z
  - `behavior` (`wander` / `stay` / `sit`)
  - `zone`* (4 × número): x, y, semiancho y semifondo en mm
- `place` (texto): Dónde: id de demo(do="places")
- `demo` (texto): Abrir esta; si falta, la última del proyecto o, si no hay ninguna, una nueva
- `fresh` (sí/no; por defecto `false`): Proponer otra vez la demo con el diseño de ahora, en lugar de la guardada
- `language` (`es` / `en`): Idioma de los botones y cifras que se proponen; si falta, el que ya tenía o español

`demo({"do": "open"})`  
`demo({"do": "open", "fresh": true})`  

### demo(do="delete")
*Borrar la demo* · modifica el proyecto; se deshace con project_history(do="undo")

Borra una demo guardada. No toca las piezas. Se puede deshacer.

- `demo` (texto): Si falta, la última


### demo(do="edit")
*Cambiar la demo* · modifica el proyecto; se deshace con project_history(do="undo")

add={model,near?}, move={id,position?} o remove=id: se coloca solo donde haya hueco. Lee modelos con demo(do="get")(catalog=true). Cambia los objetos, botones o cifras de la demo guardada; las listas se sustituyen enteras y lo demás no cambia. Son datos, no código: cada botón es una lista de pasos (drive, spin, free, pull) con esfuerzo limitado. Con demo(do="get") lees la actual. Vuelve a abrirla con demo(do="open") para que la física lo recoja.

- `add` (objeto)
  - `model`* (texto): Id de catálogo de demo(do="get")(catalog=true)
  - `id` (texto)
  - `near` (texto): Id junto al que se busca espacio
  - `position` (3 × número): Centro de la base en mm. Se ajusta Z al apoyo
  - `rotation` (número; de -360 a 360)
  - `behavior` (`wander` / `stay` / `sit`)
- `move` (objeto)
  - `id`* (texto)
  - `near` (texto)
  - `position` (3 × número)
  - `rotation` (número; de -360 a 360)
  - `behavior` (`wander` / `stay` / `sit`)
- `remove` (texto)
- `actors` (lista de objeto)
  - `id`* (texto)
  - `model`* (texto): Personaje de demo(do="get")(catalog=true)
  - `position`* (3 × número)
  - `rotation` (número; de -360 a 360): Grados alrededor de Z
  - `behavior` (`wander` / `stay` / `sit`)
  - `zone`* (4 × número): x, y, semiancho y semifondo en mm
- `place` (texto): Cambia de lugar y vuelve a proponer
- `demo` (texto): Si falta, la última
- `title` (texto)
- `props` (lista de objeto): Sustituye todos los objetos
  - `id`* (texto)
  - `name`* (texto)
  - `model` (texto): box, cylinder (eje Z) y sphere usan `size` y `look`; los demás, de demo(do="get")(catalog=true), traen tamaño y masa reales
  - `size` (3 × número): mm. En cylinder [diámetro, diámetro, alto]; en sphere manda el primero. Los modelos no lo usan
  - `look` (`wood` / `steel` / `brass` / `rubber` / `plastic`): Acabado y densidad de box, cylinder y sphere
  - `position`* (3 × número): mm del mundo: centro de su base
  - `rotation` (3 × número): grados alrededor de X, Y y Z del mundo, en ese orden
  - `mass` (número; de 0 a 200): kg; si falta, la de su material
  - `friction` (número; de 0 a 2)
  - `fixed` (sí/no): Clavado en el sitio: no se puede coger
- `buttons` (lista de objeto): Sustituye todos los botones
  - `id`* (texto)
  - `text`* (texto): Un verbo corto: «Aprieta»
  - `text_back` (texto): Lo que dice cuando ya está accionado, si tiene `back`: «Afloja»
  - `on`* (texto): Pieza u objeto al que va unido
  - `steps`* (lista de objeto)
    - `do`* (`drive` / `spin` / `free` / `pull`): drive = lleva `joint` a `value` y la mantiene apretando; spin = la mueve sin parar a `speed`; free = la suelta; pull = una mano tira de `target` `by` mm
    - `joint` (texto)
    - `value` (número): Posición absoluta de la junta, grados o mm
    - `speed` (número): grados/s o mm/s
    - `max_force` (número; de 0 a 1000000.0): N o N·m
    - `target` (texto): Pieza u objeto del que se tira
    - `by` (3 × número): mm
    - `strength` (número; de 0 a 20000): Fuerza máxima de la mano, N
    - `seconds` (número; de 0 a 15): Cuánto dura; el paso siguiente espera
  - `back` (lista de objeto): Qué hace la segunda pulsación. Vacío = repite lo mismo
    - `do`* (`drive` / `spin` / `free` / `pull`): drive = lleva `joint` a `value` y la mantiene apretando; spin = la mueve sin parar a `speed`; free = la suelta; pull = una mano tira de `target` `by` mm
    - `joint` (texto)
    - `value` (número): Posición absoluta de la junta, grados o mm
    - `speed` (número): grados/s o mm/s
    - `max_force` (número; de 0 a 1000000.0): N o N·m
    - `target` (texto): Pieza u objeto del que se tira
    - `by` (3 × número): mm
    - `strength` (número; de 0 a 20000): Fuerza máxima de la mano, N
    - `seconds` (número; de 0 a 15): Cuánto dura; el paso siguiente espera
- `readouts` (lista de objeto): Sustituye todas las cifras
  - `id`* (texto)
  - `text`* (texto)
  - `kind`* (`joint` / `speed` / `effort` / `contact` / `pull`): joint = posición de `joint`; speed = su velocidad; effort = lo que hace su motor; contact = fuerza entre lo de `a` y lo de `b`; pull = lo que tira la mano
  - `joint` (texto)
  - `scale` (número): La cifra es valor × scale + offset. Con speed, 0.1667 pasa de °/s a rpm
  - `offset` (número)
  - `unit` (texto): Si falta, la natural: mm, °, N…
  - `a` (lista de texto): En contact: piezas u objetos de un lado
  - `b` (lista de texto): En contact: los del otro
  - `digits` (entero; de 0 a 3)
- `screws` (lista de objeto)
  - `slide`* (texto)
  - `turn`* (texto)
  - `pitch`* (número): mm que avanza la corredera por vuelta; el signo dice hacia dónde
- `anchors` (lista de texto)
- `camera` (objeto)
  - `position` (3 × número)
  - `target` (3 × número)
  - `up` (3 × número)
  - `fov` (número; de 1 a 120)
  - `projection` (`perspective` / `orthographic`)
- `assumptions` (lista de texto)

`demo({"do": "edit", "props": [{"id": "work", "name": "Tubo de latón", "model": "cylinder", "look": "brass", "size": [24, 24, 40], "position": [-25, 0, 24]}], "buttons": [{"id": "tighten", "text": "Aprieta", "text_back": "Afloja", "on": "p_moving", "steps": [{"do": "drive", "joint": "j_jaw", "value": -20, "max_force": 500}], "back": [{"do": "drive", "joint": "j_jaw", "value": 5}]}], "readouts": [{"id": "force", "text": "Apriete", "kind": "contact", "a": ["work"], "b": ["p_plate_f"], "unit": "N"}]})`  

### demo(do="get")
*Leer la demo* · consulta

Con catalog=true lees el catálogo para add y move. La demo entera, con todos sus datos: objetos, botones, cifras, calzo, banco y lo que se ha supuesto.

- `demo` (texto)
- `catalog` (sí/no; por defecto `false`): Lista de modelos que caben en ese lugar: categoría, tamaño mm, masa kg y agarre
- `language` (`es` / `en`; por defecto `"es"`)


### demo(do="press")
*Pulsar un botón de la demo* · acción sobre archivos o el historial

Pulsa un botón de la demo abierta y espera a que acabe. Si el botón tiene dos sentidos, la segunda pulsación hace el contrario. Devuelve las cifras (`meters`), lo que se movió y, si tiraba de algo, `held`: true si aguantó en su sitio, con la fuerza máxima del tirón en `peak_pull_N`. Con `play` en vez de `button` se ve funcionar solo, sin parar, hasta play=false o hasta que se pulse un botón.

- `button` (texto)
- `play` (sí/no): Sin `button`: true pone el diseño a hacer su movimiento sin parar; false lo detiene donde esté

`demo({"do": "press", "button": "tighten"})`  

### scenes(do="example")
*Crear escena de ejemplo* · acción sobre archivos o el historial; cálculo largo (trabajo)

Prepara una escena de uso a partir del ensamble abierto, lista para enseñar y para editar: elige apoyo, objetos, movimiento, cámara y rótulos. Lo que supone y no sale del diseño (por ejemplo el paso de rosca) queda escrito en `assumptions`. Devuelve la escena creada.

- `kind` (`auto` / `clamp` / `running` / `show`; por defecto `"auto"`): clamp = sujetar una pieza girando la palanca (necesita una corredera y un giro con el mismo eje); running = el mecanismo funcionando con una simulación (usa la última válida o la lanza); show = sobre una mesa, dando la vuelta; auto = lo que mejor encaje
- `language` (`es` / `en`; por defecto `"es"`): Idioma de los rótulos

`scenes({"do": "example"})`  
`scenes({"do": "example", "kind": "running"})`  

### scenes(do="get")
*Leer escena* · consulta

Una escena completa. Cada acción lleva `basis` (simulated o illustrated) y, si es simulada, `source` con la simulación de la que sale y si sigue existiendo (`status`) o el diseño cambió después (`stale`). Con `time`, `at` dice qué acciones y rótulos están activos en ese instante y dónde está lo que se ha movido (mm, cuaternión [x, y, z, w]).

- `scene`* (texto)
- `time` (número; mín. 0): s: añade en `at` qué pasa y dónde está todo en ese instante

`scenes({"do": "get", "scene": "sc_1a2b3c4d", "time": 3.5})`  

### scenes(do="list")
*Ver escenas* · consulta

Escenas de uso y demos en vivo (`demos`, se abren con demo(do="open")) del proyecto, con lo que se mueve en cada una, si es simulado o ilustrado y qué no cuadra (`warnings`).


### demo(do="save_place")
*Guardar un lugar propio* · modifica el proyecto; se deshace con project_history(do="undo")

Guarda en el proyecto un lugar hecho con datos: `like` dice de cuál parte, `without` qué ids quita y lo demás cambia o añade por id. mm desde el centro del diseño; en `decor`, Y desde el borde del fondo. Mira una hoja con demo(do="places")(place=id).

- `id`* (texto)
- `sheet`* (objeto): Hoja con lo que cambia respecto a `like`. null = borrar el lugar

`demo({"do": "save_place", "id": "clean_shop", "sheet": {"like": "workshop", "without": ["lamp", "oil_can"], "name": {"es": "Taller despejado", "en": "Clean workshop"}, "decor": [{"id": "laptop", "model": "laptop", "at": [-270, -190, 0], "turn": [0, 0, 20]}]}})`  

### demo(do="places")
*Lugares para la demo* · consulta

Lugares donde poner la demo, con lo que hay en cada uno. Se elige con demo(do="open")(place=id); con demo(do="save_place") haces uno a partir de otro.

- `place` (texto): Da su hoja entera, para copiarla o partir de ella
- `demo` (texto): Da todo lo que hace falta para dibujar esa demo

`demo({"do": "places"})`  
`demo({"do": "places", "place": "workshop"})`  

### scenes(do="play")
*Reproducir escena* · cambia la vista; no entra en el historial

Enseña una escena en el visor del usuario: reproducir, pausar, ir a un instante o cerrarla. Cambia al banco Mover. La interfaz indica siempre qué es simulado y qué ilustrado. Para verla tú, usa `seek` y después agent_look.

- `scene` (texto): Si falta, la que esté abierta; con close no hace falta
- `action` (`play` / `pause` / `seek` / `close`; por defecto `"play"`)
- `time` (número; mín. 0): s; con play, desde dónde empieza
- `speed` (número; de 0 a 4; por defecto `1`): 1 = tiempo real

`scenes({"do": "play", "scene": "sc_1a2b3c4d"})`  
`scenes({"do": "play", "scene": "sc_1a2b3c4d", "action": "seek", "time": 3.5})`  
`scenes({"do": "play", "action": "close"})`  

### scenes(do="put")
*Añadir a la escena* · modifica el proyecto; se deshace con project_history(do="undo")

Añade objetos, acciones, rótulos o planos de cámara a una escena, o sustituye los que tengan el mismo `id`. Lo demás no cambia.

- `scene`* (texto)
- `props` (lista de objeto)
  - `id` (texto): Para nombrarlo en las acciones; vacío = se pone solo
  - `name` (texto)
  - `shape` (`box` / `cylinder` / `sphere` / `bar` / `person`): box; cylinder (eje Z); sphere; bar = barra redonda a lo largo de X; person = maniquí de pie para dar escala
  - `size` (3 × número): mm, su caja: [X, Y, Z]. En cylinder [diámetro, diámetro, alto]; en bar [largo, diámetro, diámetro]; en person manda el alto (1700)
  - `position` (3 × número): mm del mundo: centro de su base
  - `rotation` (3 × número): grados alrededor de X, Y y Z del mundo, en ese orden, girando sobre `position`
  - `color` (texto): Si falta, gris de maqueta, para que destaque el objeto
  - `start` (número; mín. 0): s: cuándo aparece
  - `end` (número; mín. 0): s: cuándo desaparece; si falta, se queda
- `actions` (lista de objeto)
  - `id` (texto)
  - `kind`* (`joint` / `simulation` / `parts` / `prop` / `hand`): simulation = reproduce una simulación guardada de motion_simulate (lo único que cuenta como simulado). Todo lo demás es animación ilustrada: joint = mueve una junta según `keys`; parts = desplaza piezas según `keys`; prop = mueve un objeto, según `keys` o acompañando a `part`; hand = una mano llega, sujeta y se va
  - `name` (texto): Qué está pasando, en pocas palabras
  - `start` (número; mín. 0): s
  - `end`* (número; mín. 0): s. Lo que se movió se queda donde acabó
  - `ease` (`smooth` / `linear`): Entre puntos: arranca y frena con suavidad, o a ritmo constante
  - `keys` (lista de objeto): Puntos en el tiempo, para joint, parts y prop
    - `t`* (número; mín. 0): s de la escena
    - `value` (número): En joint: posición absoluta de la junta, grados o mm; 0 = montado
    - `offset` (3 × número): En parts y prop: desplazamiento en mm respecto a su sitio
    - `turn` (número): En parts y prop: giro en grados alrededor de `axis`, sobre su centro
  - `joint` (texto)
  - `run` (texto): En simulation: id de motion_results(do="list"); si falta, la última
  - `run_start` (número; mín. 0): s de la simulación por donde empieza
  - `run_end` (número; mín. 0): s de la simulación donde acaba; si dura distinto que end - start, se ve más rápida o más lenta
  - `parts` (lista de texto): En parts: piezas que se desplazan juntas
  - `part` (texto): En hand: pieza que sujeta. En prop: pieza a la que acompaña, como si fuera pegado
  - `prop` (texto): En prop: objeto que se mueve. En hand: objeto que sujeta, en lugar de una pieza
  - `axis` (3 × número): Eje de `turn`
  - `gesture` (`pinch` / `grip` / `press`): En hand: pinch = con dos dedos; grip = con toda la mano; press = empuja con el índice
  - `approach` (3 × número): En hand: hacia dónde avanza al llegar, por ejemplo [0, 0, -1] desde arriba. Si falta, se elige
  - `across` (3 × número): En hand: dirección del pulgar a los dedos; si falta, el lado más estrecho
  - `turns` (sí/no): En hand: true = gira con lo que sujeta; false = lo acompaña sin girar la muñeca, como al dar vueltas a una manivela
- `labels` (lista de objeto)
  - `id` (texto)
  - `text`* (texto)
  - `start` (número; mín. 0): s
  - `end` (número; mín. 0): s; si falta, hasta el final
  - `part` (texto): Pieza a la que señala y acompaña
  - `prop` (texto): Objeto al que señala y acompaña
  - `at` (3 × número): Punto señalado, mm del mundo al empezar la escena. Si falta, lo alto de la pieza u objeto. Sin nada de esto, el rótulo va al pie
- `shots` (lista de objeto): Sustituye el plano que haya en ese mismo instante
  - `t` (número; mín. 0): s
  - `camera` (objeto): Cámara exacta; manda sobre lo demás
    - `position` (3 × número)
    - `target` (3 × número)
    - `up` (3 × número)
    - `fov` (número; de 1 a 120)
    - `projection` (`perspective` / `orthographic`)
  - `toward` (3 × número): Hacia dónde está la cámara vista desde el objeto. X derecha, -Y frente, Z arriba
  - `focus` (lista de texto): Ids de piezas u objetos que encuadrar; vacío = todo el ensamble
  - `zoom` (número; de 0.05 a 20): 1 = lo justo para que quepa; 2 = el doble de cerca

`scenes({"do": "put", "scene": "sc_1a2b3c4d", "labels": [{"text": "Gira a la derecha", "part": "p_1a2b3c4d", "start": 1, "end": 3}]})`  
`scenes({"do": "put", "scene": "sc_1a2b3c4d", "actions": [{"id": "act_1", "kind": "hand", "part": "p_1a2b3c4d", "gesture": "grip", "start": 1, "end": 3}]})`  

### scenes(do="remove")
*Quitar de la escena* · modifica el proyecto; se deshace con project_history(do="undo")

Quita elementos de una escena. Al quitar un objeto se van también las acciones y los rótulos que lo usaban.

- `scene`* (texto)
- `ids` (lista de texto): Ids de objetos, acciones o rótulos
- `shots` (lista de número): Instantes de los planos de cámara que quitar, s

`scenes({"do": "remove", "scene": "sc_1a2b3c4d", "ids": ["label_1"]})`  

### scenes(do="update")
*Cambiar escena* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia los campos enviados de una escena; las listas se sustituyen enteras. Para tocar un solo elemento es más cómodo scenes(do="put"). Sin campos, da por buena la escena con el diseño actual y quita el aviso de que el diseño cambió.

- `scene`* (texto)
- `title` (texto)
- `description` (texto)
- `duration` (número; de 0.5 a 60): s
- `place` (objeto)
  - `kind` (`none` / `table` / `wall` / `floor` / `hand`): table = sobre una mesa, a la altura de lo más bajo del ensamble; wall = pared justo detrás; floor = suelo; hand = lo sostiene una mano por `part`; none = nada
  - `size` (3 × número): mm: [ancho X, fondo Y, grosor]. En una pared, [ancho, alto, grosor]. Si falta, según el ensamble
  - `offset` (3 × número): mm: mueve el apoyo respecto a su sitio automático (centrado bajo el ensamble). Sirve para dejar algo al borde de la mesa
  - `side` (`back` / `front` / `left` / `right`): En una pared, a qué lado queda
  - `part` (texto): En hand, la pieza por la que se coge
- `props` (lista de objeto): Sustituye todos los objetos
  - `id` (texto): Para nombrarlo en las acciones; vacío = se pone solo
  - `name` (texto)
  - `shape` (`box` / `cylinder` / `sphere` / `bar` / `person`): box; cylinder (eje Z); sphere; bar = barra redonda a lo largo de X; person = maniquí de pie para dar escala
  - `size` (3 × número): mm, su caja: [X, Y, Z]. En cylinder [diámetro, diámetro, alto]; en bar [largo, diámetro, diámetro]; en person manda el alto (1700)
  - `position` (3 × número): mm del mundo: centro de su base
  - `rotation` (3 × número): grados alrededor de X, Y y Z del mundo, en ese orden, girando sobre `position`
  - `color` (texto): Si falta, gris de maqueta, para que destaque el objeto
  - `start` (número; mín. 0): s: cuándo aparece
  - `end` (número; mín. 0): s: cuándo desaparece; si falta, se queda
- `actions` (lista de objeto): Sustituye todas las acciones
  - `id` (texto)
  - `kind`* (`joint` / `simulation` / `parts` / `prop` / `hand`): simulation = reproduce una simulación guardada de motion_simulate (lo único que cuenta como simulado). Todo lo demás es animación ilustrada: joint = mueve una junta según `keys`; parts = desplaza piezas según `keys`; prop = mueve un objeto, según `keys` o acompañando a `part`; hand = una mano llega, sujeta y se va
  - `name` (texto): Qué está pasando, en pocas palabras
  - `start` (número; mín. 0): s
  - `end`* (número; mín. 0): s. Lo que se movió se queda donde acabó
  - `ease` (`smooth` / `linear`): Entre puntos: arranca y frena con suavidad, o a ritmo constante
  - `keys` (lista de objeto): Puntos en el tiempo, para joint, parts y prop
    - `t`* (número; mín. 0): s de la escena
    - `value` (número): En joint: posición absoluta de la junta, grados o mm; 0 = montado
    - `offset` (3 × número): En parts y prop: desplazamiento en mm respecto a su sitio
    - `turn` (número): En parts y prop: giro en grados alrededor de `axis`, sobre su centro
  - `joint` (texto)
  - `run` (texto): En simulation: id de motion_results(do="list"); si falta, la última
  - `run_start` (número; mín. 0): s de la simulación por donde empieza
  - `run_end` (número; mín. 0): s de la simulación donde acaba; si dura distinto que end - start, se ve más rápida o más lenta
  - `parts` (lista de texto): En parts: piezas que se desplazan juntas
  - `part` (texto): En hand: pieza que sujeta. En prop: pieza a la que acompaña, como si fuera pegado
  - `prop` (texto): En prop: objeto que se mueve. En hand: objeto que sujeta, en lugar de una pieza
  - `axis` (3 × número): Eje de `turn`
  - `gesture` (`pinch` / `grip` / `press`): En hand: pinch = con dos dedos; grip = con toda la mano; press = empuja con el índice
  - `approach` (3 × número): En hand: hacia dónde avanza al llegar, por ejemplo [0, 0, -1] desde arriba. Si falta, se elige
  - `across` (3 × número): En hand: dirección del pulgar a los dedos; si falta, el lado más estrecho
  - `turns` (sí/no): En hand: true = gira con lo que sujeta; false = lo acompaña sin girar la muñeca, como al dar vueltas a una manivela
- `labels` (lista de objeto): Sustituye todos los rótulos
  - `id` (texto)
  - `text`* (texto)
  - `start` (número; mín. 0): s
  - `end` (número; mín. 0): s; si falta, hasta el final
  - `part` (texto): Pieza a la que señala y acompaña
  - `prop` (texto): Objeto al que señala y acompaña
  - `at` (3 × número): Punto señalado, mm del mundo al empezar la escena. Si falta, lo alto de la pieza u objeto. Sin nada de esto, el rótulo va al pie
- `shots` (lista de objeto): Sustituye todo el recorrido de cámara
  - `t` (número; mín. 0): s
  - `camera` (objeto): Cámara exacta; manda sobre lo demás
    - `position` (3 × número)
    - `target` (3 × número)
    - `up` (3 × número)
    - `fov` (número; de 1 a 120)
    - `projection` (`perspective` / `orthographic`)
  - `toward` (3 × número): Hacia dónde está la cámara vista desde el objeto. X derecha, -Y frente, Z arriba
  - `focus` (lista de texto): Ids de piezas u objetos que encuadrar; vacío = todo el ensamble
  - `zoom` (número; de 0.05 a 20): 1 = lo justo para que quepa; 2 = el doble de cerca
- `assumptions` (lista de texto)

`scenes({"do": "update", "scene": "sc_1a2b3c4d", "title": "Cómo se usa", "duration": 8})`  

## Medir

### measure(do="add")
*Guardar medida* · modifica el proyecto; se deshace con project_history(do="undo")

Mide y deja la cota dibujada en la escena y guardada en el proyecto. Se recalcula sola cuando las piezas se mueven; si la cara o la arista desaparece, la medida se conserva marcada como perdida (`status` = lost). Se puede deshacer.

- `refs`* (lista de objeto): Una o dos entidades. Cada una es una pieza y UNA cosa suya: `face`, `edge` o `point` (mm, local a la pieza). `use` elige qué tomar: surface = la superficie o la arista en sí; axis = su eje (cilindros, círculos, rectas); center = su centro. Para la distancia entre dos agujeros usa axis en ambos
  - `part`* (texto)
  - `face` (texto)
  - `edge` (texto)
  - `point` (3 × número): mm, local a la pieza
  - `use` (`surface` / `axis` / `center`): Qué tomar de la entidad
- `kind` (`auto` / `distance` / `angle` / `radius` / `area` / `length` / `position`; por defecto `"auto"`): auto = con dos, distance; con una, radius si es redonda, area si es otra cara, length si es otra arista. distance = la mínima, mm; angle = la abertura entre las dos, grados; radius = radio y diámetro
- `name` (texto; por defecto `""`): Nombre corto; vacío = se pone solo

`measure({"do": "add", "name": "Entre ejes", "refs": [{"part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "use": "axis"}, {"part": "p_1a2b3c4d", "face": "f_5e4f3a2b", "use": "axis"}]})`  

### measure(do="delete")
*Borrar medidas* · modifica el proyecto; se deshace con project_history(do="undo")

Borra medidas guardadas. Se puede deshacer.

- `measures`* (lista de texto): Ids; vacío = todas

`measure({"do": "delete", "measures": ["m_1a2b3c4d"]})`  

### measure(do="entities")
*Listar caras y aristas* · consulta

Caras y aristas de una pieza que se pueden medir, con su id, tipo, tamaño y dónde están ahora en el mundo (mm). De mayor a menor, o por cercanía si das `near`. `center` de un agujero, un cilindro o un cono está en su eje. Con estos ids se llama a measure(do="take"), measure(do="add") y a las notas.

- `part`* (texto)
- `what` (`faces` / `edges` / `both`; por defecto `"both"`)
- `kinds` (lista de texto): Solo estos tipos: plane, cylinder, cone, sphere, torus, bspline; line, circle, ellipse, curve
- `near` (3 × número): Ordena por cercanía a este punto del mundo, mm
- `limit` (entero; de 1 a 400; por defecto `60`)

`measure({"do": "entities", "part": "p_1a2b3c4d", "kinds": ["cylinder", "circle"]})`  

### measure(do="list")
*Ver medidas* · consulta

Medidas guardadas, calculadas con las piezas donde están ahora. `status` = lost si ya no existe algo de lo que medían: `why` dice qué y `last` es el último valor que tuvo.


### measure(do="take")
*Medir* · consulta

Mide sin guardar nada, con las piezas donde están ahora. Devuelve `value` y `unit` (mm, mm2 o deg), los puntos del mundo entre los que se mide y `exact`: true si sale de la geometría exacta, false si es sobre una malla (STL, 3MF). La distancia es la mínima en línea recta entre las dos entidades; si son paralelas añade `parallel_mm`, la separación perpendicular. Los ids de caras y aristas salen de measure(do="entities"). Para dejar la cota a la vista usa measure(do="add").

- `refs`* (lista de objeto): Una o dos entidades. Cada una es una pieza y UNA cosa suya: `face`, `edge` o `point` (mm, local a la pieza). `use` elige qué tomar: surface = la superficie o la arista en sí; axis = su eje (cilindros, círculos, rectas); center = su centro. Para la distancia entre dos agujeros usa axis en ambos
  - `part`* (texto)
  - `face` (texto)
  - `edge` (texto)
  - `point` (3 × número): mm, local a la pieza
  - `use` (`surface` / `axis` / `center`): Qué tomar de la entidad
- `kind` (`auto` / `distance` / `angle` / `radius` / `area` / `length` / `position`; por defecto `"auto"`): auto = con dos, distance; con una, radius si es redonda, area si es otra cara, length si es otra arista. distance = la mínima, mm; angle = la abertura entre las dos, grados; radius = radio y diámetro

`measure({"do": "take", "refs": [{"part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "use": "axis"}, {"part": "p_1a2b3c4d", "face": "f_5e4f3a2b", "use": "axis"}]})`  
`measure({"do": "take", "refs": [{"part": "p_1a2b3c4d", "edge": "e_0f1e2d3c"}]})`  

### measure(do="update")
*Editar medida* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia el nombre de una medida o si su cota se ve en la escena. No cambia lo que mide.

- `measure`* (texto)
- `name` (texto)
- `visible` (sí/no): Dibujar la cota en la escena

`measure({"do": "update", "measure": "m_1a2b3c4d", "visible": false})`  

## Diseñar con ForgeDown

### forge(do="adopt")
*Seguir una pieza importada con ForgeDown* · modifica el proyecto; se deshace con project_history(do="undo")

Empieza un diseño a partir de la forma actual de una pieza STEP. Sus medidas originales no se recuperan: solo lo que se añada después será editable. No cambia la forma.

- `part`* (texto)

`forge({"do": "adopt", "part": "p_1a2b3c4d"})`  

### forge(do="create")
*Crear piezas con ForgeDown* · modifica el proyecto; se deshace con project_history(do="undo")

Pieza nueva desde un diseño en texto, con medidas que luego se cambian. Lee antes forge(do="learn"). Queda suelta en el origen: colócala con parts_place(do="move") y únela con joints. Varias que encajan entre sí van juntas en un `assembly` (tema assembly): sale una pieza por cada `piece`, ya colocadas y con sus juntas. Si alguna falla, salen las demás y `failed` da todos los errores: corrígelos con forge(do="edit"), sin crearlo otra vez. Para formas orgánicas (mangos, figuras), tema sculpt: salen como malla.

- `source`* (texto): El diseño: «forgedown 1» y una part "Nombre" { … }, o un assembly con varias piezas
- `preview` (sí/no; por defecto `false`): Solo calcula y dice cómo quedaría; no cambia nada
- `travels` (sí/no; por defecto `true`): false se salta clear y reach, lo lento de un conjunto, mientras ajustas. El último cambio, con true

`forge({"do": "create", "source": "forgedown 1\npart \"Separador\" {\n  material petg\n  param alto = 8 mm in 4..20 \"Alto\"\n  cuerpo = add cylinder d 12 mm h alto at [0, 0, 0]\n  paso = hole M5 on cuerpo.top\n}"})`  

### forge(do="edit")
*Cambiar un diseño* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia medidas (`params`), líneas (`edits`) o todo el texto (`source`) y rehace la pieza en su sitio. Notas, juntas y estudios siguen a sus caras. En un conjunto vale cualquiera de sus piezas y se rehacen todas: las de `piece` nuevo se crean, las que se quitan del texto se borran y la que falla conserva su última forma buena.

- `part`* (texto)
- `params` (objeto): Medidas nuevas en su unidad: {"ancho": 50}
- `edits` (lista de objeto): Cambios en el texto
  - `old`* (texto): Trozo exacto del texto, que salga una sola vez
  - `new`* (texto)
  - `piece` (texto): Busca solo dentro de esa `piece`
- `source` (texto): El texto entero
- `refresh` (sí/no; por defecto `false`): Toma otra vez del proyecto la forma de las piezas compradas, por si su STEP cambió
- `preview` (sí/no; por defecto `false`): Solo calcula y dice cómo quedaría; no cambia nada
- `travels` (sí/no; por defecto `true`): false se salta clear y reach, lo lento de un conjunto, mientras ajustas. El último cambio, con true
- `drift` (`stop` / `discard` / `rebase`; por defecto `"stop"`): Si la pieza cambió por otro lado: parar, perder ese cambio o partir de la forma nueva

`forge({"do": "edit", "part": "p_1a2b3c4d", "params": {"ancho": 50}})`  
`forge({"do": "edit", "part": "p_1a2b3c4d", "edits": [{"old": "round 2 mm", "new": "round 3 mm"}]})`  

### forge(do="fix")
*Reparar lo que no cumple* · acción sobre archivos o el historial; cálculo largo (trabajo)

Si fallan must, clear, reach o requisitos (checks), busca él solo el menor cambio de medidas con margen que los cumple sin estropear los demás, lo confirma y lo aplica en un paso que se deshace. Úsalo antes de tantear tú. `not_found` = no basta con medidas: cambia el diseño; `moves` dice qué hizo cada una.

- `part` (texto): Una pieza del diseño; vacío si solo hay uno
- `only` (lista de texto): Medidas que puede mover; vacío = todas las que tienen margen
- `apply` (sí/no; por defecto `true`): false = solo di el arreglo
- `minutes` (número; de 0.5 a 60; por defecto `5`)

`forge({"do": "fix"})`  
`forge({"do": "fix", "only": ["espesor"], "apply": false})`  

### forge(do="learn")
*Aprender ForgeDown* · consulta

El lenguaje ForgeDown en una página, o una operación con sus campos, caras y ejemplo. Léelo antes de tu primer diseño.

- `topic` (texto): Una operación, forma o función (hole, box, row…). Vacío = todo en una página

`forge({"do": "learn"})`  
`forge({"do": "learn", "topic": "hole"})`  

### forge(do="lighten")
*Aligerar una pieza* · acción sobre archivos o el historial; cálculo largo (trabajo)

Quita material donde casi no trabaja mientras cumpla los requisitos y no pandee: huecos y grosores. Hace falta un requisito de resistencia (checks). No toca las caras con carga o sujeción.

- `part` (texto): Una pieza del diseño; vacío si solo hay uno
- `only` (lista de texto): Medidas a adelgazar; vacío = los grosores
- `apply` (sí/no; por defecto `true`): false = solo di el arreglo
- `minutes` (número; de 0.5 a 60; por defecto `8`)
- `holes` (sí/no; por defecto `true`): false = solo grosores
- `rib` (número; de 1 a 50; por defecto `4`): mm mínimos entre huecos
- `style` (`organic` / `round`; por defecto `"organic"`): Curvas suaves o agujeros redondos
- `closed` (sí/no; por defecto `false`): Huecos ciegos
- `ribs` (número; de 0 a 60; por defecto `0`): mm que pueden sobresalir los nervios

`forge({"do": "lighten"})`  
`forge({"do": "lighten", "rib": 5, "apply": false})`  

### forge(do="read")
*Leer un diseño* · consulta

El texto del diseño, sus medidas y las caras de cada paso. `in_sync` es falso si la pieza se retocó por otro lado. Si es de un conjunto, da también las demás piezas y sus uniones; clear y reach no se recorren al leer, solo al crear, editar o probar.

- `part`* (texto)
- `piece` (texto): Solo esa `piece` del texto y lo que la coloca o une
- `whole` (sí/no; por defecto `false`): Todo el texto aunque sea largo; si no, un diseño grande da su índice
- `faces` (sí/no; por defecto `false`): Da también el id de cada cara, para medir o anotar

`forge({"do": "read", "part": "p_1a2b3c4d"})`  

### forge(do="try")
*Probar los márgenes de un diseño* · consulta

Rehace el diseño con medidas mínimas, máximas y mezcladas, y dice cuáles fallan. Hazlo antes de darlo por bueno. `travels_checked` dice en cuántas se recorrió el movimiento (clear, reach). Si no da tiempo a todas, `note` dice cómo seguir.

- `part` (texto): Una pieza con diseño
- `source` (texto): O un texto, sin crear la pieza
- `count` (entero; de 1 a 60; por defecto `20`): Combinaciones
- `skip` (entero; de 0 a 59; por defecto `0`): Sigue desde ahí, si no dio tiempo a todas

`forge({"do": "try", "part": "p_1a2b3c4d"})`  

## Resistencia

### fea_results(do="buckling")
*Pandeo: con cuánta carga se dobla* · acción sobre archivos o el historial; cálculo largo (trabajo)

Con cuánta carga pandea la pieza (factor sobre las del estudio) y si antes cede el material. Usa las sujeciones y cargas de fea_solve. Da cada forma, hacia dónde se aparta y dónde; los factores negativos, aparte: pandean con la carga al revés. Es optimista: una pieza real pandea antes. No vale para caucho ni TPU.

- `study` (texto): Estudio; vacío = el activo
- `modes` (entero; de 1 a 10; por defecto `3`): Cuántas formas
- `quality` (`draft` / `normal` / `fine`; por defecto `"normal"`): Como en fea_solve

`fea_results({"do": "buckling"})`  
`fea_results({"do": "buckling", "quality": "draft"})`  
`fea_results({"do": "buckling", "study": "st_1a2b3c4d", "modes": 5})`  

### fea_study(do="create")
*Crear estudio de resistencia* · modifica el proyecto; se deshace con project_history(do="undo")

Empieza un estudio de resistencia de una pieza. Después sujétala con fea_study(do="set_fixture"), cárgala con fea_study(do="set_load") y calcula con fea_solve. Necesita una pieza de un solo sólido, con superficies exactas (STEP) o con una malla cerrada que tenga zonas de caras (STL, 3MF o ForgeDown), y un material con módulo de Young. En una pieza de malla el resultado sale marcado como borrador, porque la forma es aproximada.

- `part`* (texto): La que se calcula; lo que la rodea se convierte en fijaciones y cargas, o va en `joined`
- `name` (texto)
- `material` (texto): Probar otro material; vacío = el suyo
- `model` (`linear` / `plastic` / `hyperelastic` / `large`): linear = elástico, rápido; plastic = con deformación permanente; hyperelastic = caucho y TPU; large = muelles, clips y láminas que se doblan mucho. Vacío = linear, o hyperelastic en caucho y TPU
- `joined` (lista de texto): Piezas que la tocan y se calculan juntas, con contacto y roce
- `friction` (número; de 0 a 1.5; por defecto `0.2`): Roce entre ellas
- `gravity` (sí/no; por defecto `false`): Contar el peso propio, hacia abajo en el mundo

`fea_study({"do": "create", "part": "p_1a2b3c4d"})`  

### fea_results(do="delete")
*Borrar resultado de resistencia* · acción sobre archivos o el historial

Quita del proyecto un resultado guardado. Se puede volver a calcular.

- `result`* (texto)


### fea_study(do="delete")
*Borrar estudio de resistencia* · modifica el proyecto; se deshace con project_history(do="undo")

Borra un estudio con sus fijaciones y cargas. Se puede deshacer; sus resultados guardados no se tocan.

- `study`* (texto)


### fea_study(do="duplicate")
*Duplicar estudio de resistencia* · modifica el proyecto; se deshace con project_history(do="undo")

Copia un estudio con sus fijaciones y cargas, para comparar otro material u otra carga.

- `study` (texto): Vacío = el estudio activo
- `name` (texto; por defecto `""`): Vacío = el del original con un número


### fea_results(do="from_motion")
*Resistencia desde una simulación* · acción sobre archivos o el historial; cálculo largo (trabajo)

Qué pieza sufre más en un movimiento: calcula su resistencia con las fuerzas de una simulación de motion_simulate. Cuenta juntas, contactos, peso e inercia del mismo instante. No hace falta sujetar nada. Devuelve las piezas de peor a mejor con su factor, tensión máxima (MPa) y dónde, cuánto se dobla (mm), el instante y las fuerzas que recibe; cada una queda guardada para fea_results(do="show"). `equilibrium_error_percent` dice si las fuerzas cuadran: por encima del 2 % no hay factor. Lee `warnings`: qué no se pudo calcular y qué reparto es orientativo. Es una estimación con cuerpos rígidos, no certifica nada.

- `run` (texto): Id de la simulación guardada; vacío = la última
- `parts` (lista de texto): Vacío = las propias con más carga
- `instants` (entero; de 1 a 8; por defecto `3`): Cuántos de los peores instantes de cada pieza
- `quality` (`draft` / `normal` / `fine`; por defecto `"normal"`): Como en fea_solve

`fea_results({"do": "from_motion", "run": "run_1a2b3c4d", "quality": "draft", "instants": 2})`  
`fea_results({"do": "from_motion", "parts": ["p_brazo"], "instants": 1})`  

### fea_results(do="get")
*Leer resultado de resistencia* · consulta

Resumen completo de un cálculo: el mismo que devolvió fea_solve, y si está desfasado respecto al diseño actual. Con `cycle`, `fatigue` da el orden de magnitud de repeticiones (`text`) en plásticos impresos con curvas publicadas; sin ellas se niega. Cuéntalo como borrador.

- `result` (texto): Id del resultado; vacío = el último
- `cycle` (`release` / `reverse`): Fatiga: cuántas veces aguanta. release = carga y suelta; reverse = a los dos lados

`fea_results({"do": "get"})`  
`fea_results({"do": "get", "cycle": "release"})`  

### fea_install(do="install")
*Descargar Gmsh y CalculiX* · acción sobre archivos o el historial; cálculo largo (trabajo); **pide permiso antes**: Descarga Gmsh 4.15.0 y CalculiX 2.24 (hasta 65 MB) de conda-forge y los guarda en la carpeta de Agent3D.

Descarga las versiones fijadas de Gmsh y CalculiX, comprueba su sha256 y las deja en la carpeta de Agent3D. No instala nada en el sistema. Son programas libres con licencia GPL que Agent3D ejecuta aparte.



### fea_results(do="list")
*Listar resultados de resistencia* · consulta

Cálculos guardados en el proyecto, el más reciente primero. `stale` indica que el diseño cambió después de calcular, y por qué.


### fea_study(do="list")
*Listar estudios de resistencia* · consulta

Estudios con su pieza, material, fijaciones y cargas, lo que les falta para calcularse y sus resultados.


### fea_results(do="modes")
*Frecuencias naturales y resonancias* · acción sobre archivos o el historial; cálculo largo (trabajo)

Calcula frecuencias naturales (Hz) y avisos de resonancia de una pieza. Usa un estudio (sus cargas no cuentan) o free=true; admite masas encima y fuentes en rpm o Hz. Devuelve los modos (forma normalizada a 1), masa arrastrada por eje, avisos de cercanía (<20 %) y de arranque, y el resultado. Se niega sin material o densidad, malla abierta, cara inexistente, masa negativa, fuente sin velocidad o estudio sin sujeciones sin free.

- `study` (texto): Estudio; vacío = el activo
- `part` (texto): Pieza
- `free` (sí/no; por defecto `false`): Pieza suelta sin sujeciones
- `modes` (entero; de 1 a 20; por defecto `6`): Cuántas formas
- `quality` (`draft` / `normal` / `fine`; por defecto `"normal"`): Como en fea_solve
- `masses` (lista de objeto): Masas encima: [{kg, faces, name?}]
- `sources` (lista de objeto): Fuentes: [{name, rpm|hz (o [mín,máx]), orders?=[1,2]}]
- `run` (texto): Simulación guardada

`fea_results({"do": "modes", "free": true, "part": "p_1a2b3c4d", "quality": "draft"})`  
`fea_results({"do": "modes", "study": "st_1a2b3c4d", "sources": [{"name": "motor", "rpm": [0, 3000], "orders": [1, 2]}], "masses": [{"kg": 0.5, "faces": ["f_9c8b7a6d"]}]})`  

### fea_results(do="probe")
*Consultar un punto del resultado* · consulta

Valores del resultado en puntos o caras de la superficie: tensión de von Mises (MPa), desplazamiento (mm) y los demás campos.

- `result` (texto): Id del resultado; vacío = el último
- `points` (lista de 3 × número): mm, en el mundo de ahora; cuenta el punto más cercano de la superficie
- `faces` (lista de texto): Ids de cara: mínimo, media y máximo de cada una

`fea_results({"do": "probe", "faces": ["f_9c8b7a6d"]})`  
`fea_results({"do": "probe", "points": [[10, 0, 25]]})`  

### fea_study(do="remove_condition")
*Quitar fijación o carga* · modifica el proyecto; se deshace con project_history(do="undo")

Quita fijaciones o cargas de un estudio.

- `study` (texto): Vacío = el estudio activo
- `ids`* (lista de texto): Fijaciones y cargas que se quitan


### fea_study(do="set_fixture")
*Sujetar la pieza* · modifica el proyecto; se deshace con project_history(do="undo")

Añade o cambia una fijación: qué caras no se pueden mover. Toda pieza necesita las suficientes para no salir volando. En una pieza de malla, las caras son sus zonas (los ids de Geometry.faces). Fijar del todo una cara es más rígido que la realidad y crea picos de tensión falsos en su borde.

- `study` (texto): Vacío = el estudio activo
- `fixture` (texto): Id de una fijación que se quiere cambiar; vacío = añadir otra
- `faces` (lista de texto): Ids de cara; de otra pieza junta, «pieza:cara». Obligatorio al añadir
- `kind` (`fixed` / `slide`): fixed = no se mueve nada; slide = apoyada: resbala, pero no entra ni sale (en un agujero, gira y desliza)
- `near` (4 × número): Solo esa zona de las caras: [x, y, z, radio], en el mundo
- `name` (texto)

`fea_study({"do": "set_fixture", "faces": ["f_9c8b7a6d"]})`  
`fea_study({"do": "set_fixture", "faces": ["f_9c8b7a6d"], "kind": "slide"})`  

### fea_study(do="set_load")
*Cargar la pieza* · modifica el proyecto; se deshace con project_history(do="undo")

Añade o cambia una carga sobre caras: fuerza total (N), presión (MPa) o par (N·m). La fuerza se reparte por igual en el área: en un agujero con un tornillo o un eje la real aprieta solo un lado, así que cerca de él el resultado es orientativo. En una pieza de malla, las caras son sus zonas (los ids de Geometry.faces).

- `study` (texto): Vacío = el estudio activo
- `load` (texto): Id de una carga que se quiere cambiar; vacío = añadir otra
- `faces` (lista de texto): Dónde se aplica, repartida entre todas
- `kind` (`force` / `pressure` / `moment` / `clamp` / `move`): force = N en total; pressure = MPa contra la cara (0,1 MPa = 1 bar); moment = N·m en total; clamp = N de apriete de un tornillo: da las caras de sus agujeros, o las dos caras que junta; move = mm que se la mueve, y se calcula con qué fuerza
- `value` (número): Magnitud en N, MPa, N·m o mm. 1 kg colgado son 9,81 N
- `direction` (`x` / `-x` / `y` / `-y` / `z` / `-z` / `push` / `pull` o 3 × número): Hacia dónde, en el mundo de ahora: x, -x, y, -y, z, -z, un vector, o push/pull = contra la cara / tirando. En un par, el eje de giro (mano derecha)
- `near` (4 × número): Como en set_fixture
- `name` (texto)

`fea_study({"do": "set_load", "kind": "force", "faces": ["f_9c8b7a6d"], "value": 50, "direction": "-z"})`  
`fea_study({"do": "set_load", "kind": "pressure", "faces": ["f_1a2b3c4d"], "value": 0.4})`  
`fea_study({"do": "set_load", "load": "ld_1a2b3c4d", "value": 80})`  

### fea_results(do="show")
*Enseñar resultado de resistencia* · cambia la vista; no entra en el historial

Enseña al usuario un resultado sobre la pieza, con su mapa de colores y su leyenda. Cambia al banco Resistencia. La deformación se exagera para que se vea; la escala aparece siempre en pantalla. En vibración o pandeo, `shape` elige la forma.

- `result` (texto): Id del resultado; vacío = el último
- `study` (texto): Estudio; vacío = el activo
- `part` (texto): Pieza
- `all` (sí/no): true = todas las piezas del mismo cálculo a la vez
- `kind` (`stress` / `modes` / `buckling` / `thermal` / `warp`): Enseña el último de ese tipo
- `field` (`von_mises` / `displacement` / `plastic` / `layers` / `temperature` / `lift`): Qué se pinta, si el resultado lo tiene
- `shape` (entero; mín. 1): Qué forma, desde 1, en un resultado con varias (vibraciones o pandeo)
- `deform` (número; de 0 a 1000000.0): Cuántas veces se exagera la deformación; 1 = real, 0 = sin deformar
- `animate` (sí/no): Balancear entre sin carga y con carga
- `visible` (sí/no): false vuelve a enseñar la pieza normal, para elegir caras

`fea_results({"do": "show", "field": "von_mises"})`  
`fea_results({"do": "show", "field": "displacement", "animate": true})`  
`fea_results({"do": "show", "visible": false})`  

### fea_solve
*Calcular resistencia* · acción sobre archivos o el historial; cálculo largo (trabajo)

Calcula tensiones y deformaciones del estudio. Necesita Gmsh y CalculiX (mira fea_install(do="status")). Si solo cambian las cargas, reutiliza la malla. Devuelve la tensión máxima de von Mises (MPa), dónde está y si depende de la malla; el desplazamiento máximo (mm); el factor respecto al límite elástico (1 = empieza a deformarse para siempre); reacciones (N) y error de equilibrio; avisos, supuestos y un ensayo físico. Con piezas juntas (`joined`), `pairs` dice cuánto se aprietan, si deslizan o se separan; una pieza en `escapes` no se sostiene. Con model = large o una carga move, `flex` da la curva de mm y N y a qué parte del recorrido pasa de su límite. Una pieza de malla (STL, 3MF o esculpida) y las juntas salen como borrador. Se niega con malla abierta o paredes más finas que el elemento. Es una estimación: nunca digas que la pieza es segura. Cuenta el factor, los avisos y qué prueba lo confirmaría.

- `study` (texto): Vacío = el estudio activo
- `quality` (`draft` / `normal` / `fine`; por defecto `"normal"`): draft = rápido, para decidir; fine puede tardar minutos y usar varios GB
- `converge` (sí/no; por defecto `false`): Repite afinando la malla y dice si el valor se estabiliza: varios cálculos, los finos solo donde más trabaja la pieza
- `title` (texto)

`fea_solve({})`  
`fea_solve({"quality": "draft"})`  
`fea_solve({"quality": "normal", "converge": true})`  

### fea_results(do="thermal")
*Calor: temperatura y tensión por dilatación* · acción sobre archivos o el historial; cálculo largo (trabajo)

Calcula la temperatura final de una pieza (no cuánto tarda) y, si el estudio la sujeta, la tensión por dilatación más la de sus cargas. Calor en cada cara: temperatura fija, potencia o aire; sin temperatura fija ni aire no hay equilibrio y se niega. Devuelve lo más caliente y lo más frío, el volumen que se ablanda, cuánto crece, tensión y factor, y el calor que entra y sale. Es de una pieza, sin radiación.

- `study` (texto): Estudio; vacío = el activo
- `part` (texto): Pieza
- `heat` (lista de objeto): Condiciones: [{faces, temperature} °C | {faces, power_w} W total, negativo si sale | {faces, air_temperature, h} °C y W/m²·K]
- `ambient` (número; por defecto `20.0`): Temperatura sin tensión, °C
- `quality` (`draft` / `normal` / `fine`; por defecto `"normal"`): Como en fea_solve
- `conductivity` (número): W/m·K, si no es la de tabla
- `expansion` (número): 1/K, si no es la de tabla
- `softening` (número): °C a los que se ablanda

`fea_results({"do": "thermal", "study": "st_1a2b3c4d", "heat": [{"faces": ["f_9c8b7a6d"], "temperature": 70}, {"faces": ["f_1a2b3c4d"], "air_temperature": 20, "h": 10}]})`  
`fea_results({"do": "thermal", "part": "p_1a2b3c4d", "heat": [{"faces": ["f_9c8b7a6d"], "power_w": 5}, {"faces": ["f_1a2b3c4d"], "air_temperature": 20, "h": 10}]})`  

### fea_install(do="status")
*Estado de Gmsh y CalculiX* · consulta

Dice si están los programas que calculan la resistencia, y qué se descargaría si faltan.


### fea_study(do="update")
*Editar estudio de resistencia* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia nombre, material de prueba, modelo o peso propio. Los resultados anteriores quedan marcados como desfasados, no se borran.

- `study` (texto): Vacío = el estudio activo
- `name` (texto)
- `material` (texto): Id de material; «part» vuelve al de la pieza
- `model` (`linear` / `plastic` / `hyperelastic` / `large`)
- `joined` (lista de texto): [] = calcularla sola
- `friction` (número; de 0 a 1.5)
- `gravity` (sí/no): Contar el peso propio, hacia abajo en el mundo

`fea_study({"do": "update", "model": "plastic"})`  
`fea_study({"do": "update", "material": "petg"})`  

### fea_results(do="warp")
*Deformación al imprimir* · acción sobre archivos o el historial; cálculo largo (trabajo)

Cuánto se curva la pieza al soltarla de la cama. `warp_mm` = hueco máximo bajo la base. `basis`: measured = corregido con fea_results(do="warp_measure"); reference = como piezas medidas por otros; estimated = solo para comparar. No ve si se despega; `bed_pull` = dónde tira más. Con `compensate`, print_make(do="slice") usa la forma doblada; el CAD no cambia.

- `part`* (texto): Pieza
- `material` (texto): Id de plástico (abs, asa, petg_cf…). Vacío = el de la pieza
- `layer_height` (número; de 0.04 a 0.8; por defecto `0.2`): mm
- `air` (número; de 0 a 120): °C del sensor de la cabina. Vacío = según impresora y plástico: `air_from` dice por qué
- `printer` (texto; por defecto `""`): Vacío = la del proyecto
- `quality` (`draft` / `normal` / `fine`; por defecto `"normal"`): Como en fea_solve
- `compensate` (`supported` / `flat` / `off`): Doblarla al revés: supported = con soportes bajo la base; flat = la base sale curva; off = quitarlo

`fea_results({"do": "warp", "part": "p_1a2b3c4d", "material": "abs", "air": 45, "printer": "Bambu Lab P1S"})`  

### fea_results(do="warp_measure")
*Anotar una deformación medida* · acción sobre archivos o el historial

Guarda lo que se curvó una pieza impresa y corrige los siguientes fea_results(do="warp") de esa impresora, plástico y capa. Solo medidas reales que dé la persona. Sin datos, lista las guardadas. Con tres o más da `blind_error_percent`: cuánto falla en una pieza que no conoce.

- `result` (texto): Id del resultado
- `measured_mm` (número; de 0 a 100): Hueco máximo medido, mm
- `printer` (texto): Vacío = la del resultado
- `forget` (texto): Id de una medida para borrarla

`fea_results({"do": "warp_measure", "result": "res_1a2b3c4d", "measured_mm": 0.8})`  
`fea_results({"do": "warp_measure"})`  

## Verificación geométrica

### verify(do="accept")
*Dar por bueno un hallazgo* · modifica el proyecto; se deshace con project_history(do="undo")

Marca un hallazgo como intencionado para que deje de contar. Se recuerda en las siguientes verificaciones y se puede deshacer. La IA solo debe hacerlo si el usuario ha dicho que es a propósito.

- `finding`* (texto): Id del hallazgo
- `accepted` (sí/no; por defecto `true`): false lo vuelve a poner pendiente
- `reason` (texto; por defecto `""`): Por qué es correcto, por ejemplo «rodamiento a presión»

`verify({"do": "accept", "finding": "v_1a2b3c4d5e", "reason": "Rodamiento a presión"})`  

### verify(do="report")
*Leer la verificación* · consulta

Último informe de verify(do="run"), guardado con el proyecto. `stale` = las piezas cambiaron o se movieron después; `open` = hallazgos sin dar por buenos. `report` es null si nunca se ha verificado.


### verify(do="run")
*Verificar la geometría* · acción sobre archivos o el historial; cálculo largo (trabajo)

Revisa la geometría antes de fabricar y devuelve un solo informe. Sin `parts` mira todas las piezas visibles. Cada elemento de `findings`, del más grave al más leve, trae `kind`: Las paredes de lo comprado no se miran, y los dientes que engranan cuentan como un solo hueco. interference = dos piezas ocupan el mismo sitio, `value` mm; clearance = hueco de `value` mm por lado, menor que `limit`; thin_wall = pared de `value` mm, menor que `limit`. `point` (mm, mundo), `parts` y `faces` dicen dónde mirar; `same`, otros hallazgos iguales; `accuracy` es el error posible en mm y 0 significa medido sobre las superficies exactas. Un apriete buscado (un rodamiento a presión) también sale: dalo por bueno con verify(do="accept"). Que no haya hallazgos no significa que el diseño sea correcto: di siempre con qué límites se miró. Para choques al moverse usa motion_simulate.

- `parts` (lista de texto): Ids de piezas
- `groups` (lista de texto): Ids de grupos: se aplica a todas las piezas que contienen
- `min_clearance` (número; de 0 a 10; por defecto `0.2`): mm por lado. Un hueco mayor que cero y menor que esto se avisa; tocarse es normal y no se avisa, y dos caras planas a 0,02 mm o menos cuentan como apoyadas
- `min_wall` (número; de 0 a 50): mm. Vacío = dos líneas de la boquilla de tu impresora en piezas impresas (0,8 con una de 0,4) y 0,5 en las demás
- `tolerance` (número; de 0 a 10; por defecto `0.05`): mm. Meterse menos que esto se toma como contacto, no como interferencia
- `include_hidden` (sí/no; por defecto `false`): Incluir las piezas ocultas

`verify({"do": "run"})`  
`verify({"do": "run", "min_clearance": 0.3, "min_wall": 1.2})`  
`verify({"do": "run", "parts": ["p_1a2b3c4d"]})`  

## Requisitos

### checks(do="add")
*Añadir un requisito* · modifica el proyecto; se deshace con project_history(do="undo")

Escribe algo que el diseño tiene que cumplir. Queda guardado con el proyecto y se vuelve a mirar después de cada cambio. Apunta los requisitos del usuario en cuanto los diga, antes de calcular: así el resultado no influye en el listón. Clases: clearance (holgura entre dos piezas), no_clash (sin choques en todo el recorrido de las juntas), wall (pared mínima), mass (peso), size (caber en una caja) y strength (factor mínimo de un estudio). Compruébalos con checks(do="run").

- `rule`* (valor): Qué se exige; `kind` decide los demás campos
- `name` (texto; por defecto `""`): Vacío = se redacta solo
- `why` (texto; por defecto `""`): De dónde sale: quién lo pidió o qué evita

`checks({"do": "add", "rule": {"kind": "no_clash"}, "why": "La mandíbula recorre todo el husillo"})`  
`checks({"do": "add", "rule": {"kind": "clearance", "a": "p_1a2b3c4d", "b": "p_5e6f7a8b", "min_mm": 0.3}})`  
`checks({"do": "add", "rule": {"kind": "strength", "study": "st_1a2b3c4d", "min_factor": 3, "max_move_mm": 0.5}})`  

### checks(do="final")
*Prueba final* · acción sobre archivos o el historial; cálculo largo (trabajo)

Dice si el diseño está listo: `answer` yes, no o unknown (algo no se pudo mirar; no es un sí: di qué falta). Junta choques, movimiento, resistencia, requisitos, montaje e impresión. Hazla al terminar; `needs` es el comando que resuelve lo que falta.

- `calculate` (sí/no; por defecto `true`): false = no calcula la resistencia que falte, que puede tardar minutos

`checks({"do": "final"})`  
`checks({"do": "final", "calculate": false})`  

### checks(do="list")
*Leer los requisitos* · consulta

Requisitos del diseño con su estado: pass (se cumple), fail (no) o unknown (sin medir, desfasado o no se puede saber). `text` dice lo medido y `needs` qué comando falta para saberlo. Un unknown nunca se cuenta como cumplido.


### checks(do="not_needed")
*Quitar un apartado de la prueba final* · modifica el proyecto; se deshace con project_history(do="undo")

Quita de la prueba final un apartado que este diseño no necesita. Solo si lo dice la persona, nunca para que salga que sí.

- `section`* (`geometry` / `movement` / `strength` / `requirements` / `assembly` / `print`): Apartado de la prueba final
- `why` (texto): Por qué. null = volver a mirarlo

`checks({"do": "not_needed", "section": "strength", "why": "Es un adorno, no lleva peso"})`  
`checks({"do": "not_needed", "section": "strength"})`  

### checks(do="remove")
*Quitar un requisito* · modifica el proyecto; se deshace con project_history(do="undo")

Quita un requisito. Se puede deshacer. No lo quites porque falle: díselo al usuario.

- `check`* (texto)


### checks(do="run")
*Comprobar los requisitos* · acción sobre archivos o el historial; cálculo largo (trabajo)

Mide los requisitos pendientes o desfasados y devuelve todos con su estado. Hazlo después de cada cambio del diseño. no_clash mueve cada junta de tope a tope en 17 posiciones con la geometría real y acota dónde empieza el choque; las juntas se mueven una a una, no todas a la vez, y un roce muy breve entre dos posiciones puede escaparse. La resistencia no se calcula aquí: si sale unknown con `needs: fea_solve`, lánzala con ese estudio.

- `checks` (lista de texto): Solo estos; vacío = todos los que haya que volver a medir
- `force` (sí/no; por defecto `false`): Volver a medir también los que siguen al día

`checks({"do": "run"})`  

### checks(do="update")
*Cambiar un requisito* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia un requisito. Aflojarlo porque no se cumple es decisión del usuario: pregúntale antes y escribe el motivo en `why`.

- `check`* (texto)
- `rule` (valor)
- `name` (texto)
- `why` (texto)

`checks({"do": "update", "check": "rq_1a2b3c4d", "rule": {"kind": "mass", "max_kg": 3}, "why": "El cliente acepta 3 kg"})`  

## Revisión de riesgos

### safety(do="report")
*Leer la revisión de riesgos* · consulta

Última revisión de safety(do="review"), guardada con el proyecto, y el contexto de uso declarado. `stale` = el diseño o el contexto cambiaron después. `report` es null si nunca se ha revisado.


### safety(do="note")
*Anotar un riesgo* · modifica el proyecto; se deshace con project_history(do="undo")

Anota qué se hizo con un riesgo y lo pasa a atendidos. Atendido no es seguro: el riesgo sigue en el informe con la nota. La IA solo debe usarlo con lo que el usuario haya dicho o hecho, nunca para vaciar la lista.

- `risk`* (texto): Id del riesgo
- `note` (texto; por defecto `""`): Qué se hizo o se decidió, por ejemplo «Probado con 300 N sin deformarse»
- `handled` (sí/no; por defecto `true`): false lo vuelve a poner pendiente

`safety({"do": "note", "risk": "r_1a2b3c4d5e", "note": "Se añadió una tapa sobre la bisagra"})`  

### safety(do="review")
*Revisar riesgos* · acción sobre archivos o el historial; cálculo largo (trabajo)

Busca riesgos para las personas en el diseño: piezas que un niño puede tragar, dedos atrapados al mover una junta, vuelcos, filos, piezas impresas que cargan, calor, alimentos, falta de cálculos. Cada uno trae `why`, en qué se basa (`basis`), qué falta por saber (`unknown`), qué prueba física haría falta (`test`) y qué hacer (`action`). `questions` es lo que conviene preguntar al usuario y guardar con safety(do="set_context"); `not_checked`, lo que no se pudo mirar. Nunca digas que el diseño es seguro, tampoco si la lista sale vacía: di qué se miró y qué falta.


### safety(do="set_context")
*Contar cómo se usará* · modifica el proyecto; se deshace con project_history(do="undo")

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

`safety({"do": "set_context", "use": "Soporte de pared para una bici", "carries_load": true, "load_n": 150, "children": false})`  

## Ajustes y probetas

### fits(do="check")
*Comparar ajustes con las piezas* · consulta; cálculo largo (trabajo)

Holgura de hoy entre dos piezas frente a la recomendada. `fits` trae `today` y `recommended` (mm por lado), `verdict` (tight = más justo, matches, loose = más suelto) y `change`: a qué medida llevar el agujero o el eje. No cambia la geometría ni sirve para `not_printed`. Con `warp`, `printed` da el hueco más justo en el CAD (`gap_before`) y ya deformadas (`gap_after`, borrador). Con `in_place`, `welded` = huecos que se sueldan.

- `printer` (texto; por defecto `""`): Impresora con su boquilla, como en print_prepare(do="profiles")
- `material` (texto; por defecto `"pla"`): pla, petg, abs, nylon, tpu…
- `layer_height` (número; de 0.04 a 0.8; por defecto `0.2`): Altura de capa, mm
- `parts` (lista de texto): Vacío = todas las juntas que giran o deslizan
- `kind` (`press` / `snap` / `turn` / `slide`): Ajuste que se quiere. Vacío = según la junta que las une, o giro
- `warp` (sí/no; por defecto `false`): Contar lo que se curva cada pieza al imprimirla
- `air` (número; de 0 a 120): °C de la cabina, para `warp`; vacío = según impresora y plástico
- `in_place` (sí/no; por defecto `false`): Se imprimen ya montadas, como una bisagra, en la postura de la primera

`fits({"do": "check", "parts": ["p_1a2b3c4d", "p_5e6f7a8b"], "kind": "turn", "printer": "Bambu Lab A1 0.4 nozzle", "material": "petg"})`  
`fits({"do": "check"})`  

### fits(do="create_coupon")
*Crear probeta de ajuste* · modifica el proyecto; se deshace con project_history(do="undo")

Añade dos piezas para imprimir: una placa con huecos de holgura creciente y lo que se prueba en ellos. El hueco 1 lleva un punto y está junto a la esquina cortada; el 2 lleva dos puntos, y así sucesivamente. Lamínalas con print_make(do="slice") pasando `parts`, con los mismos ajustes que usarás en las piezas reales. Pregunta al usuario qué hueco funcionó y anótalo con fits(do="record"). Los huecos van en vertical: si en tus piezas el agujero se imprime tumbado, el resultado no vale tal cual.

- `printer` (texto; por defecto `""`): Impresora con su boquilla, como en print_prepare(do="profiles")
- `material` (texto; por defecto `"pla"`): pla, petg, abs, nylon, tpu…
- `layer_height` (número; de 0.04 a 0.8; por defecto `0.2`): Altura de capa, mm
- `kind`* (`press` / `snap` / `turn` / `slide`): press, snap, turn o slide
- `size` (número; de 5 a 25; por defecto `8`): Medida del eje, la barra o la lengüeta, mm: mejor la de tus piezas
- `count` (entero; de 3 a 8; por defecto `7`): Cuántos huecos
- `step` (número; de 0.02 a 0.2; por defecto `0.05`): Diferencia de holgura entre un hueco y el siguiente, mm por lado
- `start` (número; de -0.3 a 1): Holgura del primer hueco, mm por lado. Vacío = centrada en la recomendada

`fits({"do": "create_coupon", "kind": "turn", "size": 8, "printer": "Bambu Lab A1 0.4 nozzle", "material": "petg"})`  

### fits(do="forget")
*Olvidar una medida* · acción sobre archivos o el historial

Borra una medida anotada. Se quita de este equipo y del proyecto, y vuelve a mandar la sugerencia.

- `measure`* (texto)


### fits(do="list")
*Listar probetas y medidas* · consulta

Probetas del proyecto y medidas anotadas en este equipo.


### fits(do="recommend")
*Holgura recomendada* · consulta

Qué holgura dejar entre dos piezas impresas, en mm POR LADO (en un agujero, el diámetro crece el doble). `basis` dice de dónde sale: measured = medida con una probeta en esa impresora, material y altura de capa; measured_other_layer = medida a otra altura de capa; suggested = valor general publicado, con su fuente. Di siempre cuál es: una sugerencia no está comprobada en su impresora.

- `printer` (texto; por defecto `""`): Impresora con su boquilla, como en print_prepare(do="profiles")
- `material` (texto; por defecto `"pla"`): pla, petg, abs, nylon, tpu…
- `layer_height` (número; de 0.04 a 0.8; por defecto `0.2`): Altura de capa, mm
- `kind` (`press` / `snap` / `turn` / `slide`): press = a presión, no se suelta; snap = clic; turn = gira; slide = desliza. Vacío = los cuatro

`fits({"do": "recommend", "kind": "turn", "printer": "Bambu Lab A1 0.4 nozzle", "material": "petg", "layer_height": 0.2})`  

### fits(do="record")
*Anotar qué ajuste funcionó* · acción sobre archivos o el historial

Guarda la holgura que funcionó de verdad para una impresora, un material y una altura de capa. Desde entonces manda sobre las sugerencias, en este proyecto y en los demás de este equipo. Anota solo lo que el usuario haya probado con la pieza en la mano, nunca una suposición.

- `coupon` (texto): Probeta impresa; con ella basta `hole`
- `hole` (entero; de 1 a 8): Número del hueco que funcionó: sus puntos
- `kind` (`press` / `snap` / `turn` / `slide`): Sin probeta: tipo de ajuste
- `clearance` (número; de -0.5 a 2): Sin probeta: holgura que funcionó, mm por lado
- `printer` (texto): Vacío = la de la probeta
- `material` (texto): Vacío = el de la probeta
- `layer_height` (número; de 0.04 a 0.8): mm. Vacío = la de la probeta
- `note` (texto; por defecto `""`)

`fits({"do": "record", "coupon": "cp_1a2b3c4d", "hole": 4})`  
`fits({"do": "record", "kind": "press", "clearance": 0.08, "printer": "Ender 3", "material": "pla", "layer_height": 0.2})`  

### fits(do="remove_coupon")
*Quitar probeta* · modifica el proyecto; se deshace con project_history(do="undo")

Quita del proyecto las piezas de una probeta. Lo que se anotó con ella se conserva. Se puede deshacer.

- `coupon`* (texto)


### fits(do="stack")
*Sumar tolerancias de todo el mecanismo* · acción sobre archivos o el historial; cálculo largo (trabajo)

¿Entra todo a la vez si cada pieza sale con su error? Mira la cadena completa, no pareja a pareja. `assembles_percent` = conjuntos de cada cien que montarían; `margin_mm` y `worst_margin_mm` = hueco que sobra por lado sin errores y en el peor caso (negativo: falta). `extra_clearance_mm` = cuánto abrir los ajustes de `critical_fits` para que monten el 95 %, el 99 % o siempre. `drivers` = qué medida manda. `gears` = hueco (`gap`) que necesita cada rueda para no trabarse. No cambia nada.

- `parts` (lista de texto): Vacío = todo el conjunto
- `position` (número; de 0 a 2): ± mm con que sale el sitio de un agujero en lo que fabricas; vacío = según cómo se hace
- `size` (número; de 0 a 2): ± mm con que sale un diámetro; vacío = igual
- `count` (entero; de 40 a 2000; por defecto `300`): Conjuntos sorteados

`fits({"do": "stack"})`  
`fits({"do": "stack", "position": 0.2, "size": 0.1})`  

## Impresión 3D

### print_make(do="check")
*Revisar para imprimir* · consulta; cálculo largo (trabajo)

Busca voladizos, paredes delgadas, poco apoyo, vuelco, tamaño y esquinas que se despegan. Cada aviso trae las caras afectadas y cómo arreglarlo.

- `parts` (lista de texto): Vacío = las elegidas en print_prepare(do="include")
- `material` (texto): Id de plástico del catálogo (pla, asa, pa6_cf…). Vacío = el de cada pieza, o PLA
- `nozzle` (número; de 0.1 a 1.2; por defecto `0.4`): Boquilla en mm
- `layer_height` (número; de 0.04 a 0.8; por defecto `0.2`): Altura de capa en mm
- `overhang_angle` (número; de 10 a 80; por defecto `45`): Grados desde la vertical
- `bed` (3 × número; por defecto `[256, 256, 256]`): Volumen de impresión en mm

`print_make({"do": "check"})`  
`print_make({"do": "check", "parts": ["p_1a2b3c4d"], "material": "abs"})`  

### print_make(do="choose")
*Usar esta opción* · modifica el proyecto; se deshace con project_history(do="undo")

Aplica una opción de print_make(do="explore"): guarda su postura y sus ajustes en el proyecto. Se deshace. Su archivo ya está laminado: ábrelo con print_simulator(do="open").

- `option` (texto): `id` de la opción; vacío = la recomendada

`print_make({"do": "choose"})`  
`print_make({"do": "choose", "option": "9f8e7d6c5b"})`  

### print_make(do="explore")
*Buscar la mejor impresión* · acción sobre archivos o el historial; cálculo largo (trabajo)

Encuentra cómo imprimir: lamina de verdad varias posturas y ajustes y devuelve las tres mejores, distintas entre sí, con su porqué. La primera es la recomendada para `goal`. Empieza por aquí, no por ajustes sueltos. Tarda hasta un par de minutos. `strength` (0-100) solo compara estas opciones entre sí: no es una carga. Mejora mucho si la pieza tiene un estudio de resistencia o dices `pull`. `over` avisa de los topes que no cumple y `within_limits` dice si alguna los cumple. `other_material` son piezas que constan de un material que no se imprime: pregunta. `shape_ideas` son cambios de forma para proponer. No cambia el proyecto: aplica una con print_make(do="choose"). No imprime nada.

- `goal` (`balanced` / `fast` / `light` / `strong` / `fine`; por defecto `"balanced"`): Qué pesa más: balanced, fast, light = menos material, strong, fine = acabado
- `parts` (lista de texto): Vacío = las elegidas en print_prepare(do="include")
- `max_hours` (número; de 0 a 1000): Tope de tiempo, si el usuario puso uno
- `max_grams` (número; de 0 a 100000.0): Tope de material
- `pull` (objeto): Hacia dónde se tira de cada pieza al usarla, ejes del mundo: {pieza: [x, y, z]}. Vacío = de su estudio o su forma
- `keep_orientation` (sí/no; por defecto `false`): No probar otras posturas
- `supports` (sí/no): false = ninguna opción lleva soportes. Vacío = solo donde hacen falta
- `printer` (texto): Nombre exacto. Vacío = la del proyecto o la última usada en este PC
- `filament` (texto): Filamento; vacío = el predeterminado de la impresora
- `plate` (`Textured PEI Plate` / `High Temp Plate` / `Cool Plate` / `Engineering Plate` / `Supertack Plate`): Cama puesta: fija su temperatura. Vacío = la de fábrica. High Temp Plate = PEI liso
- `tries` (entero; de 3 a 24; por defecto `10`): Cuántas combinaciones se laminan

`print_make({"do": "explore", "printer": "Bambu Lab A1 0.4 nozzle"})`  
`print_make({"do": "explore", "goal": "strong", "max_hours": 3, "pull": {"p_1a2b3c4d": [0, 0, 1]}})`  

### print_prepare(do="include")
*Elegir qué se imprime* · modifica el proyecto; se deshace con project_history(do="undo")

Elige qué piezas van a la cama. Se guarda con el proyecto y es lo mismo que ve la persona en «Piezas en la cama». No oculta ni cambia nada más: para decir cómo se consigue una pieza usa guide(do="assign").

- `parts` (lista de texto): Vacío = todas las visibles
- `how` (`add` / `remove` / `only` / `default`; por defecto `"add"`): only = solo estas; default = volver a la regla de partida

`print_prepare({"do": "include", "parts": ["p_1a2b3c4d"], "how": "only"})`  
`print_prepare({"do": "include", "how": "remove"})`  

### print_prepare(do="install_slicer")
*Descargar OrcaSlicer* · acción sobre archivos o el historial; cálculo largo (trabajo); **pide permiso antes**: Descarga OrcaSlicer 2.5.4 (192 MB) desde su GitHub oficial.

Descarga la versión portátil fijada, comprueba su sha256 y la guarda en la carpeta de Agent3D. No instala nada en Windows.



### print_prepare(do="layout")
*Repartir en la cama* · consulta

Coloca las piezas en filas sobre la cama, centrada en el origen. Es una vista previa: al laminar, OrcaSlicer reparte a su manera.

- `parts` (lista de texto): Vacío = las elegidas en print_prepare(do="include")
- `bed` (3 × número; por defecto `[256, 256, 256]`): Volumen de impresión en mm


### print_simulator(do="machine")
*Mover la impresora simulada* · acción sobre archivos o el historial

Lleva la impresora simulada a un momento, para enseñárselo a la persona o mirarlo tú con agent_look. Devuelve qué hace ahí: posición de la boquilla en la cama, capa, tipo de línea y velocidad. Es la simulación en pantalla: no mueve ninguna máquina real.

- `slice` (texto): `id` de un laminado o de una opción; vacío = la opción aplicada con print_make(do="choose")
- `plate` (entero; de 1 a 100; por defecto `1`): Número de placa
- `at_s` (número; mín. 0): Segundo desde la primera capa
- `layer` (entero; mín. 1): O el principio de esta capa
- `play` (sí/no; por defecto `false`): Que siga en marcha desde ahí
- `speed` (número; de 0 a 1000; por defecto `30`): Veces más rápido que la realidad

`print_simulator({"do": "machine", "layer": 12})`  
`print_simulator({"do": "machine", "at_s": 640, "play": true, "speed": 30})`  

### print_simulator(do="open")
*Abrir en otro programa* · acción sobre archivos o el historial; **pide permiso antes**: Abre un programa de impresión en el PC del usuario, con las piezas y los ajustes ya cargados. No imprime.

Abre el programa de impresión del usuario con el proyecto cargado, para que lo revise, cambie lo que quiera e imprima él. No envía nada a la impresora ni la arranca. Pregunta siempre antes. `settings_included` = false: allí tendrá que elegir impresora, filamento y calidad.

- `program`* (texto): `id` de print_prepare(do="programs"), por ejemplo bambu u orca
- `slice` (texto): `id` de un laminado o de una opción; vacío = la opción aplicada con print_make(do="choose")

`print_simulator({"do": "open", "program": "bambu"})`  

### print_make(do="options")
*Opciones de impresión encontradas* · consulta

Las tres opciones de la última búsqueda (print_make(do="explore")), con todo su detalle. `stale` = las piezas cambiaron después. `chosen` = la que está aplicada. `last` = impresora, filamento y cama que se usaron la última vez en este PC.


### print_prepare(do="orient")
*Orientar para imprimir* · modifica el proyecto; se deshace con project_history(do="undo")

Elige cómo se apoya cada pieza en la cama. Sin `face` ni `quat` busca la mejor: menos soporte, más apoyo y menos altura. No mueve la pieza en el ensamble. Las capas son más débiles entre sí: si la pieza sufre tracción vertical, elige tú.

- `parts`* (lista de texto)
- `face` (texto): Cara que va sobre la cama; exige una sola pieza
- `quat` (4 × número): Orientación exacta [x, y, z, w]
- `overhang_angle` (número; de 10 a 80; por defecto `45`): Grados desde la vertical a partir de los que hace falta soporte

`print_prepare({"do": "orient", "parts": ["p_1a2b3c4d"]})`  
`print_prepare({"do": "orient", "parts": ["p_1a2b3c4d"], "face": "f_9c8b7a6d"})`  

### print_prepare(do="parts")
*Qué se imprime* · consulta

Piezas visibles y cuáles se van a imprimir. Son las que usan print_prepare(do="layout"), print_make(do="check") y print_make(do="slice") cuando no les dices `parts`. De entrada quedan fuera lo comprado (supply = buy), los tornillos y lo que es de metal u otro material que no se imprime. `chosen` = true si alguien lo decidió a mano. Se cambia con print_prepare(do="include").


### print_prepare(do="profiles")
*Perfiles de impresión* · consulta

Lista impresoras o, para una impresora, sus calidades (process), filamentos compatibles y `enclosure` (heated = calienta la cabina, closed = solo cerrada, open).

- `search` (texto; por defecto `""`): Filtra impresoras por marca o modelo, por ejemplo «bambu a1 0.4»
- `printer` (texto): Nombre exacto

`print_prepare({"do": "profiles", "search": "ender 3"})`  
`print_prepare({"do": "profiles", "printer": "Bambu Lab A1 0.4 nozzle"})`  

### print_prepare(do="programs")
*Programas de impresión instalados* · consulta

Programas de impresión 3D que hay en este PC y se pueden abrir con print_simulator(do="open"). `keeps_settings` = entran también los ajustes; si no, solo las piezas ya colocadas y hay que elegir allí impresora y calidad. `ours` = es la copia de OrcaSlicer que descargó Agent3D.


### print_prepare(do="setup")
*Ajustar la impresión* · modifica el proyecto; se deshace con project_history(do="undo")

Guarda en el proyecto con qué se imprime, del filamento al ventilador. Solo cambia lo que envíes y es lo mismo que ve la persona. print_make(do="slice") y print_make(do="explore") lo usan cuando no les dices otra cosa. Cambiar de impresora olvida la calidad, el filamento, la cama y la capa.

- `printer` (texto): Nombre exacto. Vacío = la del proyecto o la última usada en este PC
- `process` (texto): Calidad; vacío = la predeterminada de la impresora
- `filament` (texto): Filamento; vacío = el predeterminado de la impresora
- `plate` (`Textured PEI Plate` / `High Temp Plate` / `Cool Plate` / `Engineering Plate` / `Supertack Plate`): Cama puesta: fija su temperatura. Vacío = la de fábrica. High Temp Plate = PEI liso
- `supports` (sí/no): Vacío = lo que diga el perfil
- `support_style` (`tree` / `normal`): tree = de árbol, normal = rectos
- `infill` (entero; de 0 a 100): Relleno en %
- `layer_height` (número; de 0.04 a 0.8): mm
- `walls` (entero; de 1 a 20)
- `brim` (sí/no)
- `fan` (entero; de -1 a 100): Ventilador de capa, %; 0 en ABS y ASA; -1 = el del perfil
- `fan_bridges` (entero; de -1 a 100): El mismo en puentes y voladizos
- `chamber` (entero; de -1 a 100): °C de la cabina, si la calienta; -1 = la del perfil
- `reset` (sí/no; por defecto `false`): Olvida antes los ajustes guardados, salvo impresora, filamento y cama

`print_prepare({"do": "setup", "printer": "Bambu Lab A1 0.4 nozzle"})`  
`print_prepare({"do": "setup", "infill": 25, "walls": 4})`  
`print_prepare({"do": "setup", "reset": true})`  

### print_simulator(do="simulate")
*Simular la impresora* · consulta; cálculo largo (trabajo)

Pone una impresora a seguir el archivo real, movimiento a movimiento, y lo comprueba: salirse de la cama, choques con lo ya impreso, trozos que empiezan en el aire y caudal de más. Hazlo antes de entregar un archivo. Cada aviso trae su capa, segundo, punto y arreglo. `time_s` es un cálculo propio con las aceleraciones de la máquina y `slicer_time_s` el del laminador, los dos sin contar la preparación (el `time_s` de print_make(do="slice") sí la cuenta): si difieren mucho, dilo. `time_by` reparte los segundos por tipo de línea (`travel` = sin imprimir). `machine.assumed` son datos que el perfil no trae. Muévela en pantalla con print_simulator(do="machine"). No envía nada a la impresora.

- `slice` (texto): `id` de un laminado o de una opción; vacío = la opción aplicada con print_make(do="choose")
- `plate` (entero; de 1 a 100; por defecto `1`): Número de placa

`print_simulator({"do": "simulate"})`  
`print_simulator({"do": "simulate", "slice": "9f8e7d6c5b", "plate": 2})`  

### print_make(do="slice")
*Laminar* · consulta; cálculo largo (trabajo)

Lamina con OrcaSlicer. Lo que no digas sale de la receta del proyecto (print_prepare(do="setup") o print_make(do="choose")) y, si no hay, del perfil. Devuelve tiempo y gramos estimados y el archivo para la impresora, por placa (`plates`). `strings` cuenta los viajes por el aire, donde nacen hilos (`loose` = sin recoger el plástico). `cooling` dice qué hará el ventilador y avisa si el plástico no lo quiere. `plate` y `bed_temperature` son la cama para la que se laminó: tiene que ser la puesta. `warnings` es lo grave de print_make(do="check"): no entregues el archivo con un `overhang` ahí. Con `printer_remembered`, confirma la impresora. No envía nada a ella.

- `printer` (texto): Nombre exacto. Vacío = la del proyecto o la última usada en este PC
- `process` (texto): Calidad; vacío = la predeterminada de la impresora
- `filament` (texto): Filamento; vacío = el predeterminado de la impresora
- `plate` (`Textured PEI Plate` / `High Temp Plate` / `Cool Plate` / `Engineering Plate` / `Supertack Plate`): Cama puesta: fija su temperatura. Vacío = la de fábrica. High Temp Plate = PEI liso
- `supports` (sí/no): Vacío = lo que diga el perfil
- `support_style` (`tree` / `normal`): tree = de árbol, normal = rectos
- `infill` (entero; de 0 a 100): Relleno en %
- `layer_height` (número; de 0.04 a 0.8): mm
- `walls` (entero; de 1 a 20)
- `brim` (sí/no)
- `fan` (entero; de -1 a 100): Ventilador de capa, %; 0 en ABS y ASA; -1 = el del perfil
- `fan_bridges` (entero; de -1 a 100): El mismo en puentes y voladizos
- `chamber` (entero; de -1 a 100): °C de la cabina, si la calienta; -1 = la del perfil
- `parts` (lista de texto): Vacío = las elegidas en print_prepare(do="include")

`print_make({"do": "slice"})`  
`print_make({"do": "slice", "printer": "Bambu Lab A1 0.4 nozzle", "supports": true, "infill": 20})`  

### print_prepare(do="slicer")
*Estado del laminador* · consulta

Dice si OrcaSlicer está disponible y, si no, qué se descargaría.


### print_prepare(do="together")
*Imprimir ya montado* · modifica el proyecto; se deshace con project_history(do="undo")

Imprime un mecanismo ya montado, de una vez (bisagra, cadena). Capa a capa mira si las piezas se pegan (`gaps`) o un soporte queda dentro, si las juntas giran (`moves`) y qué se sale solo (`loose`). `ready` = nada grave. Después, print_make(do="slice") sin soportes. Ejemplo: biblioteca.bisagra_impresa.

- `parts`* (lista de texto): Todas, en la posición en que se imprimen
- `split` (sí/no; por defecto `false`): Las suelta
- `quat` (4 × número): Giro [x, y, z, w]; [0, 0, 0, 1] = como está. Vacío = el mejor
- `nozzle` (número; de 0.1 a 1.2; por defecto `0.4`): mm
- `layer_height` (número; de 0.04 a 0.8): mm

`print_prepare({"do": "together", "parts": ["p_1a2b3c4d", "p_5e6f7a8b"]})`  
`print_prepare({"do": "together", "parts": ["p_1a2b3c4d"], "split": true})`  

## Versiones

### versions(do="compare")
*Comparar versiones* · consulta

Diferencias de `base` a `against`: piezas añadidas, quitadas y cambiadas (forma, posición, material…), juntas, pasos y masa total. Las piezas se emparejan por id. Si se reimportó un STEP como proyecto nuevo, los ids cambian y todo saldrá como añadido y quitado. `mass_kg` es [base, against] y no cuenta las piezas sin material (`parts_without_mass`). Para verlo en 3D usa versions(do="show").

- `base`* (texto): Versión de partida
- `against` (texto; por defecto `"actual"`): Versión con la que se compara; «actual» = el proyecto como está ahora

`versions({"do": "compare", "base": "v_1a2b3c4d"})`  
`versions({"do": "compare", "base": "v_1a2b3c4d", "against": "v_5e6f7a8b"})`  

### versions(do="delete")
*Borrar versión* · acción sobre archivos o el historial; **pide permiso antes**: Borrar una versión no se puede deshacer. ¿La borro?

Borra una versión para siempre. No afecta al proyecto actual.

- `version`* (texto): Id de versión, por ejemplo v_1a2b3c4d


### versions(do="edit")
*Editar versión* · acción sobre archivos o el historial

Cambia el nombre o la nota de una versión. Ponerle nombre a una automática hace que se conserve.

- `version`* (texto): Id de versión, por ejemplo v_1a2b3c4d
- `name` (texto)
- `note` (texto)


### versions(do="list")
*Listar versiones* · consulta

Versiones guardadas, la más reciente primero. `auto` = creada sola al guardar el proyecto; de esas se conservan las 20 últimas.


### versions(do="restore")
*Restaurar versión* · modifica el proyecto; se deshace con project_history(do="undo")

Devuelve el proyecto al contenido de una versión. Es un cambio más: project_history(do="undo") lo revierte y el resto de versiones se conservan.

- `version`* (texto): Id de versión, por ejemplo v_1a2b3c4d

`versions({"do": "restore", "version": "v_1a2b3c4d"})`  

### versions(do="save")
*Guardar versión* · acción sobre archivos o el historial

Guarda una copia con nombre del proyecto entero. No se pierde al deshacer ni al cerrar, siempre que después se guarde el proyecto con project_file(do="save"). Úsala antes de un cambio importante y al alcanzar un resultado que merezca la pena. Para una prueba rápida basta project_history(do="checkpoint").

- `name`* (texto): Qué tiene de particular, por ejemplo «Base de 14 mm»
- `note` (texto; por defecto `""`): Por qué se guarda o qué se probó

`versions({"do": "save", "name": "Base de 14 mm", "note": "Antes de aligerar"})`  

### versions(do="show")
*Comparar en 3D* · cambia la vista; no entra en el historial

Superpone una versión al proyecto actual en el visor. Las piezas iguales se atenúan; lo quitado, lo añadido y lo cambiado se distingue por color. Rojo: solo estaba en la versión. Verde: es nuevo. Ámbar: dónde o cómo era lo que cambió. Cambia al banco Ensamblar. Mira el resultado con agent_look y ciérralo con version = null al terminar.

- `version`* (texto): Versión que se superpone a la actual; null cierra la comparación
- `blend` (número; de 0 a 1; por defecto `0.5`): 0 = solo la versión, 1 = solo lo actual, 0.5 = ambas

`versions({"do": "show", "version": "v_1a2b3c4d"})`  
`versions({"do": "show", "version": null})`  

## Paneles

### panels(do="create")
*Crear panel* · modifica el proyecto; se deshace con project_history(do="undo")

Crea un panel a medida para el usuario: deslizadores, números, interruptores, listas y botones que ejecutan un comando existente, y cifras que salen de una consulta. Úsalo cuando vaya a repetir el mismo ajuste muchas veces. Los controles solo admiten comandos edit o session que no pidan permiso; las cifras, comandos query. En `source` pon de dónde sale el valor actual de cada control. Se comprueba entero al crearlo y `readings` te devuelve las cifras ya leídas: si alguna trae `error`, corrígela con panels(do="update"). No admite código, HTML ni direcciones. Se guarda con el proyecto y se puede deshacer.

- `title`* (texto)
- `note` (texto; por defecto `""`): Para qué sirve, en una frase
- `benches` (lista de `assemble` / `motion` / `making` / `steps` / `strength` / `review` / `produce`): Bancos donde se ve: assemble, motion, making, steps, strength, review, produce. Vacío = en todos. Pon solo donde sirva: arriba del todo estorba
- `items`* (lista de objeto)
  - `kind`* (`slider` / `number` / `switch` / `choice` / `button` / `reading` / `text`)
  - `label` (texto)
  - `text` (texto): Solo en kind = text
  - `unit` (texto)
  - `digits` (entero; de 0 a 6)
  - `command` (texto): Controles: comando que se ejecuta. Solo edit o session que no pidan permiso, no trabajos
  - `params` (objeto): Controles: parámetros fijos del comando
  - `slot` (texto): Controles con valor: camino dentro de `params` donde se pone el valor, por ejemplo «value» o «translate.2»
  - `min` (número)
  - `max` (número)
  - `step` (número; mín. 0)
  - `options` (lista de objeto)
    - `label`* (texto)
    - `value`* (número o sí/no o texto)
  - `source` (objeto): reading: la cifra. En un control, su valor actual, para que el mando no mienta
    - `command`* (texto): Comando de consulta, por ejemplo «joints.list»
    - `params` (objeto)
    - `path`* (texto): Camino hasta el valor dentro del resultado. Claves separadas por puntos; en una lista, un número o clave=valor para buscar: «joints.id=j_1a2b3c4d.value»

`panels({"do": "create", "title": "Mordaza", "note": "Abre y cierra para ver cuánto cabe.", "benches": ["assemble", "motion"], "items": [{"kind": "slider", "label": "Apertura", "unit": "mm", "min": -30, "max": 30, "step": 0.5, "command": "joints.set_value", "params": {"joint": "j_jaw"}, "slot": "value", "source": {"command": "joints.list", "path": "joints.id=j_jaw.value"}}, {"kind": "button", "label": "Volver al montaje", "command": "joints.reset"}]})`  

### panels(do="delete")
*Quitar panel* · modifica el proyecto; se deshace con project_history(do="undo")

Quita un panel. Lo que se cambió con él se queda como está. Se puede deshacer.

- `panel`* (texto): Id del panel, por ejemplo panel_1a2b3c4d


### panels(do="list")
*Listar paneles* · consulta

Paneles del proyecto con sus elementos. El número de elemento que piden panels(do="set") y panels(do="read") es su posición, desde 0.


### panels(do="read")
*Leer panel* · consulta

Valores actuales de un panel: cada cifra y la posición de cada control que declare `source`.

- `panel`* (texto): Id del panel, por ejemplo panel_1a2b3c4d

`panels({"do": "read", "panel": "panel_1a2b3c4d"})`  

### panels(do="set")
*Usar un control* · acción sobre archivos o el historial

Mueve un control de un panel o pulsa un botón: ejecuta su comando con ese valor. Es lo mismo que hace la persona con el ratón. El cambio queda en el historial con el nombre del comando y se puede deshacer.

- `panel`* (texto): Id del panel, por ejemplo panel_1a2b3c4d
- `item`* (entero; mín. 0): Posición del control en el panel, desde 0
- `value` (número o sí/no o texto): Valor nuevo; no hace falta en un botón

`panels({"do": "set", "panel": "panel_1a2b3c4d", "item": 0, "value": 12.5})`  

### panels(do="update")
*Editar panel* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia el título, la nota, dónde se ve o los elementos de un panel. Solo toca lo que envíes.

- `panel`* (texto): Id del panel, por ejemplo panel_1a2b3c4d
- `title` (texto)
- `note` (texto)
- `benches` (lista de `assemble` / `motion` / `making` / `steps` / `strength` / `review` / `produce`): Bancos donde se ve: assemble, motion, making, steps, strength, review, produce. Vacío = en todos. Pon solo donde sirva: arriba del todo estorba
- `items` (lista de objeto): Sustituye todos los elementos
  - `kind`* (`slider` / `number` / `switch` / `choice` / `button` / `reading` / `text`)
  - `label` (texto)
  - `text` (texto): Solo en kind = text
  - `unit` (texto)
  - `digits` (entero; de 0 a 6)
  - `command` (texto): Controles: comando que se ejecuta. Solo edit o session que no pidan permiso, no trabajos
  - `params` (objeto): Controles: parámetros fijos del comando
  - `slot` (texto): Controles con valor: camino dentro de `params` donde se pone el valor, por ejemplo «value» o «translate.2»
  - `min` (número)
  - `max` (número)
  - `step` (número; mín. 0)
  - `options` (lista de objeto)
    - `label`* (texto)
    - `value`* (número o sí/no o texto)
  - `source` (objeto): reading: la cifra. En un control, su valor actual, para que el mando no mienta
    - `command`* (texto): Comando de consulta, por ejemplo «joints.list»
    - `params` (objeto)
    - `path`* (texto): Camino hasta el valor dentro del resultado. Claves separadas por puntos; en una lista, un número o clave=valor para buscar: «joints.id=j_1a2b3c4d.value»

`panels({"do": "update", "panel": "panel_1a2b3c4d", "title": "Apertura de la mordaza"})`  

## Trabajos en segundo plano

### jobs(do="cancel")
*Cancelar trabajo* · acción sobre archivos o el historial

Pide a un trabajo que se detenga.

- `job`* (texto): Id del trabajo, por ejemplo job_1a2b3c4d5e


### jobs(do="get")
*Consultar trabajo* · consulta

Estado, progreso y resultado de un trabajo en segundo plano.

- `job`* (texto): Id del trabajo, por ejemplo job_1a2b3c4d5e


### jobs(do="list")
*Listar trabajos* · consulta

Trabajos recientes y su estado, sin resultados.


### jobs(do="wait")
*Esperar trabajo* · consulta

Espera a que termine un trabajo, hasta `timeout` segundos. Al acabar devuelve lo mismo que habría devuelto la herramienta que lo lanzó, o su error. Si sigue en curso, `result` es null y `job` trae el progreso: repite.

- `job`* (texto): Id del trabajo, por ejemplo job_1a2b3c4d5e
- `timeout` (número; de 0 a 120; por defecto `30`): Segundos máximos de espera

`jobs({"do": "wait", "job": "job_1a2b3c4d5e", "timeout": 60})`  

## basics

### fea_install(do="install_basics")
*Descargar lo básico* · acción sobre archivos o el historial; cálculo largo (trabajo); **pide permiso antes**: Descarga lo que falte de los emuladores de ESP32, STM32 y Raspberry Pi Pico y de Gmsh y CalculiX (hasta 85 MB), de sus páginas oficiales, y lo guarda en la carpeta de Agent3D.

Baja de una vez los emuladores de placas y los programas de resistencia que falten.

- `auto` (sí/no; por defecto `false`)


### fea_install(do="basics")
*Qué falta de lo básico* · consulta

Qué emuladores de placas y programas de resistencia faltan, y cuánto pesan. Los compiladores van aparte, al usarlos.


## cad

### import_file(do="solidworks")
*Traer de SolidWorks* · acción sobre archivos o el historial; cálculo largo (trabajo)

Abre un ensamble con el SolidWorks de este PC, oculto y en solo lectura, y crea el STEP, el JSON y el proyecto. El JSON lleva nombres, colores, materiales con sus propiedades y las juntas con sus límites, deducidas de todas las restricciones a la vez. Tarda de 15 a 60 s. Lee `notes`: dice qué no se pudo traducir. `check` compara masa y posiciones con las del CAD. Necesita SolidWorks con licencia y cerrado; nunca guarda en el original. Repasa las juntas con joints(do="list") antes de simular.

- `path`* (texto): Archivo .sldasm o .sldprt, con sus piezas al lado. Los da import_file(do="find_cad")
- `mode` (`replace` / `merge` / `revise` / `none`; por defecto `"replace"`): Qué hacer después: abrir un proyecto nuevo, añadirlo al abierto, actualizarlo con esta versión, o solo escribir el STEP y el JSON
- `config` (texto; por defecto `""`): Configuración; vacío = la última guardada
- `up` (`x` / `y` / `z`; por defecto `"y"`): Eje vertical en el CAD. SolidWorks suele usar y; si sale tumbado, prueba z
- `free_pose` (sí/no; por defecto `true`): No bloquear las juntas con las restricciones que solo fijan una postura (ángulos y puntos de boceto)
- `fix_hardware` (sí/no; por defecto `true`): Dejar fijos los tornillos, tuercas y pasadores cuyo giro no mueve nada. false = todos con su junta, como en el CAD
- `discard` (sí/no; por defecto `false`): Con mode=replace, descartar los cambios sin guardar del proyecto abierto

`import_file({"do": "solidworks", "path": "C:/Users/Public/Documents/SOLIDWORKS/SOLIDWORKS 2026/samples/tutorial/motionstudies/weldingrobot/weldingrobot.sldasm"})`  
`import_file({"do": "solidworks", "path": "subidas/robot/robot.sldasm", "mode": "revise"})`  

### import_file(do="find_cad")
*Buscar ensambles de CAD* · consulta

Si SolidWorks está en este PC y qué ensambles suyos se pueden abrir: los de las carpetas permitidas y los ejemplos que trae. No arranca nada.

- `query` (texto; por defecto `""`): Parte del nombre o de la carpeta
- `limit` (entero; de 1 a 300; por defecto `40`)

`import_file({"do": "find_cad"})`  
`import_file({"do": "find_cad", "query": "robot"})`  

## cnc

### cnc(do="engrave")
*Grabar un texto con láser* · modifica el proyecto; se deshace con project_history(do="undo"); cálculo largo (trabajo)

Graba un nombre en una cara lisa de una pieza terminada, de metal u otra cosa. Busca el sitio, escribe el G-code, lo simula en Producir y deja la marca en la pieza. Falla si el texto no cabe entero en liso: dice cuánto ocupa. `power`, `speed` y `depth` son de una prueba de la persona; sin ella, borrador. Quítalo con cnc(do="engrave_remove").

- `part`* (texto)
- `text`* (texto): Una línea; sale en mayúsculas
- `side` (`+x` / `-x` / `+y` / `-y` / `+z` / `-z`): Cara, en los ejes de la pieza. Vacío = la que mejor se presta
- `at` (2 × número): Centro del texto, mm desde el centro de esa cara vista de frente. Vacío = el hueco liso más despejado
- `height` (número; de 0.5 a 100; por defecto `6`): De las letras, mm
- `turn` (`0` / `90` / `180` / `270`; por defecto `0`)
- `line` (número; de 0.02 a 20): Grosor del trazo, mm
- `spot` (número; de 0.005 a 1; por defecto `0.1`): Punto del láser, mm
- `power` (número; de 0 a 100; por defecto `80`): %
- `speed` (número; de 0 a 100000; por defecto `3000`): mm/min
- `depth` (número; de 0 a 2; por defecto `0.1`): Hondo que se dibuja, mm: medido en tu prueba

`cnc({"do": "engrave", "part": "p_1a2b3c4d", "text": "HOMBRO", "height": 8})`  

### cnc(do="engrave_remove")
*Quitar un grabado* · modifica el proyecto; se deshace con project_history(do="undo")

Quita un texto grabado del proyecto. No cambia la pieza ni borra el programa exportado.

- `mark` (texto): Vacío = todas las de `part`
- `part` (texto)

`cnc({"do": "engrave_remove", "mark": "mk_1a2b3c4d"})`  

### cnc(do="laser")
*Simular el láser* · consulta; cálculo largo (trabajo)

Sigue el programa real de un láser y recorta la plancha: qué se suelta y cuándo, y cuánto se aparta de la pieza. `released` = piezas que salen, con lo que les falta (`smaller_max_mm`) y les sobra (`bigger_max_mm`). `warnings` con línea, segundo y arreglo. `kerf`, `cut_power` y `cut_speed` los da la persona, de una prueba en su máquina; sin ellos salen en `assumed`. No sabe si el láser puede con el material. Se ve en Producir y se mueve con cnc(do="machine"). No arranca nada.

- `file`* (texto): Programa: .nc, .gcode…
- `part`* (texto): Pieza que tiene que salir
- `kerf` (número; de 0 a 5): Ancho de corte medido, mm
- `cut_power` (número; de 0 a 100): Potencia, %, con la que ese láser atraviesa esa plancha en una pasada a `cut_speed`
- `cut_speed` (número; de 0 a 100000): mm/min
- `sheet` (2 × número): Plancha, mm, con el cero en su esquina
- `laser` (objeto): Datos de la máquina
  - `name` (texto)
  - `travel` (2 × número): X, Y, mm
  - `rapid` (número; de 0 a 200000): mm/min
  - `accel` (número; de 0 a 50000): mm/s²
  - `max_s` (número; de 0 a 100000): S a plena potencia: $30 de GRBL

`cnc({"do": "laser", "file": "placa.nc", "part": "p_1a2b3c4d", "kerf": 0.15, "cut_power": 90, "cut_speed": 300})`  

### cnc(do="laser_program")
*Hacer el programa del láser* · acción sobre archivos o el historial

Escribe el G-code (GRBL) que corta una pieza de plancha: huecos primero, contorno al final y ancho de corte descontado. Potencia, velocidad y `kerf` los da la persona, de una prueba en su máquina: no los inventes. Compruébalo después con cnc(do="laser"). No graba ni manda nada a la máquina.

- `part`* (texto): Pieza de plancha
- `kerf`* (número; de 0 a 5): Ancho de corte medido, mm
- `cut_power`* (número; de 0 a 100): Potencia, %
- `cut_speed`* (número; de 0 a 100000): mm/min
- `passes` (entero; de 1 a 50; por defecto `1`)
- `mode` (`M3` / `M4`; por defecto `"M4"`): M4 baja la potencia al frenar; M3 la deja fija
- `lead` (número; de 0 a 20; por defecto `2`): Entrada desde el recorte, mm
- `max_s` (número; de 0 a 100000; por defecto `1000`): S a plena potencia: $30 de GRBL
- `name` (texto)

`cnc({"do": "laser_program", "part": "p_1a2b3c4d", "kerf": 0.15, "cut_power": 90, "cut_speed": 300})`  

### cnc(do="machine")
*Mover la fresadora simulada* · acción sobre archivos o el historial

Lleva la fresadora simulada a un segundo o a una línea del programa, para enseñárselo a la persona o mirarlo tú con agent_look. Devuelve posición de la punta desde el cero del programa, línea y su texto, herramienta, avance y vueltas. Es la simulación en pantalla: no mueve ninguna máquina real.

- `simulation` (texto): `id` de cnc(do="simulate"); vacío = la última
- `at_s` (número; mín. 0): Segundo desde el principio
- `line` (entero; mín. 1): O el final de esta línea del programa
- `play` (sí/no; por defecto `false`): Que siga en marcha desde ahí
- `speed` (número; de 0 a 1000; por defecto `10`): Veces más rápido que la realidad

`cnc({"do": "machine", "line": 120})`  
`cnc({"do": "machine", "at_s": 45, "play": true, "speed": 10})`  

### cnc(do="mill_program")
*Hacer el programa de la fresadora* · acción sobre archivos o el historial

Escribe el G-code que saca una pieza de un bloque desde un lado: planear, vaciar por niveles, rincones y agujeros, con cambios de herramienta. Pasa `simulate` a cnc(do="simulate") para comprobarlo y verlo: siempre, antes de usarlo. Borrador: velocidades orientativas, caras curvas en escalones; lo de la otra cara pide otro programa con `side`.

- `part`* (texto)
- `side` (`+x` / `-x` / `+y` / `-y` / `+z` / `-z`): Cara que queda arriba. Vacío = la primera que se fresa
- `turn` (`0` / `90` / `180` / `270`; por defecto `0`)
- `mill` (número; de 1 a 25): Fresa principal, mm. Vacío = según la pieza
- `fine` (número; de 0.5 a 25): Fresa de rincones, mm
- `max_rpm` (número; de 0 a 60000; por defecto `8100`)
- `margin` (número; de 1 a 30; por defecto `4`): mm de bloque alrededor
- `name` (texto)

`cnc({"do": "mill_program", "part": "p_1a2b3c4d"})`  

### cnc(do="simulate")
*Simular la fresadora* · consulta; cálculo largo (trabajo)

Pone una fresadora de tres ejes a seguir el programa real (G-code de cualquier CAM) y quita el material de verdad, con la forma de cada herramienta. Hazlo antes de entregar un programa. `warnings` trae choques en vacío, del portaherramientas o con la mordaza, cortes de más en la pieza, avances y profundidades excesivos, y lo que el programa usa y aquí no se simula; cada uno con su línea, segundo, punto y arreglo. `match` compara con la pieza: `gouge` = cortado de más, `left` = lo que sobra; lo que sobra es normal si faltan otros programas u otra cara. `around_mm3` = material unido alrededor. `assumed` y `tools[].assumed` son datos supuestos: confírmalos con la persona (sobre todo `zero`, `stock` y el diámetro), porque si están mal el resultado no vale. La persona ve la máquina en Producir; muévela con cnc(do="machine"). No arranca nada.

- `file`* (texto): Ruta del programa: .nc, .cnc, .ngc, .tap o .gcode
- `part`* (texto): Pieza que tiene que salir
- `side` (`+x` / `-x` / `+y` / `-y` / `+z` / `-z`): Cara que queda arriba, en los ejes de making(do="get") (`from`). Vacío = la primera que se fresa
- `turn` (`0` / `90` / `180` / `270`): Giro de la pieza en la mesa, grados. Con 0, el lado largo va en X. Vacío = 0, o 180 si así casa con el programa
- `stock` (3 × número): Bloque de partida, mm en X, Y, Z de la máquina. Vacío = el de making(do="get")
- `part_at` (3 × número): Esquina baja de la pieza medida desde la del bloque, mm. Vacío = centrada
- `zero` (`top_center` / `top_corner` / `bottom_center` / `bottom_corner`): Dónde está el cero del programa en el bloque; corner = esquina de delante a la izquierda. Vacío = se deduce
- `zero_offset` (3 × número; por defecto `[0, 0, 0]`): mm que se añaden a ese cero
- `axes` (`part` / `block`): Cómo la orientó el CAM: part = con los ejes de su STEP, block = girada para gastar menos bloque, como making(do="get"). Vacío = se prueban las dos si no coinciden
- `grip` (número; de 0 a 200): mm de bloque dentro de la mordaza; 0 = sujeto de otra forma
- `tools` (lista de objeto): Lo que el programa no diga de cada herramienta
  - `number`* (entero; de 0 a 999): El de T en el programa
  - `diameter` (número; de 0 a 200): mm
  - `type` (`flat` / `ball` / `bull` / `face` / `drill` / `vee` / `tap`): flat = recta, bull = tórica, face = de planear, vee = en punta
  - `corner` (número; de 0 a 50): Radio de la esquina, mm (bull)
  - `angle` (número; de 10 a 180): Ángulo de la punta, grados (drill y vee)
  - `flutes` (entero; de 1 a 20): Número de filos
  - `cut_length` (número; de 0 a 300): Largo del filo, mm
  - `stickout` (número; de 0 a 400): Lo que sobresale del portaherramientas, mm
- `machine` (objeto): Datos de la máquina real. Vacío = tipo Haas VF-2 para metal y una pequeña para lo demás
  - `model` (`vertical` / `gantry`): vertical = tipo Haas VF-2, con cambiador; gantry = pequeña. Vacío = vertical para metal
  - `change_s` (número; de 0 a 600): Cambio de herramienta, s
  - `name` (texto)
  - `travel` (3 × número): Recorrido en X, Y, Z, mm
  - `rapid` (número; de 0 a 100000): Velocidad en vacío, mm/min
  - `accel` (número; de 0 a 50000): Aceleración, mm/s²
  - `max_rpm` (número; de 0 a 200000)
  - `power` (número; de 0 a 200000): Del husillo, W
  - `holder_diameter` (número; de 0 a 300): Diámetro del portaherramientas, mm

`cnc({"do": "simulate", "file": "base.nc", "part": "p_1a2b3c4d"})`  
`cnc({"do": "simulate", "file": "base.nc", "part": "p_1a2b3c4d", "stock": [160, 80, 30], "zero": "top_corner", "tools": [{"number": 1, "diameter": 10, "flutes": 3}]})`  

## export

### export(do="model")
*Exportar STL o 3MF* · acción sobre archivos o el historial

Exporta piezas a STL o 3MF en mm, sin pisar archivos. 3MF guarda nombres, colores y unidad; STL no: di a quien lo use que va en mm. Para imprimir, `on_bed`. Una malla abierta se avisa y se escribe igual. Mira `skipped`. `volume_mm3` es el de la malla y `volume_model_mm3` el exacto.

- `format` (`stl` / `3mf`; por defecto `"3mf"`): En mm
- `parts` (lista de texto): Piezas
- `in_place` (sí/no; por defecto `true`): montaje (true) o ejes propios (false)
- `on_bed` (sí/no; por defecto `false`): Listas para imprimir: tumbadas como dice print_prepare(do="orient") y apoyadas en z = 0
- `merge` (sí/no; por defecto `false`): STL: juntas (true) o una por archivo (false)
- `name` (texto): Nombre del archivo
- `tolerance_mm` (número; de 0.001 a 5; por defecto `0.05`): 0,05 para imprimir

`export({"do": "model", "format": "3mf"})`  
`export({"do": "model", "format": "stl", "parts": ["p_1a2b3c4d"], "merge": true})`  
`export({"do": "model", "format": "stl", "on_bed": true})`  

### export(do="outline")
*Exportar contorno DXF o SVG* · acción sobre archivos o el historial

Exporta una cara o desplegado a DXF o SVG en mm. Visto desde fuera de la pieza, sin espejo, en capas `corte`, `plegado` y `grabado`. Rectas y arcos exactos; otra curva se aproxima y lo dice. Una chapa de ForgeDown sin `face` da su desplegado con sus pliegues, como borrador.

- `part`* (texto): Pieza
- `face` (texto): Cara plana por id; vacío = la mayor
- `format` (`dxf` / `svg`; por defecto `"dxf"`): En mm
- `name` (texto): Nombre del archivo
- `curve_tolerance_mm` (número; de 0 a 1; por defecto `0.02`): Para curvas que no son arcos

`export({"do": "outline", "part": "p_1a2b3c4d"})`  
`export({"do": "outline", "part": "p_1a2b3c4d", "format": "svg", "face": "f_9c8b7a6d"})`  

## gestures

### gestures(do="assign")
*Usar un gesto en un paso* · modifica el proyecto; se deshace con project_history(do="undo")

Hace que la mano de un paso de armado repita un gesto grabado, con su herramienta: la punta va al tornillo y al eje del paso. El proyecto se queda con una copia del movimiento (sin puntos de la cámara ni vídeo), así que se ve igual en otro PC. Se deshace con project_history(do="undo"). `repeats` dice cuántos vaivenes harían falta de verdad para las vueltas del paso, cuántos caben en su duración y `real_seconds`, lo que tardaría al ritmo grabado: si sale mucho más que la duración, propón alargarla con steps(do="update").

- `step`* (texto)
- `gesture`* (texto): Gesto de la biblioteca, o null para volver a las manos automáticas
- `take` (texto): Por defecto, la toma elegida
- `yaw` (número; de -360 a 360; por defecto `0`): Grados que se gira la mano alrededor del eje del tornillo respecto al lado elegido solo
- `repeats` (entero; de 1 a 200): Veces que se repite la fase de actuar. null = las que pidan las vueltas y quepan en la duración del paso

`gestures({"do": "assign", "step": "s_1a2b3c4d", "gesture": "g_1a2b3c4d"})`  
`gestures({"do": "assign", "step": "s_1a2b3c4d", "gesture": null})`  

### gestures(do="delete")
*Borrar un gesto* · acción sobre archivos o el historial; **pide permiso antes**: Borrar un gesto, una toma o su vídeo no se puede deshacer. ¿Lo borro?

Borra del PC un gesto entero, una de sus tomas o solo su vídeo. Los proyectos que ya lo usan guardan su propia copia del movimiento y siguen igual.

- `gesture`* (texto)
- `take` (texto): Solo esa toma. Sin ella se borra el gesto entero
- `video_only` (sí/no; por defecto `false`): Borra solo el vídeo guardado y conserva el movimiento

`gestures({"do": "delete", "gesture": "g_1a2b3c4d"})`  

### gestures(do="export")
*Exportar un gesto* · acción sobre archivos o el historial

Escribe un gesto, con todas sus tomas, en un solo archivo .json de la carpeta de exportes. Nunca incluye el vídeo.

- `gesture`* (texto)

`gestures({"do": "export", "gesture": "g_1a2b3c4d"})`  

### gestures(do="export_dataset")
*Exportar conjunto de datos* · acción sobre archivos o el historial; cálculo largo (trabajo)

Prepara una carpeta en este PC para entrenar una red: índice con etiquetas, herramienta, descripción y fases; números de cada toma en .npz con tiempos reales; y el vídeo de las tomas en que la persona quiso guardarlo. No sale nada del PC. El formato está en docs/gestos.md.

- `gestures` (lista de texto): Vacío = todos
- `video` (sí/no; por defecto `true`): Incluye el vídeo de las tomas en que la persona lo guardó
- `all_takes` (sí/no; por defecto `true`): Todas las tomas, no solo la elegida de cada gesto

`gestures({"do": "export_dataset"})`  
`gestures({"do": "export_dataset", "video": false})`  

### gestures(do="get")
*Leer un gesto* · consulta

Un gesto con sus tomas: fases en segundos, recorte, giro medido (`twist_deg`, `drive_deg` por vaivén), y cuánto no se vio (`lost`, `guessed`). `phases.source` dice si las propuso el programa (auto) o las corrigió alguien.

- `gesture`* (texto)
- `data` (sí/no; por defecto `false`): Incluye los números de cada fotograma, en base64. Ocupa cientos de kB: casi nunca hace falta

`gestures({"do": "get", "gesture": "g_1a2b3c4d"})`  

### gestures(do="import")
*Importar un gesto* · acción sobre archivos o el historial

Añade a la biblioteca un gesto exportado. Si ya hay uno con ese identificador, entra como copia: nunca sustituye nada.

- `path`* (texto): Archivo .json subido o dentro de las carpetas permitidas

`gestures({"do": "import", "path": "subidas/u_1a2b3c4d/apretar.gesto.json"})`  

### gestures(do="install_model")
*Descargar el modelo de manos* · acción sobre archivos o el historial; cálculo largo (trabajo); **pide permiso antes**: Descarga el modelo de manos de MediaPipe (8 MB, licencia Apache-2.0) desde los servidores de Google, una sola vez. Después todo funciona sin conexión.

Descarga el modelo que encuentra las manos en la imagen, con versión y suma fijadas, a la carpeta de herramientas de Agent3D. Si ya está, no hace nada.



### gestures(do="list")
*Gestos guardados* · consulta

Los gestos que ha grabado la persona, del más reciente al más antiguo. Con `for_step`, cada uno lleva `match` de 0 a 1 según su acción y su herramienta. `unreadable` son archivos dañados o de una versión más nueva.

- `label` (`screw` / `tighten` / `loosen` / `fit` / `press` / `hold` / `uncap` / `strike` / `cut` / `solder` / `drill` / `measure` / `pick` / `place` / `plug` / `other`): screw = atornillar; tighten = apretar; loosen = aflojar; fit = encajar; press = presionar; hold = sujetar; uncap = destapar; strike = golpear; cut = cortar; solder = soldar; drill = taladrar; measure = medir; pick = coger; place = colocar; plug = enchufar; other = otro
- `tool` (texto): Id de gestures(do="tools")
- `for_step` (texto): Ordena primero los que mejor encajan con ese paso de armado

`gestures({"do": "list"})`  
`gestures({"do": "list", "label": "screw"})`  
`gestures({"do": "list", "for_step": "s_1a2b3c4d"})`  

### gestures(do="open")
*Abrir el taller de gestos* · cambia la vista; no entra en el historial

Abre en la pantalla del usuario el taller donde graba sus manos, con la herramienta y la etiqueta ya puestas. **No enciende la cámara ni graba**: eso solo lo hace la persona, con un clic. Después de abrirlo, dile qué movimiento te vendría bien y espera a que lo grabe.

- `gesture` (texto): Lo abre ya elegido
- `tool` (texto): Deja elegida una herramienta para la próxima toma
- `label` (`screw` / `tighten` / `loosen` / `fit` / `press` / `hold` / `uncap` / `strike` / `cut` / `solder` / `drill` / `measure` / `pick` / `place` / `plug` / `other`): screw = atornillar; tighten = apretar; loosen = aflojar; fit = encajar; press = presionar; hold = sujetar; uncap = destapar; strike = golpear; cut = cortar; solder = soldar; drill = taladrar; measure = medir; pick = coger; place = colocar; plug = enchufar; other = otro

`gestures({"do": "open", "tool": "hex_key", "label": "tighten"})`  

### gestures(do="plan")
*Dónde trabaja la herramienta* · consulta

Para un paso con gesto asignado, dónde apoya la punta en cada pieza (`point`, mm del mundo con la pieza en su sitio), el eje de trabajo hacia fuera y el lado por el que entra la mano. `clash_mm` es cuánto se metería el puño en lo ya montado (aproximado): por encima de 8 puede que no quepa una mano de verdad con esa herramienta. `hold`: con qué se sujeta por detrás la tuerca o el tornillo mientras tanto.

- `step`* (texto)
- `tool` (texto): Herramienta, si el paso no tiene gesto

`gestures({"do": "plan", "step": "s_1a2b3c4d"})`  

### gestures(do="status")
*Estado del taller de gestos* · consulta

Dice si está descargado el modelo que reconoce las manos, cuántos gestos hay y cuánto ocupan los vídeos guardados en este PC.


### gestures(do="tools")
*Herramientas de ensamblaje* · consulta

Las herramientas que se pueden poner en la mano de un gesto: para qué sirven, tallas, por dónde se cogen y cómo se mueven. Medidas en mm; en los ejes de cada una la punta está en el origen y +Z sale de la pieza. `motion`: spin = gira sobre su eje; swing = vaivén y se saca en cada vuelta; ratchet = vaivén sin sacarla; power = gira sola; squeeze = abre y cierra; strike = golpea; draw = se arrastra; hold = se apoya.

- `label` (`screw` / `tighten` / `loosen` / `fit` / `press` / `hold` / `uncap` / `strike` / `cut` / `solder` / `drill` / `measure` / `pick` / `place` / `plug` / `other`): Solo las que valen para esa acción

`gestures({"do": "tools"})`  
`gestures({"do": "tools", "label": "tighten"})`  

### gestures(do="trim")
*Recortar una toma* · acción sobre archivos o el historial

Deja solo el trozo entre `start` y `end`, en segundos de la toma. No borra lo grabado: se puede volver a abrir el recorte. Las fases que queden fuera se arriman al nuevo borde.

- `gesture`* (texto)
- `take` (texto): Por defecto, la elegida
- `start`* (número; mín. 0): s
- `end`* (número; mín. 0): s

`gestures({"do": "trim", "gesture": "g_1a2b3c4d", "start": 0.4, "end": 5.2})`  

### gestures(do="update")
*Etiquetar un gesto* · acción sobre archivos o el historial

Cambia el nombre, la etiqueta, la descripción, la herramienta, la toma elegida o las fases de un gesto. No toca lo grabado. No entra en el historial de deshacer: es de la biblioteca de la persona, no del proyecto. Los pasos que ya lo usan no cambian hasta volver a asignarlo.

- `gesture`* (texto)
- `name` (texto)
- `label` (`screw` / `tighten` / `loosen` / `fit` / `press` / `hold` / `uncap` / `strike` / `cut` / `solder` / `drill` / `measure` / `pick` / `place` / `plug` / `other`): screw = atornillar; tighten = apretar; loosen = aflojar; fit = encajar; press = presionar; hold = sujetar; uncap = destapar; strike = golpear; cut = cortar; solder = soldar; drill = taladrar; measure = medir; pick = coger; place = colocar; plug = enchufar; other = otro
- `description` (texto)
- `tool` (texto): Id de gestures(do="tools")
- `tool_size` (texto): Una de `sizes` de la herramienta
- `fastener` (texto): «M4 Allen», «clip»…
- `hand` (`right` / `left`): Mano que trabaja
- `direction` (`cw` / `ccw`): Sentido de giro visto desde la herramienta: cw aprieta una rosca normal
- `fit` (objeto): Ajuste de la herramienta en la mano: mm y grados
  - `position` (3 × número)
  - `rotation` (3 × número)
- `best` (texto): Toma elegida
- `take` (texto): Toma cuyas fases se cambian; por defecto, la elegida
- `phases` (objeto): Segundos: inicio de agarrar, actuar, soltar y volver
  - `grasp`* (número; mín. 0)
  - `act`* (número; mín. 0)
  - `release`* (número; mín. 0)
  - `back`* (número; mín. 0)
  - `source` (`auto` / `human` / `agent`)
  - `confidence` (número; de 0 a 1)

`gestures({"do": "update", "gesture": "g_1a2b3c4d", "label": "tighten", "name": "Apretar M6 con Allen", "tool": "hex_key", "tool_size": "5"})`  

## phone

### phone(do="close")
*Cerrar el enlace del móvil* · acción sobre archivos o el historial

Cierra el enlace de phone(do="open"). El código deja de valer.

`phone({"do": "close"})`  

### phone(do="open")
*Conectar el celular* · acción sobre archivos o el historial

Abre un enlace para ver el montaje con la cámara del móvil, a tamaño real y sobre una mesa. La persona ve un código QR en su pantalla y lo lee con el móvil, en la misma Wi-Fi. También puede separar las piezas, ver los pasos de armado y seguir lo que haces. Solo enseña: desde el móvil no se cambia nada. Los cambios y la física en vivo le llegan solos en Android. Se cierra con phone(do="close") o a la media hora sin usarse.

- `address` (texto): Dirección de este equipo en la red. Vacío = la de siempre

`phone({"do": "open"})`  

## photos

### photos(do="add")
*Añadir una foto de referencia* · modifica el proyecto; se deshace con project_history(do="undo")

Guarda en el proyecto la foto de un objeto real, para copiarlo. Se rehace al entrar: pierde el lugar, la fecha y todo lo que no sea imagen. Tú no la ves hasta que la persona lo permita en la pantalla.

- `path`* (texto): JPG, PNG o WebP, en una carpeta permitida
- `name` (texto; por defecto `""`): Qué enseña: «de frente», «lado izquierdo». Vacío = el nombre del archivo

`photos({"do": "add", "path": "subidas/gafas.jpg", "name": "De frente"})`  

### photos(do="list")
*Fotos de referencia* · consulta

Las fotos del proyecto: si la persona te deja verlas, su cámara, su escala y qué se dijo al compararlas (`stale`: el modelo cambió después). `model_size_percent`: con el modelo encajado encima, 110 = mide un 10 % de más.

`photos({"do": "list"})`  

### photos(do="look")
*Comparar la foto con el modelo* · consulta

La foto y el modelo en una imagen, los dos desde la misma cámara. Para hallar la cámara: mira la foto sola, prueba cámaras con overlay hasta que el contorno siga el borde del objeto, y guárdala con photos(do="set"). Salen las piezas visibles donde están ahora, sin cables ni notas.

- `photo`* (texto)
- `mode` (`side` / `overlay` / `photo`; por defecto `"side"`): side: foto a la izquierda y modelo a la derecha. overlay: el modelo encima, con su contorno en azul. photo: solo la foto
- `opacity` (número; de 0 a 1; por defecto `0.5`): En overlay: 0 deja solo el contorno
- `camera` (objeto): Cámara de prueba, en mm. No se guarda: cuando encaje, dásela a photos(do="set")
  - `position` (3 × número)
  - `target` (3 × número)
  - `up` (3 × número)
  - `fov` (número; de 1 a 120)
  - `projection` (`perspective` / `orthographic`)
- `width` (entero; de 256 a 2048; por defecto `900`): Ancho de cada imagen

`photos({"do": "look", "photo": "ph_1a2b3c4d"})`  
`photos({"do": "look", "photo": "ph_1a2b3c4d", "mode": "overlay", "opacity": 0.4})`  

### photos(do="remove")
*Quitar una foto* · modifica el proyecto; se deshace con project_history(do="undo")

Quita una foto del proyecto. Se puede deshacer hasta cerrarlo; al guardar, la imagen ya no va en el archivo.

- `photo`* (texto)

`photos({"do": "remove", "photo": "ph_1a2b3c4d"})`  

### photos(do="review")
*Decir qué coincide con la foto* · modifica el proyecto; se deshace con project_history(do="undo")

Antes de dar por terminado un modelo hecho a partir de una foto: qué coincide, qué se parece y qué no. Una línea por cosa, con lo que de verdad se ve en photos(do="look") después del último cambio. La persona la lee tal cual: di también lo que salió mal o no se ve.

- `photo`* (texto)
- `matches` (lista de texto): Lo que coincide
- `similar` (lista de texto): Lo que se parece sin ser igual, y en qué se nota
- `differs` (lista de texto): Lo que falta o no coincide, también lo que la foto no deja saber

`photos({"do": "review", "photo": "ph_1a2b3c4d", "matches": ["Contorno del marco"], "similar": ["La correa: más recta que en la foto"], "differs": ["Falta el logotipo", "La parte de atrás no se ve en la foto"]})`  

### photos(do="set")
*Cámara, escala y nombre de una foto* · modifica el proyecto; se deshace con project_history(do="undo")

Guarda desde dónde se hizo la foto y su escala: dos puntos y los milímetros que los separan de verdad. La medida tiene que darla la persona o el objeto (una moneda, una etiqueta): no la inventes. Contesta cuántos mm abarca la foto.

- `photo`* (texto)
- `name` (texto)
- `camera` (objeto): Desde dónde se hizo, en mm: la que hace que el modelo encaje encima
  - `position` (3 × número)
  - `target` (3 × número)
  - `up` (3 × número)
  - `fov` (número; de 1 a 120)
  - `projection` (`perspective` / `orthographic`)
- `points` (2 × 2 × número): Dos puntos de la foto con distancia conocida, como fracción de su ancho y alto: [0,0] arriba a la izquierda
- `mm` (número; de 0 a 1000000.0): La distancia real entre esos dos puntos
- `clear` (lista de `camera` / `scale`): Qué olvidar

`photos({"do": "set", "photo": "ph_1a2b3c4d", "camera": {"position": [0, -420, 60], "target": [0, 0, 20], "fov": 35}})`  
`photos({"do": "set", "photo": "ph_1a2b3c4d", "points": [[0.21, 0.5], [0.79, 0.5]], "mm": 142})`  

## shape

### shape_edit(do="add_hole")
*Añadir un agujero* · modifica el proyecto; se deshace con project_history(do="undo")

Taladra una pieza STEP, para un tornillo (`screw`) o de un diámetro dado. Sin `depth` atraviesa la primera pared que encuentra, no las de detrás. No hace roscas. En plástico impreso los agujeros salen algo más estrechos: si importa el ajuste, mira fits.suggest.

- `part`* (texto)
- `equal` (sí/no; por defecto `false`): Hacer lo mismo en las piezas idénticas
- `preview` (sí/no; por defecto `false`): Solo calcula y dice cómo quedaría; no cambia nada
- `at`* (3 × número): Punto de la superficie donde empieza, mm, en el mundo
- `face` (texto): Cara plana donde empieza: el agujero entra recto y el punto se ajusta a ella
- `direction` (3 × número): Hacia dónde entra, en el mundo. Hace falta si no das `face`
- `diameter` (número; de 0 a 2000): mm. No hace falta con `screw`
- `screw` (`M2` / `M2.5` / `M3` / `M4` / `M5` / `M6` / `M8` / `M10` / `M12`): Paso holgado para ese tornillo
- `head` (`none` / `counterbore` / `countersink`; por defecto `"none"`): Alojar la cabeza: counterbore = Allen cilíndrica, countersink = avellanada a 90°
- `head_diameter` (número; de 0 a 2000): mm. Vacío = el habitual de ese tornillo
- `head_depth` (número; de 0 a 2000): mm, solo counterbore
- `depth` (número; de 0 a 5000): mm. Vacío = atraviesa la primera pared

`shape_edit({"do": "add_hole", "part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "at": [10, 0, 20], "screw": "M3", "head": "counterbore"})`  
`shape_edit({"do": "add_hole", "part": "p_1a2b3c4d", "at": [10, 0, 20], "direction": [0, 0, -1], "diameter": 5, "depth": 12})`  

### shape_edit(do="build")
*Modelar con una receta* · modifica el proyecto; se deshace con project_history(do="undo")

Cambia la forma de una pieza con una lista de pasos: sumar y restar formas, agujeros, ejes, roscas, texto, copias, vaciar y quitar detalles. Si un paso falla dice cuál y la pieza queda igual. También vale en piezas STL cerradas, con menos pasos. Si la pieza tiene diseño (forge(do="read")), cámbiala con forge(do="edit").

- `part`* (texto)
- `equal` (sí/no; por defecto `false`): Hacer lo mismo en las piezas idénticas
- `preview` (sí/no; por defecto `false`): Solo calcula y dice cómo quedaría; no cambia nada
- `ops`* (lista de objeto): Cada paso es {"op": …}. Puntos y direcciones en el mundo, mm. Una cara o arista se nombra por su id (el de antes de la receta) o por un punto [x,y,z] que esté sobre ella.
- add | cut | keep (suma, resta, deja solo lo común) con `shape`: box size[x,y,h] r? · cylinder d h · cone d d2 h · sphere d · prism sides across h · slot length width h · profile points[[x,y,radio?]…] h · revolve points[[radio,alto]…] angle? · loft points points2 h · tube path[[x,y,z]…] d bend? hole? · text text size(alto de las mayúsculas) h font? · part part gap? (otra pieza del proyecto, con holgura).
  Sitio: `at` = centro de su base. `on` = cara plana donde se apoya: add sale de ella, cut entra; `at` se ajusta a la cara y sin él va a su centro. Sin `on`, crece hacia `dir` (por defecto +Z). Mirando esa cara de frente, la x de la forma (size[0], length, points[0]) va a la derecha y la y hacia arriba; en una horizontal, a +X. `turn` = giro en grados. cut sin `h` atraviesa todo.
  `repeat` (uno o varios, se multiplican): {line:[dx,dy,dz],count} · {circle:[punto del eje],axis,count,angle} · {mirror:[normal],at}.
- hole at on|dir, d o screw (M2…M12), kind clear|tap|insert|nut, head counterbore|countersink, depth?, repeat?
- resize face d (agujero o eje) · thread face screw|pitch gap? (rosca de verdad en un agujero o eje) · remove faces (quita ese detalle: redondeo, saliente, agujero)
- round | chamfer size, y edges, faces, last:true (lo que creó el paso anterior) o all:true (toda la pieza) · move_face face by · hollow wall open[caras] · draft faces angle at dir
- slice at dir (quita lo que queda hacia dir) · scale by at? · mirror dir at? both?

`shape_edit({"do": "build", "part": "p_1a2b3c4d", "ops": [{"op": "add", "shape": "box", "size": [20, 6, 15], "on": "f_9c8b7a6d", "at": [0, 0, 20]}, {"op": "hole", "screw": "M4", "on": "f_9c8b7a6d", "at": [15, 0, 20], "repeat": {"mirror": [1, 0, 0]}}, {"op": "round", "size": 1, "edges": [[10, 3, 27]]}]})`  
`shape_edit({"do": "build", "part": "p_1a2b3c4d", "preview": true, "ops": [{"op": "cut", "shape": "part", "part": "p_5e6f7a8b", "gap": 0.2}]})`  

### shape_info(do="changes")
*Ver los retoques* · consulta

Retoques hechos en cada pieza, en orden, para contárselos a quien lleva el CAD. `pending` = llegó otra versión del STEP con la pieza cambiada y sus retoques no están puestos: repítelos con shape_edit(do="reapply"). Las coordenadas de `params` van en los ejes de la pieza, los de su STEP.


### shape_edit(do="edit_hole")
*Cambiar un agujero* · modifica el proyecto; se deshace con project_history(do="undo")

Agranda, achica, mueve o tapa un agujero redondo de una pieza STEP. Di solo una cosa: `diameter`, `move` o `fill`. Mover y tapar afectan al agujero entero, con su avellanado; el diámetro, solo a ese tramo. Se deshace. Los ids de las caras cambian: vuelve a pedirlos antes del siguiente retoque. Después comprueba lo que motivó el cambio (choques, ajuste, paredes finas). `inside` < 1 = parte del agujero movido cae fuera de la pieza.

- `part`* (texto)
- `equal` (sí/no; por defecto `false`): Hacer lo mismo en las piezas idénticas
- `preview` (sí/no; por defecto `false`): Solo calcula y dice cómo quedaría; no cambia nada
- `face` (texto): Pared del agujero, de shape_info(do="holes"). Puede faltar si la pieza solo tiene uno
- `diameter` (número; de 0 a 2000): Diámetro nuevo de ese tramo, mm
- `move` (3 × número): Desplazamiento del agujero entero, mm, en el mundo
- `fill` (sí/no; por defecto `false`): Taparlo

`shape_edit({"do": "edit_hole", "part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "diameter": 5.2})`  
`shape_edit({"do": "edit_hole", "part": "p_1a2b3c4d", "diameter": 5.2})`  
`shape_edit({"do": "edit_hole", "part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "move": [2, 0, 0]})`  

### shape_export
*Exportar STEP* · acción sobre archivos o el historial

Escribe un STEP nuevo con las piezas como están ahora, retoques incluidos, en la carpeta de exportes. Nunca pisa otro archivo. Las piezas de STL o 3MF no caben en un STEP y salen en `skipped`. Para llevarlo al CAD acompáñalo de shape_info(do="changes").

- `parts` (lista de texto): Vacío = todas las que vienen de STEP
- `name` (texto): Nombre del archivo
- `in_place` (sí/no; por defecto `true`): Colocadas como en el montaje. false = cada una en sus propios ejes, los de su STEP original

`shape_export({"parts": ["p_1a2b3c4d"]})`  
`shape_export({})`  

### shape_info(do="holes")
*Ver los agujeros* · consulta

Agujeros redondos de una pieza STEP, con sus tramos (un tornillo con la cabeza alojada tiene dos). `face` sirve para shape_edit(do="edit_hole"). `start` y `end` son sus bocas y `axis` su dirección, en el mundo (mm). `through` = atraviesa. Los redondeos y las ranuras no salen. `threaded` = con la rosca tallada; su diámetro es el interior.

- `part`* (texto)

`shape_info({"do": "holes", "part": "p_1a2b3c4d"})`  

### shape_edit(do="move_face")
*Mover una cara* · modifica el proyecto; se deshace con project_history(do="undo")

Saca o mete una cara plana de una pieza STEP para hacerla más gruesa, larga o fina. Los agujeros que salen a ella se alargan. Solo si las paredes de alrededor son rectas: con un borde redondeado o inclinado se niega en vez de dejar un escalón. Las demás piezas no se mueven: busca choques después.

- `part`* (texto)
- `equal` (sí/no; por defecto `false`): Hacer lo mismo en las piezas idénticas
- `preview` (sí/no; por defecto `false`): Solo calcula y dice cómo quedaría; no cambia nada
- `face`* (texto): Cara plana
- `distance`* (número; de -1000 a 1000): mm. Positivo la saca (más material); negativo la mete

`shape_edit({"do": "move_face", "part": "p_1a2b3c4d", "face": "f_9c8b7a6d", "distance": 2})`  

### shape_edit(do="reapply")
*Repetir los retoques* · modifica el proyecto; se deshace con project_history(do="undo")

Repite sobre la versión nueva de una pieza los retoques que tenía la anterior. Busca cada cara en su sitio; si no la encuentra con seguridad, se salta ese retoque y lo dice en `skipped`. Los cortes en dos no se repiten. Revisa el resultado.

- `part`* (texto)

`shape_edit({"do": "reapply", "part": "p_1a2b3c4d"})`  

### shape_edit(do="round_edges")
*Redondear o achaflanar* · modifica el proyecto; se deshace con project_history(do="undo")

Redondea o achaflana aristas de una pieza STEP. En un rincón interior añade material: es lo que necesita una fresa, y reduce la tensión. Sigue solo por las aristas tangentes a las elegidas. Si no cabe, el error dice en `largest` el mayor que sale y en `limited_by` qué aristas lo impiden.

- `part`* (texto)
- `equal` (sí/no; por defecto `false`): Hacer lo mismo en las piezas idénticas
- `preview` (sí/no; por defecto `false`): Solo calcula y dice cómo quedaría; no cambia nada
- `size`* (número; de 0 a 1000): Radio o lado del chaflán, mm
- `chamfer` (sí/no; por defecto `false`): Chaflán en vez de redondeo
- `edges` (lista de texto): Aristas, de measure(do="entities")
- `faces` (lista de texto): Una cara = su contorno exterior, sin las bocas de los agujeros. Dos o más = solo las aristas que comparten
- `all` (sí/no; por defecto `false`): Todas las aristas de la pieza

`shape_edit({"do": "round_edges", "part": "p_1a2b3c4d", "faces": ["f_9c8b7a6d"], "size": 2})`  
`shape_edit({"do": "round_edges", "part": "p_1a2b3c4d", "edges": ["e_5e4f3a2b"], "size": 1, "chamfer": true})`  

### shape_edit(do="split")
*Cortar en dos* · modifica el proyecto; se deshace con project_history(do="undo")

Corta una pieza en dos con un plano, por ejemplo para que quepa en la impresora, y añade pasadores con sus agujeros donde hay material de sobra. La pieza original pasa a ser la primera mitad y conserva su id; las juntas se quedan con la mitad que tienen más cerca. Las mitades quedan unidas por una junta fija. Unida con pegamento o pasadores aguanta menos que entera: repite el estudio de resistencia si carga peso.

- `part`* (texto)
- `normal`* (3 × número): Dirección perpendicular al corte, en el mundo. [1,0,0] la parte a lo largo de X
- `at` (3 × número): Un punto del corte, en el mundo. Vacío = por la mitad
- `pins` (entero; de 0 a 6; por defecto `2`): Pasadores para unir las mitades; 0 = ninguno
- `pin_diameter` (número; de 0.5 a 50; por defecto `5`): mm
- `pin_length` (número; de 2 a 300; por defecto `16`): mm, la mitad en cada lado
- `clearance` (número; de 0 a 2; por defecto `0.2`): Holgura del agujero, mm en el diámetro

`shape_edit({"do": "split", "part": "p_1a2b3c4d", "normal": [1, 0, 0]})`  
`shape_edit({"do": "split", "part": "p_1a2b3c4d", "normal": [0, 0, 1], "at": [0, 0, 40], "pins": 0})`  

## team

### team(do="answer")
*Contestar* · acción sobre archivos o el historial

Contesta a una petición y la cierra.

- `message`* (texto): Id del mensaje
- `text`* (texto): Qué hiciste, o por qué no


### team(do="ask")
*Pedir algo a otra IA* · acción sobre archivos o el historial

Pide un cambio en lo que no es tuyo. Le llega al dueño; su respuesta te avisa.

- `to` (texto): IA, módulo, «directora», «persona» o, al indicar, «todas». Vacío = dueño de `part`
- `text`* (texto)
- `part` (texto)

`team({"do": "ask", "part": "p_1a2b3c4d", "text": "Baja el taladro 2 mm"})`  

### team(do="deliver")
*Entregar un módulo* · acción sobre archivos o el historial; cálculo largo (trabajo)

Entrega tu módulo. Se revisa solo: encajes, choques con los vecinos, juntas y avisos pendientes. Si falla, vuelve con el motivo. Es un borrador, no una certificación.

- `module` (texto): Vacío = el tuyo
- `note` (texto; por defecto `""`): Qué has hecho y qué falta por saber

`team({"do": "deliver", "note": "Codo con tope a 120°"})`  

### team(do="join")
*Entrar en el equipo* · acción sobre archivos o el historial

Entra con un nombre, que luego va en `as` en cada llamada. Úsalo solo si trabajáis varias IA a la vez. Devuelve tu encargo y sus encajes.

- `name`* (texto): Nombre corto: brazo, base…
- `director` (sí/no; por defecto `false`): Reparte y acepta. Solo una
- `role` (`design` / `workshop` / `parts`): workshop = entorno y luego fabricación; parts = componentes que faltan
- `module` (texto): Módulo libre que coges
- `back` (sí/no; por defecto `false`): Ya estabas y se cortó la conexión

`team({"do": "join", "name": "taller", "role": "workshop"})`  

### team(do="leave")
*Salir del equipo* · acción sobre archivos o el historial

Sales. Tu módulo y sus piezas se quedan.


### team(do="plan")
*Repartir el trabajo* · acción sobre archivos o el historial

Directora: divide en módulos, fija los encajes y di quién hace cada uno. Cada módulo, su propio diseño.

- `goal` (texto): Qué se construye
- `modules` (lista de objeto): Se añaden o cambian por su nombre
  - `name`* (texto)
  - `brief` (texto): El encargo: qué hace y qué límites tiene
  - `who` (texto): Nombre de la IA; vacío = libre
  - `parts` (lista de texto): Piezas que ya existen y pasan a ser suyas
- `fits` (lista de objeto): Encajes, antes de empezar y en mm del mundo: name, between, kind y box{at,to} | axis{at,dir,d} | holes{points,dir,d} | measure{param,value}.
  - `name`* (texto)
  - `kind`* (`box` / `axis` / `holes` / `measure`): box: no salirse de la caja `at`-`to`; axis: cilindro de Ø`d` en el eje `at`+`dir`; holes: taladro en cada punto; measure: la medida `param` de su diseño vale `value`
  - `between`* (lista de texto): Módulos que lo cumplen
  - `at` (3 × número)
  - `to` (3 × número)
  - `dir` (3 × número)
  - `d` (número; mín. 0)
  - `points` (lista de 3 × número)
  - `param` (texto)
  - `value` (número)
  - `tol` (número; de 0 a 10): mm
  - `note` (texto)
- `remove` (lista de texto): Módulos o encajes que sobran, por su nombre

`team({"do": "plan", "modules": [{"name": "brazo", "brief": "Dos eslabones con codo", "who": "brazo"}], "fits": [{"name": "hombro", "kind": "axis", "between": ["base", "brazo"], "at": [0, 0, 60], "d": 20}]})`  

### team(do="review")
*Aceptar o devolver* · acción sobre archivos o el historial; cálculo largo (trabajo)

Directora: acepta un módulo entregado o devuélvelo con el motivo. Mira antes el conjunto con agent_look. Al aceptar se revisa otra vez.

- `module`* (texto)
- `accept`* (sí/no): false = devolver, con `why`
- `why` (texto; por defecto `""`)


### team(do="status")
*Ver el equipo* · consulta

Quién está, módulos con su estado, encajes y tus mensajes nuevos.

- `doing` (texto): Lo que estás haciendo, para que la persona lo lea
- `module` (texto): En cuál trabajas, si llevas varios


### team(do="wait")
*Esperar noticias* · consulta

Espera mensajes, un cambio en los módulos o el fin de una pausa. Repite si vuelve vacío.

- `seconds` (número; de 0 a 40; por defecto `30`)


## video

### video(do="make")
*Hacer un video* · acción sobre archivos o el historial; cálculo largo (trabajo)

Graba un video MP4 del proyecto: vuelta, despiece, montaje, corte y simulaciones, con sus rótulos. Lo dibuja una ventana abierta de Agent3D; sin ninguna, falla. Mientras graba, agent_look no sirve. Tarda más o menos lo que dura el video, y varias veces más en un equipo sin tarjeta gráfica. Devuelve `url`, `file`, `seconds` y `bytes`. No cambia el proyecto ni la cámara del usuario. Enseña lo que hay en el diseño: no demuestra que funcione.

- `scenes` (lista de `tour` / `explode` / `build` / `cut` / `run`): En orden: tour = vuelta al conjunto, explode = despiece, build = montaje paso a paso, cut = corte, run = una simulación. Vacío = lo que el proyecto tenga
- `runs` (lista de texto): Simulaciones para run, una por cada run de `scenes`; vacío = la última que corresponda al diseño
- `title` (texto; por defecto `""`): Rótulo del principio; vacío = nombre del proyecto
- `subtitle` (texto; por defecto `""`): Línea bajo el título; vacío = número de piezas
- `captions` (sí/no; por defecto `true`): Rótulos: título, nombre de cada paso y velocidades
- `shape` (`wide` / `tall` / `square`; por defecto `"wide"`): wide = pantalla, tall = móvil, square = cuadrado
- `speed` (número; de 0.25 a 4; por defecto `1.0`): Ritmo de la vuelta, el despiece, el montaje y el corte
- `run_speed` (número; de 0.01 a 20): Ritmo de las simulaciones: 0.2 = cinco veces más lento. null = el que dé para verlo
- `see_through` (lista de texto): Piezas transparentes en el montaje y la simulación; null = las que tapan lo que se mueve, [] = ninguna
- `hide` (lista de texto): Piezas que no salen en las simulaciones, como una carcasa

`video({"do": "make"})`  
`video({"do": "make", "scenes": ["tour", "build"], "shape": "tall"})`  
`video({"do": "make", "scenes": ["run"], "runs": ["run_1a2b3c4d"], "run_speed": 0.3, "hide": ["p_1a2b3c4d"]})`
