# Trabajar varias IA a la vez

**Cuándo:** el proyecto se va a enseñar en la Demo y a fabricar, o falta un componente en la biblioteca. Para una pieza suelta o un cambio pequeño, trabaja tú sola.

**Tres IA como mucho, y lo normal son dos.** Agent3D no las lanza: las lanza la que habla con la persona, con lo que tenga su programa para abrir otra IA.

| Papel | Qué hace | Qué no hace |
|---|---|---|
| **La que diseña** (`director=true`) | Habla con la persona, escribe `plan.md`, diseña, simula y prueba | No dibuja componentes que faltan ni monta el entorno |
| **Taller** (`role="workshop"`) | Primero el entorno de la Demo; después la fabricación y los pasos de armado | No cambia piezas ni circuito |
| **Componentes** (`role="parts"`) | Solo si falta uno: lo hace entero, con su forma, su ficha con fuentes, su lógica y sus tornillos | No toca el proyecto |

## El orden
1. **Plan listo → lanza al taller.** En cuanto `plan.md` está, y sin esperar al diseño. Dale la dirección de Agent3D, la ruta de `plan.md`, su nombre y el lugar donde se usará el aparato.
2. **¿Falta un componente?** Mira la biblioteca al escribir el plan. Si falta, lanza a la de componentes ya, con el modelo exacto y su hoja de datos. Mientras, diseña con su caja y sus agujeros, que están en la hoja.
3. **La que diseña** dibuja, simula y corrige. El taller monta el entorno y se queda en `team(do="wait")`.
4. **«Ya casi está».** Cuando la forma, los tornillos y el orden ya no vayan a cambiar mucho, avisa: `team(do="ask", to="taller", text="La forma ya casi está. Ve con la fabricación")`. No esperes a que esté perfecto: retocar unos pasos cuesta menos que esperar a hacerlos todos al final.
5. El taller prepara `making` y `steps`, y tú sigues simulando.
6. **Si después cambias algo**, dile qué piezas. Solo rehace los pasos que `steps(do="list")` da como `stale` o `unverified` y la fabricación de esas piezas.
7. Al final, la que diseña mira la Demo, la Fabricación y el armado antes de enseñarlo.

## Si eres el taller
1. `team(do="join", name="taller", role="workshop")`.
2. Lee `plan.md`: dónde se usa, qué tamaño tiene y qué hace. Con eso basta para el lugar, aunque aún no haya piezas.
3. [Escenas](escenas.md): elige el lugar que ya se parezca y retócalo (`scenes`, `demo` y `demo_edit`). Mira el resultado con `agent_look`.
4. `team(do="wait")` las veces que haga falta, hasta que te avisen. Pon en `status` qué estás haciendo.
5. [Fabricación](fabricacion.md) y [armado](armado.md). Comprueba con `steps(do="verify")`.
6. ¿Un tornillo al que no llega la llave, una pieza que no se puede imprimir? No la cambies: `team(do="ask", part=…, text=…)`.

## Si eres la de componentes
1. `team(do="join", name="componentes", role="parts")`.
2. Busca la hoja de datos: medidas, agujeros, patillas y consumo. Lo que no encuentres se marca como supuesto.
3. Para que quede en la biblioteca de todos, sigue `modelos/.agents/skills/componentes-electronicos/SKILL.md`. Si solo sirve a este proyecto, basta con `electronics(do="apply", types=…)`.
4. Enseña una lámina del modelo y espera el visto bueno de la persona.
5. Avisa a la que diseña con el nombre exacto y sal con `team(do="leave")`.

# Repartir también el diseño

Solo si hay partes grandes que se pueden dibujar por separado. Siguen siendo tres IA en total: quien haga un módulo ocupa un sitio.

Pon `"as": "tu nombre"` en **todas** las llamadas, también en `batch`.

