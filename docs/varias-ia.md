# Varias IA trabajando a la vez

Propuesta del 25-12-2026. **No hay nada programado.** Desarrolla las tres líneas que había en `docs/pendiente.md`: un orquestador reparte, cada IA modifica solo su módulo y los cambios se unen con un control.

## La idea
Se parece a un taller. La IA con la que habla la persona es la **directora**: divide el diseño en módulos, fija dónde encajan y reparte. Cada **ayudante** diseña el suyo. Al terminar lo entrega, Agent3D lo comprueba y la directora lo acepta o lo devuelve. La persona lo ve crecer en la misma ventana y puede parar a cualquiera.

## Qué pasa hoy
Dos IA ya se pueden conectar al mismo proyecto. Lo he probado con el código actual, y se estorban:

| Prueba | Resultado |
|---|---|
| A deshace su último cambio | Se borra la pieza **de B** |
| B pone el ancho a 77 mm; A manda después su texto, leído antes | El cambio de B desaparece **sin aviso** |
| B cambia un nombre mientras A calcula un conjunto grande | B espera **13 s**. Leer sí puede |
| B abre un proyecto nuevo descartando lo no guardado | Se cierra el trabajo de todos |
| B crea una pieza | Cambia la selección para todos |
| Saber quién hizo algo | Imposible: todas firman «IA» |

La espera de 13 s también la sufre hoy la persona con una sola IA.

## Cómo funcionaría
### 1. Cada IA tiene nombre
Entra con `team.join` y recibe un nombre corto, que añade a sus llamadas (`as: "brazo"`). No basta con distinguir conexiones: varios ayudantes de un mismo programa pueden compartir una. Sin nombre, todo funciona como ahora.

### 2. El reparto es un plano, no un mensaje
La directora escribe en el proyecto:
- **Módulos:** nombre, encargo, quién lo hace y qué piezas son suyas.
- **Encajes:** lo que comparten dos módulos. Un hueco máximo, un eje, unos tornillos, una medida común.

Los encajes se fijan **antes** de empezar y solo los cambia la directora. Es lo más importante del sistema: si no están claros, cada uno diseña bien algo que luego no une.

### 3. Una pieza, un dueño
Cada ayudante solo cambia lo de su módulo; lo demás lo ve, pero no lo toca. Si necesita un cambio ajeno, lo pide y le llega al dueño. La persona puede tocarlo todo siempre.

Lo comprueba el bus, comparando qué cambió de verdad, así que vale para todos los comandos sin tocarlos uno a uno.

### 4. Nadie pisa a nadie
- El cálculo largo se hace sobre una copia y solo se bloquea un instante al guardar.
- Si lo que ibas a cambiar cambió mientras tanto, se rechaza y se dice qué cambió. Nunca se pierde en silencio.
- Deshacer, para una IA, es deshacer **lo suyo**, y solo si nadie ha construido encima.
- Abrir, cerrar, restaurar versiones y encender la física quedan para la directora y la persona.
- Cada IA tiene su propia selección.

### 5. Entregar tiene un control
`team.deliver` comprueba solo: los encajes, los choques con los vecinos, las juntas y los avisos pendientes. Si falla, vuelve al ayudante con el motivo. Si pasa, la directora mira el conjunto y acepta. El resultado sigue siendo un borrador, no una certificación.

### 6. Lo que ve la persona
Un panel «Equipo»: quién hay, su módulo, si diseña, espera o entregó, y su último cambio. Cada cursor lleva su nombre; el naranja sigue siendo «IA». Al tocar un módulo se resalta en el modelo. Botones para pausar a uno, darle una indicación o pararlos a todos.

## Reservar piezas o trabajar en copias
| | Reservar, sobre el mismo modelo | Una copia por IA y unir al final |
|---|---|---|
| Lo que ve la persona | Todo creciendo a la vez | Nada junto hasta el final |
| Descubrir que algo no encaja | Enseguida | Tarde |
| Dos cambios sobre lo mismo | No puede pasar | Hay que resolverlo, y en 3D es difícil |
| Probar dos ideas distintas | No sirve | Sirve |

**Propongo reservar.** Onshape permite editar a la vez, pero [aconseja no hacerlo dos personas sobre el mismo estudio de piezas](https://www.onshape.com/en/resource-center/tech-tips/tech-tip-why-onshapes-live-collaboration-is-nothing-to-fear). Para comparar ideas ya están las versiones.

## Quién pone las IA
Agent3D **no las lanza ni las paga**: las coordina. Hoy todas entran por MCP, así que sirven Claude, agy, DeepSeek o cualquier otra, mezcladas. La directora puede crear ayudantes si su programa lo permite, o la persona abre otra y le dice qué módulo coger. Lanzarlas desde Agent3D obligaría a guardar claves y controlar gasto: lo dejaría para más adelante.

## Cuándo compensa
- **Sí:** un robot con base, brazo, pinza y electrónica; una casa por habitaciones; diseñar mientras otra revisa resistencia o escribe el programa.
- **No:** una pieza sola, o partes que cambian juntas todo el rato. Una sola IA va mejor.

Cuesta más. Anthropic midió que sus sistemas de varios agentes gastan [unas 15 veces lo que una conversación normal](https://www.anthropic.com/engineering/multi-agent-research-system), y uno solo, unas 4. Empezaría con un máximo de cuatro.

## Pasos
| Paso | Qué se consigue |
|---|---|
| **V-1. Compartir sin pisarse** | Nombre de cada IA, aviso de cambio pisado, deshacer lo propio, cálculo sin bloquear a los demás. Sirve ya, también con una sola IA |
| **V-2. Módulos y encajes** | El plano, los dueños y el buzón de peticiones |
| **V-3. Entrega con control** | Comprobación automática y aceptar o devolver |
| **V-4. Panel Equipo** | Verlo, pausar y dar indicaciones |
| **V-5. Prueba de verdad** | El mismo diseño con una IA y con tres: tiempo, gasto, fallos y calidad |

V-5 decide si sigue creciendo. Si tres no ganan a una, el sistema se queda en lo hecho y no se le añade más.

## Riesgos
- **La lista de herramientas de la IA está casi llena:** 175 839 letras de 180 000. El nombre en cada llamada y una sola herramienta `team` tienen que caber; si no, habrá que recortar textos.
- **Sacar el cálculo del bloqueo** toca el corazón de Agent3D. Es la parte más delicada: va primero, con sus pruebas y sola.
- **Un conjunto escrito en un solo texto se rehace entero.** Cada módulo tiene que ser su propio diseño, y falta comprobar cómo se comparten medidas entre dos diseños.
- **La física en vivo es una sola** para todo el proyecto. Mientras corre, los demás no deberían cambiar piezas.
