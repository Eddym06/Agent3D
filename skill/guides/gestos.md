# Gestos de las manos del usuario

**Cuándo:** un paso de armado se entiende mejor con la mano y la herramienta del usuario que con las manos automáticas, o el usuario quiere grabar cómo lo hace.

Tú no enciendes la cámara ni grabas ni guardas: eso solo lo hace la persona. Tú pides, miras, etiquetas y asignas.

## Pasos
1. `gestures(do="list")` con `for_step`: si ya hay uno con `match` alto, úsalo.
2. Si no hay, `gestures(do="tools")` para elegir herramienta y `gestures(do="open")` con `tool` y `label`. Dile qué movimiento necesitas, en una frase («acerca el Allen, aprieta tres vaivenes y retíralo»), y espera.
3. Cuando lo guarde, `gestures(do="get")`: mira `stats.lost`, `stats.guessed` y las fases. Corrige nombre, etiqueta o fases con `gestures(do="update")`; recorta con `gestures(do="trim")`.
4. `gestures(do="assign")` en el paso. Lee `repeats.real`, `real_seconds` y `warnings`: si al ritmo grabado dura mucho más que el paso, propón alargarlo con `steps(do="update")`.
5. `gestures(do="plan")`: con `clash_mm` por encima de 8 puede que no quepa la mano; prueba otro `yaw` en `gestures(do="assign")` o propón otra herramienta.
6. `view(do="set")` con `mode: "steps"` y `steps(do="show")` para enseñarlo.

`gestures(do="export_dataset")` prepara los datos para entrenar una red, en el PC del usuario.

## Errores comunes
- **`model_missing`:** falta el modelo de manos. `gestures(do="install_model")`, con permiso del usuario.
- **`human_only`:** intentaste guardar un gesto. Abre el taller y pídeselo.
- **Contar el movimiento como fuerza o par comprobados:** es una guía visual, con profundidad estimada.
- **Fiarte de `repeats.real` sin mirar:** el giro medido con una cámara es poco fiable.
- **Borrar sin preguntar:** `gestures(do="delete")` pide confirmación y no se deshace.

## Comprobar
`gestures(do="plan")` sin avisos y `agent_look` a mitad del paso: la punta está en el tornillo y la mano no atraviesa piezas.
