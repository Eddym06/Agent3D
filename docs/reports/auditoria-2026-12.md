# Auditoría de Agent3D, diciembre de 2026

Sobre `main` en `e77a23a`, el 26-12-2026, con un servidor propio y una carpeta de usuario vacía. No se cambió código. Lo que ya estaba en `docs/pendiente.md` y en «Límites conocidos» no se repite.

## Estado a 27-12-2026 (rama `auditoria`)
Lo de abajo se escribió antes de arreglar nada y se conserva para saber cómo repetirlo. Cada arreglo lleva una prueba.

| Hallazgo | Estado |
|---|---|
| 1. Voladizos en el simulador | Arreglado. Avisa de lo que cuelga más de 4 mm o de un puente de más de 40; el laminado trae los avisos graves. Probado con OrcaSlicer real |
| 2. Trabajo sin guardar | Arreglado: copia aparte y aviso al volver, para la persona y la IA. Visto en el navegador |
| 3. Catálogo de electrónica | Arreglado: lista entera, y fichas completas con `types` |
| 4. La Demo devolvía a la persona | Arreglado, también en Mover |
| 5. KiCad desde la ventana | Arreglado. Visto en el navegador, soltando una placa con circuito |
| 6. Memoria | Mejorado: las formas viejas se sueltan. De 2,7 a cerca de 1 MB por cambio y con tope, porque el historial guarda 200 pasos |
| 7. `side[0]` y taladro en dos orejas | Arreglado: las caras del mismo eje valen como una |
| 8. Centro de un agujero | Arreglado |
| 9. Ruta de red | Arreglado |
| 10. «Todas se compran» | Arreglado. Visto en el navegador |
| 11 a 16, 18 y 20 | Arreglados |
| 17. Títulos en inglés | Hecho el 28-12-2026, con los demás avisos del servidor |
| 19. Subidas que no se borran | No se hace: podría ser la única copia de la persona |
| 21. Cancelar pierde lo hecho | No compensa: solo pasa en la primera pieza muy grande |
| Trabajo aplicado a otro proyecto | Cerrado: se comprueba al guardar |
| Skills | Hechos los seis cambios. Lista de herramientas, de 179 992 a unas 159 000 letras |

### Encontrado después, y arreglado
- **Una unión de plástico que aguanta salía como «desliza».** Al doblarse las piezas, el apriete seguía en su dirección dibujada y las empujaba de lado: 180 N con 150 aplicados, y sin factor. Ahora 149 N y «cerca de deslizar».
- **Lo que laminaba la IA no se veía en Producir**, y simular después pedía un `id` que ya se sabía.
- **Dos tiempos distintos «según OrcaSlicer»** en la misma pantalla: uno contaba la preparación y el otro no. Ahora lo dice.
- **El editor del programa no se podía recorrer:** un programa largo quedaba cortado.
- Una fuerza sobre una cara que ya se mueve lo que tú dices no cambiaba nada y no se avisaba.
- Compilar suponía que la placa se llama `uno`; si solo hay una con programa, ahora la encuentra.
- Los errores de parámetros mandaban a la IA a una dirección web; ahora dicen los campos que hay.
- La falta de memoria al simular se contaba como «piezas muy finas».
- «Quedan 6 preguntas» cuando faltaban 7; «1 uniones»; «0 piezas» en un trabajo que era un circuito.

### Pantalla frente a datos
Se leyó el texto de cada banco y se comparó con la respuesta del comando, tras cambios hechos por la IA y por la persona.

| Banco | Qué se comparó | Resultado |
|---|---|---|
| Modelo | Árbol, masa, volumen, área, tamaño, material, densidad, ocultar, renombrar y tres deshacer | Igual |
| Mover | Valor de la junta puesto por la IA | Igual |
| Electrónica | Ángulo, pulso, corriente y reloj, en pausa y abriendo la página a mitad | Igual |
| Resistencia | Factor por pieza, apriete, empuje, roce, presión y escala | Igual |
| Producir | Avisos, capas y tiempos del laminado y de la simulación | Dos diferencias, arregladas |
| Revisar | Requisito que falla, riesgos y preguntas | Una diferencia, arreglada |
| Armar, Fabricación y Demo | Pasos, piezas que se fabrican y cambio de proyecto | Igual, sin entrar en cada número |

En inglés, claro y a 900 px no hay textos cortados ni botones fuera. La vista en oscuro se miró en una captura.

