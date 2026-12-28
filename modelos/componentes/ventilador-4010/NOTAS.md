# ventilador-4010

Ventilador axial de `40 × 40 × 10 mm` de 5 V DC con marco hueco PBT, 4 taladros `M3`, 4 soportes de cubo, rotor móvil de 7 aspas y cable de 2 hilos con conector XH2.54.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/ventilador-4010/modelo.glb`
- Resultado: **CUMPLE**
- Triángulos: `9828` (límite `30000`)
- Mallas: `10` (límite `12`)
- Tamaño: `570 kB` (límite `900 kB`)
- Caja: `[[-20, -30.9, -0.08], [20.11, 20, 10]]` mm

## Vueltas de revisión
1. **Vuelta 1**: el bisel `bevelSize: 0.25` expandió el marco a `40,5 × 40,5 mm` (`±20.25 mm`); el adhesivo plateado superior se veía demasiado brillante/plano; las aspas eran estrechas.
2. **Vuelta 2**: se restó `2 × bevelSize` (`0.5 mm`) dejando el marco exacto en `40,0 × 40,0 mm`; se cambió el cubo superior a negro con punto central plateado y se ensancharon las 7 aspas alabeadas. Quedó solo la flecha lateral `arrowShaft` en `x = 20.26`.
3. **Vuelta 3**: se ajustó la flecha de flujo al ras del flanco `+X` con punta triangular plana (`0,1 mm`, `CUMPLE`).

## Medidas y fuentes
- Marco `40 × 40 × 10 mm`, paso de agujeros `32,0 mm`, `5 V DC`, `0,07–0,19 A`, peso `11–14,5 g`: [Same Sky / Mouser CFM-4010](https://www.mouser.com/datasheet/2/670/cfm-4010-1312572.pdf).
- Caudal y velocidades típicas 4010 5 V: [Fandis](https://www.fandis.com/en/products/axial-fans).
- Estimado: curvatura y ángulo exacto de las 7 aspas y longitud corta del cable hasta el conector XH2.54.

## Serigrafía
- Etiqueta circular trasera (`-Z`): `5V` y `0.15A` (sin marcas comerciales).

## Electrónica
- **Alimentación**: `5 V DC` (controlable por PWM con MOSFET/transistor externo).
- **Corriente**: típica `~0,11–0,15 A` (`0,07–0,19 A` según versión).
- **Potencia**: `~0,35–0,95 W`.
- **Velocidad**: `~4000–7400 rpm` según variante.
- **Caudal**: `~5,0–10,0 CFM` (`~8,5–17 m³/h`).
- **Orden de pines (XH2.54 2P)**: `VCC` (rojo, `+5 V`), `GND` (negro, masa).
- **Peso**: `~11–14,5 g`.

## Lo más flojo que queda
- Las 7 aspas tienen perfil extruido plano inclinado sin alabeo variable desde la raíz hasta la punta.
- No incluye versión con tercer hilo de tacómetro (`FG`).
