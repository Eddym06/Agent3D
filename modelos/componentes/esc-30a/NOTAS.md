# esc-30a

Controlador electrónico de velocidad (ESC) de 30 A para motor brushless, con funda termorretráctil amarilla, cables de potencia con XT60, tres cables de motor con conectores bala de `3,5 mm` y cable de señal de 3 pines JR/Dupont.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/esc-30a/modelo.glb`
- Resultado: **CUMPLE**
- Triángulos: `4868` (límite `30000`)
- Mallas: `11` (límite `12`)
- Tamaño: `172 kB` (límite `900 kB`)
- Caja: `[[-12.8, -46.54, 0], [13.2, 45.58, 9.34]]` mm

## Vueltas de revisión
1. **Vuelta 1**: `CUMPLE` (`4628` tris, `11` mallas, `161 kB`), pero en las láminas el frente del conector XT60 quedó cerrado tapando sus dos contactos dorados y los dos condensadores interiores no se veían.
2. **Vuelta 2**: se rehízo el XT60 como faldón hueco polarizado en D con fondo oscuro y dos pines bala dorados visibles; los pines de señal (`GND`, `5V`, `SIG`) quedaron a `0,76 mm` del metal al adelantar las cajas.
3. **Vuelta 3**: se ajustaron las puntas metálicas del conector JR a `y = -44.0` (`CUMPLE`) y se añadieron los taladros oscuros en el interior de los dos contactos bala del XT60.

## Medidas y fuentes
- Cuerpo `~45–52 × 24–26 × 7–8 mm`, `30 A` continuos / `40 A` pico, `BEC 5V / 2A`, peso `22–28 g`: QuadMeUp (fuente inexistente, sin verificar).
- Alimentación `2S–3S LiPo` y protocolo PWM `1–2 ms`: [Voltaat](https://www.voltaat.com/products/30a-brushless-esc-simonk-firmware).
- Estimado: longitud corta de los cables de batería, señal y fases, y cotas exactas del XT60 polarizado.

## Serigrafía
- Cara superior (`+Z`): `30A`, `2-3S`, `BEC 5V` sobre la banda central negra; `U V W` en el extremo de motor y `+ - S` en el extremo de batería/señal (sin marcas comerciales).

## Electrónica
- **Alimentación (`VBAT`, `GBAT`)**: `2S–3S LiPo` (`7,4–12,6 V`, algunas variantes admiten `4S`).
- **Corriente**: `30 A` continuos, `40 A` pico (`≤ 10 s`).
- **Salida BEC (`5V`, `GND`)**: regulador lineal `5 V / 2 A` (según variante hasta `3 A`).
- **Señal de control (`SIG`)**: PWM servo estándar (`1000 µs` = apagado / mínimo, `2000 µs` = 100 % gas; frecuencia `50–490 Hz`).
- **Salidas de motor (`U`, `V`, `W`)**: señal trifásica conmutada sin sensores (back-EMF); invertir dos fases invierte el sentido de giro.
- **Orden de pines**:
  - Salida motor (`+Y`): `U`, `V`, `W`.
  - Entrada batería (`-Y`, XT60): `VBAT` (rojo), `GBAT` (negro).
  - Conector señal JR (`-Y`, paso `2,54 mm`): `GND` (negro), `5V` (rojo), `SIG` (blanco).
- **Peso**: `~22–28 g` con cables.

## Lo más flojo que queda
- Los condensadores electrolíticos y la PCB quedan mayormente cubiertos por la funda amarilla, solo visibles parcialmente por los extremos abiertos.
- Los cables se representan cortos para mantener el componente compacto en el visor.
