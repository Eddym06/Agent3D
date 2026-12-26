# ESP32-P4-Function-EV-Board

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/esp32-p4-function-ev/modelo.glb`: **CUMPLE**
- `backend/.venv/Scripts/python scripts/componente.py esp32_p4_function_ev`: **CUMPLE**
- Triángulos: `15 398` (tope `70 000`)
- Mallas: `17` (tope `24`)
- Peso GLB: `786 kB` sin empaquetar / `393 kB` empaquetado (tope `900 kB`)

## Regenerar texturas
Antes de ejecutar `modelo.mjs`, genera `pcb_top.rgba` y `shield.rgba` con:
```powershell
C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python.exe modelos/componentes/esp32-p4-function-ev/textura.py
```

## Medidas oficiales vs estimadas
- Todas las medidas (`88,0 × 74,0 mm`, agujeros M3 en `±40,5 × ±33,5 mm`, peso `48,0 g`) y la asignación exacta de pines `J1` están marcadas como estimadas (`assumed`).

## Dudas en pines
- En la cabecera `J1` de 40 pines, los pines **27–28** figuran como `NC` en revisiones v1.5+ (`GPIO24/25` en v1.4) y los pines **39–40** varían entre fuentes (`GND`/`GPIO45` vs `5V`/`GND`). Se dejó `GND8` y `GPIO45`.

## Qué quedó más flojo
- La cara inferior solo lleva pistas sutiles, vías y los meniscos de `J1`.
- El `GLTFExporter` en Node avisa por `pcb_top.rgba` (`1024 × 861`), aunque empaquetado queda en `393 kB`.
