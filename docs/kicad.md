# KiCad y Agent3D: un solo diseño

Propuesta del 25-12-2026. **K-1 está hecho** (26-12-2026): `electronics.import_board` lee `.kicad_pcb` y `.kicad_sch` sin KiCad, mete la placa como pieza y su circuito en el montaje. Cómo se simula deprisa: `docs/simulacion-pcb.md`. Falta que el dueño decida lo del final.

## Leer una placa de KiCad (K-1)
- `kicad.read_board` y `kicad.read_schematic` leen el texto de KiCad directamente, sin ejecutar nada. Comprueban tamaño, paréntesis y versión conocida; si algo no cuadra dan un error que dice qué pasa.
- La placa entra en los ejes de Agent3D: X igual, Y cambiada de signo (KiCad tiene la Y hacia abajo) y Z arriba. Se leen contorno, grosor, agujeros, piezas, pads con su red, pistas (rectas y arcos), vías y zonas.
- Cada pieza se empareja por `Agent3D`, por número de parte, por `Sim.Device` o por prefijo y valor (`R 4k7`, `C 100n`, `L`, `D`, `LED`). Un transistor no se adivina: entra conectado y sin simular. Lo no reconocido queda en la lista `unmodeled` y da el aviso `unmodeled`.
- `electronics.import_board` crea la pieza de la placa con su contorno, grosor y agujeros, y el circuito del montaje con las redes de KiCad. Los conectores y sus pines quedan accesibles para cablear. Guarda solo el nombre del archivo y su huella SHA-256; repetirlo actualiza sin perder programas, cables de fuera ni piezas añadidas, y cuenta lo que cambió.
- Los valores básicos (`resistor`, `capacitor`, `inductor`, `diode`, `led`) se reconocen pero **todavía no se simulan**; está marcado en su ficha y en `simulated: false`. No se simulan interferencias, ruido, calor ni alta velocidad.
- `electronics.import_board` no usa `kicad-cli`. Una versión de KiCad guarda `)filter_ratio` sin su paréntesis (se ve en su ejemplo `RoyalBlue54L-Feather`) y lo abre igual: aquí también. Cualquier otro descuadre se rechaza con `kicad_invalid`.
- **Cobre (26-12-2026):** `electronics.board_check` es un trabajo que mide resistencia de cada red entre sus pads, caída de tensión entre los que llevan corriente, calor de pistas y vías con la fórmula de IPC-2221 (constantes supuestas) y zonas de cobre en malla cuadrada, diciendo cuánto cambia al afinarla. Da avisos con red, sitio y ancho necesario. Es un **borrador**: no mira antenas, interferencias, impedancia ni señales rápidas, y no certifica una placa.

## La idea en una frase
El circuito es uno solo. KiCad dibuja la placa; Agent3D pone los componentes en el mundo, ejecuta el programa y mueve las piezas. Los dos leen la misma ficha de cada componente.

## Qué manda cada uno
| Dato | Manda | El otro |
|---|---|---|
| Qué es un componente: pines, medidas, lógica | La ficha de Agent3D (`library/TIPO/ficha.json`) | KiCad recibe un símbolo y una huella hechos desde ella |
| Qué pin va con cuál | El esquema de KiCad, si el proyecto tiene placa; si no, Agent3D | Lo lee |
| Sitio en la placa, pistas, contorno, agujeros | KiCad | Agent3D lo enseña y lo usa para la caja y los tornillos |
| Programa, ajustes, piezas, movimiento | Agent3D | No lo ve |

Sin este reparto, los dos podrían cambiar lo mismo y habría que adivinar cuál vale.

## Tres clases de componente
1. **Módulos**: Arduino, ESP32, HC-SR04, L298N. Ya tienen ficha y modelo. De la ficha se generan solos el símbolo y la huella: los pines ya llevan nombre, función y posición. No se dibujan dos veces.
2. **Piezas sueltas de la placa**: resistencias, condensadores, LED, conectores, chips. Hay miles, y KiCad ya trae símbolo, huella y modelo 3D. **No los rediseñamos**: se usan los de KiCad y Agent3D solo añade su lógica. Con unas diez lógicas comunes (resistencia, condensador, diodo, LED, transistor, botón, potenciómetro, regulador, cristal, conector) se cubre casi todo. Un chip concreto necesita su propia ficha; sin ella, se ve pero no funciona, y se avisa.
3. **Lo que va fuera de la placa**: motores, servos, pilas, sensores con cable. En KiCad solo aparece su conector. En Agent3D el cable va del conector al componente.

