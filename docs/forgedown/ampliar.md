# Ampliar ForgeDown

Para quien le añada algo, persona o IA. Casi todo se hace **sin tocar el lector**: se declara una operación y el resto (errores, ayuda, referencia, pruebas) sale solo.

## Dónde está cada cosa
Todo en `backend/agent3d/plugins/forge/`.

| Archivo | Qué hace | ¿Lo tocas? |
|---|---|---|
| `ops/*.py` | Formas, operaciones y dibujos planos | **Casi siempre solo esto.** Un archivo nuevo se carga solo |
| `drawing.py` | Geometría de los dibujos planos y el nombre de cada tramo | Al añadir una forma o un tipo de contorno nuevo |
| `constraints.py` | Restricciones de un dibujo plano: variables, ecuaciones y mínimos cuadrados | Al añadir un tipo de relación |
| `registry.py` | Qué es un campo, una forma, una operación | Para un tipo de campo nuevo |
| `bind.py` | Convierte lo escrito en valores | Para un tipo de campo nuevo |
| `units.py` | Unidades | Una línea por unidad |
| `evaluate.py` | Fórmulas y funciones (`row`, `min`…) | Para una función nueva |
| `body.py` | Sigue el nombre de cada cara | Con mucho cuidado |
| `engine.py` | Recorre los pasos, coloca, guarda resultados | Pocas veces |
| `routes.py`, `strands.py` | Recorridos y sólidos de las piezas largas (`strand`) | Pocas veces |
| `reroute.py` | Lo que se arrastra en el visor, escrito de vuelta en la línea de un `strand` | Al dar a `strand` un campo que se edite a mano |
| `syntax.py` | Texto a árbol. No sabe qué operaciones existen | Solo si cambia la gramática |
| `helping.py`, `__init__.py` | Ayuda y comandos | Pocas veces |

El camino de una línea: `syntax` la separa en términos → `bind` los reparte entre los campos declarados → `engine` llama a la función → la función cambia `engine.body`.

## Antes de programar
1. ¿Se puede escribir ya como **componente** en ForgeDown? Entonces es una muestra, no una operación.
2. ¿Es una forma (se suma y se resta) o una operación (cambia la pieza)?
3. Escribe cómo quedaría la línea. Si hay que explicarla, cámbiala.

## Añadir un componente a la biblioteca
Un archivo `.forge` en `biblioteca/` con su `assembly` y, arriba, `// @título`, `@imprime`, `@tornillos`, `@montaje`, `@caras` y `@nota`. Se pide por el nombre del archivo y sale solo en el tema `biblioteca`. Añádelo a `tests/forge/test_library.py` con su valor normal y sus extremos, y míralo dibujado, también desde abajo y en corte.

## Añadir una forma
La base va en z=0, centrada, y crece hacia `k·z` (`k` vale −1 cuando un corte entra en una cara).

```python
# ops/shapes.py
@shape("star", "Estrella", [
    Field("tips", "count", "Cuántas puntas", True),
    Field("d", "size", "Diámetro por las puntas", True),
    H,                                    # el alto, común a casi todas
], "remate = add star tips 5 d 30 mm h 4 mm at [0, 0, 0]", FLAT)
def star(a, h, k):
    r = a.d / 2
    points = [(q * math.cos(t), q * math.sin(t)) for i in range(2 * a.tips) for q, t in [(r if i % 2 == 0 else r / 2, math.pi * i / a.tips)]]
    return _raised(points, h, k)
```
Con eso funcionan `add star`, `cut star` y `keep star`, colocarla, repetirla y nombrar sus caras. `_raised` levanta un contorno y numera sus lados. Para otra cosa devuelve `Drawn(solido)`.

