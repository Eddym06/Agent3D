# driver-uln2003

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/driver-uln2003/modelo.glb`: **CUMPLE**
- Triángulos: `11 316` (máx. `30 000`)
- Mallas: `12` (máx. `12`)
- Tamaño GLB: `443 kB` (máx. `900 kB`)
- Caja envolvente: `[[-17.5, -16, -1], [17.5, 16, 10.43]]` mm

## Vueltas y defectos corregidos
1. **Vuelta 1**: la serigrafía `A B C D` pisaba el marco superior del chip DIP-16, las etiquetas `IN1..IN4` estaban en una sola cadena y no alineadas sobre cada pin, y los LED tenían `emissive` alto incluso apagados.
2. **Vuelta 2**: se movieron `A B C D` a la izquierda de cada LED, se separaron `IN1`, `IN2`, `IN3`, `IN4`, `-` y `+` centrándolos sobre sus pines, se oscureció el `emissive` apagado de `led_a..led_d` y se añadió `ULN2003` en el dorso.
3. **Vuelta 3**: se rebajó la muesca pin 1 del DIP-16 al ras del cuerpo, se añadió reborde de extracción al capuchón del jumper `ON/OFF` y se reubicó la vía `(0, 8.8)` que quedaba junto al rótulo trasero. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- **Oficiales / cotejadas**: placa PCB `35 × 32 × 1.6 mm`, paso de pines `2.54 mm`, chip DIP-16 `19.4 × 6.4 mm`, conector blanco XH-5A de 5 pines para el motor 28BYJ-48.
- **Estimadas**: separación exacta entre centros de los 4 taladros de esquina (`29 × 26 mm`, `Ø3.0 mm`), posición exacta de las vías del dorso y perfil del reborde del puente `ON/OFF`.

## Electrónica
No existe un documento único del fabricante del módulo genérico; los datos del circuito integrado salen de la hoja de Texas Instruments (`https://www.ti.com/lit/ds/symlink/uln2003a.pdf`) y la disposición del módulo se coteja con HandsOn Technology (`(dirección inexistente, sin verificar)`).

- **Chip principal**: `ULN2003A` (7 pares Darlington NPN en colector abierto con diodos de rueda libre integrados). Se usan 4 canales.
- **Tensión de alimentación de potencia (`+` / `VCC`, `-` / `GND`)**: `5–12 V DC` (según motor conectado; el `28BYJ-48` habitual es de `5 V`).
- **Corriente máxima por canal** (hoja TI): `500 mA` continuos (`600 mA` pico), hasta `50 V`.
- **Tensión lógica de entrada (`IN1..IN4`)**: compatible con `3.3 V` y `5 V` (`TTL / CMOS`). Activo en alto (`HIGH` satura el par Darlington y pone la salida `OUT` a `GND`, encendiendo el LED correspondiente).
- **Puente `ON/OFF`**: conecta o corta la alimentación `+` al común del motor (`COM`, pin 5 del conector XH-5A) y a los cátodos comunes de los diodos internos.
- **Indicadores**: 4 LED rojos SMD (`A`, `B`, `C`, `D`) en paralelo con las bobinas `IN1..IN4` para visualizar la secuencia de paso.
- **Orden de pines**:
  - Tira de control (4 pines, paso `2.54 mm`, izquierda a derecha en `-Y`): `IN1`, `IN2`, `IN3`, `IN4`.
  - Tira de alimentación (2 pines, paso `2.54 mm`, derecha en `-Y`): `GND` (`-`), `VCC` (`+`, `5–12 V`).
  - Conector de motor `XH-5A` (5 pines, paso `2.54 mm`, izquierda a derecha en `+Y`): `OUT4` (azul), `OUT3` (rosa), `OUT2` (amarillo), `OUT1` (naranja), `COM` (rojo, `+VCC`).
- **Peso**: `~7 g` (`assumed` típico).

## Qué quedó más flojo
- El chip ULN2003A va montado con sus patas soldadas directamente (en algunos lotes comerciales va en zócalo DIP-16 desmontable).
- Los 4 LED van con color rojo apagado; no tienen un bisel metálico curvo adicional para mantener el tope de 12 mallas.
