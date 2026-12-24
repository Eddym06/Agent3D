# Prueba: un pedal de batería de SolidWorks, de principio a fin

24-12-2026. Ejemplo `drum_pedal` de SolidWorks 2026 (29 piezas). `import_file(do="solidworks")` lo convirtió con SolidWorks oculto y en solo lectura; después trabajó `deepseek/deepseek-v4.1-flash-1214` por OpenRouter, solo y sin saber qué defectos traía. El modelo es de Dassault: no se guarda en el repositorio.

**Conversión:** 39 s, 29 de 29 piezas en su sitio, 31 juntas. La masa no se puede comparar (0,149 kg contra 0,496) porque 26 piezas vienen sin material.

**Agente:** 80 turnos (justo el tope), 17 minutos, 0,113 $. Siete encargos hechos; el de suavizar bordes, a medias.

## Lo comprobado aparte
| Dato | DeepSeek | Medido aparte |
|---|---|---|
| Giro de la maza con la tabla a 10° | 78,9° | 78,90° |
| Giro con la tabla a 12,2° | 114,9° | 114,87° |
| El tope toca la tabla | a 11,3°; 0,48 mm a 12,2° | libre a 11,3°; 0,48 mm a 12,2° |
| Cadena contra tuerca a −1,5° | 1,24 mm | 1,24 mm |
| Base con los agujeros | 178 716 mm³ | 178 716,4 mm³ |
| Masa total | 1,125 kg | 1,1254 kg |

En pantalla: los cuatro tornillos se alcanzan desde arriba con el pedal montado y el grabado cabe en su cara. El cálculo de resistencia no se repitió aparte.

## Lo que no hizo bien
- Dijo que las aristas largas del soporte estaban achaflanadas y no se podían redondear: ya venían redondeadas. El error de la herramienta no lo decía.
- Culpó a la simulación de abrir el lazo por dar 130° en vez de 115°. A 12,2° el mecanismo está casi en punto muerto (su límite es 12,4°) y una holgura mínima cambia muchos grados; la simulación no avisó de lazos abiertos.
- No comprobó los pasos de la guía. Lo dijo.

## Lo que cambió en Agent3D
| Fallo | Arreglo |
|---|---|
| Al recorrer un mecanismo de barras se probaban saltos de 22,5°; si no llegaba al primero, no miraba nada | Busca hasta dónde llega y reparte las posiciones ahí. Encuentra solo el choque de la cadena a −0,98° |
| Recorrer las 21 juntas tardaba 210 s | 39 s, con los mismos valores en los choques que ya encontraba |
| `joint_unreachable` daba el alcance a saltos de hasta 4° | Lo acota mucho más |
| En la simulación, la fuerza se aplicaba en el origen de la pieza, no en su centro | Va al centro de masas, o al `point` que se dé |
| `verify` devolvía 99 000 caracteres y no se podía leer | A la IA le llegan juntos los hallazgos iguales: 34 000 |
| `verify` con `min_clearance` 20 daba un error interno | El máximo real es 10 y así se dice |
| Redondear una arista ya suave decía «no cabe» | `already_smooth`; y si otras no lo admiten, dice cuáles |
| Los tornillos llegaban girando libres y llenaban la lista de juntas (arreglado después) | Se fijan los que no mueven nada: de 22 juntas móviles a 7, con el mismo movimiento |
| La guía de recetas citaba `joints(do="add")`, que no existe | `joints(do="create")` |

## Pendiente
- `guide(do="get")` devuelve demasiado y `measure(do="entities")` no da el ancho y alto de una cara.
- Poner material cambia el color que traía la pieza.

Los arreglos se probaron con pruebas automáticas y con este pedal; no se repitió la vuelta con DeepSeek.

## Encargo
```
El proyecto ya está abierto: lo acaban de traer de SolidWorks y nadie lo ha revisado. Haz estos encargos, en orden, y comprueba cada resultado con medidas y mirándolo:
1. "¿Qué es esto y qué le falta o tiene mal?"
2. "Ponle materiales razonables a lo que no tenga."
3. "Cuando lo piso, ¿se mueve como debe? Dime cuánto gira la maza y si algo choca."
4. "¿Aguanta la tabla si la piso fuerte, unos 400 N?"
5. "Quiero atornillarlo a una tarima: hazle a la base cuatro agujeros para tornillo M5 avellanado, donde no estorben."
6. "Grábale «PEDAL 1» al soporte vertical, donde se lea, y suaviza sus bordes vivos si se puede."
7. "Créame un tope de goma que vaya sobre la base, debajo de la tabla, para que no golpee al pisar a fondo."
8. "Déjame una guía corta de cómo se arma." Y guarda una versión con su motivo.
No instales ni descargues nada. No abras otro proyecto ni guardes el archivo encima. No inventes resultados: si algo falla o no se puede, dilo.
Cuando acabes, responde a la persona con lo que sacaste de cada encargo, con cifras, y aparte qué te confundió de las herramientas.
```

