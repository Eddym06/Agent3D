# Biblioteca de componentes electrónicos

Pedido del usuario, 23-12-2026: cada componente lleva dentro su ficha, su lógica, su física y su animación, y el motor solo presta servicios comunes. **Uno por tipo, bien hecho**: no diez modelos de cada uno. Es la base de la E-2 de `docs/duet.md`.

**Hecho el 25-12-2026** (rama `componentes`): cada tipo tiene su carpeta en `electronics/library/ID/` con `ficha.json` (pines, cifras y su origen) y, si se atornilla, `forma.forge` (su forma en ForgeDown, con peso, puntos de montaje y eje). El modelo va en `frontend/src/plugins/electronics/library/ID/modelo.glb`. La lógica son clases comunes en `parts.py` (servo, pantalla, pilas, motor y puente) y las corrientes las calcula `power.py` junto a la física. Lo de abajo sigue siendo el plan para lo que contesta en microsegundos.

**Sensores, el mismo día:** diez, con la forma del plan pero sin código por carpeta. La ficha elige un `device` de una lista cerrada; lo que ve en la escena está en `senses.py`, lo que contesta en microsegundos en `firmware/host/devices.mjs` y lo que se dibuja en `sense.ts`. Así la IA puede crear un sensor parecido dentro de un proyecto sin escribir lógica.

**Placas:** once. Ejecutan programa la Uno y la Nano, que llevan el mismo chip, y la Mega, con sus cuatro puertos serie. Lo que sale por Serial1, Serial2 y Serial3 no llega al monitor USB. Desde el 26-12-2026 también las ESP32, S3 y C3 (`docs/esp32.md`); las P4, la Leonardo y la Uno R4, no.

**Piezas básicas (26-12-2026):** resistencia, condensador electrolítico, LED, 1N4007, 2N2222A, IRLZ44N, pulsador y potenciómetro. Su ficha es `kind: "device"`: `base` nombra la pieza de `devices.py` que la simula, y `defaults` cambia sus cifras si es un modelo concreto. Las bandas de la resistencia dicen su valor, el LED toma su color y brillo, la tecla baja y el eje gira. En una placa importada de KiCad manda su huella: no se dibuja el cuerpo de patas largas.

**Lección:** dos placas salieron con otra forma, y dos con pines cambiados, aunque el comprobador decía CUMPLE. El comprobador solo mira que modelo y ficha casen entre sí. Antes de aceptar un componente, compáralo con la foto, el plano y la tabla de pines del fabricante.

**Lo que no hacen los sensores:** rebotes dobles del sonido, calor de verdad en el PIR, ruido (salvo el LiDAR) ni tiempo de calentamiento. Los rayos chocan con las formas de la física, que parten lo curvo en trozos.

**Falta:** que en el ensamble se vea el modelo detallado en vez de la forma sencilla.

## Una carpeta por componente
```
backend/agent3d/plugins/electronics/library/hc_sr04/
  ficha.json     pines, tensiones, consumos, medidas, propiedades, y de dónde sale cada cifra
  device.mjs     lógica rápida: lo que hace el chip con las señales
  physics.py     lo que siente o mueve en la escena
  test_*.py      sus pruebas (o en backend/tests/electronics/, si el CI lo prefiere)
frontend/src/plugins/electronics/library/hc_sr04/
  view.ts        carga su GLB, enciende luces, mueve partes y dibuja sus ondas
  modelo.glb
modelos/componentes/hc-sr04/
  modelo.mjs, ficha.json, NOTAS.md    de dónde sale el GLB
```
Se descubren por carpeta, como los plugins: añadir uno no edita ningún archivo común. Uno, servo y pantalla de la E-1 pasan también a esta forma, sin cambiar lo que hacen. Todo este código es del repositorio y se revisa; un `.a3d` solo dice **qué** componentes usa y con qué propiedades, nunca trae lógica.

## Por qué la lógica va en dos sitios
Placa y física se hablan cada 5 ms. Un HC-SR04 contesta en menos de 1 ms, y hay bibliotecas de Arduino que se rinden si tarda más. Una respuesta calculada en Python llegaría tarde. Por eso:

| Parte | Dónde corre | Ritmo | En el ultrasonidos |
|---|---|---|---|
| `device.mjs` | En el proceso de la placa, junto al emulador | Exacto, en µs | Ve el pulso de TRIG, espera la ráfaga y sube y baja ECHO en su momento |
| `physics.py` | En el servidor, con la física | Cada tramo de 5 ms | Lanza los rayos y dice «el eco tarda 1166 µs» o «no hay eco» |
| `view.ts` | En la ventana | Cada fotograma | Dibuja el cono, las ondas que salen y las que vuelven |

