# Sistema de diseño

Lo cambia solo el orquestador. Los tokens viven en `frontend/src/ui/tokens.css`; este documento explica el porqué.

## Mundo físico

- **Referente:** una mesa de metrología. Granito mate, instrumentos calibrados, luz cenital suave.
- **Materia:** superficies mate y planas. La profundidad sale de la diferencia de luminancia y de bordes finos. Solo flota lo que de verdad flota (menús, diálogos, barra de vista).
- **Temperamento:** serena, precisa y densa sin apretar. La pieza 3D es lo más saturado de la pantalla.

## Color con significado

| Token | Claro | Oscuro | Uso |
|---|---|---|---|
| `--bg` | `#e4e7e9` | `#121517` | Marco de la aplicación |
| `--surface` | `#f6f7f8` | `#1a1e21` | Paneles |
| `--surface-2` | `#eaedef` | `#242a2e` | Campos, controles, fila activa |
| `--border` | `#d3d8db` | `#2f363b` | Separadores |
| `--text` / `--text-muted` | `#14181b` / `#535d65` | `#e7ebed` / `#9da8b0` | AA sobre las tres superficies |
| `--accent` | `#17579c` | `#84b8f3` | **Tú.** Azul de trazado, el tinte con que se marca una pieza antes de medirla. Selección, acción principal, foco |
| `--agent` | `#b8400b` | `#ff9159` | **La IA.** Minio, la imprimación naranja. Cursor, anotaciones y actividad del agente. Nada más usa este color |
| `--ai-1` a `--ai-4` | `#7c47d9` `#0b7643` `#770a4d` `#3d4900` | `#b57bfb` `#4fe0c8` `#f2609f` `#cfe85a` | **Las ayudantes**, cuando hay equipo. La directora sigue en naranja |
| `--ok` / `--warn` / `--danger` | verde / ámbar / rojo | | Estados reales, siempre con texto o icono |

Azul = persona, naranja = agente. Esa pareja es la firma del producto: quien mire la pantalla sabe quién hizo qué.

**Varias IA a la vez:** cada una tiene un color, el mismo en su cursor, en el destello de lo que cambia, en su fila y en su barra de la isla. El azul sigue siendo solo de la persona. Los cuatro se distinguen entre sí, del azul y del naranja también con daltonismo, aunque en claro algunos se acercan: **el nombre acompaña siempre al color**. No se usan para nada más.
Ejes: X `#c8413b`, Y `#4d8f3a`, Z `#2f6fbf`. Mapas de resultados: secuencial perceptual (`viridis` o similar), nunca arcoíris, siempre con leyenda y unidades.

## Tipografía

- **Archivo Variable** para toda la interfaz. Títulos con `font-stretch: 112%` y peso 600: recuerda a la placa grabada de un instrumento.
- **Spline Sans Mono** para cifras, medidas, atajos e identificadores.
- Escala: 11 (metadatos), 12 (secundario), 13 (base), 15 (título de panel), 20 (diálogo), 30 (bienvenida). Tres pesos: 400, 500, 600.
- Cifras siempre con `tabular-nums` y la unidad en `--text-muted`.

## Espacio y forma

- Rejilla de 4 px. Controles de 28 px; la acción principal, 32 px. En puntero táctil, mínimo 44 px.
- Radios 4 / 7 / 11. Interior = exterior − relleno.
- Los grupos se separan con espacio, no con cajas. Prohibida una caja dentro de otra caja.
- Sombras: solo `--shadow-float`, para lo que flota.

## Iconos

Phosphor, peso `regular`, 16 px (18 en la barra de vista). `fill` solo para un estado activado. Sin emojis. Un botón con solo icono usa `IconButton`, que obliga a tener etiqueta.

## Movimiento

Una sola física: llega rápido, frena suave, sin rebote.

| Token | Valor | Para |
|---|---|---|
| `--dur-tap` | 110 ms | Pulsar, hover |
| `--dur-panel` | 220 ms | Paneles, menús, diálogos |
| `--dur-exit` | 150 ms | Salidas |
| `--ease-out` | `cubic-bezier(.16,1,.3,1)` | Entradas |
| `--ease-in` | `cubic-bezier(.4,0,1,1)` | Salidas |
| Cámara | 650 ms, `easeInOutCubic` | Encuadrar, cambiar de vista |
| Explosión | 900 ms, escalonada por nivel | De dentro hacia fuera |
| Sólido → color | 700 ms | Barrido de abajo arriba, una sola vez al abrir |
| Destello de un cambio | 1,5 s | Se apaga solo. Con movimiento reducido, un tono fijo |
| Cursor del agente | 450–700 ms según distancia | Llega **antes** de que se ejecute la acción |

- En la interfaz se animan solo `transform` y `opacity`. En la escena, `AnimationMixer` o el bucle de `SceneApi.onFrame`.
- Si no comunica origen, cambio, progreso o vida, se quita.
- `prefers-reduced-motion`: fundidos de 100 ms o cambio directo. En la escena, `motionScale()` de `core/motion.ts` devuelve 0. Las simulaciones y animaciones que el usuario pide explícitamente sí se reproducen.

## Estructura