**Sin probar:** conjunto de 80 piezas en pantalla, Láser y Fresadora (hay cambios en otra rama), gestos con cámara, pantalla táctil, lector de pantalla, varias IA reales y el instalador en un equipo limpio.

## Resumen
1. La base es sólida: 34 tipos de cambio probados con deshacer y rehacer, archivos rotos, 200 cambios simultáneos de persona e IA y cierres a medias, sin perder ni mezclar datos.
2. Los cálculos que comparé con una cuenta a mano salieron bien: masa, par de sujeción, caída de un brazo, viga en voladizo, láser y ultrasonidos.
3. **Lo más grave:** el simulador de impresión da por limpia una pieza con 28 cm² volando en el aire y sin soportes. Esa impresión fallaría.
4. **Si Agent3D se cierra sin guardar, se pierde todo.** No hay copia automática ni aviso al volver a abrir.
5. **La IA no puede ver el catálogo de electrónica:** le llegan 5 tipos de 76, y ninguno es una placa ni un servo.
6. Si se abre la Demo y se cambia de banco mientras carga, la aplicación devuelve a la persona a la Demo sin pedirlo.
7. Una placa de KiCad no se puede abrir desde la ventana, solo a través de la IA.
8. La memoria crece con cada cambio de medidas y no se devuelve hasta cerrar el proyecto.
9. La skill funciona, pero dice cosas que ya no son verdad (chapa, superficies, resistencias) y no se activa cuando se pide diseñar algo desde cero o montar electrónica.
10. Empezaría por los hallazgos 1, 2 y 3, y por los textos de la skill, que son cambios pequeños.

**Tamaños:** pequeño, menos de medio día; mediano, uno o dos días; grande, más.
**Marcas:** [A1] toca el trabajo del agente 1 (impresión, resistencia, ForgeDown); [A2], el del agente 2 (electrónica, instalador).

## Graves

### 1. El simulador de impresión no ve los voladizos sin apoyo [A1]
- **Qué pasa:** `print.simulate` devuelve `warnings: []` para una T de 160 × 20 × 3 mm sobre un pie de 20 mm: 70 mm al aire por cada lado, 28 cm², sin soportes. `print.slice` tampoco avisa; solo dice `has_supports: false`. La guía manda simular «antes de entregar nada», así que el último paso dice que todo está bien.
- **Repetirlo:** crear `a = add box [20,20,30] mm at [0,0,0]` y `b = add box [160,20,3] mm at [0,0,30] mm` en PLA. `print.check` da un aviso alto de 28,0 cm² en voladizo. Laminar para Bambu Lab A1 a 0,20 mm sin soportes y simular ese laminado: ningún aviso. Lo mismo con una repisa de 40 × 19 mm.
- **Debería:** avisar de las líneas que se depositan sin nada debajo más allá de un puente razonable, y arrastrar al laminado los avisos altos de `print.check`.
- **Dónde:** `backend/agent3d/plugins/print/motion.py:261-307`. `in_air` solo salta si el trozo entero de una capa no toca nada; si una esquina toca la pared, todo cuenta como apoyado. `print/__init__.py:288`.
- **Arreglo:** pequeño para el laminado: si `print.check` da un aviso alto y no hay soportes, devolverlo en `warnings`. Mediano para el simulador: medir por celdas cuánto se aleja cada línea del último punto apoyado.

### 2. Lo no guardado se pierde al cerrarse el servidor
- **Qué pasa:** el proyecto vive solo en memoria. Si se cierra la consola, se reinicia Windows o falla el programa, desaparece. Al volver a arrancar sale un proyecto vacío, sin aviso.
- **Repetirlo:** crear una pieza, no guardar, parar el servidor y arrancarlo. `project.get_state` da 0 piezas y `versions.list` está vacía. En esta auditoría pasó con un proyecto de varios cientos de cambios.
- **Debería:** guardar solo una copia cada pocos minutos y ofrecerla al abrir. Importa más aquí que en un CAD normal, porque la IA trabaja mucho rato sola.
- **Dónde:** `backend/agent3d/core/runtime.py:184` (`close`) y `core/project.py`. `versions.autosave` solo se llama desde `project.save` (`plugins/project.py:72`).
- **Arreglo:** mediano. Copia en `cache/recuperar/` con la misma escritura segura de `Project.save`, unos segundos después del último cambio y fuera del candado; al arrancar, ofrecerla a la persona y a la IA. Se borra al guardar o descartar.

