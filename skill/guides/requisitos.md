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

2. `checks(do="run")`. Mide lo pendiente y devuelve todos. La resistencia no la calcula: si sale `needs: "fea.solve"`, lanza ese estudio ([esfuerzos](esfuerzos.md)).
3. En cada `fail`, `text` dice qué falla y dónde. En un choque, `joint` y `at` dicen con qué junta y desde qué valor: llévala ahí con `joints(do="set_value")` y enséñalo.
4. Si la pieza es de ForgeDown, `forge(do="fix")`: Agent3D busca el menor cambio de medidas que cumple todo, lo confirma y lo aplica. No tantees tú. Con `apply: false` solo lo propone. Si dice `not_found`, lee `moves` y cambia el diseño.
5. Si no, propón el arreglo. Si llega otra versión del STEP, `import_file(do="step")` con `mode: "revise"` ([importar](importar.md)) y vuelve al paso 2.

## Prueba final
Antes de dar un diseño por terminado, `checks(do="final")`. Mira choques y paredes, movimiento, resistencia y pandeo, requisitos, montaje e impresión, y contesta una sola cosa: `answer` = `yes`, `no` o `unknown` (algo no se pudo mirar).
1. Deja hecho antes lo que solo tú sabes: los requisitos, un estudio con sus cargas y el factor que se le pide, y los pasos de montaje.
2. Arregla cada `fail` y completa cada `unknown`: `needs` dice con qué. Repite: lo que no cambió no se vuelve a calcular.
3. No mira las reglas `must`, `clear` y `reach` de ForgeDown ni si el conjunto está incompleto: eso lo dicen `forge(do="read")` y `forge(do="edit")`. Con una regla rota, el diseño no está listo aunque conteste `yes`.
4. Da a la persona `text` y el porqué de lo que no sea `pass`. Un `unknown` es «no se pudo mirar», no «sí».

Si la persona dice que un apartado no hace falta (un adorno no lleva peso), `checks(do="not_needed")` con su motivo. Nunca lo quites tú para que salga que sí.

## Errores comunes
- **Contar un `unknown` como cumplido.** Significa que no se midió, que caducó o que falta un dato.
- **Bajar el listón o quitar el requisito porque falla.** Es decisión del usuario; si la toma, escribe el motivo con `checks(do="update")`.
- **Inventar un número.** Si el usuario no lo dio, propón uno, di de dónde sale y espera a que lo acepte.
- **Creer que `no_clash` lo mira todo:** mueve las juntas una a una, en 17 posiciones cada una y sin fuerzas. No prueba dos juntas en marcha a la vez.
- **Decir «cumple, así que es seguro».** Solo se miró lo que está escrito.

## Comprobar
`checks(do="list")` sin `unknown`, y cada `fail` contado al usuario con su propuesta.
