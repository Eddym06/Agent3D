# Sharp GP2Y0A21YK0F

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/sharp-gp2y0a21/modelo.glb`: **CUMPLE** (3 vueltas).
- `backend/.venv/Scripts/python scripts/componente.py sharp_gp2y0a21`: **CUMPLE**.
- Triángulos: `~4 950` (tope 30 000).
- Mallas: `10` (tope 12).
- Peso empaquetado: ver salida de `empaquetar.mjs` (tope 500 kB).

## Medidas y ficha
- Cuerpo `29,5 × 13 × 13,5 mm` (nodo `body`), orejas de montaje en nodo hermano `orejas` con taladros `Ø3,2 mm` a `±18,5 mm` (`37 mm` entre centros, según hoja de Sharp/Pololu).
- Lentes centradas en `[-10, 0, 13.5]` (`emisor`, coincide con `sensor.eye`) y `[10, 0, 13.5]` (`receptor`), separadas `20 mm`.
- Conector JST PH blanco de 3 pines hueco con puntas metálicas en `[-2|0|2, -8, 3]`.

## Lo peor que le queda
- El blindaje trasero es una chapa plana lisa sin el relieve del circuito impreso ni remaches de la pieza real.
- La pareja de lentes usa esferas achatadas oscuras sin la retícula interna del fotodiodo PSD.