Si la forma sabe nombrar sus caras mejor que el motor, que empieza por `start`, `end`, `sides` y `side[i]`, devuelve `Drawn(solido, names=lambda cara: ("bore",))`: esos nombres son los que valen, y las seis direcciones se añaden igual. Lo usan las formas que siguen un recorrido (`ops/sweeps.py`), que saben qué cara es la boca y cuál el hueco. Para una forma nueva con recorrido no calcules curvas: `core/curves.py` tiene la curva suave que comparten cables y piezas largas, y `forge/routes.py` las rectas, arcos, poleas, orientación y largo.

## Añadir un dibujo plano
Un dibujo plano es un paso que no cambia la pieza: deja un valor que se usa en `add`, `cut`, `keep`, `revolve`, `sweep` o en otro dibujo.

```python
# ops/draw.py
@draw("star", "Estrella plana", [Field("points", "count", "Cuántas puntas", True), *PLACE2],
      "estrella = star points 5 at [0, 0] mm", FLAT)
def star(e, step, a):
    ns = step.rsplit(".", 1)[-1]                                  # Delante de los nombres de sus tramos: estrella.side[0]
    corners = [(r * math.cos(t), r * math.sin(t)) for t in turns(a.points)]  # Los puntos del borde
    drawing = place_drawing(trace_drawing(corners, ns), _spots(a), a.turn, ns, step)
    return drawing, "Estrella de 5 puntas"                        # El dibujo y lo que lee la persona
```
`Drawing` guarda sus caras en z=0 y cada tramo del borde con sus nombres (`side[i]`, `corner[i]`). Al combinar, `_carry` pasa el nombre de un tramo viejo al nuevo que sigue por el mismo sitio; si no hay uno claro, `_fresh` le da uno del paso. Al levantarlo, `raised` da a cada cara el nombre de su tramo. Para un contorno de fuera, devuelve los bucles cerrados a `_loops_to_faces`, que anida los de dentro como huecos. Los campos `drawing` y `contour` del registro aceptan un dibujo por su nombre, y `spot` es un `[x, y]` o una lista de ellos.

## Añadir una operación
```python
# ops/finish.py
@op("push", "Saca (+) o mete (−) una cara plana", [
    Field("face", "face", "Cuál", True, bare=True),   # bare: puede ir sin su nombre
    Field("by", "length", "Cuánto", True),
], BLOCK + "mas = push pie.top by 3 mm", {"new": "las caras nuevas"})
def push(e, step, a):
    face = e.face(a.face)                 # la cara de verdad; el error ya lo da el motor
    …
    e.body = adopt(e.body, forma, step, historial)
    return "Saca una cara 3 mm"           # lo que lee la persona
```

Lo que da el motor (`e`):

| | |
|---|---|
| `e.body` | La pieza hasta ahora. **No se modifica: se sustituye** |
| `e.face(ref)`, `e.faces(ref)`, `e.edges(ref, only)` | De un campo a geometría, con errores claros |
| `e.seat(a)` | Dónde va, si usas los campos de `PLACE` |
| `e.apply(step, "add" o "cut", cuerpo)` | Suma o resta comprobada, y la guarda para poder copiarla |
| `e.p(punto)`, `e.d(dirección)` | De los ejes del bloque a los de la pieza. **Úsalos siempre**: dentro de un componente son distintos |
| `e.notes.append(…)` | Aviso que no impide seguir |
| `raise Wrong(qué pasa, cómo salir)` | Error. El motor le pone la línea y el nombre |

## La regla de las caras
Es lo que sostiene el lenguaje. Al terminar un paso, **toda cara tiene dueño y ninguna tiene el equivocado**.

- Con `e.apply` ya está hecho.
- Si cambias la forma por tu cuenta, acaba con `e.body = adopt(e.body, forma, step, historial)`. `historial` es la operación de OpenCascade: sirve si tiene `Modified` e `IsDeleted`, o `ModifiedShape`. Sin él, las caras se reconocen por sitio, y solo valen las que no se movieron.
- Si tu operación mueve caras sin historial, llévalas tú. `push` es el ejemplo.
- Ante la duda, pierde el nombre. Un error claro se arregla; una cara equivocada se fabrica.

