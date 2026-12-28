# Encargo para Duet: electrónica viva

**Al día el 28-12-2026:** hechas E-0, E-1, E-2 y E-4, y también el ESP32, el STM32, el Mega y las placas de KiCad, que aquí figuraban fuera. Quedan el montaje y la soldadura (E-5) y el cierre (E-6). Lo que diga [pendiente.md](pendiente.md) manda sobre este encargo.

Escrito el 23-12-2026. Tú trabajas en la nube, desde este repositorio. Este documento manda sobre lo que supongas; si algo del código lo contradice, dilo en tu informe.

## Qué hay que conseguir
Que un conjunto de Agent3D funcione con su electrónica: el programa **real** de un Arduino o un ESP32 corre dentro de Agent3D, mueve servos y motores en la física, escribe en una pantalla y lee sensores. Y que se pueda aprender a montarlo: jumpers, baterías, chips y soldadura.

**La IA es quien trabaja; la persona pide, mira y decide.** Diseña primero los comandos para la IA: que con pocos pasos monte el circuito, escriba el programa, lo ejecute y compruebe sola si funciona, leyendo pines, pantalla, serie y avisos. La interfaz enseña lo que hace y deja intervenir. Todo pasa por un comando del bus.

## Lee antes de escribir código
1. `CLAUDE.md`: reglas y comandos.
2. `docs/architecture.md`: cómo se añade un comando, un plugin y un panel.
3. `docs/design.md`: interfaz. Azul = persona, naranja = IA.
4. `docs/ownership.md` y `docs/status.md`.
5. `backend/agent3d/plugins/motion/live.py`: la física en vivo. Mira `Staging`, `launch`, `Drive`, `Live._advance` y `motion.live_drive`.
6. `backend/agent3d/plugins/scenes/demo.py`: la demo en el taller, con sus botones y cifras.
7. `backend/agent3d/plugins/cables/` y `steps/`: cables físicos y pasos de montaje. Reutilízalos.

## Lo que NO te toca
- **La PCB y su JSON.** Un compañero trabaja en KiCad y ese formato. No importes PCB, no leas archivos de KiCad y no inventes ese JSON. Deja solo el hueco descrito en «Hueco para la PCB».
- **Las manos:** movimientos y agarre de herramientas. No edites `hands/` ni `scenes/demo/grasp.ts`; los hará el dueño del proyecto.
- **Fabricación, impresión, CNC, torno y resistencia:** `making`, `print`, `fea`.
- **Placa real por USB:** se hará en el PC del usuario. Deja `Board` preparada para que sea un adaptador más.
- **Fallo conocido de la demo:** un objeto llevado con la mano puede hundirse en otro. Ya está diagnosticado; no lo arregles.

## Tu terreno
| Tuyo | Con cuidado |
|---|---|
| Plugins nuevos `electronics` y `firmware`, en `backend/agent3d/plugins/`, `frontend/src/plugins/` y `backend/tests/` | `motion/live.py`: solo el enganche descrito abajo |
| `examples/electronica-*/` | `scenes/demo.py` y `frontend/src/plugins/scenes/demo/`: solo para mostrar tus componentes, botones y cifras |
| `skill/guides/electronica.md`, `firmware.md`, `soldadura.md` y su enlace en `skill/SKILL.md` | `steps`: solo lo necesario para que un paso incluya conexiones |
| `docs/reports/E-*.md` | `pyproject.toml`, `package.json`, `docs/LICENSES.md` y `AREAS` de `skill_docs.py`: solo para añadir lo tuyo |

Comandos reservados: `electronics.*` y `firmware.*`. No cambies `core/models.py`: tus datos van en `doc.ext["electronics"]`, con sus propios modelos pydantic y un número de versión.

## Los emuladores
No escribas un emulador de procesador. Usa estos y **compruébalos tú mismo** antes de construir encima.

### Arduino Uno, Nano y Mega (AVR)
`avr8js`, licencia MIT: https://github.com/wokwi/avr8js. Solo trae el núcleo y sus periféricos; los componentes conectados los haces tú. El Uno es el objetivo.

