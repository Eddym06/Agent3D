# Notas: lcd1602-i2c

## Verificación
- **Estado**: `CUMPLE` con `ver-componente.mjs` y con `scripts/componente.py lcd1602_i2c`.
- **Triángulos**: 11 302 (máximo: 40 000).
- **Mallas**: 17 (máximo: 20).
- **Peso**: 595 kB en bruto / 274 kB empaquetado (tope 700 kB en `componente.py`).
- **Caja**: `[-41.00, -18.15, -11.05]` a `[40.15, 18.15, 8.60]` mm.
- **Cuerpo (`body`)**: 80,3 × 36,3 × 13,1 mm (el adaptador I2C va en el nodo `adaptador` y la pantalla en `pantalla`).

## Medidas usadas (de `ficha.json`)
- Placa verde principal: 80,0 × 36,0 × 1,6 mm, canto FR-4 visible, radio de esquina 1,5 mm.
- Cuatro taladros metalizados en las esquinas a 75,0 × 31,0 mm (`±37,5`, `±15,5`), Ø 3,2 mm.
- Fila superior de 16 agujeros metalizados a paso 2,54 mm (`y = 15,5`), con rótulos `1` y `16` fuera del marco y los pads.
- Marco metálico negro de 71,3 × 26,4 mm (`z = 1,6..8,6`) con ventana real de 64,5 × 16,4 mm y 6 pestañas metálicas dobladas en la cara trasera.
- Nodo aparte `pantalla`: plano de 64,5 × 16,4 mm en `z = 7,6` (geometría trasladada, nodo en origen), UV de 0 a 1 con el texto al derecho, pintado en vivo con `drawLcd` desde `library.ts`.
- Adaptador I2C negro (`41,5 × 19,0 × 1,6 mm`, `z = -5,8..-4,2`) con chip PCF8574 (SOIC-16), potenciómetro azul con cruceta, puente de la retroiluminación con capuchón negro, pads A0/A1/A2, SMD básicos y serigrafía `GND`, `VCC`, `SDA`, `SCL`, `A0`.
- Pines `GND`, `VCC`, `SDA`, `SCL` acodados en `x = -41`, `y = 12,5 / 10 / 7,5 / 5`, `z = -5`.
- `forma.forge` con cuatro taladros de Ø 3,2 mm y masa `36 g` (marcada como supuesta en `ficha.json`, típico 35–37 g).

## Medidas estimadas
- Posición exacta del adaptador I2C, chip PCF8574, potenciómetro, puente de luz y pads A0/A1/A2.
- Dos gotas epoxi negras (COB) en la cara trasera de la PCB principal y bloque blanco difusor lateral de la luz.
- Pestañas metálicas del marco negro y altura de los 16 postes que unen la LCD con el adaptador.

## Qué quedó flojo
- En el dorso del adaptador solo se rotuló `A0` para evitar solapes con el cuerpo del chip SOIC-16; `A1` y `A2` tienen sus pads pero sin etiqueta individual.
- No se probó el render en navegador vivo dentro de la escena completa de la aplicación (sin MCP de navegador en este entorno); la textura dinámica está conectada por `library.ts` y verificada por `typecheck` y tests.
