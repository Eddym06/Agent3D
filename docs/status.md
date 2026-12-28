# Estado

Lo que falta y lo futuro, todo junto y por orden: `docs/pendiente.md`.

Actualizado: 28-12-2026. Todo el encargo y el alcance añadido están en `main` (pull requests 1, 2 y 3 fusionados) y probados en un Windows 11 de verdad con Intel Arc.

## Rama `haas-cnc-y-rendimiento`: unida a `main` el 28-12-2026
- **Armado sin manos:** la pieza se coloca, llega la herramienta, trabaja y se aparta. Llaves Allen y Torx, llave que sujeta la tuerca suelta, e insertos metálicos con soldador (y pinza si van de lado).
- **Fabricación acaba en el mismo sitio:** hace las piezas una a una y al final las ensambla.
- **Celular:** isla con el código QR arriba, pestaña Demo con botón AR y el producto entero con sus componentes y cables. **Sin probar en un celular de verdad.**
- **Equipo de tres IA como máximo, con papeles:** diseño, taller (entorno y fabricación) y componentes. Los permisos están probados; **sin probar con IA reales trabajando juntas.**
- **Carrito robot** (`examples/carrito-robot`): 98 piezas, 62 pasos, cables que no atraviesan piezas ni se pisan, y guía. No se ha construido.
- **Fresadora y láser:** modelo nuevo de la fresadora, bordes en su curva real y menos carga al dibujar.

## Rama `auditoria`: todo lo de la noche del 27-12-2026, unida a `main`
- **Uniones de 2 a 5 piezas:** contacto, roce y apriete de tornillo. Comprobado con placas apiladas, roce, tornillo y Hertz. Al revisarlo salió un fallo: en plástico que se dobla, el apriete seguía en su dirección dibujada y daba por deslizada una unión que aguantaba (180 N de lado con 150 aplicados); ahora da 149.
- **Muelles y clips** (`model: "large"`): viga de giro grande, clip y muelle de manual, dentro de un 2 a un 10 %.
- **Fatiga:** orden de magnitud en siete plásticos con curvas publicadas. PETG, con dos ensayos.
- **Cabina, ventilador y 16 plásticos más**, con fibra y técnicos. El efecto del ventilador en la deformación no se calcula: no hay medidas.
- **Conjuntos grandes:** el recorrido se reparte entre procesos.
- **Instalador de Windows** de un solo archivo, sin firmar. Falta probarlo en un equipo limpio.
- **Ocho piezas básicas**, **ESP32 con Wi-Fi y Bluetooth simulados** y **STM32 Blue Pill**. Las dos placas, probadas otra vez desde cero: compilar, encender, botón, LED y consumo.
- **Trabajo sin guardar:** copia aparte a los pocos segundos de cada cambio. Al abrir tras un cierre inesperado se ofrece recuperarla o descartarla, a la persona y a la IA. No pisa nunca un archivo.
- **Impresión:** el simulador ve lo que cuelga sin apoyo, y el laminado trae los avisos graves. Lo que lamina la IA se ve en Producir.
- **Lista de herramientas de la IA:** de 179 992 a unas 159 000 letras. Lo poco usado sale sin explicaciones y se piden con `do="help"`.
- **Fresadora vertical tipo Haas VF-2** (modelo de agy, solo para metal): carrusel horizontal de 20 huecos que va hasta el husillo y solo lleva las herramientas del programa, refrigerante por movimiento y viruta que se acumula. El dibujo no imita la física de la viruta. En la fresadora y el láser, los bordes cortados se ven en su curva real (`cnc/edges.py`); es dibujo, las medidas se calculan aparte.
- **Programa de fresadora desde la pieza** (`cnc.mill_program`): planear, vaciar por niveles, rincones y agujeros. Una cara, 2,5D. En las piezas de aluminio del brazo, simuladas: ninguna comida; algunas piezas altas avisan de que el portaherramientas roza.
- **Nombres grabados con láser** (`cnc.engrave`): se ven en la pieza y se guardan con el proyecto. Es una marca, no cambia la forma.
- **Realidad virtual** (WebXR): entrar, la pieza en una mesa y la máquina a su tamaño. Probada con gafas simuladas, no con unas reales. Las gafas sin cable necesitan https.
- **En la mesa con el móvil** (`phone.open`): código QR y la pieza a tamaño real sobre una mesa, con sombra; se arrastra, gira y cambia de tamaño. En Android sigue los cambios y la física en vivo; el iPhone abre una foto fija de la postura. Probado con un móvil y una cámara simulados; falta un móvil de verdad, y el archivo del iPhone no se ha abierto en ninguno. La misma página cuenta qué es cada pieza, la separa, la arma paso a paso (también sobre la mesa) y enseña qué hace la IA.
- **Brazo de metal** (`examples/brazo-metal`): cinco ejes, garra de tres dedos, ESP32 en C++ y reductores. Coge, gira y deja un cilindro en la física. La caja no la coge bien y fuera de la rutina hay posturas que chocan.
- **Pantalla frente a datos**, leyendo los textos y comparándolos con cada comando: Modelo, Mover, Armar, Producir, Fabricación, Electrónica, Resistencia, Revisar y Demo, en español; textos cortados, en inglés, claro y a 900 px. Coincide lo comparado. El detalle, en `docs/reports/auditoria-2026-12.md`.