**Cambio acordado tras E-0 (23-12-2026): sin Arduino Mega.** avr8js trae sus puertos, pero no sus temporizadores ni sus interrupciones.

### ESP32
`esp-emulator` (`esp-emu`), oficial de Espressif: https://github.com/espressif/esp-emulator. Según su documentación, leída el 23-12-2026 y **sin probar por nosotros**:
- Repositorio con licencia Apache-2.0. Guarda guías y herramientas; el emulador se publica ya compilado. Comprueba que esa licencia cubra también los binarios antes de distribuirlos o descargarlos.
- Cubre ESP32, C3, C5, C6, H2, P4, S3 y S31, con GPIO, LEDC, MCPWM, RMT, I2C, SPI, ADC y UART. Tabla en `docs/guides/FEATURES.md`.
- `--cosim-tcp` conecta aparatos externos: recibe cambios de los pines y responde por I2C y SPI. Es la vía natural para servos y pantallas. Ver `docs/guides/HOST-INTERFACES.md`.
- Hay binarios para Linux y macOS, y una versión para navegador (WASM). **No aparece uno nativo para Windows.**
- Dice aceptar programas de Arduino-ESP32, con la imagen de flash unida. Comprueba cómo se genera.

**Cambio acordado tras E-0 (23-12-2026): el ESP32 se compila a 80 MHz por defecto** (opción `CPUFreq=80` de la placa). 240 MHz queda como opción y, al elegirla, se avisa de que puede ir a cámara lenta.

Velocidad medida, en veces el tiempo real:

| | Uno | ESP32 a 240 MHz | ESP32 a 240 MHz, sin descansar |
|---|---|---|---|
| PC del dueño (Windows 11), medido por él | 4,2 | 0,71 | 0,39 |
| CI de Windows | 1,9 | 0,27 | 0,17 |

A 80 MHz solo hay medida en Linux, unas tres veces más rápido que a 240: 0,75 en la prueba entera y 0,49 sin descansar.

No uses el QEMU de Espressif para esto: su propia tabla marca I2C y la matriz de pines como no emulados.

### Restricción que decide el diseño
**El usuario trabaja en Windows 11** y tú en Linux: lo que solo funcione en Linux no vale. Además, la IA debe poder usarlo sin navegador abierto, así que la verdad vive en el servidor. Camino propuesto: un proceso aparte de Node (ya es requisito de instalación) que ejecute `avr8js` y la versión WASM de `esp-emu`. Si no sirve, compara WSL2 y navegador, y anota lo elegido y el porqué en tu informe.

## Cómo se une todo

```
código ─ compilador ─ programa ─► Board (emulador, proceso aparte)
                                    ▲ │ pines, I2C, SPI, UART, ADC
                                    │ ▼
                              red eléctrica y componentes
                                    ▲ │ posición, par, corriente
                                    │ ▼
                             física en vivo (MuJoCo) ─► visor, demo, IA
```

**`Board`**, una interfaz para todos los emuladores: `load`, `reset`, `run_until(tiempo)`, leer y poner pines, entregar tensión a un ADC, atender I2C y SPI, leer y escribir por serie y `close`. Cada placa es un adaptador.

**Un solo reloj.** El emulador avanza a la par que la física, por tramos de pocos milisegundos, con los cambios de pin fechados con su hora exacta: un servo se mide por el ancho del pulso y no puede perderse entre tramos. Pausar, reiniciar y cambiar la velocidad afectan a los dos. Si el PC no llega al tiempo real, los dos van más despacio y se dice; nunca se desfasan en silencio.

**Enganche en `live.py`.** Añade a `Staging` una lista opcional de acoplamientos que `Live` llama en cada tramo: les da tiempo y estado de las juntas, y recibe órdenes de motor. Que sea pequeño, genérico y sin mencionar electrónica. Sin acoplamientos, el comportamiento debe ser idéntico al de ahora.

## Datos: `doc.ext["electronics"]`

