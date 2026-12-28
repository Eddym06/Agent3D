# solenoide-jf0530b

Solenoide lineal de empuje y tiro JF-0530B (carrera `10 mm`, fuerza `5 N`) con armazón abierto de acero zincado, bobina azul, émbolo móvil con horquilla, muelle helicoidal de retorno y dos cables estañados.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/solenoide-jf0530b/modelo.glb`
- Resultado: **CUMPLE**
- Triángulos: `5772` (límite `30000`)
- Mallas: `9` (límite `12`)
- Tamaño: `227 kB` (límite `900 kB`)
- Caja: `[[-8, -21.5, -12], [8, 7.5, 48.3]]` mm

## Vueltas de revisión
1. **Vuelta 1**: `CUMPLE` (`4908` tris, `9` mallas, `207 kB`), pero en las láminas el muelle de retorno no aparecía porque `addMuelle()` del kit común pasa `THREE.Vector3` a `tuboCurvo()` (que espera `[x, y, z]`); además el agujero inferior quedaba muy cerca del pasacables.
2. **Vuelta 2**: se implementó `addMuelleLocal()` dentro de `modelo.mjs` usando arrays `[x, y, z]`, logrando un muelle helicoidal nítido alrededor del vástago superior (`5772` tris), y se reposicionaron los dos taladros `M3` (`[-4.5, 11.0]` y `[4.5, 22.5]`).
3. **Vuelta 3**: se intentó bajar el muelle a `zStart: 31.4` y `ver-componente.mjs` detectó choque al `0 %` contra el casquillo superior (`31.2 mm`); se restauró `zStart: 31.8` (`0,15 mm` de holgura real, `CUMPLE`).

## Medidas y fuentes
- Armazón `~30 × 15–16 × 13–15 mm`, émbolo `Ø6 × 58 mm`, carrera `10 mm`, fuerza `5 N`, peso `30–39 g`: [HobbyTronics](https://www.hobbytronics.co.za/jf-0530b-dc12v-solenoid).
- Corriente `~300 mA` (12 V), potencia `~3,6 W`, ciclo de trabajo intermitente `< 2 s`: [TinyTronics](https://www.tinytronics.nl/en/mechanics-and-actuators/solenoids/push-pull-solenoid-12v-jf-0530b).
- Estimado: dimensiones exactas del muelle exterior, horquilla superior con taladro y longitud corta de los dos cables.

## Serigrafía
- Sin marcas ni logotipos comerciales. La bobina lleva cinta aislante azul lisa.

## Electrónica
- **Alimentación**: `6 V DC` o `12 V DC` según variante (hay versiones de `24 V`).
- **Corriente**: `~300 mA` nominal (picos de arranque mayores según resistencia de bobina); potencia `~3,6 W`.
- **Ciclo de trabajo**: intermitente (recomendado `< 2 s` encendido seguido para evitar sobrecalentamiento). Requiere transistor/MOSFET y **diodo de rueda libre (flyback)** en antiparalelo.
- **Carrera lineal**: `10 mm`.
- **Fuerza de tiro/empuje**: `~5 N` (`~0,5 kgf` en final de carrera).
- **Orden de pines**: `M1` (rojo), `M2` (negro); bobina no polarizada (funciona en cualquier sentido de corriente, el sentido del flujo magnético no altera la retracción del núcleo).
- **Peso**: `~30–39 g`.

## Lo más flojo que queda
- El muelle está unido al nodo `embolo` para no atravesar el armazón en el barrido lineal, por lo que no se comprime visualmente contra el casquillo sino que acompaña al émbolo.
- No lleva rótulo impreso sobre la cinta azul de la bobina.