## Entornos

- Biblioteca con una ficha por objeto, preparador de modelos, hojas de lugar y un solo montador. El taller y el jardín son ya hojas de datos; se ven igual que antes. Detalle y medidas: `docs/reports/entornos/base.md`.
- Escritorio: tercer lugar, de día y de noche, con monitor, teclado, ratón y taza propios. `docs/reports/entornos/escritorio.md`.
- Cocina: cuarto lugar, con grifo, fregadero, microondas, armarios y nevera propios. `docs/reports/entornos/cocina.md`.
- Sala : quinto lugar; un diseño grande va al suelo, sobre la alfombra. `docs/reports/entornos/sala.md`.

## Placas de KiCad encendidas en tiempo real (26-12-2026, rama `placa-viva`)
- Se importa una placa `.kicad_pcb`, se alimenta y se enciende junto al Arduino emulado, los motores y la física. Motor propio, comprobado con ngspice. Medidas, errores y límites: `docs/simulacion-pcb.md`.
- Tres placas: una sencilla de 35 piezas, un puente H con motor y una de 1125 piezas. Las tres van a tiempo real en el navegador, la última sin Arduino; con él moviendo 12 transistores solo se midió sin pantalla ni física, y tarda 0,45 s por segundo.
- Visto en Chrome: los LED brillan según su corriente, los botones hacen girar el motor en los dos sentidos y los avisos salen de lo más forzado a lo menos.
- La placa se ve con los modelos 3D del KiCad instalado. Visto en Chrome con las dos placas pequeñas.
- Cámara térmica: cada pieza se pinta por sus grados estimados, con botón y para la IA. Vista con un puente H de internet moviendo un motor con un Uno.
- El calor pasa por la placa y cambia cómo conduce cada pieza; reguladores conmutados promediados; el ATmega328P y el ATmega2560 sueltos ejecutan su programa; señales rápidas en `electronics.board_check`; cifras leídas de 25 hojas de datos y `electronics.figures` para que la IA traiga las demás.
- De los procesadores sueltos en una placa de KiCad, solo esos dos se simulan. Ninguna placa se ha comparado con la de verdad.