### 3. La IA solo recibe 5 de los 76 tipos del catálogo [A2]
- **Qué pasa:** es el paso 1 de la guía de electrónica. La respuesta pesa demasiado y se recorta: llegan `resistor`, `capacitor`, `inductor`, `potentiometer` y `switch`. No hay forma de pedir uno solo: el comando no admite parámetros. La guía dice «No inventes pines», pero no hay dónde verlos.
- **Repetirlo:** `electronics(do="catalog")` devuelve `shortened: ["types: los primeros 5 de 76", "devices: los primeros 7 de 29"]`. Con `type`, `kind` u `of` da `params_invalid`.
- **Consecuencia:** hubo que adivinar los pines y hacia dónde mira el sensor. Fueron tres montajes hasta que vio algo.
- **Dónde:** `backend/agent3d/plugins/electronics/__init__.py:50` y `plugins/agent/shorten.py`.
- **Arreglo:** pequeño. Sin parámetros, una línea por tipo (`id`, nombre, `kind`); con `types: [...]`, las fichas enteras. Hará falta aún más si se añaden las piezas básicas y los STM32.

## Medios

### 4. La Demo devuelve a la persona aunque se haya ido a otro banco
- **Repetirlo:** abrir la prensa, pulsar «Demo» y enseguida «Producir». A los dos segundos la pantalla vuelve sola a Demo. La primera vez, que calcula las formas de choque, pasa a los 15 o 20 s, en mitad de otra tarea.
- **Debería:** terminar en segundo plano sin mover a nadie, o cancelarse al salir.
- **Dónde:** `backend/agent3d/plugins/scenes/demo.py:583-586` pone `session.mode = "demo"` siempre al acabar. Por el código, `motion/live.py:686` hace lo mismo con «Mover» (no probado).
- **Arreglo:** pequeño. Cambiar de banco al empezar y, al acabar, no tocarlo.

### 5. Una placa de KiCad no se puede abrir desde la ventana
- **Repetirlo:** soltar un `.kicad_pcb` en la ventana: «Ese archivo no se puede abrir. Usa un proyecto .a3d, un STEP…». `POST /api/files` también lo rechaza. La función existe, pero solo la alcanza una IA que sepa la ruta del archivo.
- **Dónde:** `backend/agent3d/api/app.py:33` (`UPLOADS`) y el filtro de archivos de la interfaz.
- **Arreglo:** pequeño. Admitir `.kicad_pcb` y `.kicad_sch`, soltar los dos juntos y llamar a `electronics.import_board`.

### 6. La memoria crece con cada cambio de forma
- **Medida:** una placa pequeña con 24 agujeros, cambiando una medida: de 469 a 790 MB en 120 cambios, unos 2,7 MB cada uno. Tras 210, 975 MB. Abrir un proyecto nuevo la dejó en 812 MB.
- **Dónde:** `backend/agent3d/core/geometry.py:254` (`GeometryStore`). El historial se corta en 200 pasos (`core/project.py:210`), pero las formas y mallas de los pasos borrados no se sueltan nunca.
- **Arreglo:** mediano. Al cortar el historial, soltar las que ya no use nadie: documento, deshacer, rehacer, puntos de control y versiones.

### 7. ForgeDown aconseja algo que no funciona [A1]
- **Qué pasa:** en una horquilla, un mismo taladro cruza las dos orejas. `place pasador on axis soporte.taladro.side` da «son 2 caras y aquí va una. Elige una con su número, como side[0]». Se hace caso y responde «`side[0]` no existe. ¿Querías decir «side»?». `sides[0]` tampoco vale. Solo sirve la segunda opción, `face near`.
- **Repetirlo:** dos cajas separadas, `taladro = cut cylinder` a través de las dos y un `place` o un `fit` sobre `taladro.side`.
- **Debería:** aceptar varias caras cilíndricas del mismo eje como un solo eje, que es lo que se quiere en una bisagra. O, al menos, no recomendar un número que no existe.
- **Dónde:** `backend/agent3d/plugins/forge/engine.py:383` y `:1257`.
- **Arreglo:** pequeño corregir el texto; mediano aceptar caras coaxiales.

