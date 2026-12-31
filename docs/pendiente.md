# Pendiente y futuro

Actualizado el 31-12-2026. Es la única lista completa de lo que falta. Los detalles están en los documentos enlazados; al terminar algo se quita de aquí y se cuenta en `docs/status.md`.

**Quién:** *DeepSeek*, lo que se comprueba con cuentas. *Sonnet*, lo que hay que mirar, diseñar o usar. *Orquestador*, diseñar los encargos, revisar y unir. *Dueño*, decidir y probar con cosas reales.

## 1. En marcha
**La placa de KiCad funcionando en tiempo real:** unida a `main`, con las medidas en `docs/simulacion-pcb.md`. Incluye el calor por la placa, los reguladores conmutados, los ATmega sueltos y las señales rápidas.

La licencia AGPL-3.0 está puesta y Niko-Vanetti aceptó `CONTRIBUTING.md` por escrito en la petición 14 de GitHub.

**Componentes:** la tanda 3 está en `main`; la 4 sigue en otra sesión.

## Cierre: lo que no depende del dueño ni de pruebas físicas
Orden propuesto para dar la aplicación por cerrada (27-12-2026). Las ideas nuevas están en [ideas.md](ideas.md) y no entran aquí.
1. **Compiladores recortados.** Si la persona ya tiene el suyo, se usa y no se toca; si no, se baja recortado de GitHub Release. STM32: hecho y publicado (`compiladores-stm32-1`), 27 MB en vez de 323, para Blue Pill y Black Pill. ESP32, S3, C3 y P4: hecho y publicado (`compiladores-esp32-1`), de 143 a 174 MB en vez de 1,9 GB y 0,8 GB en disco en vez de 6,4.
2. Repetir la prueba a ciegas del brazo y corregir lo que salga. Es el examen final.
3. Comparar pantalla y datos en la fresadora nueva.
4. Pasar todas las pruebas y el instalador en limpio, y preparar la versión 1.0. *Publicarla lo decide el dueño.*

## Reconstruir objetos a partir de fotos (31-12-2026)
Encargo del dueño en cuatro partes; cada una espera su visto bueno. La primera (piezas largas, `strand`) va en su propia rama; la segunda, materiales y acabados, está hecha.
- [ ] Mirar los acabados en el visor con un navegador real, en claro y oscuro. *Sonnet.*
- [ ] Datos sin fuente fiable: fricción de la silicona, el vidrio, el cuero y las telas (llevan un valor neutro, y lo dicen); módulo medido de la silicona (el que hay sale de su dureza); rigidez de las telas, Poisson del cuero y datos térmicos de los tres (vacíos).
- [ ] Parte 3: conservar las piezas buenas de un conjunto cuando otras fallan, con todos los errores juntos.
- [ ] Parte 4: pieza en espejo, foto de referencia, escala y fotos sin metadatos. Antes, un boceto de la interfaz.
- [ ] Repetir las gafas de natación con el mismo modelo y comparar. Hacen falta las fotos del dueño y su permiso.

## Del análisis independiente (30-12-2026)
Lo grave ya está arreglado. Falta, por orden de utilidad:
- [ ] **Prueba final única:** mueve, revisa requisitos, resistencia, pandeo, montaje e impresión, y contesta «sí / no / no se pudo mirar».
- [ ] **Muelles en las juntas** de `motion` (N/mm o N·m por grado, con precarga). Sin ellos no se prueban levas con seguidor, gatillos ni retornos.
- [ ] Calcular un mecanismo antes de dibujarlo: de «subir 2 kg 100 mm en 3 s» a motor, reducción y husillo.
- [ ] ForgeDown: caras con nombre dentro de `hollow`, texto sobre cilindros, avisar si un corte sin `h` atraviesa otra pared, muelle de extremos planos y polea GT2 de perfil real.
- [ ] El factor principal de una pieza impresa usa el límite de una probeta maciza; la pérdida entre capas va aparte.

