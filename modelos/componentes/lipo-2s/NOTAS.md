# lipo-2s

Paquete de batería de polímero de litio (**LiPo 2S**, `7.4 V` nominales, `1000 mAh` / `7.4 Wh` típicos) con funda termorretráctil azul, collarín de cinta Kapton ámbar, etiqueta técnica genérica sin marcas, cables de potencia con conector polarizado **tipo XT60** y cables de equilibrado con conector **JST-XH de 3 pines** (paso `2.5 mm`).

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/lipo-2s/modelo.glb` → **CUMPLE** (tras 3 vueltas).
- Triángulos: **5 226** (máx. 30 000).
- Mallas: **11** (máx. 12).
- Tamaño: **189 kB** (máx. 900 kB).
- Caja envolvente: `[-63.45, -17.67, 0.00]` a `[36.00, 17.67, 15.08]` mm.

## Vueltas realizadas
1. **Vuelta 1**: cuerpo de dos celdas apiladas, Kapton, etiqueta blanca y cables. Defectos: `xtGeo` mal girado (`z` llegaba a `-13.6 mm` con casquillos flotando) y puntas `pin_*` a `0.90–0.94 mm` del vértice metálico más cercano.
2. **Vuelta 2**: corregido perfil 2D de `xtGeo` en `(z, y)` antes de `rotateY(-Math.PI/2)`, recolocados los casquillos de latón y pines justo en el frente de las bocas (`x = -63.0` y `-61.1 mm`). Resultado: **CUMPLE**.
3. **Vuelta 3**: base apoyada en `z = 0.00 mm`, borde blanco en la etiqueta técnica y aros de latón más visibles en el conector tipo XT60. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- Conector de equilibrado JST-XH paso `2.5 mm` (`3` vías, hasta `3 A`): [JST-XH Series](https://www.jst-mfg.com/product/index.php?series=277).
- Orden de pines de equilibrado 2S: [RCGroups 2S Balance Plug Guide](https://www.rcgroups.com/forums/showthread.php?1290472).
- Dimensiones típicas de un paquete LiPo 2S `1000–1500 mAh`: [Reichelt LiPo 7.4V 1500mAh](https://www.reichelt.com/de/en/shop/product/lipo_battery_7_4_v_1500_mah-275030).
- Geometría genérica sin fabricante único (`assumed`): cuerpo `70 × 35 × 15 mm`, largo de cables acortado para encuadre compacto y detalle del conector tipo XT60.

## Electrónica
- **Química y configuración**: polímero de litio (`LiPo`), **2 celdas en serie (2S1P)**.
- **Tensiones**:
  - Nominal: `7.4 V` (`3.7 V / celda`).
  - Carga completa: `8.4 V` (`4.20 V / celda`, perfil CC/CV).
  - Corte mínimo recomendado bajo carga: `6.4–6.6 V` (`3.2–3.3 V / celda`); límite absoluto `6.0 V` (`3.0 V / celda`).
- **Capacidad y energía de referencia**: `1000 mAh` (`7.4 Wh`, `assumed`). Carga recomendada `1 C` (`1.0 A`) con cargador balanceador.
- **Pines de potencia** (conector tipo XT60 amarillo, polarizado en forma de D):
  - `POS` (`[-63.0, -9.1, 5.2]`, cable **rojo**, lado plano): `+7.4 V` nominal (`+8.4 V` máx.).
  - `NEG` (`[-63.0, -1.9, 5.2]`, cable **negro**, lado chaflanado): `0 V` / masa.
- **Pines de equilibrado** (conector JST-XH 3 pines, paso `2.5 mm`):
  - `B0` (`[-61.1, 6.5, 4.2]`, cable **negro**): negativo celda 1 (`0 V`).
  - `B1` (`[-61.1, 9.0, 4.2]`, cable **blanco**): punto intermedio (`+3.7 V` nom. / `+4.2 V` máx.).
  - `B2` (`[-61.1, 11.5, 4.2]`, cable **rojo**): positivo celda 2 (`+7.4 V` nom. / `+8.4 V` máx.).
- **Peso aproximado**: `~50–60 g` (`assumed`).

## Lo más flojo que queda
- Los cables de potencia y equilibrado están acortados respecto a los `~80–120 mm` habituales para mantener un encuadre limpio.
- La textura del termorretráctil es lisa, sin arrugas leves en los dobleces de esquina.