### 8. El «centro» de un agujero no es su centro
- **Qué pasa:** `measure.entities` da para un agujero de Ø10 hecho en (20, 0) el centro (25, 0, 2): un punto de la pared, desplazado un radio. Una IA que lo use para colocar un tornillo falla por ese radio. Tampoco se da el punto del eje.
- **Repetirlo:** caja de 100 × 50 × 4 con `hole 10 mm on a.top at [20, 0] mm` y pedir las caras cilíndricas. `measure.take` sí lo hace bien.
- **Dónde:** `backend/agent3d/core/geometry.py:120` y `plugins/measure/__init__.py:155`.
- **Arreglo:** pequeño. En cilindros y conos, `center` sobre el eje, solo en la respuesta de `measure.entities`. El valor guardado sirve para reconocer caras y no conviene cambiarlo.

### 9. Un archivo en una ruta de red congela toda la aplicación
- **Repetirlo:** `project.open` con `\\192.0.2.77\x\y.a3d`. Tarda 20,5 s en decir que la ruta no está permitida, y mientras tanto `project.get_state` tampoco contesta.
- **Dónde:** `backend/agent3d/core/runtime.py:168` (`resolve`): consulta la red antes de comprobar si la carpeta está permitida, con el candado puesto.
- **Arreglo:** pequeño. Rechazar las rutas `\\` que no cuelguen de una carpeta permitida antes de `resolve()`.

### 10. «Todas las piezas se compran», cuando aún no lo sabe
- **Qué pasa:** el banco Fabricación dice eso mientras carga. En la prensa es falso: hay siete que se fabrican. La primera lectura tardó 2,5 s, y si falla el mensaje se queda.
- **Repetirlo:** abrir la prensa con la caché vacía e ir a «Fabricación» mientras se prepara la Demo.
- **Dónde:** `frontend/src/plugins/making/panels.tsx:19`.
- **Arreglo:** pequeño. Distinguir cargando, error y vacío.

## Leves

11. **Errores internos con datos corrientes.** `joints.create` y `joints.update` con `parent: ""` dan `internal: KeyError ''`; `joints.update` con `axis` o `axis2` en `[0,0,0]`, un error interno en inglés. La guía dice de `internal` «reintenta», y aquí no sirve. `motion/joints.py:195` y `:306`. Pequeño.
12. **Exportar con `tolerance_mm: 1e-9`** pasa la validación y falla dentro de OpenCascade, sin decir qué hacer. `exports/model.py:37`: poner un mínimo, por ejemplo 0,001. Pequeño.
13. **Una resistencia de 0 Ω se acepta y congela la simulación.** Sale `fault: «ohms» = 0.0: tiene que ser mayor que 0`, pero con los valores anteriores como si siguieran midiéndose. El límite dice «de 0 a …». [A2] `electronics/devices.py`. Pequeño.
14. **Un `.a3d` con datos dañados de un plugin se abre bien y falla después.** Con `ext.fea.studies: 5`, `ext.checks.items: []`, `ext.scenes.items: 7` o `ext.print.include: 4`, `project.open` responde bien y luego `fea.list_studies`, `checks.list`, `scenes.list` y `print.parts` dan `internal`. Electrónica lo hace bien con `electronics_invalid`. Arreglo: que cada plugin compruebe lo suyo al abrir. Mediano.
15. **El aviso sobre el pico de tensión se contradice.** En un rincón vivo, `convergence.message` dice que el pico «es del modelo, no de la pieza», y el aviso de al lado, que «un radio en esa esquina la baja de verdad». Una esquina viva sí concentra tensión, y por ahí rompe un plástico. [A1] `fea/run.py:615`: separar «borde de una fijación» de «esquina viva». Pequeño.
16. **El banco Resistencia se abre vacío a la vista.** Sin estudios, su único panel sale plegado y esconde el texto que dice por dónde empezar. `frontend/src/plugins/fea/index.ts:25` (`simple: "fold"`): desplegarlo si no hay estudios. Pequeño.
17. **Textos en español con la interfaz en inglés:** los títulos de las órdenes («Crear piezas con ForgeDown», «Pausar, reiniciar o cerrar la física en vivo») salen en los avisos de actividad. `docs/status.md` solo cuenta los avisos redactados. Mediano, junto con los demás del servidor.
18. **`forge.try` responde `ok: true` con reglas incumplidas.** Las pone en `rules_broken`, pero una IA que mire solo `ok` lo da por bueno. [A1] Pequeño.
19. **Las subidas no se borran nunca.** Cada archivo soltado queda en `subidas/`, también los que no se pudieron abrir. Pequeño: quitar al arrancar las que tengan más de un mes y nadie use.
20. **`CONTINUAR.md` ya no es verdad.** Es del 23-12 y pide leerlo primero, pero pone fuera de alcance «exportar geometría, electrónica y circuitos», que ya existen. Actualizarlo o borrarlo. Pequeño.
21. **Al cancelar no se aprovecha lo ya hecho en esa pieza:** el cálculo de formas de choque de una sola pieza tardó más de 15 s, y repetirlo vuelve a empezar. Mediano; solo si molesta.

