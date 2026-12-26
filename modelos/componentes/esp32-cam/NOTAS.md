# ESP32-CAM (OV2640 + microSD)

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/esp32-cam/modelo.glb`: **CUMPLE**
- `backend/.venv/Scripts/python scripts/componente.py esp32_cam`: **CUMPLE**
- Triángulos: `7 232` (tope `70 000`)
- Mallas: `18` (tope `24`)
- Peso GLB: `381 kB` sin empaquetar / `204 kB` empaquetado (tope `900 kB`)

## Regenerar texturas
Antes de ejecutar `modelo.mjs`, genera `pcb_top.rgba` y `shield.rgba` con:
```powershell
C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python.exe modelos/componentes/esp32-cam/textura.py
```

## Medidas oficiales vs estimadas
- Todas las medidas (`40,5 × 27,0 × 1,6 mm`, paso `2,54 mm`, separación `22,86 mm`, peso `10,0 g`) y el orden de los 16 pines AI-Thinker están marcados como estimados (`assumed`).

## Qué quedó más flojo
- La cara trasera lleva el blindaje `ESP32-S` con grabado láser y el pulsador `RST`, pero no tiene serigrafía blanca en la PCB inferior.
- En `forma.forge`, la envolvente de la cámara difiere `0,7 mm` del alto total del barril/lente (dentro del margen de `componente.py`).