## Respuesta del modelo, tal cual
He terminado los ocho encargos. Resumen con cifras y, aparte, lo que me confundió de las herramientas.

---

### 1 · Qué es y qué le falta o tiene mal

Es un **pedal de bombo** (bass drum pedal) de 29 piezas: base de 283,9 × 95,25 mm, soporte vertical de 164 mm, eje principal Ø11,43, brazo con varilla y maza, tabla de 245,7 mm, una pieza de cadena y un sistema de muelle. Ocupa 287,6 × 113,0 × 289,9 mm. Traía 31 juntas y **0 pasos de montaje**.

Lo que está mal o falta:

- **Material**: solo 3 piezas lo tenían (`shaft` y `beater_shaft` AISI 1020, `beater_mount` Alloy Steel). Las otras 26 no → masa total **0,149 kg**, sin masa no hay física ni resistencia.
- **Interferencias** (`verify`, 8 piezas estructurales): 4. Las dos graves: `beater_shaft` se mete **0,753 mm** en `pan cross head (3)` y en `(4)` (1,56 mm³ cada uno) — los tornillos que fijan la maza están justo encima de la varilla. Las otras dos son las tuercas hexagonales (9) y (10) mordiendo 0,165 mm por lado en la varilla Ø6,858: eso es rosca, es normal.
- **Holgura cero** en lo que tiene que girar: el eje Ø11,43 en el agujero Ø11,43 del soporte (0,000 mm), `bolt2` Ø3,81 en los agujeros Ø3,81 de base y tabla, el tornillo (32) Ø1,52 en su agujero Ø1,52.
- **Pared más fina**: 0,719 mm en la tabla (la base 1,896, el brazo de la maza 1,154). Ninguna por debajo de 0,5 mm.
- **Juntas**: 31, sin **ningún límite**. Y el importador convirtió en `revolute` cada tornillo, tuerca y cojinete (p. ej. `rocker_support – pan cross head base (26)` girando sobre Z). Eso es ruido: un tornillo apretado debería ser rígido.
- **No hay muelle elástico ni motor**: `spring` es una pieza rígida. El pedal no tiene retorno.
- **Riesgos** (`safety`, con contexto «lo pisa un baterista, 400 N»): 2 medios por atrapamiento de dedo (entre tabla y maza el hueco pasa de 207 a 0 mm; entre brazo y cadena de 222 a 20 mm), 1 medio por falta de cálculo de resistencia, 1 bajo por filos agudos en `spring_system_cylinder` y `beater_head`. No se pudo recorrer el movimiento entero de 4 juntas.

### 2 · Materiales

Asigné a las 26 piezas sin material — **es suposición mía, no venía en el CAD**:

| Material | Piezas | Masa |
|---|---|---|
| Aluminio 6061-T6 | base, soporte vertical, tabla | 0,487 + 0,135 + 0,262 kg |
| Acero S235 | tornillería, cadena, cilindro y pistón del muelle, abrazaderas | ~0,10 kg |
| Acero 42CrMo4 | resorte, 2 cojinetes | 0,013 kg |
| Caucho NBR 70 | maza (`beater_head`) | 11,3 g |

**Total: 0,149 → 1,127 kg** (1,125 kg con el tope de goma). Es un peso realista para un pedal (0,9–1,5 kg).

### 3 · ¿Se mueve como debe?

Cadena cinemática: la tabla gira en el talón (x=244,1), tira de la pieza de cadena y esta hace girar el brazo de la maza sobre el eje principal (x=25,4, z=160,77).