## 2. Para cerrar esta etapa
- [ ] Repetir la prueba a ciegas del brazo con los nueve fallos arreglados y comparar el tiempo (la primera: 65 min). *Sonnet, cuando lo diga el dueño.*
- [ ] Acelerar aún más los conjuntos de 80 piezas: crear con `clear` tarda 25 s y `forge try` prueba 5 combinaciones por llamada. Lo que queda es casi todo el cálculo exacto de cada pieza. *Orquestador.*
- [ ] Corregir el brazo: dos choques al plegarse, retención de la torreta y paredes finas. *Sonnet.*
- [ ] Calcular la resistencia de los componentes de robótica que cargan. Encargo escrito: `scripts/deepseek/tareas/23-componentes-aguantan.md`. *DeepSeek, cuando lo diga el dueño.*
- [ ] **Imprimir una pieza pequeña y medirla con un calibre.** *Dueño.* Hasta hoy no se ha impreso nada. Hace falta antes de la fatiga y de la deformación de impresión.

## 3. Simulación, en este orden (aprobado)
1. Movimiento y resistencia: hecho (`fea.from_motion`), con la fuerza en dientes, correas y roscas.
2. Vibraciones, pandeo y calor: hechos. Falta el calor con el tiempo (cuánto tarda en calentarse) y poder poner las zonas calientes desde la pantalla; hoy se le pide a la IA.
3. Fatiga: hecha como orden de magnitud, con curvas de otros. *Dueño, si quiere afinar: romper probetas de su impresora.*
4. Juntas de 2 a 5 piezas que se tocan: hechas. Falta la rigidez del tornillo, que se afloje y arrastrar la unión a un movimiento.
5. Deformación de impresión: calcula milímetros y aprende de medidas propias (`docs/deformacion-impresion.md`). Tiene veinte plásticos, compensa la pieza y cuenta la deformación en los ajustes. Falta que el dueño mida unas barras (`docs/medir-deformacion.md`) y usarlo en `print.explore`.
6. Piezas flexibles: muelles y clips, hechos en estático. Falta que se doblen dentro de un mecanismo en marcha. *Orquestador el prototipo; DeepSeek las partes.*

### Después: aire y líquidos, con simulador propio
- **Para qué:** empuje y freno del aire en una pieza (un alerón), aire dentro de una carcasa, cuánto enfría a los componentes, y lo mismo con líquidos en tubos, canales y depósitos.
- **Propuesta, sin aprobar:** método Lattice Boltzmann en la tarjeta gráfica.
- **Orden propuesto:** aire en carcasas, refrigeración, tubos, aire por fuera, líquidos con superficie libre.
- **Comprobación:** casos publicados y un programa de referencia (OpenFOAM). El error se dice en cada resultado. Antes de usar programas o dependencias nuevas, `docs/LICENSES.md`.
- *Orquestador el diseño; DeepSeek el motor por partes.*

## 4. ForgeDown
Detalle y límites en `docs/forgedown/hoja-de-ruta.md`.
- [ ] Piezas largas (`strand`), en el visor: probar en un navegador de verdad arrastrar, añadir, quitar y enganchar puntos. Hecho y con pruebas, sin ver.
- [ ] Aviso de conjunto incompleto: mirarlo en un navegador de verdad, en claro y oscuro. Hecho y con pruebas, sin ver.
- [ ] Fotos de referencia: programar la pantalla cuando el dueño apruebe el boceto y mirarla en un navegador de verdad. Los comandos están hechos y con pruebas.
- [ ] Espejo de un subconjunto entero (hoy, pieza a pieza).
- [ ] Reglas `must` de pared mínima y resistencia. *DeepSeek.*
- [ ] Tornillo sinfín y cónicos en espiral. Los helicoidales, en espiga y cónicos rectos están hechos.
- [ ] SVG y DXF grandes sin pegarlos en el texto del diseño. *DeepSeek.*
- [ ] **Biblioteca de componentes electrónicos para el ensamble** (decisión del dueño, 25-12-2026): forma 3D, electrónica y lógica, y que la IA pueda crear los suyos. Hecho: once placas Arduino y ESP32, diez sensores con un LiDAR, SG90 y dos MG, pantalla LCD, portapilas, motor 130 y L298N, y la sincronización con `kicad-ai-components`. También las ocho piezas básicas. Falta el modelo detallado en el ensamble. *Orquestador; los modelos, agy.*
- [ ] Buscar fallos con diseños al azar también en retoques y movimiento. *DeepSeek.*
- [ ] Límites que se pueden mejorar: al mover una medida de un conjunto solo cambia en vivo la pieza elegida; una pieza esculpida no sale a STEP; la chapa solo se dobla en los cuatro cantos de la base; el juego y las pérdidas de unos dientes se piden aparte (`backlash`, `loss`) y su cuenta de resistencia es de libro, sin medir en una pieza real.