## Componentes sincronizados con `kicad-ai-components` (26-12-2026)
- **Al arrancar** se busca esa carpeta en el equipo, se baja su última versión y se trae lo nuevo que cumple. Nunca pisa, borra ni ejecuta nada de allí. Con la carpeta real: 28 piezas iguales y dos por mandar (SG90 y LCD); el arranque se alarga unos 5 s con el equipo cargado.
- **Publicar** es una orden aparte que abre un pull request (`scripts/sincronizar.py --publicar`). Ensayado contra un repositorio local: rama propia, y la segunda vez no repite. **Sin probar contra GitHub.**
- **SG90 y LCD 1602** con modelo propio (agy). La pantalla 3D salía sin letras porque el empaquetador borraba sus coordenadas de textura; corregido, y `scripts/componente.py` lo comprueba. Visto en Chrome con el ejemplo de la barrera.
- **Varias IA**, segunda revisión: cuatro IA y una persona cambiando y deshaciendo al azar 25 s, 7230 llamadas, ningún bloqueo ni error, 0,25 s de espera máxima. Contestar, aceptar y devolver, pulsados en el navegador.

## Varias IA a la vez

- Nombre y color por IA, módulos con dueño, encajes, buzón, entrega con revisión e isla del equipo. `docs/varias-ia.md`.
- Probado con IA simuladas por HTTP y MCP: ningún cambio perdido, y el mismo robot con una y con tres. `docs/reports/varias-ia.md`.
- Sin probar: modelos reales, sesiones largas y lector de pantalla.

## Interfaz sencilla 

- Pieza a pantalla completa con pestañas, tarjeta flotante y vista avanzada (`Ctrl K`). «Cambiar» y «+» envían pedidos a la IA (`annotations.requests`, `annotations.suggest`). Resistencia enseña primero el veredicto; las versiones guardan su motivo.
- Comprobado en el navegador sobre la prensa, haciendo de IA por la API: pedidos, sugerencias, un cálculo de resistencia real, una versión con motivo y «Cambiar» en la Demo.
- Sin probar: una IA conectada de verdad, fresadora, electrónica, laminado y Revisar en la vista nueva, ni teclado completo y lector de pantalla.
- Sin hacer: arrastrar las cargas o las juntas sobre la pieza (se usan botones y deslizadores) y nombrar las pestañas de resultados según sus datos.
- Resuelto (24-12-2026): el servidor o las pruebas podían caerse en Windows («stack overflow», «access violation») por falta de memoria. Dos causas: seis procesos de CoACD reservaban 1,4 GB cada uno por OpenBLAS (ahora 0,06, con las mismas formas), y cada sesión de física en vivo cerrada retenía 256 MB (ahora se suelta). El servidor en reposo sigue reservando unos 2,3 GB.

## Comprobado
- Pruebas de servidor y de interfaz en Windows 11 y en el CI. En Windows se salta una: simula un OrcaSlicer de Linux.
- Resistencia contra soluciones exactas y simulación contra casos conocidos: cifras en `docs/reports/B-1.md` y `B-2.md`.
- Los seis bancos de entonces en Chrome DevTools con perfil vacío, en claro y oscuro, a 1440×900 y 1100×700, con la consola limpia.
- De extremo a extremo sobre la versión compilada. Como persona: soltar un STEP, darle material, elegir caras con el ratón, calcular, revisar riesgos y guardar. Como IA, por MCP: leer lo que hizo la persona, medir, mirar, anotar, simular y deshacer, y comprobar que se le niega borrar sin permiso.
- Instalación desde cero siguiendo el README, en Linux.
- Las guías, con una IA sin contexto que solo tenía la skill y las herramientas: completó 13 encargos y lo que le costó se corrigió.

### En Windows 11 (Intel Arc, Chrome DevTools)
- **Gmsh y CalculiX:** la descarga propia tarda 14 s (145 MB) y pasa todas las pruebas de resistencia; también con los que trae FreeCAD.
- **OrcaSlicer 2.5.4:** la prensa entera con soportes en una Bambu A1, en PLA y PETG, con la cama a la temperatura de su perfil.
- **Fluidez:** 165 fps con 200 piezas y 1,1 millones de triángulos, orbitando y moviéndolas todas (p95 de 6,2 ms). Manos, 164 fps. Escena, 157 fps, con un tirón de 0,12 s.
- Medidas, notas con dibujo, paneles de la IA, comparación de versiones y laminado, en tema claro y oscuro, con la consola limpia.
- **La skill, otra vez, con una IA sin contexto:** 12 encargos. Completó 10; el laminado en PETG fallaba y no podía ver las imágenes. Los dos fallos están corregidos, y las guías que la confundieron también.
- El agente de ejemplo tiene una prueba completa contra un modelo fingido.