Hay una vista **sencilla**, la de entrada, y una **avanzada** (`Ctrl K` → «Cambiar a la vista avanzada»).

**Sencilla** (decisión 38): barra superior, fila de pestañas y la pieza a todo el ancho. Pestañas: **Modelo, Demo, Fabricación, Armar, Producir**; Electrónica, Resistencia y Revisar salen solo cuando el proyecto tiene circuito, estudio o informe, y Mover y las que faltan esperan en «+». Lo propio de la pestaña flota en una tarjeta a la derecha («Detalles»); la lista de piezas, a la izquierda y solo en Modelo («Piezas»). Las propiedades aparecen al seleccionar. Por debajo de 860 px la tarjeta es una hoja bajo la vista, que nunca la tapa. Antes de añadir algo a una tarjeta: ¿se puede pedir a la IA? Para pedir está «Cambiar», en la barra de la vista: se toca o se rodea algo, se escribe y queda como pedido (`annotations.requests`) hasta que la IA lo cierra contestando. En «+», además de las pestañas que faltan, salen las sugerencias que la IA escribió para ese diseño (`annotations.suggest`) y «Otra cosa…». En Resistencia manda el veredicto y las cifras van en «Detalles»; las versiones se abren desde la barra superior y se guardan con su motivo; una pieza con junta seleccionada ofrece «Mover esta pieza». «Retocar» sale solo si hay retoques: enseña la lista, el antes y ahora y el STEP, sin herramientas para cambiar la pieza.

**Diseño** (Modelo, decisión 42): sale solo si la pieza elegida se diseñó en ForgeDown. La persona mueve medidas que ya existen; añadir o rediseñar se le pide a la IA. Mientras arrastra, la pieza cambia en la escena sin guardar nada; al soltar es un solo paso que se deshace. Una medida que no cabe se dice y se queda en la última que sí. El texto solo se ve en la vista avanzada. Una **pieza larga** elegida enseña su recorrido sobre el visor: línea azul, puntos redondos que se arrastran, cuadrados donde está enganchada a otra pieza y un «+» entre cada dos. El panel lleva su perfil, sus medidas y el largo real.

**Isla del equipo:** sale solo con varias IA, arriba a la izquierda (al centro en la avanzada y en estrecho). Cerrada ocupa una línea: quién trabaja, en qué y una barra por módulo. No se abre sola ni tapa la pieza.

**Logo** (`ui/brand/mark.ts`): siete cubos, tres tonos de azul y la barra naranja; igual en claro y en oscuro, y sin marco. De ahí salen `public/icon.svg`, la portada de `index.html` y el icono del instalador: una prueba comprueba que coinciden.

**Entrada** (`shell/arrival.ts` decide, `shell/Entry.tsx` dibuja): el logo, 1,5 s, y el nombre con un barrido. Con una IA conectada y el proyecto vacío, los cubos se reparten por un plano pequeño y se arman en bucle hasta que llega su primera orden que cambia el diseño; entonces el plano crece hasta ser el del editor. La IA pone el texto con `view(do="say")`. A los 12 s se ofrece entrar; a los 10 min sin noticias de la IA vuelve la bienvenida. Sin IA, o con piezas, solo el logo.

**Glifo de carga** (`Loading`, en `ui/brand`): solo para esperas de verdad y con texto (demo, máquina, abrir un proyecto). Sale a las tres décimas y nunca por debajo de 24 px. Los botones siguen con su propio indicador.

**Isla de descargas** (`shell/Island.tsx`): arriba en el centro, sin velo: se puede seguir trabajando. Pasa por permiso, descarga, instalación y «Listo». «Continuar» la deja en una pastilla abajo a la izquierda con el paquete en curso y su velocidad; un fallo la vuelve a abrir, porque hay que decidir. Un banco solo llama a `ask({ command, title, note, items, done })` de `core/downloads.ts`.

**Avanzada:** Barra superior (proyecto · bancos de trabajo · acciones), panel izquierdo (piezas), visor, panel derecho (contexto) y franja inferior (tiempo). Los bancos son tareas: **Ensamblar, Mover, Fabricación, Armar, Resistencia, Revisar, Producir** y **Demo**, que enseña el conjunto funcionando a pantalla completa y aparta los paneles sin cambiar los que la persona tenía abiertos. Revisar reúne lo que se comprueba antes de fabricar: verificación geométrica y riesgos. Las escenas de uso van en Mover, los ajustes en Producir, la guía de construcción en Armar y el cableado en Ensamblar. Los paneles secundarios empiezan plegados (`folded`). Cambiar de banco cambia los paneles, nunca la cámara ni la selección.

## Voz

Español directo, de tú, frases cortas y verbos concretos: «Suelta aquí un STEP», no «Potencia tu flujo». Los errores dicen qué pasó y qué hacer. Los resultados aproximados llevan siempre la palabra **Borrador**. Sin jerga interna (`job`, `payload`, ids) salvo en modo detalle.

## Antes de dar por buena una pantalla

Captura en claro y oscuro a 1440×900 y 1100×700; vacío, cargando, error y éxito; teclado completo; reducir movimiento; consola limpia. Pregunta final: ¿qué puedo quitar?
