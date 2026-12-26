# ESP32 DevKit V1 (30 pines)

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/esp32-devkit-v1/modelo.glb`: **CUMPLE**
- `backend/.venv/Scripts/python scripts/componente.py esp32_devkit_v1`: **CUMPLE**
- Triángulos: `16 142` (tope `70 000`)
- Mallas: `18` (tope `24`)
- Peso GLB: `828 kB` sin empaquetar / `432 kB` empaquetado (tope `900 kB`)

## Regenerar texturas
Antes de ejecutar `modelo.mjs`, genera `pcb_top.rgba` y `shield.rgba` con:
```powershell
backend/.venv/Scripts/python.exe modelos/componentes/esp32-devkit-v1/textura.py
```

## Medidas oficiales vs estimadas
- Módulo `ESP-WROOM-32`: `18,0 × 25,5 × 3,1 mm` (hoja oficial Espressif).
- Placa portadora `51,5 × 28,0 × 1,6 mm`, paso `2,54 mm`, separación `25,4 mm`, peso `10,5 g`: estimados.

## Qué quedó más flojo
- La cara inferior solo lleva pistas sutiles y vías sin serigrafía blanca.
- El `GLTFExporter` en Node avisa por el tamaño de `pcb_top.rgba` (`1024 × 557`), aunque empaquetado queda en `432 kB`.
- Unas versiones/clones de la DevKit V1 traen cuatro agujeros de montaje en las esquinas y otras no; se han añadido cuatro (`Ø 2,0 mm`) en `[-23,6, -11,6]`, `[-23,6, 11,6]`, `[23,4, -11,6]` y `[23,4, 11,6]` (`tornillo_a` a `tornillo_d` en `forma.forge`), y su sitio es estimado.
- La antena PCB se cambió a pista oscura sobre zona de despeje gris oscuro (contraste sutil sobre fondo oscuro).