```json
{
  "version": 1,
  "source": "manual",
  "components": {
    "uno": {"type": "arduino_uno", "name": "Arduino Uno", "part": null, "pose": null, "props": {}},
    "servo": {"type": "servo_sg90", "name": "Servo", "part": "p_servo", "props": {}, "drives": {"joint": "j_arm", "scale": 1, "offset": -90}}
  },
  "wires": {"w1": {"from": "uno.D9", "to": "servo.SIG", "color": "orange", "kind": "jumper_mf", "cable": null}},
  "programs": {"uno": {"language": "arduino", "board": "arduino:avr:uno", "files": {"main.ino": "…"}, "firmware": null}}
}
```

- Identificadores estables. Un extremo es siempre `componente.PIN`, con el nombre impreso en la placa.
- `part` une el componente con una pieza del STEP; si es null, se dibuja un modelo propio en `pose`.
- `wire` es la conexión eléctrica; `cable` apunta, si existe, al recorrido físico del plugin `cables`.
- Los tipos salen de un catálogo en datos: pines, tensiones, consumos, dimensiones y **de dónde sale cada cifra**. Si es supuesta, se marca.
- Los binarios compilados van en `results["electronics/…"]`.
- El detalle es tuyo; si cambias algo de este esquema, explícalo.

### Hueco para la PCB
`source` admitirá más adelante `"pcb"`. Lo único que pedimos: que componentes y conexiones se puedan crear por comando **en bloque** (`electronics.apply`), sin suponer que hay protoboard ni jumpers. Así un importador futuro llamará a ese comando. Nada más.

## Entregas
Una rama y un pull request por entrega, en este orden. No empieces una sin cerrar la anterior.

### E-0. Prueba de viabilidad (pequeña)
Un programa mínimo, sin interfaz: un Uno mueve un pin y se mide el ancho de pulso; lo mismo con un ESP32 y un I2C. Responde con pruebas: ¿corre igual en Windows?, ¿a qué velocidad respecto al tiempo real?, ¿se puede ir por tramos? Añade un trabajo de CI en `windows-latest`. Si el ESP32 no sale, dilo y sigue con Arduino.

### E-1. Un caso completo de principio a fin
**Aprobada e integrada el 23-12-2026.** Al revisarla: `load` comprueba ahora también lo que viene de un archivo (`electronics_invalid`), y la barra superior hace sitio a los nueve bancos. Puedes empezar la E-2 desde `main`.

Un Arduino Uno, un servo SG90 y una LCD 1602 por I2C, en `examples/electronica-servo/`. Botón Compilar, monitor serie, consola de errores con la línea señalada. El servo mueve una junta real y la LCD muestra el texto en 3D. Todo también por comandos de la IA.

### E-2. Más componentes
**Lee antes `docs/componentes.md`:** cada componente es una carpeta con su ficha, su lógica, su física, su dibujo y su modelo, y el motor solo presta servicios. Empieza por esa estructura y por el ultrasonidos, enséñalo funcionando de principio a fin, y sigue con los demás. Los modelos 3D salen de la skill `modelos/.agents/skills/componentes-electronicos`. Uno por tipo.

LED, botón, potenciómetro, motor DC con driver, paso a paso con driver, relé, zumbador, OLED SSD1306, ultrasonidos, temperatura y final de carrera. Los sensores leen la escena: el ultrasonidos mide la distancia real a la pieza, el final de carrera se activa al tocarlo. Catálogo ampliable sin tocar código común.

### E-3. ESP32
**Hecho el 26-12-2026, sin Wi-Fi: `docs/esp32.md`.** Lo de abajo es el encargo original.

Antes de nada: medir el ESP32 a 80 MHz en Windows, y pedir permiso diciendo la cifra antes de descargar los 2,4 GB de su soporte en `arduino-cli`.

El mismo caso de E-1 y dos más, en ESP32 y S3. Wi-Fi solo si sale sin abrir la red del usuario; por defecto, cerrado.