## Solo sospecho
- **Aplicar un trabajo cancelado a otro proyecto.** `Context.commit` (`core/bus.py`) no comprueba que el proyecto siga siendo el mismo. Lo intenté 20 veces con seis cálculos y no ocurrió, porque casi todos lo miran por su cuenta. Comprobarlo en `commit` lo cerraría para siempre. Pequeño.
- **Que falte memoria al verificar.** `verify.run` se quedó sin memoria una vez, con el equipo casi lleno por varios trabajos a la vez. Lo dijo bien y siguió funcionando.

## Skills

### La skill de uso (`skill/`)
Ocupa 8 kB la portada, 92 kB las 27 guías y 222 kB la referencia de herramientas. La estructura es buena: portada corta y una guía por tarea. Las 52 herramientas y las acciones que nombran las guías existen y no hay enlaces rotos (comprobado con un programa).

**Tres encargos seguidos al pie de la letra**

| Encargo | Resultado | Llamadas útiles y perdidas | Dónde me atasqué |
|---|---|---|---|
| Soporte de balda en PETG con 5 kg | Bien: 8,9 MPa y 2,9 mm; a mano, unos 10 MPa y 2,7 mm | 12 y 1 | En nada importante |
| Brazo con eje que gira, cae y se calcula | Bien: par de 0,00695 N·m, igual que a mano | 12 y 3 | Consejo imposible de `side[0]` (hallazgo 7) |
| Arduino, servo y ultrasonidos con programa | Bien al final: ve 132 mm y el servo va a 90° | 7 y 8 | Catálogo recortado (hallazgo 3), forma de `components` y orientación del sensor |

**Lo que dice y ya no es verdad**
1. `forgedown.md`, «Límites»: «Todavía no hay transiciones entre contornos, chapa ni superficies de estilo. Para eso, un CAD». Las tres existen (`loft`, `sheet` y `bend`, tema `surfaces`), y también esculpir. Una IA que lo lea rechaza trabajos que sí puede hacer.
2. `electronica.md`, paso 1: las resistencias, condensadores, diodos y LED «todavía no se simulan». Sí: 6,27 V sobre 100 Ω dan 62,7 mA, con potencia, temperatura y aviso de sobrecarga.
3. `electronica.md`, entrada: «no calor, picos ni ruido», mientras el paso 6 de la misma guía explica la vista térmica y existe `electronics(do="transient")`.
4. `electronica.md`, paso 1: el catálogo no da «los tipos y sus pines» (hallazgo 3).

**Lo que falta**
- **La activación.** La descripción solo habla de archivos CAD, armar, mover, resistencia, riesgos, guía e impresión. No nombra diseñar desde cero, ForgeDown, Arduino, ESP32, circuitos, KiCad, láser ni fresadora. «Hazme una caja para mi Arduino» no la activaría.
- `electronica.md`: un ejemplo completo de `apply`. `components` y `wires` son diccionarios con nombre, y la guía solo enseña un cable suelto. También hacia dónde mira un sensor sin girar (el HC-SR04, hacia arriba) y un giro de ejemplo.
- `electronica.md`: cuándo usar `transient` y `spice`. Ninguna guía los nombra.
- `limites.md` solo trata medidas, capturas e impresión. Faltan resistencia, movimiento, electrónica y deformación, y la portada lo presenta como el sitio donde se explica «el significado de un resultado».
- `errores.md` explica 118 de los 395 códigos. No hace falta tenerlos todos, porque cada error trae su salida, pero conviene decirlo y añadir los de ForgeDown, que no tienen apartado.

**Lo que sobra**
- `references/herramientas.md` repite lo que ya va en la descripción de cada herramienta. La portada avisa de no leerla entera; bastaría con generar un índice y dejar el detalle a `do="help"`.
- `esfuerzos.md` (13 kB) mezcla seis tareas. Partirla en resistencia, desde el movimiento, vibraciones y pandeo, calor y deformación ahorra dos tercios a quien solo quiere una.
- **La lista de herramientas pesa 179 993 caracteres en cada conversación,** antes de empezar a trabajar. Las mayores son `joints` (9,8 mil), `shape_edit`, `electronics`, `fea_results`, `cnc` y `gestures`. Láser, fresadora, gestos y equipo se usan poco: podrían ofrecerse solo con su nombre y pedir ayuda al usarlos.

