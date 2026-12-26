# ESP32-C3 SuperMini (16 pines)

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/esp32-c3-supermini/modelo.glb`: **CUMPLE**
- `backend/.venv/Scripts/python scripts/componente.py esp32_c3_supermini`: **CUMPLE**
- Triángulos: `9 348` (tope `70 000`)
- Mallas: `16` (tope `24`)
- Peso GLB: `494 kB` sin empaquetar / `241 kB` empaquetado (tope `900 kB`)

## Regenerar texturas
Antes de ejecutar `modelo.mjs`, genera `pcb_top.rgba` con:
```powershell
C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python.exe modelos/componentes/esp32-c3-supermini/textura.py
```

## Medidas oficiales vs estimadas
- Todas las medidas (`22,52 × 18,0 × 1,6 mm`, paso `2,54 mm`, separación `15,24 mm`, peso `2,4 g`) y el orden de pines están marcados como estimados (`assumed`), al no haber hoja de datos oficial del fabricante.

## Qué quedó más flojo
- La cara inferior solo lleva pistas y vías sin serigrafía blanca.
- El chip ESP32-C3 QFN-32 no lleva grabado láser en textura.
