# Gestos de las manos del usuario

**Cuándo:** un paso de armado se entiende mejor con la mano y la herramienta del usuario que con las manos automáticas, o el usuario quiere grabar cómo lo hace.

Tú no enciendes la cámara ni grabas ni guardas: eso solo lo hace la persona. Tú pides, miras, etiquetas y asignas.

## Pasos
1. `gestures_list` con `for_step`: si ya hay uno con `match` alto, úsalo.
2. Si no hay, `gestures_tools` para elegir herramienta y `gestures_open` con `tool` y `label`. Dile qué movimiento necesitas, en una frase («acerca el Allen, aprieta tres vaivenes y retíralo»), y espera.
3. Cuando lo guarde, `gestures_get`: mira `stats.lost`, `stats.guessed` y las fases. Corrige nombre, etiqueta o fases con `gestures_update`; recorta con `gestures_trim`.
4. `gestures_assign` en el paso. Lee `repeats.real`, `real_seconds` y `warnings`: si al ritmo grabado dura mucho más que el paso, propón alargarlo con `steps_update`.
5. `gestures_plan`: con `clash_mm` por encima de 8 puede que no quepa la mano; prueba otro `yaw` en `gestures_assign` o propón otra herramienta.
6. `view_set` con `mode: "steps"` y `steps_show` para enseñarlo.

`gestures_export_dataset` prepara los datos para entrenar una red, en el PC del usuario.

## Errores comunes
- **`model_missing`:** falta el modelo de manos. `gestures_install_model`, con permiso del usuario.
- **`human_only`:** intentaste guardar un gesto. Abre el taller y pídeselo.
- **Contar el movimiento como fuerza o par comprobados:** es una guía visual, con profundidad estimada.
- **Fiarte de `repeats.real` sin mirar:** el giro medido con una cámara es poco fiable.
- **Borrar sin preguntar:** `gestures_delete` pide confirmación y no se deshace.

## Comprobar
`gestures_plan` sin avisos y `agent_look` a mitad del paso: la punta está en el tornillo y la mano no atraviesa piezas.