### E-4. Energía, avisos y fallos
Baterías y reguladores con cálculo de corriente continua: caída de tensión, consumo y autonomía estimada. Avisos: corto, polaridad, tensión equivocada (5 V en un pin de 3,3 V), LED sin resistencia, masa sin unir, servo alimentado desde un pin y consumo por encima de lo que da la fuente. **Modo fallo:** soltar un cable, atascar un servo o bajar la batería, y ver qué hace el programa. No es SPICE: dilo en la interfaz y en la guía.

### E-5. Montaje y soldadura
- Cada conexión es un paso en Armar, con sus dos extremos resaltados. Protoboard con sus filas unidas de verdad.
- Montar baterías, módulos y chips con su orientación: muesca, pin 1 y polaridad.
- **Soldadura THT** sobre una placa perforada propia: insertar, calentar, aportar estaño, retirar y cortar. Se aprende el orden y se ven los defectos: soldadura fría, poco estaño, exceso, puente y polaridad invertida. Un puente o una unión fría cambian de verdad la conexión eléctrica.
- Es una guía ilustrada, no un cálculo térmico. Sin manos: usa el cautín y el estaño solos, y deja puntos de agarre con nombre para que se añadan después.

### E-6. Cierre
Guías de la skill, prueba de la IA sin contexto con 5 encargos reales, rendimiento medido y documentación.

## Reglas de seguridad
- El programa del usuario **solo corre en el emulador**, en un proceso aparte, con límite de tiempo y memoria y sin acceso a sus archivos ni a la red.
- Abrir un `.a3d` nunca compila ni arranca nada. Hace falta una orden clara de la persona o de la IA.
- Compilar es ejecutar un programa externo: `arduino-cli` o PlatformIO se detectan antes de ofrecer descargarlos, con permiso, versión fijada y suma comprobada. No se importan ni se incluyen.
- Nunca se graba una placa real.
- Nada de tensión de red. Las baterías de litio llevan su aviso. Nunca se declara un montaje seguro.
- Licencias en `docs/LICENSES.md` antes de añadir una dependencia. Nada de código, modelos ni marca de Wokwi, Proteus o 3D Builds, salvo las bibliotecas MIT citadas. Los modelos 3D, propios o CC0.

## Pruebas que deben existir
| Caso | Se espera |
|---|---|
| Pulso de 1500 µs cada 20 ms | Servo en su centro, error menor de 1° |
| LCD con «Hola» en la línea 1 | La memoria de la pantalla contiene «Hola» |
| Servo bloqueado por una pieza | Se queda corto, sube la corriente y llega a su tope |
| Cable de señal suelto en marcha | El servo deja de recibir órdenes; el programa sigue |
| LED sin resistencia | Aviso, con la corriente estimada |
| Dos masas sin unir | Aviso; la señal no llega |
| Pausa de 10 s | Ni la física ni `millis()` avanzan |
| Bucle infinito y programa que no compila | La interfaz responde y se puede parar; error con archivo y línea |
| Proyecto sin electrónica | Todo igual que antes |

## Cómo trabajar
- Rama `duet/e0`, `duet/e1`…, desde `main` al día. Pull request a `main`; **no lo fusiones**: lo revisa el orquestador. Nunca `push --force`.
- Commits pequeños en español que digan qué cambia, sin líneas de atribución. Sube a menudo: si se acaban los créditos, otro debe poder seguir.
- Antes de cada pull request: `ruff check agent3d tests`, `pytest`, `agent3d contracts --check`, `agent3d skill --check`, `pnpm test`, `pnpm typecheck` y `pnpm build`.
- Prueba en Chromium con DevTools, **no Playwright**, en claro y oscuro, con la consola limpia. Puertos: API 8130, web 5183 y `AGENT3D_HOME` propio.
- Compara con `docs/img` y con el resto de bancos: que parezca la misma aplicación. Sin emojis ni degradados.
- Cada entrega acaba con `docs/reports/E-n.md`, de una página: hecho, evidencia, fallos conocidos, lo que no pudiste probar y siguiente paso.
- Nada está hecho sin evidencia. Si algo no sale, dilo en lugar de disimularlo con una animación: lo ilustrado se marca como ilustrado.
- Pregunta solo ante algo de pago, destructivo o que cambie este encargo.
