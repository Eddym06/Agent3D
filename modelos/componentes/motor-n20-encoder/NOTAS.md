# motor-n20-encoder

Micromotor reductor N20 con encoder magnético de efecto Hall y conector JST PH de 6 pines.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/motor-n20-encoder/modelo.glb`
- Resultado: **CUMPLE**
- Triángulos: `8690` (límite `30000`)
- Mallas: `12` (límite `12`)
- Tamaño: `473 kB` (límite `900 kB`)
- Caja: `[[-6.6, -10.2, -31.3], [6.6, 5.1, 9.86]]` mm

## Vueltas de revisión
1. **Vuelta 1**: `cilindro()` está alineado por defecto en `+Y`, así que los ejes de los engranajes, remaches y el disco magnético salieron girados 90° (superando `y = 6.0` mm y atravesando la placa trasera); la cavidad del conector JST tenía un bloque oscuro macizo en la boca.
2. **Vuelta 2**: se añadió `cilindroZ()` para alinear todo en `Z`, se rehízo el conector JST como carcasa blanca hueca con fondo oscuro y 6 pines metálicos visibles dentro, y se ajustó el engranaje superior para evitar el choque con el muñón interior del eje (`CUMPLE`).
3. **Vuelta 3**: se reubicaron la serigrafía `M1 G A B V M2` y `ENC` para evitar el solape con los pads de soldadura del motor y se suavizó la carcasa metálica del motor (`curveSegments: 36`).

## Medidas y fuentes
- Sección `12 × 10 mm`, eje en D `Ø3 mm` (`2,5 mm` entre plano y arco), taladros `M1.6` a `9 mm`: [Pololu 4788](https://www.pololu.com/product/4788).
- Orden de 6 pines JST PH 2 mm (`M1, GND, A, B, VCC, M2`): Core Electronics (fuente inexistente, sin verificar).
- Estimado: alto exacto de la placa trasera del encoder (`13,8 mm`), profundidad de la carcasa JST y disposición de los engranajes visibles.

## Serigrafía
- Cara trasera (`-Z`) de la placa del encoder: `M1`, `G`, `A`, `B`, `V`, `M2` y `ENC` (sin marcas comerciales).

## Electrónica
- **Alimentación motor (`M1`, `M2`)**: 3–12 V DC (habitual 6 V o 12 V).
- **Alimentación encoder (`VCC`, `GND`)**: 3,3–5 V DC (compatible con lógica 3,3 V / 5 V).
- **Orden de pines (izquierda a derecha en el conector)**: `M1`, `GND`, `A`, `B`, `VCC`, `M2` (paso `2,0 mm`, JST PH 6P).
- **Corriente**: sin carga `~30–100 mA`; bloqueo `~0,2–1,6 A` según relación de reducción (fuente: Core Electronics (fuente inexistente, sin verificar)).
- **Velocidad y par**: dependen de la reductora (p. ej. 15–300 rpm típicos en versiones estándar, hasta ~2000 rpm en baja reducción; par de bloqueo típico `0,3–3,0 kg·cm`).
- **Señal del encoder**: cuadratura A/B de efecto Hall. Las cuentas dependen de la variante y no se pueden mezclar: 3 PPR = 12 cuentas por vuelta del eje del motor (x4); 7 PPR = 28 cuentas. En el eje de salida se multiplica por la relación exacta.
- **Variante elegida por el dueño (28-12-2026): la placa genérica.** Orden `M1, GND, A, B, VCC, M2`: **supuesto, de tienda, no oficial**.
- **Aviso: hay genéricos con GND y VCC al revés.** La [hoja de Olimex MG-12V-DE](https://www.olimex.com/Products/Robot-CNC-Parts/GearMotors/MG-12V-1-100-DE/resources/Olimex_MG-12V-DE_Datasheet.pdf) da `M1, VCC, A, B, GND, M2` (visto en el resumen de la búsqueda, sin abrir el PDF). Comprobar la pieza real antes de alimentarla.
- **Peso**: `~10–15 g`.

## Lo más flojo que queda
- Los engranajes interiores son representativos de la vista lateral abierta; no se ha modelado una relación de dientes exacta con un módulo único.
- El disco magnético se ve parcialmente entre la tapa blanca del motor y la placa del encoder, sin detalle del mazo de cables externo.