- **Relación**: 10° de pedal → **78,9° de maza**. A 12,2° → **114,9°**.
- **Recorrido del mecanismo** (lazo cerrado): de −2,5° a +12,4°. A 12,5° ya no llega: es un punto muerto del cuadrilátero.
- **Bajada (0 → 12,2°): no choca nada nuevo.**
- **Subida: casi nada.** A −0,5° limpio; a −1,0° la pieza de cadena ya araña la tuerca (9) 0,25 mm; a −1,5° entra 1,24 mm en la tuerca y 0,39 mm en la varilla; a −2,5°, 3,24 mm en la varilla. **El pedal no puede volver hacia arriba.**
- **Simulación dinámica** (borrador, motor de posición en `base – foot_board` a 30 N·m, 1,5 s): estable, la tabla llega a 12,22° y la maza a 130,4°. **No vuelve**: el motor no alcanzó el objetivo de 0° y acabó en 12,06°. Par y reacción pico en la tabla: 25,6 N·m y 109,7 N.
- Contacto durante el recorrido: el resorte roza con el tornillo `pan cross head clamp (32)` (174,8 N de pico). Es un artefacto de cómo está unido el muelle a la abrazadera que gira con el eje.
- Ojo con la relación: la maza en reposo está 24,6° detrás de la vertical; a 12,2° de pedal queda horizontal. Llega a la vertical con solo **2,6°** de pedal y a 15° por delante con 4,2°, así que el recorrido de pedal (12,2°) es mucho mayor que el que hace falta para golpear el parche.

**Veredicto**: articula en el sentido correcto, pero el recorrido es muy corto, no puede volver y a fondo se enclava.

### 4 · ¿Aguanta la tabla con 400 N?

Estudio lineal de `foot_board`, aluminio 6061-T6, 400 N hacia −Z repartidos en la cara superior principal (5 861 mm²), con los 10 agujeros de los ejes de talón y puntera empotrados.

- **von Mises máximo: 54,5 MPa**, en el borde del agujero de la puntera — **depende de la malla** y está en el borde de una fijación.
- **Lejos de las fijaciones: 26,3 MPa.**
- **Deformación máxima: 0,19 mm.**
- **Factor frente al límite elástico (276 MPa): 5,1** en el pico, **10,5** lejos.
- Reacciones suman exactamente 400 N, error de equilibrio 0,0 %. Convergencia: 21 926 → 26 212 elementos, cambia **0,85 %**, estable. (Borrador: 39,2 / 15,1 MPa.)

Es una estimación: estático, macizo, isótropo, fijaciones perfectamente rígidas, sin golpes ni fatiga, y **no calcula el tornillo ni el eje de la puntera**. Prueba física: sujetar como en el cálculo y cargar 400 N (40,8 kg) en 4–5 escalones con comparador; debería marcar ~0,19 mm y volver a cero.

### 5 · Cuatro agujeros M5 avellanados en la base

Ø5,5 con avellanado 90°, en las dos zonas planas, lejos del eje del talón (x=244) y de los tornillos del soporte:

- Bloque trasero (z=8,37, **8,4 mm** de espesor): x=46, y=+34 y y=−34 → 313,1 mm³ cada uno.
- Bloque del talón (z≈13,8, **13,8 mm**): x=264, y=+24 y y=−24 → 440,7 mm³ cada uno.

Base: 180 224 → **178 716 mm³**. Cero choques nuevos. Aviso: la cara del talón está inclinada **1,15°**, así que esos dos avellanados salen con esa misma inclinación.

### 6 · «PEDAL 1» y bordes

- Grabado **0,4 mm** de hondura en la cara −Y del soporte (y=38,735), centrado en x=25,4, a z=112, con **alto de mayúsculas 3 mm**, 8,38 mm³. Se lee desde el lado del baterista por encima de la tabla.
- A 4 mm solo el 84 % del texto caía dentro (la cara mide 22,86 mm de ancho y el texto medía ~27 mm); a 3 mm entra entero con ~1,2 mm de margen por lado.
- **Bordes: solo a medias.** Las cuatro aristas largas del poste ya venían achaflanadas 1,9 mm; intenté redondearlas (0,6 / 0,8 mm, y chaflán 1,5 mm, por `round_edges` y por receta) y siempre devuelve `largest: 0.0`. Probablemente porque mueren en tangencia con la cabeza redondeada. **No se pudo.**
- Sí se redondeó a **2 mm todo el perímetro inferior del pie** del soporte: 49 936,0 → 49 792,8 mm³.

### 7 · Tope de goma

`tope_goma`, caucho NBR 70, 24 × 30 mm, **2 548 mm³ / 3,06 g**, sobre la cara superior de la base entre x=190 y 214, centrado. Recorté su cara inferior con la propia base, así que copia la pendiente de 1,15° y apoya con holgura 0. Altura visible **3,78 mm** (techo en z=9,0). Fijado a la base con junta fija.

