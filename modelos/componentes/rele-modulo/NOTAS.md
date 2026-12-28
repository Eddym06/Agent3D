# rele-modulo

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/rele-modulo/modelo.glb`: **CUMPLE**
- Triángulos: `6 768` (máx. `30 000`)
- Mallas: `12` (máx. `12`)
- Tamaño GLB: `309 kB` (máx. `900 kB`)
- Caja envolvente: `[[-25, -13, -1.3], [25, 13, 16.64]]` mm

## Vueltas y defectos corregidos
1. **Vuelta 1**: los 3 tornillos de latón de la borna verde quedaban hundidos bajo la tapa plástica; el rótulo `IN` del LED rojo quedaba pegado al `IN` de la tira de pines; faltaban separaciones entre los 3 polos de la borna.
2. **Vuelta 2**: se elevaron los pozos y cabezas de tornillo de latón con ranura en cruz, se añadieron separaciones oscuras en la borna y línea discontinua de aislamiento en el dorso. El último trazo del dorso rozaba el `5` de `5V 1CH RELAY`.
3. **Vuelta 3**: se recortó la línea de aislamiento del dorso y se desplazó el texto a `x = -3.2`; se renombró la serigrafía del LED rojo a `RLY` y se añadió la referencia funcional `817` al optoacoplador. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- **Oficiales / cotejadas**: placa PCB `50 × 26 × 1.6 mm`, relé SPDT `19.0 × 15.2 × 15.0 mm`, borna de 3 tornillos paso `5.08 mm`, tira de control paso `2.54 mm`.
- **Estimadas**: separación exacta entre centros de los 4 taladros (`44 × 20 mm`, `Ø3.0 mm`), geometría interior de la borna y distribución exacta de pistas en el dorso.

## Electrónica
No existe un único documento oficial del módulo genérico; los datos del relé electromecánico salen de la hoja de Songle `SRD-05VDC-SL-C` (`(dirección inexistente, sin verificar)`) y la configuración del módulo se coteja con HandsOn Technology (`(dirección inexistente, sin verificar)`).

- **Relé**: SPDT electromecánico de `5 V DC`, bobina de `~70 Ω` (`~71 mA` típicos en activación, `~360 mW`).
- **Tensión de alimentación (`VCC`, `GND`)**: `5 V DC` (consumo en reposo `~5 mA` con LED `PWR` encendido; `~75–85 mA` con relé activado).
- **Lógica de disparo (`IN`)**: los módulos comerciales con optoacoplador `817` suelen ser **activos en bajo** (`LOW` energiza la bobina, `HIGH` la suelta); existen variantes seleccionables por puente o activas en alto (`assumed` según lote).
- **Capacidad de los contactos de salida** (hoja `SRD-05VDC-SL-C`): hasta `10 A / 250 V AC`, `10 A / 125 V AC`, `10 A / 30 V DC` (o `10 A / 28 V DC` según tabla).
- **Tiempos típicos**: activación `≤ 10 ms`, liberación `≤ 5 ms`.
- **Indicadores**: LED verde `PWR` (alimentación presente), LED rojo `RLY` (bobina activada).
- **Orden de pines**:
  - Borna de carga (`-X`, paso `5,08 mm`, de `+Y` a `-Y`): `NO` (normalmente abierto), `COM` (común), `NC` (normalmente cerrado).
  - Tira de control (`+X`, paso `2,54 mm`, de `+Y` a `-Y`): `VCC` (`+5 V`), `GND` (`0 V`), `IN` (señal de control).
- **Peso**: `~17 g` (`assumed` típico).

## Qué quedó más flojo
- La variante real con selector de disparo alto/bajo (puente H/L) no se incluye; se modela la versión compacta de 3 pines `VCC / GND / IN`.
- Las cavidades laterales de entrada de cable de la borna verde no están perforadas de lado a lado (usan fondo oscuro).