### `.claude/skills/agent3d-dev`
Corta (1,6 kB), cierta y se activa bien. Le falta lo que hace fallar el CI o choca con otros: añadir el comando a su grupo en `plugins/agent/toolset.py`, el tope de 180 000 letras, ejecutar `agent3d skill` y `agent3d contracts`, y no editar `docs/status.md` desde una rama. Cinco líneas.

### `.agents/skills/entornos`
Muy completa y al día: archivos y comandos existen. Dos problemas:
- Está en `.agents/`, que Claude Code no lee; solo la encuentra quien pase por `AGENTS.md`. Basta con una ficha corta en `.claude/skills/entornos` que apunte a ella.
- Con 14 kB, mezcla cómo se hace con planes ya cumplidos. El apartado «Añadir cosas al entorno» describe en futuro algo que ya está hecho.

### `modelos/.agents/skills/componentes-electronicos` [A2]
Es la mejor: orden claro, comprobación automática y lista final. Pero:
- Dice que solo hay seis `kind` (`servo`, `motor`, `battery`, `driver`, `lcd`, `board`) y que, si ninguno sirve, «dilo y para». Ya existe `sensor`, con diez componentes hechos, y las piezas sueltas (`device`). Siguiéndola, una IA se negaría a hacer un sensor. Falta también su plantilla.
- Está dentro de `modelos/`: solo se activa trabajando desde esa carpeta.

### `modelos/.agents/skills/modelos-impresoras`
Correcta para lo suyo y con comprobación propia. Le falta decir que `ver.mjs` está en `modelos/` y desde dónde se ejecuta: escribe `node ver.mjs` y la skill hermana usa rutas desde la raíz.

### Cambios que haría, por orden
1. Corregir las cuatro frases falsas de `forgedown.md` y `electronica.md`.
2. Ampliar la descripción de `skill/SKILL.md`: «…o se pida diseñar una pieza o un mecanismo desde cero, una caja o soporte a medida, montar Arduino o ESP32, revisar una placa de KiCad, o preparar láser o fresadora».
3. Añadir `sensor` y `device` a la skill de componentes, con su plantilla.
4. Ejemplo completo de `apply` en `electronica.md`, y catálogo que se pueda consultar por tipo.
5. Partir `esfuerzos.md` y ampliar `limites.md`.
6. Fichas en `.claude/skills` que apunten a `entornos` y a `componentes-electronicos`.

## Qué se probó y salió bien
- **Deshacer y rehacer:** 34 cambios de 14 áreas. Los que se aplicaron vuelven exactamente al estado anterior.
- **Entradas raras:** ceros, negativos, enormes, textos vacíos, acentos, símbolos, ids inexistentes y listas repetidas en casi todos los 280 comandos, con la prensa abierta. Solo salieron los errores internos 11 y 12.
- **Archivos:** STEP, .a3d, STL y 3MF vacíos, cortados o falsos: siempre un mensaje claro. Unidades y STL invertidos o abiertos, bien.
- **Cerrar el proyecto a mitad de un cálculo:** 20 intentos, sin mezclar proyectos.
- **A la vez:** 8 hilos con 200 movimientos de persona e IA: suma exacta.
- **Cuentas:** masa (0,02441 kg), par de sujeción (0,00695 N·m), caída a los 0,05 s (10,7° frente a unos 10,5°), láser (33,6 s), distancia del ultrasonido (132 mm) y área en voladizo (760 mm²).
- **Fresadora:** avisa de rápidos dentro del material, de quitar de más, de falta de avance y entiende pulgadas.
- **Navegador:** todos los bancos en español e inglés y uno en oscuro. Consola sin errores, solo dos avisos del controlador gráfico.
- **Claves en el repositorio:** ninguna, tampoco en el historial, con los patrones habituales.

## Qué no se probó
Placas de KiCad con circuito, ESP32, SolidWorks, gestos, varias IA reales, pantalla táctil, teclado completo y diseños de 80 piezas. `cad`, las instalaciones, `verify` (a medias), `versions.delete` y `view` quedaron fuera de las entradas raras. Las medidas de tiempo se tomaron con el equipo compartido.
