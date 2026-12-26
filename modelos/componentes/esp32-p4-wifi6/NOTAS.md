# Waveshare ESP32-P4-WIFI6

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/esp32-p4-wifi6/modelo.glb`: **CUMPLE**
- `backend/.venv/Scripts/python scripts/componente.py esp32_p4_wifi6`: **CUMPLE**
- Triángulos: `14 346` (tope `70 000`)
- Mallas: `17` (tope `24`)
- Peso GLB: `736 kB` sin empaquetar / `367 kB` empaquetado (tope `900 kB`)

## Regenerar texturas
Antes de ejecutar `modelo.mjs`, genera `pcb_top.rgba` y `shield.rgba` con:
```powershell
C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python.exe modelos/componentes/esp32-p4-wifi6/textura.py
```

## Medidas oficiales vs estimadas
- Todas las medidas (`85,0 × 56,0 mm`, agujeros Ø `2,75 mm` en `±39,0 × ±24,5 mm`, peso `28,0 g`) y el orden de la cabecera de 40 pines están marcados como estimados (`assumed`).

## Dudas en pines
- La documentación pública de Waveshare confirma `GPIO7`/`GPIO8` (I2C compartido) y el uso interno de `GPIO9–13` (I2S) y `GPIO39–44` (SDIO microSD), pero la asignación exacta pin a pin de los 40 pines de la cabecera varía entre variantes y conviene confirmarla contra el esquemático de la revisión antes de cablear.

## Qué quedó más flojo
- La cara inferior solo lleva pistas sutiles, vías y los meniscos de la cabecera de 40 pines.
- El `GLTFExporter` en Node avisa por `pcb_top.rgba` (`1024 × 675`), aunque empaquetado queda en `367 kB`.
