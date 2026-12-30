# Diseñar con ForgeDown

**Cuándo:** hay que crear una pieza desde cero, o una que luego va a cambiar de medidas. También para añadir cosas editables a un STEP. Para un cambio suelto en una pieza que no volverás a tocar bastan los [retoques](retoques.md) o una [receta](recetas.md).

ForgeDown es el lenguaje de Agent3D: la pieza es su texto y se rehace al cambiarlo.

Si es un aparato, o algo con varias piezas, empieza por [planear](planear.md): aquí se dibuja lo que allí se decidió.

## Pasos
0. Mira si ya está hecho: `forge(do="learn", topic="biblioteca")` da el índice (y `topic="biblioteca motor"`, las fichas de lo que lleve esa palabra): tiene ruedas, bisagras, reductoras, pinzas, soportes de servo, cajas y los componentes comprados con sus agujeros. Se usan con `use rueda = biblioteca.rueda diametro 65 mm`.
1. `forge(do="learn")`: el lenguaje en una página. Con `topic`, los campos de una operación. No lo escribas de memoria.
2. Pregunta o mide lo que no sepas: con qué encaja, qué tornillos, cómo se fabrica. No inventes una medida que tenga que encajar.
3. `forge(do="create", source, preview: true)`. Lee `steps` (cuánto cambia cada paso), `size`, `checks` y `warnings`.
4. Créala sin `preview` y con `look: true`. La imagen y las cifras deben contar lo mismo.
5. Si falla un `must`, un `clear` o un requisito, `forge(do="fix", part)` lo arregla solo moviendo las medidas con margen. Por eso, da margen a las que puedan cambiar.
6. `forge(do="try", part)`: prueba las medidas en sus extremos. Si alguna combinación falla, corrige el diseño o estrecha el margen.
7. Colócala con `parts_place(do="move")` y únela con `joints`.

## Cambiarla
- Si falla, el error trae **todas** las líneas mal y su arreglo: corrígelas en una sola llamada.
- Una medida: `forge(do="edit", part, params: {"ancho": 50})`.
- En un conjunto grande con `clear` o `reach`, ajusta con `travels: false` y pasa el último cambio sin él.
- Una línea: `edits: [{"old": "round 2 mm", "new": "round 3 mm"}]`, con el trozo exacto de `forge(do="read")`.
- Las juntas, notas y estudios que apuntaban a sus caras las siguen. Mira `suspect_joints` si aparece.
- `design_drifted`: alguien la retocó por otro lado. Cuéntalo antes de usar `drift: "discard"`, que pierde ese cambio.

## Varias piezas que encajan
Bisagras, ejes con soportes, cajas con tapa: un solo diseño con `assembly` en vez de `part` (`forge(do="learn", topic="assembly")`). Las medidas comunes van arriba, así que cambiar el eje cambia su agujero.
- Sale una pieza por cada `piece`, en un grupo, ya colocadas y con sus juntas. No las vuelvas a colocar ni a unir a mano.
- `forge(do="edit")` con cualquiera de ellas las rehace todas. Conservan su sitio, sus notas y el motor de sus juntas. Quitar una `piece` del texto borra la pieza.
- `fit` comprueba la holgura entre un eje y su agujero, y el conjunto se niega si dos piezas se cortan al montarlas. `clear` recorre las uniones entre sus topes y dice choques y holgura mínima (`min` para exigirla); `reach` da la caja o nube de una cara y si llega a un punto. Son aproximados: lee su `note`.

## Sobre un STEP
`forge(do="adopt", part)` y añade pasos después de `base = import original`. Al llegar otra versión del archivo, `edit` con `drift: "rebase"`. Sus medidas originales no se recuperan: dilo.

## Buen diseño
- Pon como `param` lo que la persona querrá cambiar, con margen y etiqueta en su idioma. Lo demás, calculado con `let`.
- Apoya cada cosa en una cara (`on pie.top`), no en cotas sueltas: así se mueve con ella.
- Cada pieza, sujeta por algo que se vea: tornillo, tope, encaje o plano. Una junta `fixed` no sujeta nada.
- Una carcasa es una pared con hueco (`hollow`), no un bloque; también si está esculpida.
- Nombres que digan qué es: `pared`, `tornillos`; no `b1`.
- Una regla `must` por cada cosa que la persona pidió y se pueda medir.
- Un comentario donde un cambio inocente estropearía algo.

## Errores comunes
- **`at` con `on` se cuenta desde el centro de esa cara**, no desde el origen.
- **Un taladro que cruza dos orejas** es un solo eje: `place pasador on axis soporte.taladro.side` y `fit` lo aceptan tal cual.
- **`hole M4` es de paso.** Para roscarle el tornillo, `tap`; en plástico, `insert` o `nut`.
- **Redondear antes de copiar.** Lo redondeado no se copia: copia primero.
- **`thread`** talla la rosca y es lento. Solo si se imprime.

## Límites
Hace piezas mecánicas: placas, soportes, cajas, ruedas y ejes. También dibuja contornos planos (rect, círculo, polígono, ranura, trazado, SVG o DXF), los combina en 2D y los levanta, los tornea o los barre. Y engranajes de evolvente (`gear`: recto, helicoidal con `helix`, en espiga con `herringbone`, cónico con `bevel`, corona con `internal` y cremallera con `rack`) con `axis_distance` para la distancia entre dos ruedas: son para prototipos y no comprueban ninguna norma ni la resistencia.

También tiene, cada cosa con su `topic` en `forge(do="learn")`: transiciones entre contornos (`loft`), chapa con dobleces y desplegado (`sheet`, `bend`), superficies de forma libre (`surfaces`) y formas orgánicas esculpidas (`sculpt`). Lo que sigue siendo de un CAD: carrocerías con continuidad exacta entre superficies y conjuntos de cientos de piezas. No diseñes armas, sus piezas ni réplicas.

## Comprobar
`steps` suma lo esperado, `size` es el pedido, todo `checks` se cumple, `forge(do="try")` no falla y la imagen enseña lo que se pidió. Crear la pieza no demuestra que aguante ni que encaje: eso lo dicen [esfuerzos](esfuerzos.md), [ajustes](ajustes.md) y los choques.