## 5. Entornos, objetos y personajes
Notas en `docs/entornos.md`; cómo se añade algo, en la skill `entornos`. Hecho el 25-12-2026: fichas, preparador, hojas de lugar, montador, colocar y añadir en cualquier lugar, y el taller y el jardín pasados a ese sistema. También el escritorio, la cocina y la sala.

1. Que los muebles fijos choquen: hoy un objeto que se lleva con la mano atraviesa el monitor o el microondas.
2. Lugares: parque y calle. Los originales descargados están fuera del repositorio. *agy los objetos, orquestador el montaje; el dueño aprueba cada uno.*
3. Órdenes comunes para personajes: ir, sentarse, mirar, saludar, coger.
4. Más personajes: persona adulta (a partir de Microsoft Rocketbox), pájaro, conejo, gallina, pato y caballo.
5. Apoyar un objeto añadido encima de otro: la ficha ya trae la altura (`top`), pero al añadir solo se usa la mesa o el suelo.

## 6. Varias IA a la vez
Hecho y probado con IA simuladas (`docs/varias-ia.md`). La lista de herramientas de la IA va por unas 159 000 letras; la prueba avisa a las 165 000.
- [ ] Probar con dos o tres modelos reales el mismo diseño que con uno: tiempo, gasto, fallos y calidad. Eso decide si sigue. *Dueño.*
- [ ] Después, si compensa: que Agent3D abra las ayudantes. Obliga a guardar claves y controlar el gasto. *Decisión del dueño.*

## 7. Fabricación
- [ ] Reparar STL: lo que queda además de cortar y agujerear.
- [ ] Torno con simulador del archivo final, como la fresadora y el láser.
- [ ] Láser: probar un archivo en una máquina de verdad (*dueño*), y varias piezas en una plancha.
- [ ] Comparar dos resultados de resistencia lado a lado.
- La búsqueda en catálogos de piezas compradas (McMaster y similares) se comentó, pero **no se ha pedido**.