## Un tipo de campo nuevo
Una entrada en `registry.KINDS` (qué es, en palabras) y otra en `bind.CONVERT` (cómo se convierte). Si nombra caras o pasos en vez de un valor, va en `bind.SYMBOLS`. Devuelve siempre algo inmutable: forma parte de la clave con la que se guarda el paso.

## Una función o una unidad
```python
@func("half", "La mitad", "half(ancho)")
def _half(a): return Q(_num(a).v / 2, a.d)
```
`Q` es valor más unidad. Una unidad es una línea en `units.UNITS`.

## Probarlo
```
cd backend
.venv/Scripts/python -m agent3d.cli skill          # rehace la ayuda y la referencia
.venv/Scripts/python -m pytest tests/forge
.venv/Scripts/ruff check agent3d tests
```
El ejemplo que declaraste ya se ejecuta como prueba, y se comprueba que no deja caras sin nombre. Añade tú:
1. Un volumen **contra una cuenta hecha a mano**, no contra lo que salió.
2. Que un nombre anterior sigue valiendo después de tu paso.
3. El caso imposible y su mensaje.
4. Si es algo grande, un diseño en `examples/forgedown/` con márgenes: se prueba solo en sus extremos. `forge.try` prueba además mezclas al azar.

Y pruébalo con una IA que no lo haya visto. Si falla dos veces igual, cambia el lenguaje.

## Versiones
**Dentro de la 1** se puede: añadir operaciones, formas, funciones, unidades y campos opcionales; aceptar algo que antes era un error; mejorar mensajes.

**Obliga a una 2:** quitar o renombrar algo, volver obligatorio un campo, cambiar un valor por defecto, o que un diseño existente dé otra forma. Entonces:
1. Sube `syntax.VERSION` y acepta las dos.
2. Escribe un convertidor de texto de la 1 a la 2 que conserve los comentarios.
3. Los diseños guardados no se reescriben solos: se convierten al editarlos.

Hoy un diseño de una versión más nueva se rechaza con un mensaje y su texto queda como está.

## Lo que no se hace
- Ejecutar código del diseño, leer archivos o usar la red.
- Arreglar en silencio lo que está mal escrito.
- Copiar código, sintaxis o textos de otros lenguajes. Las ideas, sí, diciendo de dónde vienen.
- Añadir dependencias sin pasar por `docs/LICENSES.md`.

## Trampas conocidas
- OpenCascade puede dar un sólido «válido» con el volumen mal. Por eso `combine` calcula dos veces: no la esquives. Mídelo con `body.volume`: el rápido se va hasta un 3 % en una cara de spline recortada, y el preciso cuesta un 40 % más, así que solo se usa ahí.
- Un barrido tiene siempre volumen de sección × largo del eje. Si sale otra cosa, está mal. Pero **uno que se atraviesa a sí mismo también cumple esa cuenta**: los solapes se niegan antes, midiendo distancias, y se contrastan con cortes de la malla.
- Un barrido por un quiebro sin radio sale mal y OpenCascade lo da por bueno: ni se intenta.
- `Face.center()` de un cilindro cae en su pared, no en su eje.
- El centro de una cara con agujeros puede caer fuera de ella: usa `body._inner_point`.
- En un vaciado, el historial puede dar la cara de dentro como si fuera la de fuera: `hollow` no lo usa.
- Tras unir caras que siguen una en otra, una misma cara tiene varios nombres. No supongas que cada cara tiene uno.

## Probar con diseños al azar
Tras tocar el motor o añadir una operación, desde `backend`: `python tests/forge/fuzz.py --seed 1 --count 500` (con `PYTHONPATH=.`), y `--family chaos` para medidas sin sentido. Mide cada resultado por otro camino: volumen a mano y por la malla, que cierre y no se atraviese, nombres de las caras, mismo texto mismo resultado, y girada igual. Con la misma semilla salen los mismos diseños. Si añades una operación, añade su generador; si sale un fallo, redúcelo y déjalo en `test_fuzz.py`.
