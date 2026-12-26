# Electrónica: piezas sueltas y solucionador en el tiempo

26-12-2026. `backend/agent3d/plugins/electronics/devices.py`, `transient.py` y `tests/electronics/test_devices.py`.
Es una referencia de laboratorio, no una certificación. Todo es aproximado y se dice.

## Qué hay
- 29 piezas: resistencia, condensador (ESR), bobina (DCR y saturación), potenciómetro, interruptor, diodo, Schottky,
  Zener, LED (color y brillo), NPN, PNP, NMOS, PMOS con diodo interno, SCR, triac, optoacoplador, relé, fusible,
  operacional, regulador lineal, comparador, NOT, AND, OR, NAND, NOR, XOR, biestable D y registro 74HC595.
- Cifras con su origen o `assumed: true`: diodo `vf`, `if_vf`, `vrrm`, `ir`, `vz`, `iz`, `cj`, `trr`; MOSFET
  `polarity`, `vds_max`, `id_max`, `vgs_th`, `rds_on`, `vgs_rds_on`, `id_rds_on`, `ciss`.
- Temperatura por pieza con `rth_ja`, constante de tiempo y aviso al pasarse; con `breaks` queda abierta o en corto
  según la pieza. Newton con límite de salto en uniones. Backward Euler con paso adaptativo.
- Comando `electronics.transient` (en el grupo `electronics`) y `electronics.catalog` trae `devices`.
- El solucionador lineal tiene una vía vectorizada; el resto es la vía general.

## Piezas sueltas frente a ngspice o cuenta a mano
| Pieza | Qué se comparó | Diferencia medida |
|---|---|---|
| Resistencia | divisor 10 V, 1 k/1 k | menos de 1e-6 V |
| Condensador + ESR | RC 1 k, 1 µF, 0,05 Ω con ngspice (uic) | 2,0 % en t = 1 ms (peor punto) |
| Bobina + DCR | RL 100 Ω, 1 mH, 10 Ω con ngspice (uic) | 1,3 % de 5 V en t = 20 µs |
| Potenciómetro, interruptor | divisor y abierto/cerrado a mano | exacto (±0,1 %) |
| Fusible | resistencia en frío vs ngspice; fusión por I²t a mano | frío 0 %; fusión cualitativa |
| Diodo, Schottky | punto directo 5 V/220 Ω con ngspice | 0,0001 % |
| Zener | regulador 12 V, 220 Ω, 1 k con ngspice | 0,00004 % en V |
| LED rojo / azul | punto directo 5 V/220 Ω con ngspice | 0,0015 % / 0,0004 % |
| NPN, PNP | punto de continua con ngspice | 0,0002 % / 0,0001 % |
| NMOS, PMOS | curva de salida vs Level 1 de ngspice | menos de 1e-8 % |
| Optoacoplador | LED + fototransistor vs ngspice | 0,0035 % en Vce |
| SCR | conducción vs equivalente de codo de ngspice | 1,03 % |
| Triac | disparo con fuente sinusoidal | **no comprobada**: el disparo en el tiempo se quedó atascado |
| Relé | bobina RL y conmutación por tiempo | bobina comprobada a mano; contacto con retardo a mano |
| Operacional | inversor vs fuente E de ngspice | 0,937 % de la amplitud |
| Comparador | umbral alto/bajo a mano | correcto; sin ngspice |
| Regulador | 12 V → 5 V con carga de 100 Ω | menos de 0,1 % de la cuenta |
| Puertas | tabla de verdad de las seis | correcta; cadena vs ngspice, 3,4e-10 V |
| Biestable D, 74HC595 | flanco, desplazamiento, latch, OE y MR | tabla de verdad a mano; sin ngspice |

## Ocho circuitos con ngspice
| Circuito | Diferencia máxima medida (fuera del flanco) |
|---|---|
| Rectificador en puente con condensador y carga | 1,94 % |
| Regulador Zener | 0,00004 % |
| BJT en conmutación (corte y saturación) | 0,0002 % |
| BJT en emisor común como amplificador | 0,058 % del recorrido |
| MOSFET N con motor RL y diodo de rueda libre | 0,262 % de 12 V |
| SCR con carga (conducción) | 1,03 % |
| Operacional inversor | 0,937 % de la amplitud |
| Cadena NOT → NAND → XOR | 3,4e-10 V |

Extra: oscilador astable con dos comparadores, biestable NOR y transistor de descarga (555 hecho con piezas):
4 225 Hz frente a 4 800 Hz de la fórmula ideal (12,0 % menos). No se comparó con ngspice; queda como
aproximado y se dice.

## Velocidad (referencia, no el motor rápido)
Circuito de 60 piezas y 40 nudos con PWM a 490 Hz, 0,2 s simulados: **7,90 veces el tiempo real** en un núcleo
(511 pasos, 25,3 ms). La prueba exige solo superar 3,5 veces: el motor rápido será otro.

## Casos raros probados
Pieza al revés (diodo en inversa), corto de dos fuentes ideales (se niega con `transient_singular`, 422, con
sugerencia), dos fuentes enfrentadas a través de 1 Ω (aviso de potencia), nudo suelto, nada conectado
(`circuit_empty`), valores imposibles (0, negativo, NaN) y rotura por potencia, sobretensión y temperatura
con `breaks: true`.

## No comprobado o con límites
- Triac: no comprobado en el tiempo por un atasco del disparo; se rechaza en la prueba.
- Oscilador: comparado con la fórmula del 555, no con ngspice.
- Biestable D y 74HC595: lógica comprobada, no contra ngspice.
- Relé: contacto y retardo comprobados a mano, no contra un modelo de ngspice.
- El límite de corriente del operacional no se compara con ngspice; el corto se queda en unos −0,2 V.
- Las curvas del LED azul necesitaron idealidad 2,2 para que ngspice no aplique su suelo de `IS`.
- La temperatura no se ha comparado con una medida real; los valores térmicos son supuestos.
