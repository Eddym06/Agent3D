# portapilas-18650

Portapilas abierto para dos celdas de ion-litio **18650** conectadas **en serie** (2S), con cables rojo y negro de salida, puente metálico exterior en serie, muelles cónicos, cunas curvas interiores y dos taladros de montaje M3.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/portapilas-18650/modelo.glb` → **CUMPLE** (tras 3 vueltas).
- Triángulos: **10 012** (máx. 30 000).
- Mallas: **5** (máx. 12).
- Tamaño: **383 kB** (máx. 900 kB).
- Caja envolvente: `[-45.00, -20.12, 0.00]` a `[39.15, 20.12, 20.94]` mm.

## Vueltas realizadas
1. **Vuelta 1**: base biselada con taladros M3, paredes con costillas tipo almena y muelles cónicos. Defectos detectados: `z` bajaba a `-0.15 mm` por `bevelThickness`, huecos excesivos en el tabique central y bloques de apoyo cuadrados poco realistas.
2. **Vuelta 2**: base corregida a `z = 0.00..2.00 mm`, cunas curvas interiores a radio `9.3 mm`, pared lateral continua con muesca central para extraer las celdas y costillas bajas alrededor de los taladros M3. Resultado: **CUMPLE**.
3. **Vuelta 3**: cunas exteriores separadas a `x = ±28.0 mm`, collarines pasacables en los terminales `-X` y mayor resolución en los muelles cónicos (`64` pasos). Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- Cuerpo nominal `77.0 × 40.0 × 21.0 mm` (cotas habituales para portapilas 2×18650 en serie con cables): [MPD BH-18650-W2 / Mouser](https://www.mouser.com/ProductDetail/MPD-Memory-Protection-Devices/BH-18650-W2) y HandsOn 18650 Battery Holder PDF (fuente inexistente, sin verificar).
- Módulo genérico sin plano mecánico único de fabricante universal: marcados como `assumed` la geometría exacta de los nervios, muescas laterales, posición de taladros M3 (`x = ±20.0 mm`, `y = 0`, Ø `3.2 mm`) y largo abreviado de cables (terminados en `x = -45.0 mm` para encuadre; los reales traen `~150 mm`).

## Electrónica
- **Conexión**: 2 celdas 18650 en serie (`2S`).
- **Tensión nominal**: `7.4 V` (`2 × 3.7 V` típicas; rango operativo `6.0 V` descargada a `8.4 V` recién cargada).
- **Corriente recomendada**: depende de los contactos de muelle de acero niquelado; típicamente `≤ 2–3 A` continuos en portapilas económicos con muelle de alambre (`assumed`). No incluye BMS ni protección contra cortocircuito.
- **Orden de pines / cables**:
  - `POS` (en `[-45.0, -3.5, 5.0]`, sale `[-1, 0, 0]`): cable **rojo**, positivo del conjunto (`+7.4 V` nominal / `8.4 V` máx.), sale del polo `+` de la celda 1 (`y = -9.75`).
  - `NEG` (en `[-45.0, +3.5, 5.0]`, sale `[-1, 0, 0]`): cable **negro**, negativo del conjunto (`0 V`), sale del polo `-` de la celda 2 (`y = +9.75`).
  - Puente serie interno en `+X`: une el negativo de la celda 1 con el positivo de la celda 2.
- **Marcas**: `celda_1` en `[0, -9.75, 11.4]`, `celda_2` en `[0, +9.75, 11.4]`, `tornillo_1` en `[-20, 0, 2.0]`, `tornillo_2` en `[+20, 0, 2.0]`.
- **Peso aproximado**: `~15–20 g` sin celdas (`assumed`); `~110 g` con dos celdas 18650 típicas de `~45 g`.

## Lo más flojo que queda
- Los relieves `+` y `-` son del mismo plástico negro que el cuerpo y se leen con sutileza en vistas lejanas.
- Los cables están acortados a `~6 mm` desde la pared `-X` para mantener el encuadre compacto en las láminas.
