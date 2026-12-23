# Encargo: componentes electrónicos para Agent3D, empezando por el HC-SR04

Agent3D simula circuitos con el programa real de la placa. Sus componentes se ven de cerca, a un palmo, junto a una placa Arduino, y a veces hay treinta a la vez. Tienen que ser fieles al real (quien lo tenga en la mano debe reconocerlo al instante), elegantes y ligeros.

## Parte 1: el sensor, en `componentes/hc-sr04/`
Entrega `modelo.mjs`, `modelo.glb` y `NOTAS.md`. Los datos están en `ficha.json`; no la cambies. Comprueba con `node ver-componente.mjs componentes/hc-sr04/modelo.glb`.
Contrato:
- Milímetros. Origen y ejes, los de la ficha.
- Nodo raíz `body` con las mallas, sin girar ni escalar, fusionadas por material.
- Un nodo VACÍO `pin_NOMBRE` en la punta de cada pin y uno por cada marca (`emisor`, `receptor`), en las coordenadas de la ficha. El programa engancha ahí los cables y las ondas. Las ondas y el cono NO se modelan.
- Lo que se mueve va en su propio nodo raíz (`mueve` en la ficha) y lo que se enciende usa un material propio con el nombre de `luces`. Este sensor no tiene ninguno.
- Límites: los de `maximos`.
Cómo es de verdad: placa azul; dos cápsulas de aluminio con reborde y ligera forma de vaso, y dentro una rejilla metálica fina que deja ver el cono del piezoeléctrico, no un círculo plano; un cristal de cuarzo HC-49 tumbado o de pie entre ellas; cuatro agujeros de montaje metalizados en las esquinas; tira de cuatro pines acodados con su base de plástico negro. Detrás: tres circuitos integrados SOIC con sus patas, resistencias y condensadores SMD, un transistor, pistas y vías insinuadas, y las soldaduras de cápsulas y pines con forma de menisco.
La serigrafía funcional SÍ va: VCC, TRIG, ECHO y GND junto a sus pines y T y R junto a las cápsulas, con trazos propios. Marcas, logotipos y nombres comerciales, no. Nada descargado.

## Parte 2: la skill, en `.agents/skills/componentes-electronicos/`
Cuando el sensor te convenza, escribe la skill con lo aprendido, para que otra IA (Claude, en Linux, sin haber visto esto) haga LED, botón, potenciómetro, motor, driver, relé, OLED, zumbador, sensores... y salgan de la misma familia:
- `SKILL.md`: corta, con entregables, contrato, presupuesto, método y qué no comprueba el verificador. Incluye cómo escribir la ficha de un componente nuevo a partir de su hoja de datos, con `fuentes` y `estimado`, y cuándo usar `mueve` y `luces`.
- `scripts/kit-electronica.mjs`: piezas reutilizables ya probadas en el sensor: placa con agujeros metalizados, serigrafía por trazos con un alfabeto completo (A-Z, 0-9, + - . / ), tira de pines recta y acodada, soldaduras, SOIC, SMD (resistencia, condensador, LED), transistor, cristal, rejilla metálica, y una paleta común de materiales. Reutiliza `exportarGLB` y `crearColector` del kit de impresoras importándolos; no los copies.
- `references/`: errores reales que encontraste y lista de crítica visual.
Base: la skill `modelos-impresoras`, que ya conoces. No la edites.

## Método
Genera, comprueba, ABRE `vistas.jpg` y `detalle.jpg`, critícalas como director de arte y como electrónico, corrige y repite: mínimo tres vueltas. Mide tú que ninguna pieza flote ni atraviese otra. No termines hasta que diga CUMPLE y te convenza en claro y en oscuro.
No toques nada fuera de esas dos carpetas. No instales nada. No preguntes nada. Termina con un resumen corto y sincero en español.
