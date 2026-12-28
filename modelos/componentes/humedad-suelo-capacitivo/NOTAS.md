# humedad-suelo-capacitivo

Sensor capacitivo de humedad de suelo genérico v1.2 (`98 × 23 × 1,6 mm`) con oscilador CMOS `TL555C` (SOIC-8), regulador LDO en `SOT-23`, diodo rectificador `SOD-123` y conector acodado `JST-PH 2.0` de 3 pines.

## Verificación del modelo
- `node modelos/ver-componente.mjs modelos/componentes/humedad-suelo-capacitivo/modelo.glb`: **CUMPLE** (tras 3 vueltas).
- Presupuesto: `4 882` triángulos, `10` mallas, `275 kB` (límite: `30 000` tris, `12` mallas, `900 kB`).
- Sin marcas ni logotipos comerciales; únicamente referencia de chip (`TL555C`) y serigrafía funcional (`GND`, `VCC`, `AOUT`, `WARNING LINE`, `V1.2`, `MAX`, `CAPACITIVE SOIL`).

## Vueltas y correcciones
1. **Vuelta 1**: las vías en `(±6,2, 17,5)` pisaban `WARNING LINE`; el marco blanco lateral no seguía el chaflán hasta la punta; `GND`/`AOUT` quedaban pegados al conector.
2. **Vuelta 2**: se movieron las vías a `(±8,0, 15,0)`, se extendió el marco blanco por todo el chaflán de la punta y se separó ligeramente la serigrafía del conector JST-PH.
3. **Vuelta 3**: se subió la rugosidad de la máscara negra (`0.54`) y de las pistas (`0.44`) para evitar reflejos blancos en ángulos bajos, y se añadió el marco de serigrafía y rótulo `U1` alrededor del `TL555C`.

## Medidas oficiales vs estimadas
- **Con fuente**: `98 × 23 mm`, conector `PH2.0-3P` (DFRobot SEN0193, equivalente dimensional), encapsulado SOIC-8 del `TL555C` (TI).
- **Estimadas (`assumed`)**: espesor PCB `1,6 mm`, perfil exacto del chaflán desde `y = -28` hasta `y = -49 mm`, distribución exacta de resistencias/condensadores SMD y altura de la línea de aviso (`y = +19,2 mm`).

## Electrónica
> **Nota:** no existe hoja de datos oficial de un fabricante único para el módulo genérico v1.2; se cotejan dos fuentes independientes (DFRobot SEN0193 + how2electronics) y la hoja oficial de Texas Instruments para el temporizador `TL555C`.

- **Alimentación (`VCC`)**: `3,3 V` a `5,5 V DC` (DFRobot SEN0193; `assumed` para clones v1.2).
- **Consumo**: `~5 mA` típico (DFRobot SEN0193 / clones v1.2, `assumed`).
- **Temporizador**: `TL555C` (CMOS, `2 V` a `15 V`, TI `(dirección inexistente, sin verificar)`). Algunas tiradas baratas montan `NE555` bipolar, que no opera correctamente a `3,3 V`.
- **Salida (`AOUT`)**: tensión analógica DC proporcional inversamente a la humedad (`~3,0 V` en aire seco hasta `~1,2 V` sumergido hasta la línea de aviso; DFRobot indica rango nominal `0–3,0 V`).
- **Pines** (vista frontal `+Z`, conector arriba en `+Y`, de izquierda a derecha `-X` a `+X`):
  1. `GND` (cable negro típico) — Masa (`0 V`).
  2. `VCC` (cable rojo típico) — Alimentación (`3,3–5,5 V`).
  3. `AOUT` (cable amarillo típico) — Salida analógica.
  - **Advertencia (`assumed`)**: en lotes genéricos v1.2 existen variantes con el orden de pines invertido (`AOUT`/`VCC`/`GND` o `VCC`/`GND`/`AOUT`); verificar siempre la serigrafía de la placa real.
- **Peso**: `~15 g` (referencia SEN0193).

## Lo más flojo que queda
- Sin cable/arnés JST-PH 3 hilos conectado ni serigrafía de valores en las resistencias/condensadores SMD.
