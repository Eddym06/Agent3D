# ESP32-S3-DevKitC-1 (44 pines, doble USB-C)

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/esp32-s3-devkitc/modelo.glb`: **CUMPLE**
- `backend/.venv/Scripts/python scripts/componente.py esp32_s3_devkitc`: **CUMPLE**
- Triángulos: `16 986` (tope `70 000`)
- Mallas: `19` (tope `24`)
- Peso GLB: `872 kB` sin empaquetar / `435 kB` empaquetado (tope `900 kB`)

## Regenerar texturas
Antes de ejecutar `modelo.mjs`, genera `pcb_top.rgba` y `shield.rgba` con:
```powershell
backend/.venv/Scripts/python.exe modelos/componentes/esp32-s3-devkitc/textura.py
```

## Medidas oficiales vs estimadas
- Placa `62,74 × 25,40 mm`, paso `2,54 mm`, separación `22,86 mm`: guía oficial Espressif.
- Módulo `ESP32-S3-WROOM-1`: `18,0 × 25,5 × 3,1 mm` (hoja oficial Espressif).
- Peso `11,0 g` y posición de SMD/LED: estimados.

## Qué quedó más flojo
- La cara inferior solo lleva pistas y vías sin serigrafía blanca.
- El `GLTFExporter` en Node avisa por `pcb_top.rgba` (`1024 × 415`), aunque empaquetado queda en `435 kB`.
- La antena PCB se cambió a pista oscura sobre zona de despeje gris oscuro (contraste sutil sobre fondo oscuro).
- Los dos USB-C se acercaron ligeramente al centro (`y = ±4,75 mm`, ancho `8,4 mm`) para no tapar los rótulos `5V/GND/19/20`.