### Mejoras tras comparar con 3D Builds (detalle en `docs/research.md`)
- **Física en vivo:** agarrar piezas con el ratón, mover juntas con esfuerzo limitado, pausa, reinicio y dejar las piezas así. La IA tira a la vez, en naranja. 165 fps.
- **Requisitos** en el banco Revisar. En la prensa encuentra que el husillo choca con su soporte a −24 mm, y la primera medida tarda 1,5 s.
- **Versión nueva de un STEP** desde la ventana y como IA: con un husillo 10 mm más largo se conservó todo y el requisito pasó a cumplirse.
- **Resistencia:** de 48 a 10 s en la misma pieza, y 3 s si solo cambia la carga, con el mismo resultado que CalculiX.
- **Fabricación:** banco nuevo con la fabricación animada de cada pieza. Probado con la prensa y una chapa, en claro y oscuro, a 122–165 fps.
- **Demo:** banco nuevo con el conjunto funcionando en un taller, con física, botones y cifras en vivo. Sin terminar: al llevar un objeto con la mano contra otro, puede hundirse en él (medido, hasta 26 mm), porque la mano lo mueve demasiado rápido. Los movimientos de las manos los hará el dueño del proyecto.
- **Producir:** el banco Imprimir pasa a llamarse así y busca la mejor impresión. Con una Bambu A1 de 0,4: una pieza, de 4 a 7 s; tres, menos de 16 s; la prensa entera (14 piezas), 34 s. Aplicar, deshacer, ver las capas y llegar desde Fabricación, probado en Chrome en claro y oscuro. El archivo copiado como `.3mf` se volvió a abrir y laminar con OrcaSlicer por línea de comandos.
- **La impresora sobre el archivo real:** una máquina sigue el G-code movimiento a movimiento. En doce laminados de verdad (Bambu A1 y P1S), el tiempo calculado aquí queda a un 1 % o menos del de OrcaSlicer, sin avisos falsos; tarda hasta 1,7 s. Los avisos se probaron con archivos hechos adrede para fallar. A 165 fps en Chrome, en claro y oscuro.
- **Máquinas con modelo propio:** seis impresoras (Bambu A1, A1 mini y P1S, Creality K1 y Ender-3 V3, Prusa MK4S), un torno y una fresadora, hechos con código en `modelos/`. Vistos funcionando a unos 165 fps; las demás impresoras usan la genérica. En la K1, la MK4S y la Ender-3 V3 hay medidas exteriores y de cabezal estimadas (`ficha.json`). Las máquinas de Fabricación cambian de escala con la pieza.
- **Perfiles con erratas:** 73 de las 1201 configuraciones de OrcaSlicer citan un ajuste por defecto que no existe y no laminaban; ahora se usa el compatible más parecido, y el resultado dice cuál.
- **La fresadora sobre el archivo real:** en Producir se elige Impresora o Fresadora. Sigue el G-code de tres ejes, quita el material con la forma de cada herramienta y lo compara con la pieza. Volumen, tiempo, potencia, profundidad de más y arcos se prueban contra cuentas hechas a mano, y los avisos, con programas con fallos puestos a propósito. El ejemplo (`examples/fresadora/base.nc`, 2128 líneas) tarda 2,3 s. Visto en Chrome en claro y oscuro, a 166 fps, pedido como IA.
- **Retoques de STEP:** cambiar, mover, tapar y añadir agujeros, redondear, achaflanar, mover caras planas y partir una pieza con pasadores, como IA y desde el panel Retocar. Los volúmenes se prueban contra cuentas hechas a mano. En la prensa, partir la base deja 0 choques, igual que antes, y cada tornillo con su mitad. Si llega otra versión del STEP, los retoques se conservan o se repiten. Probado en Chrome, en claro y oscuro.
- **Recetas de modelado:** sumar, restar y copiar formas, ejes, agujeros para tornillo, macho, inserto o tuerca, roscas talladas, texto, vaciar, inclinar, quitar detalles, recortar, escalar y reflejar, en STEP; y las básicas en STL y 3MF. Volúmenes contra cuentas a mano, y 372 recetas al azar iguales en el motor exacto y en el de malla. Sin probar: roscas e insertos impresos, y piezas de CAD con superficies complicadas.
- **Sensor HC-SR04 y skill de componentes:** modelo, comprobador y kit en `modelos/`, listos para la E-2 de Duet.
- **Electrónica (E-1, de Duet):** un Arduino Uno emulado corre el programa real, mueve un servo con la física y escribe en una pantalla. Revisado en el PC del dueño con el compilador de su Arduino IDE: compila en unos 14 s, va a tiempo real a 165 fps, señala el error en su línea, y soltar o unir un cable y pausar funcionan en marcha. Se añadió que un circuito dañado o ajeno se compruebe al leerlo, antes de llegar al compilador. Siguiente: E-2.