- **Toca la tabla a 11,3°**, en su arista trasera (x=213,8). Queda **1,1° de margen** antes del enclave del mecanismo (12,4°).
- A 12,2° el tope se metería 0,48 mm en la tabla (55,9 mm³): es lo que se comprimiría la goma si se forzase hasta el tope mecánico.
- Con NBR 70 y 400 N sobre 720 mm² la compresión es de décimas, así que hace de tope firme y evita llegar al enclave. Si lo quieres más blando, baja el techo del tope o usa caucho más blando.

### 8 · Guía de montaje y versión

**8 pasos** (base → tope → soporte → eje principal → brazo y maza → tabla → cadena → muelle), con las 30 piezas repartidas (`parts_without_step` vacío) e introducción con los 5 avisos importantes.

- La propuesta automática `steps(do="propose")` daba 30 pasos con **5 piezas atascadas** (bolt1, bolt2, bolt3, foot_board, pan cross head shaft (33)) y un orden sin sentido práctico (metía el eje antes de montar el soporte). **No la apliqué**; escribí la mía.
- Pendiente (dicho claro): los 30 materiales están **sin decidir cómo se consiguen** (comprar / mecanizar / cortar), **no he corrido `steps(do="verify")`** (los 8 pasos están `unverified`) y la guía no tiene imágenes.
- **Versión guardada**: `v_ff0cc578` «Revisión completa antes de fabricar», con su motivo por escrito.

No he instalado ni descargado nada, no he abierto otro proyecto y no he guardado encima del archivo. Todo queda en el proyecto abierto y se puede exportar con `shape_export` + `shape_info(do="changes")` para pasarlo al CAD.

---

### Qué me confundió de las herramientas

1. **`verify` es ilegible con el conjunto entero**: `verify(do="run")` y `verify(do="report")` devuelven 99 kB y el cliente los rechaza con `result_too_large`; no hay forma de pedir un resumen, hay que acotar `parts` y adivinar qué subconjunto mirar.
2. **`verify(min_clearance)` miente en el esquema**: acepta hasta 20, pero con 20 **revienta con un error interno** (`tolerance` debe ser ≤ 10). El máximo real es 10.
3. **`round_edges` dice «N aristas» y solo redondea una.** Con 5 aristas y con 1 el volumen cambió exactamente igual (−36,09 mm³ con r=1) y el id de geometría coincidía con el de la primera. Es un resultado falso si te lo crees.
4. **`round_edges` sobre las aristas largas del poste**: `retouch_failed` con `largest: 0.0`. No dice por qué ni qué radio serviría, y el mismo error sale desde `shape_edit(do="build")` con `round`. Tampoco diferencia «radio demasiado grande» de «esta arista no se puede redondear».
5. **Los ids de cara y arista cambian solos**: tras el redondeo desaparecieron todas las aristas (hubo que reinspeccionar) y la cara donde iba el texto cambió de `f_4a2c15b5` a `f_0205d131` sin que el texto tocara esa cara.
6. **`shape_edit(do="create")` deja la pieza suelta y la guía de recetas dice `joints(do="add")`**, que no existe; la acción correcta es `joints(do="create")`.
7. **`motion_simulate` no acepta `loads[].point`** aunque la descripción del campo dice «fuerza aplicada en `point`»; el esquema solo tiene `{part, force, torque, start, end}`. No se puede dar el punto de aplicación de una carga.
8. **La simulación dinámica no cierra el lazo del mecanismo**: a la misma apertura de tabla da 130,4° de maza donde el cálculo cinemático exacto da 114,9°, y `foot_board–chain` va a −31,6° en vez de −27,1°. Las juntas ceden y el dato de dinámica no es comparable con el cinemático; no avisa de que el lazo se abre.
9. **`measure(do="entities")` no da la extensión de una cara** (solo centro y área). Para saber si el texto cabía tuve que deducir el ancho dividiendo área entre altura.
10. **`agent_look` con `parts` y `camera` a la vez ignora `parts`** y encuadra lo que diga la cámara: pedí encuadrar la base y me devolvió el conjunto entero.
11. **`parts_edit(do="material")` cambia el color de la pieza** al del material sin avisar; la base pasó de gris oscuro a blanco de golpe.
12. **`guide(do="get")` devuelve 30 fichas de pieza de golpe** (una respuesta enorme) cuando solo querías el resumen; no hay forma de pedir solo los totales.
