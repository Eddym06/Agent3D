# receptor-ir — Módulo receptor de infrarrojos 38 kHz VS1838B (formato KY-022)

## Verificación del modelo 3D
- `ver-componente.mjs`: **CUMPLE** (vuelta 3).
- Geometría: **4 124 triángulos**, **12 mallas**, **195 kB** (dentro del límite `30 000 / 12 / 900 kB`).
- Caja: `[-7.75, -13.31, -2.60]` a `[7.75, 10.50, 9.25]` mm.
- Materiales (12 exactos): `pcbMask`, `pcbTrace`, `pcbEdge`, `silkWhite`, `aluminumCap`, `solderSilver`, `icBlack`, `darkPlastic`, `cavityDark`, `smdCapTan`, `irDome`, `led_rx` (`luces`).

## Medidas oficiales vs. estimadas
- **Oficiales**:
  - Tensión de operación del módulo KY-022: `3.3 V – 5 V` (Joy-It; el VS1838B desnudo típico admite `2.7 V – 5.5 V`).
  - Corriente: `0.4 – 1.5 mA`.
  - Portadora: `38 kHz`, alcance `18 m`, ángulo `±45°`.
  - Paso de pines: `2.54 mm`.
- **Estimadas (`assumed`)**:
  - Dimensiones de la PCB (`15.5 x 18.5 x 1.6 mm`) y taladros (`Ø 2.2 mm` en `x = ±5.2, y = -2.0`).
  - Medidas de la jaula metálica y domo del encapsulado VS1838B (`6.4 x 5.4 x 7.6 mm`).

## Pines (tira acodada de 3 pines hacia `-Y`)
Vista desde la cara superior (componentes), de izquierda a derecha:
1. `-` (`pin_GND`, `x = -2.54`): masa (`0 V`).
2. `+` (`pin_VCC`, `x = 0.00`): alimentación positiva (`3.3–5 V`).
3. `S` (`pin_S`, `x = +2.54`): salida digital demodulada (`OUT`, activa en bajo).

> **Aviso de variantes**: existen módulos clónicos KY-022/VS1838B donde `-` y `S` aparecen intercambiados en la serigrafía. Revisar siempre el rótulo físico del módulo antes de conectar.

## Serigrafía incluida
- Cara superior: `-`, `+`, `S`, `R1`, `C1`.
- Cara inferior: `VS1838B`, `38KHZ IR`, `2.7-5.5V`, `G`, `V`, `S`.
- Cero marcas comerciales ni logotipos.

## Vueltas de revisión visual
1. **Vuelta 1**: `CUMPLE` (`4 040 tris`). Defectos vistos: puntas de los 3 pines con sombra oscura por cono fino, texto inferior `2.7-5.5V` cerca de los agujeros y jaula metálica demasiado lisa.
2. **Vuelta 2**: `CUMPLE` (`4 124 tris`). Se añadieron ranuras laterales y recorte superior en la jaula EMI, domo IR más saliente, puntas piramidales macizas y texto inferior reajustado.
3. **Vuelta 3**: `CUMPLE` (`4 124 tris`). Se elevaron las tiras en X de la tapa superior de la jaula (`z = T + bodyH + 0.21`) y se ajustó el radio de la punta piramidal (`pinW * 0.707`) para encajar a ras con el pin cuadrado de `0.64 mm`.

## Lógica
- **Funcionamiento del receptor (VS1838B)**:
  - Salida **activa en bajo** (reposo = `HIGH`; cuando llega una ráfaga modulada a `38 kHz` baja a `LOW` durante el pulso).
  - Filtro óptico infrarrojo integrado + amplificador AGC + demodulador de `38 kHz`.
  - LED indicador `led_rx` en la placa que parpadea brevemente cuando detecta pulsos IR.
- **Protocolo NEC del mando** (fuente: `sbprojects.net/knowledge/ir/nec.php`):
  - **Portadora**: `38 kHz`, modulación por distancia de pulsos (*pulse distance encoding*).
  - **Cabecera (AGC leader)**: ráfaga de **`9 ms`** seguida de silencio de **`4.5 ms`**.
  - **Datos (32 bits, LSB primero)**:
    - `8 bits` dirección + `8 bits` inversa de la dirección.
    - `8 bits` comando + `8 bits` inversa del comando.
    - En modo extendido NEC la dirección ocupa 16 bits (si el byte bajo no es el inverso exacto del alto).
  - **Codificación de bit**:
    - Todo bit empieza con un pulso de **`560 µs`** (~21 ciclos de `38 kHz`).
    - Bit **`0`**: `560 µs` pulso + `560 µs` espacio = **`1.125 ms`** total.
    - Bit **`1`**: `560 µs` pulso + `1.69 ms` espacio = **`2.25 ms`** total.
  - **Bit de parada**: un pulso final de **`560 µs`** para poder medir el último espacio.
  - **Código de repetición** (mientras se mantiene pulsada una tecla): cada **`110 ms`** se envía `9 ms` pulso + `2.25 ms` espacio + `560 µs` pulso.
- **Librería habitual**: `IRremote` (`IRremote.hpp`, `IrReceiver.begin(...)`, `IrReceiver.decode()`). Umbral típico de tolerancia en `IRremote`: `±25 %`.
- **Casos a probar (incluidos fallos)**:
  1. Recibir trama NEC válida (ej. dirección `0x00`, comando `0x45`) verificando inversión de bits y decodificación exacta.
  2. Mantener tecla pulsada: primer evento trama completa, siguientes marcados como `REPEAT` cada `110 ms`.
  3. Rechazar portadora fuera de banda (p. ej. `20 kHz` o luz continua sin modular no debe generar trama NEC).
  4. Mal conectado: sin `VCC` o con `VCC`/`GND` invertidos (salida fija/sin respuesta); `S` conectado a `VCC` o `GND` en lugar de pin digital.
- **Qué no se probó**: no se encontró una URL oficial única del PDF del fabricante original del VS1838B (existen múltiples fabricantes genéricos); no se simuló en `backend/` ni se compiló `IRremote`.

## Qué quedó más flojo
- No se pudo citar un PDF oficial de un único fabricante para el VS1838B desnudo; se usaron Joy-It (`KY-022`), `sbprojects.net` (protocolo NEC) y la documentación oficial de `Arduino-IRremote`.
- Las dimensiones de la PCB (`15.5 x 18.5 mm`) y el paso de los dos taladros son típicos estimados de módulos KY-022 comerciales.
