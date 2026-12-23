# Enseñar y mirar

**Cuándo:** quieres que el usuario vea algo, o verlo tú.

- **Mirar tú** sin molestar: `agent_look`. No mueve la cámara del usuario. Con `view` y `parts` encuadras lo que quieras.
- **Llevar al usuario:** `view_look` encuadra piezas, `view_select` las marca. Hazlo solo cuando toque: es su pantalla.
- **Ver por dentro:** `view_section` con una normal. Apágalo al terminar con `enabled: false`.
- **Separar las piezas:** `view_set` con `explode` de 0 a 1. No mueve nada de verdad.
- **Tapar lo que estorba:** `parts_isolate` y luego `parts_show_all`. Queda en el historial.
- **Cambiar de banco:** `view_set` con `mode`: `assemble`, `motion`, `making`, `steps`, `strength`, `review` o `produce`.
- **Presentar el objeto:** `view_set` con `environment` y `finish`.

## Errores comunes
- **Deducir números de una captura.** Una pieza puede estar oculta, cortada o separada: consulta los datos.
- **Dejar la vista cambiada:** devuelve explosión, corte y visibilidad a como estaban.
- **No mirar `source`:** `server` es una imagen sin mapas ni explosión; pide al usuario que abra Agent3D si necesitas verlos.

## Comprobar
Una captura con `view: "current"` es exactamente lo que ve el usuario.
