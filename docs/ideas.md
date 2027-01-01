# Ideas para potenciar Agent3D

Escrito el 27-12-2026. **Ninguna está aprobada ni empezada**, salvo donde se dice. Lo comprometido está en [pendiente.md](pendiente.md). El orden es el recomendado.

## 1. Caja automática para una placa
**Qué es:** a partir de una placa de KiCad o de un montaje, Agent3D diseña la caja que la guarda, lista para imprimir.

**Cómo se usa:** la persona abre la placa y pide «hazle una caja». La IA pregunta solo lo que no puede saber: atornillada o a presión, de mesa o de pared, y qué tiene que quedar a la vista.

**Qué hace, paso a paso**
1. Lee el contorno, el grosor y los agujeros de la placa, y lo alto que es cada componente por las dos caras.
2. Hace el hueco interior con holgura, y postes donde están los agujeros de la placa.
3. Abre una ventana para cada conector, pantalla, botón, luz y sensor, en la pared a la que miran.
4. Pone la tapa, con tornillos o clips.
5. Pone rejillas junto a lo que más calienta, según la vista térmica.
6. Se comprueba sola: que la placa entra y sale, que nada choca, que los cables se pueden enchufar, que se imprime sin problemas y que los clips aguantan.
7. Si la placa cambia, la caja se rehace con las mismas decisiones.

**Qué hay ya:** leer la placa con contorno y agujeros (`electronics.import_board`), una plantilla de caja con medidas a mano (`caja_electronica` en la biblioteca de ForgeDown), ajustes, choques, calor y revisión de impresión.

**Qué falta:** la altura fiable de cada componente, saber hacia dónde mira cada conector y cuánto sitio pide su enchufe, y unir los pasos en una orden.

**Límite:** la altura de un componente sin modelo 3D no se sabe. Se pregunta o se supone, y se dice.

## 2. «Hazla más ligera sin que se rompa»
Se pone un objetivo (aguantar 5 kg, no doblarse más de 2 mm, menos de 40 g) y Agent3D prueba variantes, las calcula y enseña las mejores con lo que se gana y se pierde. Ya existen `forge.try` y el cálculo de resistencia; falta el bucle que busca. Una red como NeuroMyc podría descartar deprisa las malas, pero la elegida se calcula siempre con el simulador.

## 3. Comparar con el aparato real
La ESP32 o el Arduino se conecta por USB y se ven juntos lo que hace y lo que decía la simulación: pines, sensores y posición de los servos. Con las diferencias se corrigen los modelos. Solo lee; no maneja máquinas. Necesita una placa de verdad para probarse.

## 4. Pruebas que se repiten solas
Se escribe «debe aguantar 5 kg», «debe girar 90°», «no puede pesar más de 200 g», y cada cambio las vuelve a comprobar y avisa de lo que dejó de cumplirse. Hoy existen las reglas `must` de un diseño y los requisitos, también de resistencia y de función. Falta que abarquen la electrónica y el programa.

## 5. El diseño en tu mesa, a tamaño real
Con el móvil o unas gafas, para juzgar tamaño y comodidad. three.js ya trae lo necesario para el navegador. Necesita un aparato para probarse.

## 6. Actualizar con un clic
Para quien use el instalador: avisar de que hay una versión nueva e instalarla sin perder proyectos, comprobando que el archivo es el original. Nada se actualiza sin que la persona acepte.