### SolidWorks y CAM real
- **Traer de SolidWorks** (`cad.convert`): el ejemplo `weldingrobot` llega con 14 de 14 piezas en su sitio, 19,2094 kg igual que SolidWorks, 5 juntas móviles y 0 choques, en unos 20 s.
- **ForgeDown, lenguaje de diseño propio (primera versión):** texto con medidas, caras con nombre y componentes; `docs/forgedown/`. 20 diseños en unas 1700 variantes, contrastadas con otro núcleo geométrico: ninguna salió mal sin avisar. DeepSeek acertó 24 de 24 piezas y diseñó un soporte completo en 17 turnos. Con editor de medidas en Modelo. Falta lo de su hoja de ruta.
- **Tornillería de SolidWorks:** llega fija la que no mueve nada. En el pedal quedan 7 juntas móviles de 22, con el mismo movimiento; en otros cuatro ejemplos (rueda loca, cardán, procesador de alimentos y engranajes) sigue girando lo que debe.
- **Un mecanismo real con una IA:** el pedal de batería de ejemplo (29 piezas, lazo de barras) se convirtió en 39 s y DeepSeek lo revisó, retocó y documentó por 0,11 $. Informe en `docs/reports/prueba-deepseek-pedal.md`.
- **Láser simulado y programa propio** (`cnc.laser`, `cnc.laser_program`): recorta la plancha con el ancho del haz, dice qué se suelta y cuándo y mide la pieza. El programa que hace Agent3D sale a menos de 0,045 mm en tres formas, con una y tres pasadas. Sin probar en un láser de verdad.
- **Deformación al imprimir** (`fea.warp`): 10,5 % de error medio contra 33 tamaños de ABS impresos y medidos por otros; del 8 al 21 % en tamaños no usados para ajustar. Sin comprobar en PLA y PETG.
- **La fresadora con un CAM real:** FreeCAD 26.3 generó el G-code de una pieza del robot en linuxcnc, grbl y fanuc. En la fresadora simulada: 0 mm de más, 0 mm³ de menos y 38 828 mm³ quitados (38 838 calculados aparte). Detectó cuatro fallos puestos a propósito. No se fresó nada en una máquina real.

### Gestos
- Taller de gestos (`gestures.*`, `docs/gestos.md`): grabar la mano, recortar, marcar fases, etiquetar y usar el gesto en un paso. Probado con manos dibujadas, sin cámara: error medio de 9 a 15 grados en los dedos y de 20 a 28 mm en las yemas; el giro de cada vaivén es poco fiable. **Con una cámara real no se ha probado nada.**

