# Requisitos: qué tiene que cumplir

**Cuándo:** en cuanto el usuario diga un límite («que no pese más de 2 kg», «que la mordaza abra 60 mm», «que aguante 3000 N con margen»), y después de cada cambio del diseño.

## Pasos
1. Apúntalo **antes de calcular** con `checks(do="add")`, con el motivo en `why`. Si primero miras el resultado y luego eliges el listón, no prueba nada.

   | Lo que se pide | `rule` |
   |---|---|
   | Que nada choque al moverse | `{"kind": "no_clash"}` |
   | Hueco entre dos piezas | `{"kind": "clearance", "a": …, "b": …, "min_mm": 0.3}` |
   | Pared mínima | `{"kind": "wall", "part": …, "min_mm": 2}` |
   | Peso máximo | `{"kind": "mass", "max_kg": 2}` |
   | Que quepa | `{"kind": "size", "max_mm": [256, 256, 256]}` |
   | Que monte aunque cada pieza salga con su error | `{"kind": "assembles", "min_percent": 99}` |
   | Que aguante | `{"kind": "strength", "study": …, "min_factor": 3}` |
   | Que haga su trabajo | `{"kind": "function", "run": …, "expect": […], "repeat": 2}` |

2. `checks(do="run")`. Mide lo pendiente y devuelve todos. La resistencia no la calcula: si sale `needs: "fea.solve"`, lanza ese estudio ([esfuerzos](esfuerzos.md)).
3. En cada `fail`, `text` dice qué falla y dónde. En un choque, `joint` y `at` dicen con qué junta y desde qué valor: llévala ahí con `joints(do="set_value")` y enséñalo.
4. Si la pieza es de ForgeDown, `forge(do="fix")`: Agent3D busca el menor cambio de medidas que cumple todo, lo confirma y lo aplica. No tantees tú. Con `apply: false` solo lo propone. Si dice `not_found`, lee `moves` y cambia el diseño.
5. Si no, propón el arreglo. Si llega otra versión del STEP, `import_file(do="step")` con `mode: "revise"` ([importar](importar.md)) y vuelve al paso 2.

## Prueba final
Antes de dar un diseño por terminado, `checks(do="final")`. Mira choques y paredes, movimiento, resistencia y pandeo, requisitos, montaje e impresión, y contesta una sola cosa: `answer` = `yes`, `no` o `unknown` (algo no se pudo mirar).
1. Deja hecho antes lo que solo tú sabes: los requisitos, un estudio con sus cargas y el factor que se le pide, y los pasos de montaje.
2. Arregla cada `fail` y completa cada `unknown`: `needs` dice con qué. Repite: lo que no cambió no se vuelve a calcular.
3. En requisitos cuentan también las reglas `must`, `clear` y `reach` de ForgeDown y que el conjunto esté entero. Una rota se arregla en el diseño con `forge(do="edit")`, no aflojando la regla.
4. Da a la persona `text` y el porqué de lo que no sea `pass`. Un `unknown` es «no se pudo mirar», no «sí».

Si la persona dice que un apartado no hace falta (un adorno no lleva peso), `checks(do="not_needed")` con su motivo. Nunca lo quites tú para que salga que sí.

## Errores comunes
- **Contar un `unknown` como cumplido.** Significa que no se midió, que caducó o que falta un dato.
- **Bajar el listón o quitar el requisito porque falla.** Es decisión del usuario; si la toma, escribe el motivo con `checks(do="update")`.
- **Inventar un número.** Si el usuario no lo dio, propón uno, di de dónde sale y espera a que lo acepte.
- **Creer que `no_clash` lo mira todo:** mueve las juntas una a una, en 17 posiciones cada una y sin fuerzas. No prueba dos juntas en marcha a la vez.
- **Cambiar el movimiento para que salga.** `checks(do="update")` sin `run` conserva el que había. Uno más suave es otra prueba: díselo al usuario.
- **Decir «cumple, así que es seguro».** Solo se miró lo que está escrito.

## Que haga su trabajo
Un mecanismo bonito que no hace lo suyo es el fallo más corriente. Si algo se mueve, escribe qué tiene que conseguir antes de probarlo.

1. Con las piezas en su montaje (`parts_place(do="reset")`), haz el movimiento completo con `motion_simulate`: acercar, hacer la fuerza, soltar y volver. Mete lo que carga de verdad: el bloque que coge, el peso que sube, el empujón (`loads`).
2. Añade el requisito con ese `run` y sus condiciones. Se guarda el movimiento, no el resultado. Ejemplo, una pinza que sujeta un bloque y lo suelta:
   ```json
   {"kind": "function", "run": "run_1a2b3c4d", "repeat": 2, "expect": [
     {"of": "contact", "a": "p_dedo", "b": "p_bloque", "min": 10, "when": "always", "start": 0.5, "end": 1.5},
     {"of": "slip", "a": "p_bloque", "b": "p_dedo", "max": 1, "when": "always", "start": 0.5, "end": 1.5},
     {"of": "contact", "a": "p_dedo", "b": "p_bloque", "max": 0, "when": "end"}]}
   ```
   `of` mide una junta (`value`, `velocity`, `force`, `torque`, `motor`) o piezas: `contact` (N entre dos), `slip` (mm que se desliza una respecto a otra), `turn` (grados que gira) y `rise` (mm que sube). `when` es `always`, `sometime` o `end`, dentro de `start` y `end`.
3. Repítelo: con `repeat: 2` se ve si vuelve a funcionar sin recolocar nada. El movimiento tiene que acabar donde empieza.
4. Una condición por cada cosa que importe: que sujete, que no resbale, que suelte, que vuelva. Si solo miras una, las demás pueden fallar sin que se note.
5. En un `fail`, `expect` da lo medido, cuándo y en qué vuelta, y `run` es la simulación para verla con `motion_results(do="playback")`. Arregla el diseño, no la condición.

Entre piezas unidas por una junta no se calcula el apriete. Un pico más corto que un fotograma puede escaparse a un mínimo; contra un máximo sí se vigila el mayor de cada junta.

## Comprobar
`checks(do="list")` sin `unknown`, y cada `fail` contado al usuario con su propuesta.
