# Varias IA trabajando a la vez

Hecho el 26-12-2026 en la rama `varias-ia`, etapas V-1 a V-5. **Probado con IA simuladas, no con modelos reales.** Medidas en `docs/reports/varias-ia.md`; cómo la usa una IA, en `skill/guides/equipo.md`.

## La idea
Se parece a un taller. La IA con la que habla la persona es la **directora**: divide el diseño en módulos, fija dónde encajan y reparte. Cada **ayudante** diseña el suyo. Al terminar lo entrega, Agent3D lo revisa y la directora o la persona lo acepta o lo devuelve. Todo crece en la misma ventana y la persona puede parar a cualquiera.

## Lo que fallaba y cómo quedó

| Antes | Ahora |
|---|---|
| A deshace y se borra la pieza de B | Cada una deshace lo suyo, y solo si nadie construyó encima |
| Un texto viejo de A borra el ancho nuevo de B sin aviso | Se rechaza, se dice quién lo cambió y se conserva |
| B espera 13 s mientras A calcula | 6 ms de media, 326 ms como mucho |
| B puede cerrar el trabajo de todos | Solo la directora y la persona |
| B crea una pieza y cambia la selección de todos | Cada IA tiene la suya |
| Todas firman «IA» | Cada cambio lleva su nombre |

La espera de 13 s también la sufría la persona con una sola IA: ya no.

## Cómo funciona

### Nombre
`team(do="join", name="brazo")`, y después `"as": "brazo"` en cada llamada. Sin nombre todo sigue como antes. El nombre se cree, no se comprueba: ordena el trabajo, no es seguridad. Máximo, tres IA.

### Papeles
`role` en `team.join`: `workshop` monta el entorno y luego la fabricación y los pasos; `parts` añade componentes al catálogo. Ninguno puede cambiar piezas ni circuito (`not_yours`), aunque no haya módulos. Lo normal son dos: quien diseña y el taller, que empieza en cuanto hay `plan.md` y pasa a la fabricación cuando le avisan. Agent3D no lanza las IA: lo hace el programa donde vive la que diseña.

### Guardar sin pisar
- El cálculo largo se hace sobre una copia, fuera del bloqueo. Al guardar se compara con lo que hay: si los dos cambios tocan cosas distintas se juntan, también dentro del mismo `ext`; si no, se calcula otra vez, hasta tres.
- Agent3D apunta qué leyó cada IA con nombre. Si va a cambiar algo que otro tocó después, contesta `changed_meanwhile`.
- Las llamadas de una misma IA van en orden. Las de distintas no se esperan.

### Módulos y dueños
- El plano vive en el proyecto (`ext.team`) y se guarda con él. Los `.a3d` antiguos se abren igual. Queda fuera del historial: ni deshacer ni restaurar una versión lo cambian.
- Un encaje es una caja máxima, un eje, unos agujeros o una medida común.
- El permiso se comprueba al guardar, mirando qué cambió de verdad. Mover una junta propia puede arrastrar piezas ajenas: solo cambia su postura.
- Una pieza nueva entra en el módulo de quien la crea.

| Quién | Puede cambiar |
|---|---|
| Persona | Todo |
| Directora | Todo, y el plano |
| Ayudante | Lo de sus módulos, mientras no estén aceptados |
| IA sin nombre, con equipo trabajando | Solo piezas sin dueño |

### Entregar
`team.deliver` revisa los encajes, los choques con los vecinos (también al mover, hasta 60 piezas), las juntas, las normas del diseño, lo que pidió la persona y las preguntas sin contestar. Si falla, vuelve con el motivo. Es un borrador, nunca una certificación. Cambiar la forma de algo entregado o aceptado lo pone otra vez en marcha; cambiar su nombre o color, no.

### Física en vivo
Hay una sola para todo el proyecto. Mientras corre, una ayudante puede leer, anotar y cambiar nombres y colores, pero no la forma, las juntas ni el sitio (`live_running`): cerraría la prueba de las demás. La directora y la persona sí pueden, y se cierra como siempre.

### Lo que ve la persona
- Un cursor por IA, con su color y su nombre. Se queda junto a lo último que tocó.
- Un destello de ese color en la pieza que acaba de cambiar. No sale en las imágenes que ve la IA.
- Una **isla** pequeña: cerrada, quién trabaja y en qué, con una barra por módulo. Abierta: cada IA, su módulo, su último cambio, las entregas y sus motivos, y botones para deshacer lo suyo, darle una indicación, pausarla o pararlas a todas. Pulsar una IA lleva la vista a su módulo. Sin equipo no aparece.

Los colores están en `docs/design.md`.

## Quién pone las IA
Agent3D no las lanza ni las paga: las coordina. Todas entran por MCP o por `/api/x/agent/call`, y se pueden mezclar.

## Cuándo compensa
- **Sí:** un robot con base, brazo, pinza y electrónica; diseñar mientras otra revisa.
- **No:** una pieza sola, o partes que cambian juntas todo el rato.

Cuesta más. Anthropic midió que sus sistemas de varios agentes gastan [unas 15 veces lo que una conversación normal](https://www.anthropic.com/engineering/multi-agent-research-system), y uno solo, unas 4.

## Límites conocidos
- **No se ha probado con modelos reales.** No se sabe si reparten bien, cuánto gastan ni si el resultado es mejor. Eso decide si el sistema sigue creciendo.
- El cálculo de geometría no va más deprisa con varias IA: el núcleo hace una cuenta cada vez. Se gana mientras las demás piensan.
- Una directora y un ayudante pueden tocar la misma pieza: el aviso de cambio pisado evita la pérdida, pero uno de los dos repite el trabajo.
- Un choque lo ve quien entrega, aunque lo tenga que arreglar la vecina. Se le pide y se entrega otra vez.
- El equipo vive mientras el servidor está encendido. Al reiniciar, el plano sigue y cada IA vuelve a entrar con su nombre.
- Los avisos del servidor salen en español, como el resto.
