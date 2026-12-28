# Trabajar varias IA a la vez

**Cuándo:** hay partes que se pueden diseñar por separado. Para una pieza sola, o partes que cambian juntas, trabaja tú sola.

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
| `benches_full` | Ya hay tres bancos. Espera a que una ayudante salga, o pide la prueba a la directora |
| `paused` | La persona o la directora te ha parado. `team(do="wait")`; no insistas |
| `team_unknown` | No has entrado, o el servidor se reinició. `join` con el mismo nombre |

## Comprobar
`team(do="status")` enseña todos los módulos aceptados, y `parts_check_collisions(travel=true)` no encuentra choques. Es un borrador: dilo así.
