# zumbador

## Resultado de verificación
- `node modelos/ver-componente.mjs modelos/componentes/zumbador/modelo.glb`: **CUMPLE**
- Triángulos: `5 082` (máx. `30 000`)
- Mallas: `9` (máx. `12`)
- Tamaño GLB: `188 kB` (máx. `900 kB`)
- Caja envolvente: `[[-7.5, -9.25, -1.15], [7.5, 9.25, 10.1]]` mm

## Vueltas y defectos corregidos
1. **Vuelta 1**: la cápsula de `Ø12 mm` tocaba las bases negras de la tira de 3 pines y tapaba la serigrafía `- NC S` superior.
2. **Vuelta 2**: se orientó la placa `15.0 × 18.5 mm` con el eje largo en `Y` para dar holgura real entre la cápsula (`y = +2.5`), la serigrafía `- NC S` (`y = -4.65`) y los pines (`y = -6.9`).
3. **Vuelta 3**: se añadió ranura de asiento inferior y arista superior más nítida en la cápsula, más pads planos bajo las soldaduras traseras del zumbador.
4. **Ajuste final**: al subir el plano superior de la cápsula había quedado oculto el signo `+`; se elevó a `zTop + bh - 0.14` para dejarlo legible. Resultado: **CUMPLE**.

## Medidas oficiales vs. estimadas
- **Oficiales / cotejadas**: PCB `18.5 × 15.0 × 1.6 mm`, cápsula piezoeléctrica `Ø12.0 × 8.5 mm`, paso entre patas del zumbador `7.6 mm`, tira de 3 pines paso `2.54 mm`.
- **Estimadas**: taladros de montaje de `Ø2.2 mm` en `x = ±5.4, y = -6.9 mm`, profundidad de la boca acústica (`2.1 mm`) y diámetro visible del disco de latón (`Ø2.72 mm`).

## Electrónica
No existe un único documento oficial universal del módulo genérico `KY-006`; los datos se han cotejado entre Joy-IT (`https://sensorkit.joy-it.net/en/sensors/ky-006`) y Components101 (`(dirección inexistente, sin verificar)`).

- **Tipo**: zumbador piezoeléctrico **pasivo** (sin oscilador interno; requiere señal PWM u onda cuadrada externa para sonar).
- **Tensión de trabajo**: `1,5–15 V DC` (habitualmente `3,3 V` o `5 V` desde un pin digital/PWM).
- **Corriente**: `< 25 mA` (típica `~15–20 mA` a `5 V`).
- **Rango de frecuencia audible / óptima**: `~1,5–2,5 kHz` de mayor rendimiento acústico (reproduce tonos en un rango amplio de frecuencias mediante `tone()` o PWM).
- **Orden de pines** (paso `2,54 mm`, izquierda a derecha en `-Y` visto desde arriba):
  1. `GND` (serigrafía `-`): tierra (`0 V`).
  2. `NC` (pin central, sin conexión en la variante pasiva estándar KY-006; en algunos módulos alternativos lleva puente o `+`).
  3. `S`: entrada de señal PWM / onda cuadrada.
- **Peso**: `~2,5 g` (`assumed` típico).

## Qué quedó más flojo
- La cápsula es de plástico negro liso sin el pequeño reborde curvo del pasacables ni textura moldeada en la cara superior.
- Los dos taladros de esquina no existen en todas las variantes comerciales del KY-006.
