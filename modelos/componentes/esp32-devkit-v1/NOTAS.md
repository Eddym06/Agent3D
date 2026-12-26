# ESP32 DevKit V1 (30 pines)

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/esp32-devkit-v1/modelo.glb`: **CUMPLE**
- `backend/.venv/Scripts/python scripts/componente.py esp32_devkit_v1`: **CUMPLE**
- Triángulos: `14 762` (tope `70 000`)
- Mallas: `17` (tope `24`)
- Peso GLB: `764 kB` sin empaquetar / `401 kB` empaquetado (tope `900 kB`)

## Regenerar texturas
Antes de ejecutar `modelo.mjs`, genera `pcb_top.rgba` y `shield.rgba` con:
```powershell
C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python.exe modelos/componentes/esp32-devkit-v1/textura.py
```

## Medidas oficiales vs estimadas
- Módulo `ESP-WROOM-32`: `18,0 × 25,5 × 3,1 mm` (hoja oficial Espressif).
- Placa portadora `51,5 × 28,0 × 1,6 mm`, paso `2,54 mm`, separación `25,4 mm`, peso `10,5 g`: estimados.

## Qué quedó más flojo
- La cara inferior solo lleva pistas sutiles y vías sin serigrafía blanca.
- El `GLTFExporter` en Node avisa por el tamaño de `pcb_top.rgba` (`1024 × 557`), aunque empaquetado queda en `401 kB`.
- Sin agujeros de montaje físicos (la placa DOIT de 30 pines no los trae).