## Sin comprobar
- La electrónica emulada contra una placa, un servo y una pantalla de verdad.
- Los modelos de máquinas frente a las máquinas reales: solo se han comparado con medidas publicadas y perfiles.
- La fresadora contra una pieza cortada de verdad, y con CAM que no sea FreeCAD. Avances, giros y potencia de referencia son orientativos.
- Los retoques en caras curvas complicadas (en el pedal real se retocaron caras planas y bordes), y las mitades con pasadores impresas y montadas.
- La simulación contra una impresión cronometrada, y en impresoras que no sean Bambu. Las de tipo delta se dibujan como una de cama móvil, y se dice que está supuesto.
- Abrir el archivo en la ventana de OrcaSlicer, y en Bambu Studio, PrusaSlicer, Cura y los demás, que no están en este PC: se buscan en sus carpetas conocidas.
- El índice de resistencia de `print.explore` contra piezas rotas de verdad. El 55 % entre capas es un supuesto.
- Revisar un STEP salido de un programa de CAD real: las pruebas usan archivos generados aquí.
- Imprimir de verdad: ni una pieza ni una probeta.
- Qué rompió el contexto gráfico del servidor en la validación. No se consiguió repetir; ahora, si pasa, las imágenes se dibujan en un proceso aparte.
- Táctil, lector de pantalla y navegadores que no sean Chrome.
- Juntas exportadas desde un Fusion real, y las de SolidWorks en ensambles propios (solo se probaron sus ejemplos); STL y 3MF de programas de terceros.
- El agente de ejemplo con un modelo real.

## Límites conocidos
- Los avisos que redacta el servidor (riesgos, impresión, resistencia) salen solo en español, también con la interfaz en inglés.
- Entre piezas unidas por una junta no se calcula el choque: si se atraviesan, sale en `passed_through` y en un aviso, pero la simulación no se detiene.
- La cama de impresión se supone la que suele traer cada impresora. Hay que confirmar que es la que está puesta.
- La primera simulación de un conjunto tarda de 15 a 25 s: calcula las formas de choque y las guarda.
- La revisión de riesgos usa los límites de las juntas y no ve si otra pieza frena antes. Lo avisa.
- La física en vivo supone los rozamientos y piezas rígidas. `no_clash` mueve las juntas una a una, en 17 posiciones.
- Al revisar un STEP las piezas se emparejan por nombre: si el CAD los cambia, salen como nuevas y como ausentes.
- En el ejemplo de la prensa, la palanca toca la mesa hacia los 46° y la cabeza del husillo hace tope a 24 mm, aunque su junta declara 32. Es del diseño del ejemplo.

## Simulación: lo siguiente, en este orden (aprobado por el dueño el 25-12-2026)
No se empieza hasta que lo actual esté completo y en `main`.
1. **Movimiento y resistencia:** hecho con `fea.from_motion`. Con el brazo de prueba y 100 g: 12 de 12 piezas propias calculadas en 109 s, en borrador; tras acelerarlo, las mismas 12 en unos 35 s con un movimiento más corto (a veces no acababa: por unos pocos elementos torcidos se alisaba la malla entera durante minutos, y ahora solo se enderezan esos); la más débil, la placa del servo del brazo (factor 7). La fuerza de dientes, correas y roscas llega a donde se tocan las piezas (tangencial y separadora exactas frente a la cuenta a mano; la raíz de un diente, 11,3 MPa frente a 9,7 de la fórmula de Lewis). No se cuenta el apriete de los tornillos. Visto en la aplicación con el brazo de 80 piezas, en claro y oscuro, con el contacto en vivo (el antebrazo topa con la base con 22 a 30 N y los motores dicen que empujan al máximo) y `joints.reach`. Límite: un motor en modo posición cede si la carga es grande para la inercia del tren; el resultado lo avisa.
   Velocidad en ese brazo: crearlo con `clear`, de 38 a 25 s; `forge.try`, de 4 combinaciones con 1 recorrida a 5 con las 5 recorridas, en unos 65 s.