## Cómo se enlazan
- Cada símbolo de KiCad lleva un campo **`Agent3D`** con el tipo de la ficha (`hc_sr04`). KiCad lo conserva y lo entrega al exportar.
- La referencia (`U1`, `M2`) es el mismo nombre en los dos sitios. El identificador interno de KiCad permite seguir la pieza aunque cambie de referencia.
- En el ensamble, la placa entera es **un componente** de tipo `pcb`, pegado a una pieza y con sus tornillos. Dentro lleva sus piezas y sus uniones.
- Para la simulación, una pista es lo mismo que un cable: une pines. Las cuentas de corriente, los avisos y el programa funcionan igual con protoboard o con placa.
- Si la placa lleva el chip suelto (un ATmega328P en vez de un Arduino), una tabla dice qué pata es cada pin, y corre el mismo emulador.

## El ir y venir
1. **De Agent3D a KiCad.** Se prueba el circuito con módulos y cables. Al funcionar, se crea un proyecto de KiCad con los símbolos ya unidos, las huellas y el contorno que cabe en la caja.
2. **En KiCad** se colocan las piezas y se trazan las pistas.
3. **De KiCad a Agent3D.** Al guardar, se lee otra vez, se dice qué cambió y entra como un paso que se puede deshacer. La caja se queja si un conector ya no coincide con su hueco.

## Lo que he comprobado en este PC
Con KiCad 10.0.4, ya instalado, y su placa de ejemplo `pic_programmer` (63 componentes). KiCad se ejecuta aparte, como OrcaSlicer: no se instala nada ni se importa su código.

| Prueba | Resultado |
|---|---|
| Sacar las conexiones | 63 componentes y 111 redes, en 1,3 s |
| Sacar la posición de cada uno | En 0,9 s |
| Sacar la placa en 3D (GLB) | En 9 s. **14 MB y 357 000 triángulos**: demasiado para usarla tal cual |
| Reconocer cada componente en ese 3D | 56 de 63 salen con su referencia |
| Que KiCad acepte una huella hecha desde nuestra ficha (HC-SR04) | Sí. Conserva referencia y posición; su revisión da seis avisos menores, ningún error |

Por el peso, el plan es pedir a KiCad **solo la placa** con pistas y serigrafía, y poner encima nuestros modelos ligeros. Los que no tengamos se toman de KiCad, simplificados y sin repetir los iguales.

**Sin comprobar:** generar un esquema completo que KiCad abra sin quejas, y conservar los cambios hechos a mano al volver a exportar. Es la parte con más riesgo.

## Límites
- La conexión en directo con KiCad [necesita el programa abierto en KiCad 9 y 10](https://dev-docs.kicad.org/en/apis-and-binding/ipc-api/for-addon-developers/). Por eso se propone leer sus archivos y [su herramienta de consola](https://docs.kicad.org/10.0/en/cli/cli.html), que sirven con él cerrado.
- Las bibliotecas de KiCad se pueden usar en cualquier diseño, pero [repartirlas como colección obliga a mantener su licencia](https://www.kicad.org/libraries/license/) (CC-BY-SA 4.0). Se leen de la instalación de cada uno; no se copian al repositorio.
- No se simulan interferencias, ruido ni señales de alta velocidad.
- Una placa que funciona aquí no está certificada: antes de fabricar, manda la revisión de KiCad.

## Orden propuesto
| Paso | Qué se consigue |
|---|---|
| K-1. Traer una placa | Se elige un `.kicad_pcb`, aparece en el ensamble y sus conexiones funcionan con los módulos que ya hay |
| K-2. Las diez lógicas comunes | Resistencias, LED, botones y demás funcionan, dentro y fuera de la placa |
| K-3. Nuestra biblioteca en KiCad | Símbolo y huella de cada módulo, generados desde su ficha |
| K-4. Crear el proyecto de KiCad | El circuito probado en Agent3D sale como esquema y placa por trazar |
| K-5. Ida y vuelta | Guardar en KiCad y ver el cambio en el ensamble |

K-1 va primero porque ya da algo útil y es lo más comprobado. K-2 son los componentes básicos que quedaron en espera: conviene hacerlos ya con esta forma, para no hacerlos dos veces.

## Lo que hay que decidir
1. **Quién manda en las conexiones cuando hay placa.** Propongo KiCad.
2. **De dónde salen las piezas sueltas.** Propongo las de KiCad, y que agy solo diseñe las que se vean mucho, como LED, botones y potenciómetros.
3. **El JSON del compañero que trabaja en KiCad** (citado en `docs/duet.md`). Si sigue en marcha, hay que ver un ejemplo antes de K-1: podría sustituir a la lectura directa o sobrar.
