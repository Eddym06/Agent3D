# paso-a-paso-28byj48

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/paso-a-paso-28byj48/modelo.glb`: **CUMPLE**
- Triángulos: `8 044` (máx. `30 000`)
- Mallas: `12` (máx. `12`)
- Tamaño GLB: `294 kB` (máx. `900 kB`)
- Caja envolvente: `[[-21.1, -42.28, -0.4], [21.1, 14, 28.73]]` mm

## Vueltas y defectos corregidos
1. **Vuelta 1**: las 5 bocas del conector JST-XH tenían el metal demasiado retranqueado (`0.73 mm` de `pin_NOMBRE`, NO CUMPLE), las guías blancas superiores solapaban las ventanas de trinquete y la tapa azul era demasiado plana.
2. **Vuelta 2**: se añadió marco escalonado y pestaña superior a la tapa azul, se suavizaron los aros traseros de la carcasa, se reubicaron las guías del conector en `±3.81 mm` y se adelantó el metal. Seguía a `0.68 mm` por medir vértices de esquina de una caja.
3. **Vuelta 3**: se añadieron terminales cilíndricos de contacto en `pin_NOMBRE` y marca de centro en la punta del eje de latón. Resultado: **CUMPLE** sin fallos y sin colisiones en todo el giro `0..360°` del nodo `eje`.

## Medidas oficiales vs. estimadas
- **Oficiales / cotejadas**: carcasa `Ø28 × 19 mm`, distancia entre orejas `35 mm`, taladros `Ø4.2 mm`, desplazamiento del eje `8 mm` respecto al centro, casquillo `Ø9 × 1.5 mm`, eje `Ø5 mm` con doble plano de `3.0 mm` entrecaras, tapa de cables `14.6 mm` de ancho y `3.0 mm` de saliente, conector de 5 hilos paso `2.54 mm`.
- **Estimadas**: cables acortados (`~20 mm` frente a `~240 mm` reales) para encuadrar motor y conector en la misma lámina; espesor de chapa estampada (`0.8 mm`); forma interior del conector JST-XH y hendiduras de la cara trasera.

## Electrónica
No existe un único documento oficial universal para todos los lotes genéricos de 28BYJ-48; los datos se han cotejado entre la hoja distribuida por Mouser (`https://www.mouser.com/datasheet/2/758/stepd-01-data-sheet-1143075.pdf`) y el desmontaje/plano de Cookie Robotics (`https://cookierobotics.com/042/`). Datos variables entre lotes marcados como `assumed`.

- **Tipo**: motor paso a paso unipolar de 4 fases y 5 hilos con reductora interna.
- **Tensión nominal**: `5 V DC` (existe también variante de `12 V DC`).
- **Resistencia por bobina**: `~50 Ω ± 7 %` a `25 °C` → corriente aprox. `~100 mA` por fase activa (`~200 mA` en paso completo de dos bobinas).
- **Relación de reducción exacta** (`assumed` según lote): en la mayoría de unidades modernas `(32/9) × (22/11) × (26/9) × (31/10) = 63,68395:1`, no `64:1` exacto.
- **Pasos por vuelta del eje interno**: `32` en paso completo (`64` en medio paso, ángulo de paso `5,625° / 64` según hoja).
- **Pasos por vuelta del eje de salida**:
  - Con reductora `63,68395:1`: `2 037,886` pasos/vuelta (paso completo) / `4 075,773` medios pasos/vuelta (`assumed` exacto según variante).
  - En la hoja comercial estándar redondeada a `1/64`: `2 048` pasos/vuelta (paso completo) / `4 096` medios pasos/vuelta.
- **Par de retención / tracción**: `≥ 34,3 mN·m` (`~350 gf·cm`) a `120 Hz` (hoja genérica).
- **Peso**: `~34 g` (`assumed` típico).
- **Orden de pines en el conector JST-XH de 5 pines** (visto desde las ranuras frontales, izquierda a derecha, paso `2,54 mm`):
  1. `AZUL` — Fase D (`IN4`), `5 V` conmutado a `GND` por colector abierto (ULN2003).
  2. `ROSA` — Fase C (`IN3`), `5 V` conmutado a `GND`.
  3. `AMARILLO` — Fase B (`IN2`), `5 V` conmutado a `GND`.
  4. `NARANJA` — Fase A (`IN1`), `5 V` conmutado a `GND`.
  5. `ROJO` — Común central de todas las bobinas (`+5 V`).

## Qué quedó más flojo
- El cable real mide ~24 cm; aquí está acortado para la vista.
- En el acercamiento muy cerrado al eje de latón se nota que la tapa superior plana no tiene grabado/troquelado de la cara metálica del motor (omitido por no llevar marcas comerciales).
