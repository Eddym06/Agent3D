# cargador-tp4056

Módulo cargador lineal de ion-litio / LiPo de una celda (`4.2 V`, hasta `1 A`) basado en **TP4056**, con etapa de protección **DW01A + FS8205A**, entrada **Micro-USB** hueca y dos LED de estado (`led_chrg` rojo y `led_stdby` azul).

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/cargador-tp4056/modelo.glb` → **CUMPLE** (tras 3 vueltas).
- Triángulos: **3 800** (máx. 30 000).
- Mallas: **11** (máx. 12).
- Tamaño: **227 kB** (máx. 900 kB).
- Caja envolvente: `[-13.00, -8.50, -0.08]` a `[13.00, 8.50, 4.38]` mm.

## Vueltas realizadas
1. **Vuelta 1**: PCB azul con Micro-USB, 6 pads pasantes, LEDs y SMD. Defectos: `addPlacaPCB` recibió `w/h/t` en lugar de `width/height/thick` (generaba placa de `45 × 20 mm`) y `addSOIC` quedó en cara inferior (`face: "bot"` por defecto).
2. **Vuelta 2**: corregidos parámetros de `addPlacaPCB` (`26.0 × 17.0 × 1.6 mm` exactos) y añadido `face: "top"` en `addSOIC` para `4056` y `8205`. Resultado: **CUMPLE**.
3. **Vuelta 3**: desplazados `8205`, SMD y rótulos `OUT+`/`B-` para eliminar cualquier roce visual desde la cenital y acercado el Micro-USB al borde `-X`. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- Hoja de datos del fabricante del chip: [TP4056 PDF](https://dlnmh9ip6v2uc.cloudfront.net/datasheets/Prototyping/TP4056.pdf).
- Módulo genérico `26 × 17 mm` con protección DW01A: JavaN Elec TP4056 Guide (fuente inexistente, sin verificar).
- Módulo genérico sin plano único de fabricante universal (`assumed`): distribución exacta de SMD y pistas.

## Electrónica
- **Entrada (`IN+`/`IN-` o Micro-USB)**: `4.5–5.5 V` DC (nominal `5.0 V`).
- **Tensión de fin de carga (float)**: `4.20 V ± 1 %` (CC/CV para celda 1S Li-ion / LiPo).
- **Corriente de carga**: `I_BAT = 1200 / R_PROG (kΩ)` en `mA`. Con `R_PROG = 1.2 kΩ` de fábrica entrega **`1000 mA` (`1 A`)**.
- **Protección integrada (`DW01A + FS8205A`)**:
  - Corte por sobredescarga: `~2.4–2.5 V`.
  - Corte por sobrecorriente / cortocircuito: `~2.5–3.0 A` (`assumed`, depende del MOSFET dual).
- **Orden de pines** (6 pads pasantes):
  - Lado `-X` (entrada): `IN+` (`[-11.2, +6.2, 1.65]`), `IN-` (`[-11.2, -6.2, 1.65]`).
  - Lado `+X` (salida y batería): `OUT+` (`[+11.2, +6.4, 1.65]`), `B+` (`[+11.2, +2.6, 1.65]`), `B-` (`[+11.2, -2.6, 1.65]`), `OUT-` (`[+11.2, -6.4, 1.65]`).
- **LEDs de estado** (`malla`/`material` propio):
  - `led_chrg` (rojo): encendido cuando `CHRG` está a nivel bajo (cargando).
  - `led_stdby` (azul): encendido cuando `STDBY` está a nivel bajo (carga completa).
- **Peso aproximado**: `~2–3 g` (`assumed`).

## Lo más flojo que queda
- Los componentes SMD pequeños no llevan serigrafía de valor (p. ej. `122` en `Rprog`).
- El Micro-USB es la variante `kit-electronica.mjs` de boca lisa, sin pines de datos `D+`/`D-` visibles en el borde trasero.
