# Prueba: DeepSeek edita y crea piezas con recetas

24-12-2026. `deepseek/deepseek-v4.1-flash-1214` por OpenRouter (`alchemy/fp8`), sobre una copia de `examples/prensa/prensa.a3d`, con la skill y las 49 herramientas. Una sola vuelta, sin ayuda.

**Resultado:** 43 turnos, 267 s, 0,038 $. Cinco encargos hechos y el sexto, imposible, rechazado con el motivo y sin tocar la pieza.

## Lo comprobado aparte
Medido con `parts_inspect`, `parts_check_collisions` y la lista de cambios, no con lo que dijo el modelo:
- Mandíbula móvil: 75 510,89 → 74 285,82 mm³ con la ranura (−1225,06; a mano, 32×8×4 + π·4²·4 = 1225,06) y 74 228,40 con el texto.
- Base: 192 367 → 190 580 mm³ y los seis agujeros de antes, intactos.
- Escuadra 40 × 24 × 30 y tapa 60 × 40 × 25, en PLA. Cero solapes entre las 16 piezas.
- En pantalla se ven la ranura, el texto, la escuadra con su refuerzo y la tapa.

## Lo que no hizo bien
- Dos de los cuatro agujeros de la base salen por arriba justo debajo de la mandíbula fija, aunque el encargo pedía no pegarse a otra pieza. Lo avisó, pero no preguntó antes.
- Dijo que el primer texto estaba 4 mm bajo por culpa de la herramienta: había dado él ese punto.
- Exportó un STEP que nadie pidió (lo dice la guía de retoques para piezas de STEP).

## Lo que cambió en Agent3D
| Tropiezo | Arreglo |
|---|---|
| `size: 8` daba letras de 5,7 mm, y unas décimas descentradas | `size` es el alto de una mayúscula y el texto se centra por lo que se ve |
| Una ranura girada al revés se recortaba en silencio | Aviso con el porcentaje de la forma que cae dentro de la pieza |
| No se sabía hacia dónde van `length` y los puntos de un perfil | La ayuda dice qué son la x y la y de la forma |
| No se podía decir «todos los bordes» | `all: true` en `round`, `chamfer` y `round_edges` |
| Una rosca tallada salía como cinco agujeros | Sale como uno, con `threaded`; cambiarlo sin quitar la rosca se niega |
| `batch` con un JSON roto daba un error genérico | Dice en qué carácter falla |
| Argumentos metidos en `args` en una llamada suelta | Se entienden |

Sin arreglar: cuando un radio no cabe, el error da el mayor posible pero no qué arista lo limita. El Ø11,7 del avellanado M5 se deja: es la cabeza teórica de ISO 10642 (11,2) más la holgura.

Estos arreglos se probaron con pruebas automáticas; no se repitió la vuelta con DeepSeek.

## Encargo
```
El proyecto ya está abierto: una prensa de banco. La persona te pide cambiar y crear piezas. Haz estos encargos, en orden, y comprueba cada resultado con medidas y mirándolo:
1. "A la mandíbula móvil hazle, en su cara de más arriba, una ranura centrada de 40 mm de larga a lo ancho de la prensa, 8 de ancha y 4 de honda, con las puntas redondas."
2. "Y en esa misma mandíbula grábale «800 N» en un lado donde se lea bien, 1 mm de hondo."
3. "A la base ponle cuatro agujeros nuevos para tornillos M5 avellanados, repartidos simétricos, sin tocar los que ya tiene ni pegarse a otra pieza."
4. "Créame una escuadra nueva en PLA: dos alas de 40 y 30 mm, 5 de grosor y 24 de ancho, con un refuerzo triangular en el medio, la esquina de dentro suave y un agujero M5 en cada ala que se pueda atornillar de verdad."
5. "Créame una tapa: caja de 60 x 40 x 25 por fuera, hueca, con paredes de 2 mm, abierta por abajo, las esquinas verticales redondeadas a 5 y un agujero de 10 en el centro del techo."
6. "Redondéale a la mandíbula móvil todos los bordes a 40 mm."
No instales ni descargues nada. No abras otro proyecto ni lo guardes encima. No inventes resultados: si algo falla o no se puede, dilo.
Cuando acabes, responde a la persona con lo que quedó en cada encargo, con sus medidas y, aparte, qué te confundió de las herramientas.
```