## Si eres la directora
0. Escribe `plan.md` como dice [planear](planear.md) **antes** de lanzar a nadie. A cada ayudante dale la dirección de Agent3D, la ruta de `plan.md`, su nombre y su módulo: empieza sin saber nada de lo hablado.
1. `team(do="join", name="directora", director=true)`.
2. Dibuja o decide primero lo que comparten las partes y escríbelo como encajes. **Sin encajes claros, cada una diseña bien algo que luego no une.**
3. `team(do="plan", goal=…, modules=[{name, brief, who}], fits=[{name, kind, between, …}])`. `between` son los módulos que cumplen el encaje. En `brief` pon qué tiene que hacer, medidas, límites, el sitio en el conjunto y qué prueba lo da por bueno.

| Encaje | Para |
|---|---|
| `box`, con `at` y `to` | El hueco máximo de un módulo, en mm del conjunto |
| `axis`, con `at`, `dir` y `d` | Un eje o agujero común |
| `holes`, con `points` y `d` | Tornillos que tienen que coincidir |
| `measure`, con `param` y `value` | Una medida igual en dos diseños |

4. `team(do="wait")` hasta que haya noticias. Contesta las preguntas con `answer`: sin contestar no se puede entregar.
5. Cuando un módulo esté entregado, mira el conjunto con `agent_look` y usa `team(do="review", module=…, accept=true)`, o `accept=false` con `why`.
6. Un cambio de encaje obliga a rehacer trabajo. Avisa antes con `ask`.
7. **Quien va por fuera espera a quien va por dentro.** La carcasa puede empezar con las cajas y ejes del plan, pero se entrega cuando la base ya está aceptada.
8. Al juntarlo, pruébalo tú en marcha, en la física que ve la persona: que cada módulo cumpla no quiere decir que el conjunto funcione.

## Si eres ayudante
0. Lee `plan.md` entero. Si algo no cuadra o falta, pregunta con `ask`; no te lo inventes ni cambies una medida común por tu cuenta.
1. `team(do="join", name="brazo")`. La respuesta trae tu encargo y tus encajes.
2. Di en qué estás con `team(do="status", doing="Dibuja el codo")`: la persona lo ve.
3. Haz tu módulo como **un diseño propio**, no dentro del de otra. Lo que crees entra solo en tu módulo.
4. ¿Necesitas algo ajeno? `team(do="ask", part=…, text=…)` y sigue con otra cosa. No lo rodees.
5. **Prueba en tu banco.** Al encender (`electronics(do="start")` o `motion_live(do="start")`) se abre una copia del proyecto solo tuya, en otro proceso. No esperas a nadie ni paras a nadie, y los cambios de las demás no te la apagan. Lee y maneja con las mismas herramientas. Si cambias el diseño, vuelve a encender: la copia es del momento en que encendiste. `outdated` en una lectura avisa de eso mismo en la física de todos.
6. Mira los choques **una vez al terminar cada parte** y otra antes de entregar, no tras cada cambio.
7. `team(do="deliver", module=…, note=…)`. Si vuelve con problemas, corrige y entrega otra vez. Si el choque es culpa de una vecina, pídeselo y repite después.

Mira `team` en las respuestas: dice si tienes mensajes, si estás en pausa o si alguien cambió algo tuyo.

## Errores comunes
| Código | Qué hacer |
|---|---|
| `changed_meanwhile` | Otro cambió eso después de tu lectura. Lee otra vez y aplica tu cambio sobre lo nuevo; no repitas el texto viejo |
| `not_yours` | Es de otra. Pídeselo con `ask` |
| `reserved` | Solo la directora o la persona |
| `built_on_top` | Alguien usó lo que quieres deshacer. Habladlo |
| `module_accepted` | Ya está cerrado. Pide a la directora que lo devuelva |
| `bench_off` | Tu banco está apagado. Enciende con `electronics(do="start")` o `motion_live(do="start")` |
| `team_full` | Ya sois tres. Que salga la que acabó, o haz tú esa parte |
| `benches_full` | No quedan bancos. Espera a que una ayudante salga, o pide la prueba a la directora |
| `paused` | La persona o la directora te ha parado. `team(do="wait")`; no insistas |
| `team_unknown` | No has entrado, o el servidor se reinició. `join` con el mismo nombre |

## Comprobar
`team(do="status")` enseña todos los módulos aceptados, y `parts_check_collisions(travel=true)` no encuentra choques. Es un borrador: dilo así.
