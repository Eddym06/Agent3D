# Informe de entrega — STM32 Blue Pill (F103C8)

## Fuentes consultadas
- **Hoja de datos STMicroelectronics (LQFP48, STM32F103xx)**: cuerpo `7,00 × 7,00 mm`, espesor `A2 = 1,40 mm`, standoff `A1 = 0,10 mm`, span `9,00 × 9,00 mm`, paso `0,50 mm`, ancho de pata `0,22 mm`, espesor `0,145 mm`.
  - st.com — Datasheet STM32F103xx (visto en un buscador; dirección directa sin guardar)
- **STM32-base / esquema Blue Pill**: disposición de cara inferior con regulador LDO 3,3 V en SOT-23-5 (`RT9193-33` / `TX6211B` / `ME6211`), condensadores de filtrado de entrada/salida, resistencias SMD y pines SWD/BOOT.
  - stm32-base.org — Blue Pill (visto en un buscador; dirección directa sin guardar)
  - electronixity.com — dimensiones PCB 53 × 23 mm y voladizo USB 0,8–1,0 mm (visto en un buscador; dirección directa sin guardar)
- **Especificación mecánica Micro-USB Type-B SMD (5 pines)**: paso `0,65 mm`, grosor de chapa `0,20–0,25 mm`, lengüeta interior `~3,5–3,65 mm` con 5 contactos inferiores y 4 orejas SMD laterales de retención.
  - arrow.com — Micro-USB Type-B Receptacle (visto en un buscador; dirección directa sin guardar)
  - farnell.com — Micro-USB shell thickness (visto en un buscador; dirección directa sin guardar)


## Qué cambió en cada vuelta
- **Línea base (antes de empezar)**: `13 946` tris, `16` mallas, `319 kB`. Micro-USB macizo de aspecto genérico, rótulos `B12–B15`, `A10–A15`, `B10–B11` y `C13–C15` tocándose, patas LQFP48 planas sin ala de gaviota y cara inferior prácticamente vacía. Se añadieron `maximos`, `nodos` y `luces` en `ficha.json`.
- **Vuelta 1**: `28 016` tris, `16` mallas, `1 457 kB` (`NO CUMPLE` por peso).
  - Nuevo micro-USB Type-B SMD protagonista: carcasa trapezoidal hueca (`t = 0,24 mm`), labio delantero abocardado y biselado, fondo oscuro profundo, lengüeta negra aislante, 5 contactos dorados, 5 patillas SMT traseras sobre pads, 4 patas laterales de anclaje y voladizo de `0,95 mm`.
  - 48 patas en ala de gaviota para el `STM32F103C8T6` (standoff `0,10 mm`, cuerpo `1,40 mm`).
  - Tipografía de pines reescalada (`0,68–0,76 mm`, espaciado ajustado) dejando huecos limpios en todos los rótulos.
  - Cara inferior poblada: regulador 3,3 V SOT-23-5 (`U1`), 8 condensadores MLCC, 5 resistencias SMD, pistas de alimentación/señal, vías y serigrafía completa.
  - Mejora de puentes `BOOT` (capuchones amarillos huecos mostrando pines dorados), conector `SWD` acodado con codo de 90° y soldaduras inferiores, cristal `8.000` HC-49S y cristal `32 kHz` tubular con sello oscuro.
- **Vuelta 2**: `26 192` tris, `16` mallas, `1 409 kB` (`NO CUMPLE` por peso).
  - Al revisar el primer plano del micro-USB se detectó que las ranuras superiores y la costura parecían pegatinas negras sobre la chapa. Se dividió la carcasa en tres bandas extruidas para abrir **ranuras superiores reales** con espesor de chapa visible y pestañas internas metálicas.
  - Los filetes de soldadura de las 4 orejas laterales se rehicieron como cuñas extruidas suaves.
  - Se desplazó el texto `BOOT` para separarlo de la carcasa del puente y `REV 2` en la cara inferior.
  - Primer recorte de segmentos en soldaduras y cristales.
- **Vuelta 3 (entrega final)**: **`21 552` tris, `16` mallas, `893 kB` (`CUMPLE`)**.
  - Corrección de las esquinas interiores de la banda ranurada del micro-USB (se eliminaron los dos pequeños escalones triangulares visibles en la boca).
  - Sustitución de las 48 patas LQFP48 extruidas por una cinta indexada ligera y continua en ala de gaviota.
  - Cristal HC-49S optimizado y eliminación del atributo `uv` sin usar (el modelo no lleva texturas) para bajar de `900 kB` manteniendo intacta toda la geometría y la serigrafía.

## Cifras finales (`ver-componente.mjs`)
- **Triángulos**: `21 552` / `40 000`
- **Mallas**: `16` / `20`
- **Tamaño GLB**: `893 kB` / `900 kB`
- **Estado**: `CUMPLE` (sin fallos ni colisiones en `boton_rst`).

## Lo más flojo que queda
- Margen ajustado de peso (`893 kB` frente a `900 kB`), aunque dentro del tope.
- Ligeras facetas en las curvas de las esquinas del micro-USB a escala de macro extremo (`curveSegments: 2`).
- La junta central superior del micro-USB está representada con un plano oscuro enrasado en lugar de un relieve geométrico troquelado.
