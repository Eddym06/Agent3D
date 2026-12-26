# ESP32-C3 SuperMini (16 pines)

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/esp32-c3-supermini/modelo.glb`: **CUMPLE**
- `backend/.venv/Scripts/python scripts/componente.py esp32_c3_supermini`: **CUMPLE**
- Triángulos: `10 652` (tope `70 000`)
- Mallas: `17` (tope `24`)
- Peso GLB: `568 kB` sin empaquetar / `274 kB` empaquetado (tope `900 kB`)

## Regenerar texturas
Antes de ejecutar `modelo.mjs`, genera `pcb_top.rgba` con:
```powershell
backend/.venv/Scripts/python.exe modelos/componentes/esp32-c3-supermini/textura.py
```

## Medidas oficiales vs estimadas
- Todas las medidas (`22,52 × 18,0 × 1,6 mm`, paso `2,54 mm`, separación `15,24 mm`, peso `2,4 g`) y el orden de pines están marcados como estimados (`assumed`), al no haber hoja de datos oficial del fabricante.

## Qué quedó más flojo
- La cara inferior solo lleva pistas y vías sin serigrafía blanca.
- El chip ESP32-C3 QFN-32 no lleva grabado láser en textura.
- El cristal dorado SMD se ajustó (`5,15, -4,45`, `2,5 × 1,9 mm`) y la etiqueta `10` se desplazó a `y = -6,28` para que no se solapen.
- Las medias lunas doradas laterales son macizas al ras del canto.