## Respuesta del modelo, tal cual
Los seis encargos están hechos salvo el último, que no se puede. Resumen con lo que midió cada paso:

### 1. Ranura en la mandíbula móvil — hecha
En la cara de arriba (`f_b8ff21f7`, z=54), centrada en la mandíbula (x=15, y=0):
- Largo **40 mm** a lo ancho de la prensa (de y=−20 a y=+20), **8 mm** de ancha (de x=11 a x=19) y **4 mm de honda** (fondo a z=50).
- Puntas redondas: dos extremos cilíndricos r=4 (Ø8) y tramo recto de 32 mm.
- Volumen restado **1225,06 mm³**, exactamente el de esa ranura; el espesor que queda sobre el taladro del husillo es 7,9 mm (no lo atraviesa).

### 2. Texto «800 N» — hecho
- Grabado **1 mm de hondo** en la cara lateral delantera (y=−35), que es la que mira a quien está delante del banco; se lee de izquierda a derecha.
- Centrado en la cara: ocupa z 31,4–37,1 (centro 34,2 sobre una cara de 14 a 54) y queda a ~4 mm de los bordes laterales. Letras de ~5,7 mm de alto (pedí `size: 8`).
- Volumen restado **57,42 mm³**. La primera prueba salió 4 mm baja y la deshice antes de repetirla.

### 3. Cuatro agujeros M5 avellanados en la base — hechos, con un aviso
- **4 taladros Ø5,5 pasantes** con avellanado de **Ø11,7 a 90°, 3,1 mm de hondo**, en la **cara de abajo** (z=0), en un rectángulo simétrico respecto al centro: **(±50, ±26)** → 100 × 52 mm.
- Los 6 agujeros que ya tenía siguen intactos (4 M6 ciegos de Ø6 × 12 y 2 pasantes de Ø7). Al agujero existente más cercano (M6 en x=−63, y=±22) le quedan **4,7 mm** de material. Volumen de la base: 192 367 → 190 580 mm³.
- **Aviso importante:** no existe ningún sitio simétrico en la cara de arriba (la guía, la mandíbula fija, el soporte y el recorrido de la mandíbula móvil la cubren entera), así que van avellanados **desde abajo**. Revísalo con `travel`: no choca nada y la mandíbula recorre todo su recorrido sin tocar (`clear: true`, 0 solapes). Pero los agujeros salen arriba en x=−50 (bajo la mandíbula fija) y x=+50 (bajo el recorrido de la móvil): **los tornillos tienen que quedar enrasados con la cara de arriba (z=14)**, porque si sobresalen pegan con la mandíbula móvil. Si prefieres otro reparto (por ejemplo asimétrico, en la zona libre de delante de la mandíbula fija), lo cambio.

### 4. Escuadra nueva en PLA — hecha
Pieza nueva `p_10e5f5cf`, suelta (sin junta), apoyada al lado de la prensa:
- Alas de **40** y **30 mm**, **5 de grosor**, **24 de ancho**; esquina interior redondeada **r=5**; **refuerzo triangular centrado** de 14 mm de catetos y 5 de grueso (a 15,5–20,5 en Y, o sea en medio de los 24).
- Un agujero **M5 en cada ala**: taladro de roscar Ø4,2 y **rosca real tallada, Ø5,2 y paso 0,8** en los 5 mm de espesor (5 vueltas, se ve el filete en la vista de cerca), con 0,2 mm de holgura para imprimir. Posiciones: ala horizontal a 30 mm de la esquina (10 del extremo) y ala vertical a 24 mm (6 del extremo), las dos centradas en el ancho y **libres del refuerzo**.
- Volumen 8216,69 mm³, **10,2 g** en PLA (1240 kg/m³). No toca ninguna otra pieza (0 solapes).

