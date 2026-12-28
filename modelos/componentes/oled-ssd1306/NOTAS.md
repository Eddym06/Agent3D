# oled-ssd1306

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/oled-ssd1306/modelo.glb`: **CUMPLE**
- Triángulos: `5 826` (máx. `30 000`)
- Mallas: `11` (máx. `12`)
- Tamaño GLB: `284 kB` (máx. `900 kB`)
- Caja envolvente: `[[-13.65, -15.35, -8.5], [13.65, 13.9, 3.36]]` mm

## Vueltas y defectos corregidos
1. **Vuelta 1**: la curva de la cinta FPC sobresalía hasta `y = -15.25` (excedía el límite inicial `-14.6`) y se veía en dos tramos separados; las etiquetas `GND VCC SCL SDA` se rozaban entre sí y la barra plateada COF frontal era demasiado ancha.
2. **Vuelta 2**: se reconstruyó la cinta FPC en una sola extrusión continua curvada alrededor del canto `-Y`, se ajustó el límite `y` a `-15.5`, se redujeron/separaron las etiquetas `GND VCC SCL SDA` y se afinó la barra COF. Resultado: **CUMPLE**.
3. **Vuelta 3**: se dio más aire entre el cristal negro y `GND VCC SCL SDA`, se añadió el punto pin 1 junto a `GND` en ambas caras y se afinó el `emissive` sutil de reposo del material `pantalla`. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- **Oficiales / cotejadas**: PCB `27.3 × 27.8 × 1.6 mm`, cristal OLED `26.7 × 19.2 × 1.45 mm`, área activa `21.74 × 10.86 mm` (hoja/plano SSD1306 y LCDWiki), tira de 4 pines paso `2.54 mm`.
- **Estimadas**: separación exacta de los 4 taladros de esquina (`23.3 × 23.8 mm`, `Ø2.2 mm` presentes en las variantes comerciales de 4 pines con taladros), disposición exacta de componentes SMD traseros y radio de plegado de la cinta flex FPC.

## Electrónica
Los datos del controlador salen de la hoja de Solomon Systech distribuida por Adafruit (`https://cdn-shop.adafruit.com/datasheets/SSD1306.pdf`) y los del módulo I2C de 0,96" se cotejan con LCDWiki (`https://www.lcdwiki.com/0.96inch_OLED_Module_MC096GX`).

- **Controlador**: `SSD1306` (matriz orgánica `128 × 64` píxeles monocromos o bicromos según panel; sin retroiluminación).
- **Material de la pantalla en el GLB**: `pantalla` (listado en `luces` en `ficha.json`).
- **Tensión de alimentación (`VCC`, `GND`)**: `3,3–5 V DC` (el módulo integra regulador LDO `3,3 V` para el panel y lógica).
- **Consumo típico**: `~10–20 mA` a `3,3–5 V` según el número de píxeles encendidos (`~1 mA` apagada / en reposo).
- **Protocolo**: **I2C** (solo 2 hilos de datos: `SCL`, `SDA`).
- **Dirección I2C**:
  - Por defecto (puente en `0x78` de 8 bits): **`0x3C`** en notación de 7 bits.
  - Alternativa (puente movido a `0x7A` de 8 bits): **`0x3D`** en notación de 7 bits.
- **Orden de pines** (paso `2,54 mm`, izquierda a derecha en `+Y` visto desde el frente):
  1. `GND`: tierra (`0 V`).
  2. `VCC`: alimentación (`3,3–5 V DC`).
  3. `SCL`: reloj I2C.
  4. `SDA`: datos I2C.
  *(Nota: algunos lotes comerciales invierten `VCC` y `GND` en los pines 1 y 2; verificar siempre la serigrafía del módulo físico).*
- **Peso**: `~4 g` (`assumed` típico).

## Qué quedó más flojo
- La pantalla `pantalla` es una superficie lisa azul-cian sin rejilla ni textura de píxeles (pensada para que el simulador proyecte encima el contenido real).
- El contorno inferior de la curva FPC se asoma ligeramente más allá del borde `-Y` de la PCB (`y = -15.35`).