`device.mjs` usa el último dato de la física, así que puede ir un tramo atrasado (5 ms). Es menos de lo que tarda el propio sensor entre dos medidas. Lo que no necesita física, como un botón que rebota, vive entero en `device.mjs`.

## Qué presta el motor
Pequeño y sin nombrar ningún componente. Si uno necesita algo que solo le sirve a él, va en su carpeta.
- **Señales** (`device.mjs`): enterarse de un flanco con su µs, poner un pin alto, bajo o suelto **en un instante futuro**, dar tensión a una entrada analógica, contestar por I2C o SPI, y un reloj propio. En el Uno, `cpu.addClockEvent` ya da la precisión. Hoy la orden `run` de `serve.mjs` no admite entradas: hay que añadirlo.
- **Escena** (`physics.py`): lanzar rayos y saber pieza, distancia, normal y material; contactos; posición y esfuerzo de una junta; mover una junta con par y velocidad limitados; temperatura ambiente. Cuidado: la física en vivo usa formas convexas, y una caja hueca le parece maciza. Para medir, usa la malla de verdad, o dilo si no se puede.
- **Corriente**: tensión que llega, y lo que consume cada componente en cada estado. El cálculo de caídas es de la E-4.
- **Dibujo** (`view.ts`): cargar el GLB, sus nodos y sus luces, y un material de ondas y conos compartido.

## Fidelidad: hasta dónde
Se simula lo que cambia **lo que lee el programa** o **lo que se mueve**. No se resuelve la presión del aire ni el campo magnético de un motor.

### El ultrasonidos, como ejemplo completo
Cápsulas de 40 kHz: una emite, la otra escucha.
1. TRIG alto 10 µs o más → ráfaga de 8 ciclos (200 µs) → sube ECHO → baja cuando vuelve el eco.
2. La física lanza un haz de rayos dentro del cono, unos 50, y sigue uno o dos rebotes.
3. Cada rayo llega con una intensidad: la directividad de las dos cápsulas, la distancia (ida y vuelta), lo que absorbe el aire y lo que devuelve el material. Una superficie lisa refleja como un espejo, porque la onda mide 8,6 mm: si está muy girada, el eco se va a otro lado y **el sensor no la ve**. Tela y espuma devuelven poco.
4. Vale el **primer** eco que pasa del umbral, no el más cercano al eje. Por eso una mesa por debajo puede engañarlo, como en la realidad.
5. Tiempo = camino ÷ velocidad del sonido, 331,3 + 0,606 × °C (m/s). El programa divide entre 58, así que con frío o calor se equivoca un poco: es fiel que ocurra.
6. Por debajo de 2 cm no mide bien. Sin eco, ECHO se queda alto hasta agotar el tiempo.