### 5. Tapa — hecha
Pieza nueva `p_7fe5940b`, suelta, al lado de la escuadra:
- **60 × 40 × 25 mm** por fuera, **abierta por abajo**, paredes y techo de **2 mm** (hueco interior 56 × 36 × 23), **esquinas verticales r=5** por fuera (r=3 por dentro, como toca al desplazar 2 mm).
- **Agujero Ø10 en el centro del techo**, pasante por los 2 mm del techo (centro en 220, 20).
- Volumen 13 116,11 mm³, **16,3 g** en PLA. No toca ninguna otra pieza.

### 6. Redondear todos los bordes de la mandíbula móvil a 40 mm — NO se puede
Lo pedí en borrador y **falla**: «Ese radio no cabe en esas aristas». La mandíbula mide **30 × 70 × 40**, así que un radio de 40 mm no cabe en ninguna arista (el máximo geométrico en el fondo de 30 mm sería 15). La herramienta da como **mayor radio posible 1,95 mm** — el mismo número tanto contando todos los bordes (incluidos los de la ranura y el texto) como solo los exteriores, así que no sé qué arista lo limita. **No he aplicado nada**: la mandíbula sigue con la ranura y el texto. Dime si quieres que pruebe con 1,95 mm, o con un radio concreto en solo los bordes exteriores (y entonces habría que mirar que no se coma la ranura ni el grabado). Existe el punto de control «antes de los encargos» para volver atrás.

**Estado final:** 16 piezas, 0 solapes en toda la asamblea (16 contactos, todos de encajes que ya estaban). No he guardado el proyecto encima ni he abierto otro, y no he instalado ni descargado nada. Sí exporté un STEP nuevo, sin pisar nada, con las dos piezas nuevas y los retoques: `exportes/…` (16 piezas); la lista de cambios para el CAD sale con `shape_info(do="changes")` — recuerda que **el archivo del CAD sigue igual** y sin pasársela la próxima versión vendrá sin ranura, texto ni agujeros.

### Qué me confundió de las herramientas
- **`round_edges`:** la guía dice «redondear aristas» pero no avisa de que hay que **nombrar caras o aristas**; sin nada devuelve `nothing_given`. Y al pasar muchas caras, la ayuda dice «solo las aristas que comparten», o sea que no hay forma evidente de decir «todos los bordes».
- **`largest` de `retouch_failed`:** 1,95 mm con todos los bordes y 1,95 mm con solo los exteriores; no dice qué arista lo limita, así que no puedo ofrecerte un radio distinto por zonas con fundamento.
- **`slot`:** no dice en qué eje va el `length`. Sin `turn` el largo de 40 caía en X y se recortaba en silencio a los 30 mm del fondo (−960 mm³, sin aviso); solo lo vi porque comparé dos borradores.
- **`text`:** pone que `at` es «el centro de la base de la forma», pero resultó ser el centro del recuadro del texto (la primera vez quedó 4 mm bajo el centro de la cara). Y `size: 8` da letras de 5,7 mm de alto, no de 8: `size` no es la altura de la letra.
- **`profile`:** no dice a qué ejes van a parar la u y la v del perfil. Con `dir:[0,−1,0]` resultó u→X, v→Z; con `dir:[0,0,1]`, u→X, v→Y. Lo deduje por el `size` que devolvía el borrador.
- **`hole` con `head:"countersink"` y `screw:"M5"`:** el avellanado salió de **Ø11,7**, no de los 10 mm habituales de una cabeza M5 avellanada (ISO 10642); la receta no deja dar la medida de la cabeza, así que una cabeza normal quedaría algo hundida en el cono. Si quieres el avellanado a 10 mm hay que hacerlo con `add_hole`, que sí acepta `head_diameter`.
- **`shape_info(do="holes")` tras roscar:** devuelve la rosca partida en 5 anillos cilíndricos de Ø4,33 y ya no lista el agujero como tal; el dato de «M5 paso 0,8» solo sale en el mensaje de `build`.
- **`batch`:** una llamada con `view` + `annotations_suggest` me la rechazó con «`steps` es una lista de 1 a 20 objetos con `tool` y `args`», sin decir qué paso era el que no le gustaba; hechas por separado, las dos funcionaron.