## 8. Electrónica
Encargo en `docs/duet.md`. E-1 está hecho: Arduino Uno, servo y pantalla emulados. También los componentes (E-2) y la energía en continua (E-4). Falta:
- [ ] Osciloscopio y avisos sobre la placa 3D. *Sin aprobar.*
- [ ] El aire que enfría la placa: `Warmth(air=…)` es donde se unirá el simulador de aire. *Orquestador.*
- [ ] Reguladores conmutados: comparar un golpe de carga con ngspice, los que invierten o aíslan, y leer sus cifras en las hojas. *Orquestador.*
- [ ] Procesadores: el ESP32 suelto en una placa de KiCad, y que los chips sin simular gasten su corriente. *Orquestador.*
- [ ] Señales rápidas: vías, interferencia entre pistas vecinas y redes con ramas. *Orquestador.*
- [ ] El tirón de unos 0,1 s al encender una placa de mil piezas: preparar las combinaciones antes. *Orquestador.*
- [ ] Que los sensores muevan el circuito analógico y que una pieza muy forzada se rompa. *Orquestador.*
- [ ] Raspberry Pi Pico: la placa entera con su figura 3D; hoy está el chip suelto. *Agy, enseñando láminas antes.*
- [ ] Black Pill: la placa entera con su figura 3D; hoy están los chips sueltos. *Agy, enseñando láminas antes.*
- [ ] Que la Black Pill corra más: el emulador da unos 20 millones de instrucciones por segundo. *Orquestador.*
- [ ] Más placas: otras STM32 de `stm32-emu` (dice cubrir 54; probadas F401 y F411) y `rp2350js` 2.0.1, la Pico 2, MIT, sin ejecutar. *Orquestador.*
- [ ] ESP8266 y Arduino Uno R4: sin emulador que sirva todavía (`docs/pico.md`). *Mirar de vez en cuando.*
- [ ] ESP32: consumo de la placa y SPI. Serial2 espera a que Espressif arregle `esp-emu` (`docs/esp32.md`). *Orquestador.*
- [ ] De Agent3D a KiCad: símbolos, huellas y proyecto creados desde nuestras fichas (K-3 a K-5 de `docs/kicad.md`). *Sin aprobar.*
- [ ] Modelos 3D de más piezas: tiristores, compuertas y encapsulados de chip. Su simulación ya está. *El compañero, con su agy y la skill; falta escribirle el encargo.*
- [ ] El SG90 y la LCD están propuestos en [kicad-ai-components, petición 14](https://github.com/Niko-Vanetti/kicad-ai-components/pull/14). *Falta que el compañero la acepte.*
- [ ] Las piezas que solo traen su simulación (DRV8144 y DRV8145) esperan a que el montaje en vivo sepa usarla.
- [ ] Montaje y soldadura (E-5) y cierre (E-6).

## 9. Interfaz y gestos
- [ ] Inglés: faltan los nombres de materiales y las fichas de componentes. La página del celular tampoco traduce los avisos del servidor.
- [ ] Preguntar a la persona si quiere borrar subidas viejas: hoy se quedan en `subidas/`.
- [ ] Probar los gestos con una cámara real y grabar los primeros. *Dueño.* Después, manejar la demo con la mano, practicar gestos y gafas de realidad virtual.
- [ ] Antes de eso: que un objeto llevado con la mano no se hunda en otro.
- [ ] Arrastrar las cargas y las juntas sobre la pieza; hoy se usan botones y deslizadores.
- [ ] Probar pantalla táctil, teclado completo, lector de pantalla y otros navegadores.

## 10. Falta probar con cosas reales
- Impresión: tiempos, medidas, resistencia y encajes.
- Fresadora: una pieza cortada, y un CAM que no sea FreeCAD.
- Electrónica: una placa, un servo y una pantalla de verdad.
- Archivos para taller: abrirlos en una máquina o en el programa de un taller.
- CAD: juntas desde Fusion, y STEP, STL y 3MF de otros programas.
- Bambu Studio, PrusaSlicer y Cura, que no están en este equipo.

La lista completa, con sus motivos, está en «Sin comprobar» y «Límites conocidos» de `docs/status.md`.

## 11. Decisiones del dueño
1. Dar el visto bueno a cada lugar nuevo (punto 5).
2. Quién manda en las conexiones cuando hay placa (`docs/kicad.md`): se propone KiCad.
3. Elegir con qué modelos se prueba el trabajo de varias IA a la vez.
4. Cuándo se miden las barras de deformación, y con qué impresora y plástico.

## Fresadora, realidad virtual y brazo de metal
- [ ] Probar la realidad virtual con unas gafas de verdad. *Dueño.*
- [ ] Fresadora: segunda cara y agujeros de los cantos en un solo programa, largo de herramienta según la pieza y acabado de caras curvas.
- [ ] Contrastar un programa hecho por Agent3D con una pieza cortada. *Dueño.*
- [ ] Brazo de metal: repartir la fuerza entre los dedos (diferencial o muelles) para coger cajas, y topes que dependan de varias juntas a la vez.
- [ ] Probar «Ver en mi mesa» en un Android y en un iPhone. *Dueño.*
- [ ] En la mesa: medir con el móvil, ocultar lo que quede detrás de objetos reales y sacar una foto.
- [ ] Móvil: ver la impresora, la fresadora y el láser trabajando, y los mapas de esfuerzos. *Pedir cosas a la IA desde el móvil necesita decidir antes cómo se protege.*