| Dato | Valor | Origen |
|---|---|---|
| Alcance, precisión | 2 a 400 cm, 3 mm | [Manual del HC-SR04](https://www-users.cs.york.ac.uk/~mjf/roach/Datasheets/HCSR04_Manual.pdf) y copias de la hoja de ElecFreaks |
| Ángulo, corriente, medidas | 15°, 15 mA, 45 × 20 × 15 mm | Hoja de ElecFreaks |
| Entre medidas | 60 ms o más | Hoja de ElecFreaks |
| Espera hasta subir ECHO, y tiempo máximo sin eco | unos 450 µs y 38 ms | **Supuesto**: cambia según el fabricante y no lo encontramos en una hoja |
| Reflexión de cada material, umbral, absorción del aire | por fijar | **Supuesto**. Ajústalo para que una pared lisa de frente se vea a 4 m |

**Animación.** El cono se ve al seleccionar el sensor o pedirlo. Las ondas son arcos que salen del emisor, chocan donde chocó el rayo que ganó, y vuelven al receptor. La onda real tarda milisegundos: se enseña más lenta y se dice «ondas ralentizadas». Verde si hay eco; apagadas si se pierden. Nunca se dibuja un eco que la física no calculó.

**Pruebas mínimas:** pared a 20 cm → 20 ± 0,3 cm por `pulseIn`; pared girada 45° → sin eco; objeto fuera del cono → no cuenta; espuma lejos → sin eco; dos objetos → el primero; TRIG de 5 µs → nada; a 0 °C la lectura sale larga; y una biblioteca habitual lo lee sin fallar.

## Los demás de la E-2, con lo que los hace reales
| Componente | Lo que no puede faltar |
|---|---|
| LED | Brillo según la corriente media (PWM incluido); se quema sin resistencia (con aviso, no con drama) |
| Botón | Rebota unos ms al pulsar; pull-up interno; se pulsa con el ratón o con una pieza |
| Potenciómetro | Reparte tensión según el giro de su eje o de una junta |
| Motor DC con driver | Par y velocidad según tensión y carga; arranca, frena y se bloquea |
| Paso a paso con driver | Pierde pasos si se le pide más par o velocidad de la que da |
| Relé | Tarda en cambiar, suena y aísla los dos circuitos. Solo baja tensión |
| Zumbador | Frecuencia y volumen del PWM; el sonido, apagado por defecto |
| OLED SSD1306 | Su memoria real por I2C, píxel a píxel |
| Temperatura | Sigue al ambiente con retraso, no al instante |
| Final de carrera | Lo cierra un contacto de verdad de la física |

## El modelo 3D
Lo hace la skill `modelos/.agents/skills/componentes-electronicos/SKILL.md` (escrita por Antigravity al hacer el HC-SR04). Léela antes de modelar y usa su kit, para que todos parezcan de la misma familia. Resumen del contrato:
- GLB en mm, hecho con código, sin nada descargado ni marcas. La serigrafía de los pines sí va.
- Nodo `body`; un nodo vacío `pin_NOMBRE` en la punta de cada pin; las marcas que haga falta (`emisor`, `receptor`); lo que se mueve, en su nodo; lo que se enciende, con un material de nombre propio.
- `ver-componente.mjs` lo comprueba y saca dos láminas. **Míralas** y corrige, tres vueltas como mínimo.
- Ligero: hasta 30 000 triángulos y 12 mallas. Puede haber treinta a la vez.
- Las ondas, los conos y la luz no van en el GLB: los dibuja `view.ts`.

En Linux: `cd modelos && npm install`, y `CHROME=/ruta/al/chrome` si no lo encuentra. `modelos/componentes/` es también terreno de Duet.

## Sincronizar con `kicad-ai-components`
El compañero tiene el mismo contenido en `componentes/<clase>/<pieza>/` (`ficha.json`, `modelo.glb`, `forma.forge`, `NOTAS.md`, `vista.jpg`, `simulacion.json` y `fuente/{modelo.mjs,textura.py,ficha.json}`). Se reconoce su repositorio porque tiene `ORGANIZACION.md`, `tools/carpetas.py` y `componentes/`. `backend/agent3d/plugins/electronics/sync.py` compara y copia **archivos** y no ejecuta nada suyo (`fuente/` se lee como texto). La tabla de los 30 nombres TIPO ↔ pieza ↔ ID está en `sync.py`; los nuevos cambian guion por guion bajo.

- `find(inicio)` lo busca en `AGENT3D_KICAD_COMPONENTS` o junto a Agent3D y un nivel dentro de sus vecinas.
- `plan(ours, theirs)` solo lee las dos bibliotecas y da por pieza `equal`, `bring` (nueva o cambiada solo allí), `send` (nueva o cambiada solo aquí), `clash` (cambió en los dos lados, difieren sin historia, o algo se borró) o `waiting` (`kind` que aquí no existe, o falta modelo o ficha). Las fichas se comparan por contenido (sin espacios ni orden de claves), los textos sin mirar CRLF, y los campos propios de su ficha (`manufacturer`, `mpn`, `aliases`, `license`, `author`, `kicad`, `contains`) no cuentan. La última huella de cada archivo queda en `library/sincronizado.json`, ordenado y legible en git; solo avanza lo que ya es igual.
- `bring(ours, theirs, nombres)` revisa en una carpeta temporal con las mismas comprobaciones que `scripts/componente.py` y copia entera o nada; nunca borra. `send(..., autor)` escribe con su formato, conserva sus campos y `simulacion.json`, pone `"Genérico"` y el nombre si no hay fabricante o número de parte, y no manda nada sin `vistas.jpg` ni `NOTAS.md`. Un resultado incompleto o con valores puestos por defecto lo dice con avisos.
- Todo lo de allí es desconocido: se rechazan enlaces simbólicos, nombres que no sean `[a-z0-9-]`, archivos fuera de la lista, `modelo.glb` de más de 900 kB o sin `glTF`, y JSON que no sea un objeto.

```powershell
backend/.venv/Scripts/python scripts/sincronizar.py [--con RUTA] [--traer] [--mandar CARPETA --autor NOMBRE] [--publicar --autor USUARIO] [--json]
```
**Al arrancar** Agent3D lo hace solo si encuentra ese repositorio en el equipo: baja su última versión (`git pull --ff-only`, 8 s como mucho; si la carpeta está en otra rama, tiene cambios o no hay red, usa lo que hay y lo dice), trae lo que cumple y dice en el registro qué queda por mandar o en choque. Se apaga con `AGENT3D_SYNC=0`. Publicar no es automático: `--publicar` abre un pull request con lo nuestro, y lo mismo no se propone dos veces. Lo que se trae es CC-BY-SA-4.0: su autor se apunta en `docs/LICENSES.md`. La lámina `vistas.jpg` no cuenta como diferencia.

Sin opciones solo cuenta el plan y sale con 1 si hay choques. `plan` no toca ninguna pieza; `bring` y `send` nunca borran archivos.
