# Notas: l298n

## Verificación
- **Estado**: `CUMPLE` (con `ver-componente.mjs`).
- **Triángulos**: 12 888 (máximo: 40 000).
- **Mallas**: 15 (máximo: 20).
- **Peso**: 526 kB en bruto / 254 kB empaquetado (tope 900 kB).
- **Caja**: `[-21.75, -21.60, -1.00]` a `[21.75, 21.60, 26.60]` mm.
- **Luz**: material propio `led_encendido` encendido y apagado en las capturas.

## Medidas usadas (de `ficha.json`)
- Placa PCB roja con canto FR-4: 43,5 × 43,2 × 1,6 mm, 4 taladros metalizados de Ø 3,2 mm en `(±18,5, ±18,5)`.
- Disipador negro de 7 aletas: 23 × 16 × 25 mm en `+Y`, hasta `z = 26,6`.
- Bornas azules de tornillo (paso 5,0 mm, alto 10,0 mm): una de 3 (`12V`, `GND`, `5V`) en `-Y` y dos de 2 (`OUT1/2` en `-X`, `OUT3/4` en `+X`), con bocas huecas, jaula metálica a `0,0 mm` de cada pin y tornillo ranurado superior.
- Tira de pines de control (`ENA`, `IN1`–`IN4`, `ENB`) en `y = -19,0`, paso 2,54 mm, punta en `z = 10,0`.
- Tres puentes desmontables en sus propios nodos: `puente_5v`, `puente_ena`, `puente_enb`.

## Medidas estimadas
- Dos condensadores electrolíticos grandes (`Ø 8,4 mm`, alto `10,5 mm`) entre el L298N y las bornas inferiores; regulador SOT-223 (78M05) en `(8,6, -6,8)`; 8 diodos SMA de rueda libre en dos columnas de 4 a cada lado del disipador (`x = ±15,4`).
- Perfil Multiwatt-15 del integrado L298N con 15 patas escalonadas y serigrafía `L298N`.

## Qué quedó flojo
- La serigrafía de `5V` queda muy cerca de la patilla del regulador SOT-223. Los rótulos `OUT1`–`OUT4` se ajustaron a `x = ±11,3`, `y = 2,05 / -1,45` (`h = 0,64`) para quedar legibles y separados en el canal rojo entre cada borna azul y el L298N.
- El LED de encendido queda en una esquina pequeña y no lleva una marca `PWR` junto a él.