2. **Vibraciones, pandeo y calor:** hechos (`fea.modes`, `fea.buckling`, `fea.thermal`), por DeepSeek en tres encargos y revisados con piezas difíciles. Frente a la cuenta a mano:
   - Vibraciones: vigas y un disco, de 0,1 a 2,8 %.
   - Pandeo: vigas, columna cuadrada, tubo y un puntal flojo entre otros estirados, de 0,2 a 3 %; placa con los cuatro bordes empotrados, 5 % en borrador. Una articulación hecha con una lengüeta estrecha da un 4 % de más.
   - Calor: barra, pared con aire, tubo y aleta, menos de 0,1 %; tensión de una barra entre topes, exacta, y de un tubo grueso caliente por dentro, 0,7 %. Un soporte de motor en L tarda de 1 a 4 s.
   Límites: pandeo lineal (una pieza real pandea antes); calor solo en su estado final, de una pieza, sin radiación, con el enfriamiento del aire como dato y propiedades a temperatura ambiente. Las propiedades térmicas son valores típicos de tabla. Nada se ha comparado con una pieza de verdad.
   En pantalla se elige el tipo de simulación y se ven todas las piezas de un movimiento con una sola escala, o una pulsándola. Visto en claro y oscuro con el brazo de 80 piezas y la consola limpia.
3. **Fatiga:** cuántos usos aguanta una pieza.
4. **Deformación de impresión:** hecha con datos publicados de ABS; faltan medidas propias y compensar la pieza (`docs/deformacion-impresion.md`).
5. **Piezas flexibles en movimiento:** muelles, clips y mecanismos de una sola pieza.

Reparto propuesto: DeepSeek, 1, 2, 3 y 5 por partes pequeñas, cada una revisada contra cuentas a mano; el 4 lo hará Claude Sonnet, cuando el dueño lo diga.

**Aire y líquidos (idea del dueño, para después):** simulador propio, acelerado y pensado para lo práctico: cuánto empuja y frena el aire a una pieza (un alerón), cómo entra y se mueve por una carcasa y cuánto calor retira de los componentes; con líquidos, lo mismo en tubos, canales y depósitos. Su precisión se mide contra casos publicados y contra un programa de referencia, y se dice en cada resultado.

## Ideas para después
- **Compensar la deformación de impresión** (deformar la pieza al revés), cuando haya medidas propias.

Motivo escrito en cada versión. Traducir los avisos del servidor y comparar dos resultados de resistencia lado a lado.

## Plan acordado (23-12-2026)
Por orden: ~~Producir con impresión 3D~~ (hecho) · ~~retoques de STEP~~ (hecho) · reparar STL (cortar y agujerear, hecho) · temperatura · ~~fresadora con simulador del archivo final~~ (hecho) · torno y láser con lo mismo · aerodinámica. En paralelo, Duet con la electrónica (`docs/duet.md`) y el compañero con la PCB.

### Mejora futura, cuando acabe todo lo anterior: manos por cámara
1. **Prueba corta:** la mano de la persona mueve la mano 3D en directo (candidato: MediaPipe, 21 puntos por mano, en el navegador). Medir retraso y calidad antes de seguir. Comprobar licencia.
2. **Grabador de gestos:** cámara a un lado, mano simulada al otro. Se graba, se recorta y se etiqueta («atornillar»). El movimiento se guarda respecto a la herramienta y en fases (acercar, agarrar, actuar, soltar, volver), con la fase central repetible. Los dedos se ajustan al contacto después. Varias tomas por gesto y, si hace falta, un marcador impreso en la herramienta real.
3. **Biblioteca de gestos** en formato propio, para la persona y la IA, en pasos y demo.
4. **Manejar la demo con la cámara:** pellizcar para coger. Antes hay que arreglar que un objeto llevado con la mano se hunda en otro.
5. Después: practicar un gesto y ver en qué fase se desvía; gafas VR.

El vídeo no sale del PC: solo se guardan los movimientos. Los gestos los graba el dueño del proyecto.
