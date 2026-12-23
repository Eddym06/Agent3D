# Notas del modelo — Torno CNC de bancada

Generado con `node torno/modelo.mjs` reutilizando `.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs` y utilidades propias en `torno/piezas.mjs`. Validado con `node ver-maquina.mjs torno/modelo.glb`: **CUMPLE** (66.804 triángulos, 54 mallas, 21 materiales, 2.565 kB).

## Medidas del contrato (`torno/ficha.json`)
- Unidades: mm, `+Z` arriba, frente en `-Y`, eje de giro en `X` a `z = 300`.
- Plato: Ø160 mm (`r = 79.5 mm`, cara frontal en `x = -0.25` con ranuras de referencia en `x <= -0.1`, todo `x ∈ [-88, -0.1]`), 3 ranuras radiales en T a `0° (+Z)`, `120°` y `240°`.
- Garras: una garra escalonada en `+Z` (`z ∈ [0, 47.1]`, `x ∈ [-16.7, 23.5]`) con superficie de agarre en `z = 0`.
- Carro longitudinal (`carriage`): corre en `X` con origen alineado a la punta de la cuchilla.
- Herramienta (`tool`): punta de la plaquita exactamente en `(0, 0, 0)`, envolvente en `x >= 0` y `y <= 0`.
- Contrapunto (`tail`): punta del punto giratorio en `(0, 0, 0)`, cuerpo en `x ∈ [0, 184.8]`.
- Base (`base`): `x ∈ [-468, 808]`, `y ∈ [-241, 241.6]`, `z ∈ [0, 470]`.

## Medidas estimadas (no especificadas en `ficha.json`)
- Altura de cima de las guías prismáticas y planas: `z = 160 mm` (vuelo sobre bancada `Ø280 mm`, escote bajo el plato rebajado a `z = 128 mm`).
- Geometría de guías: dos guías prismáticas en V exteriores (`y = -108`, `y = +108`, base 28 mm, altura 13.5 mm) y dos guías planas interiores (`y = -48`, `y = +52`, ancho 30 mm).
- Husillo de bolas delantero: centro en `(y = -142, z = 132)`, núcleo `r = 8.9 mm`, hélice hasta `r = 10.6 mm`, paso `6.8 mm`.
- Pedestal y bandeja de virutas: patas niveladoras de `z = 0` a `16 mm`, armario de `z = 16` a `96 mm`, fondo de bandeja `z = 98 mm`, respaldo trasero bajo hasta `z = 230 mm`.
- Cabezal: nariz del husillo terminando en `x = -93 mm` (5 mm de holgura axial hasta la trasera del plato), paso de barra interior Ø44 mm (`r = 22 mm`), motor trasero con aletas en `(y = 128, z = 214)`.
- Carro y delantal: puente `x ∈ [-4, 78]`, guías cola de milano en `Y` en `z = 204 mm` (`zLocal = -96 mm`), delantal bajando hasta `z = 115 mm` (`17 mm` sobre el fondo de bandeja).
- Torreta y cuchilla: plaquita romboidal tipo CNMG 80° dorada TiN (`lado 15 mm`, espesor `5.4 mm`), mango `20 × 20 mm`, boquilla articulada tipo Loc-Line en el lateral derecho.
- Contrapunto: zapata `x ∈ [62, 150]`, caña `r = 18 mm`, punto giratorio de `60°` (`x ∈ [0, 43]`), volante trasero de 3 radios `r = 38 mm` centrado en `x = 166 mm`.

## Qué quedó flojo (crítica sincera)
1. **Unión trasera del plato en el extremo de apertura (`jaw = 60`)**: la lengüeta trasera de la garra (`x ∈ [-16.7, 0], z ∈ [8, 42]`) está pensada para deslizar en la ranura en T con barras medianas/finas; cuando la barra es muy gruesa (`r = 60`, pose 1), parte de la lengüeta sobresale radialmente por detrás del borde exterior del plato (`r = 79.5`). Es aceptable físicamente, pero en un plato real una garra normal lleva escalones/tornillos propios más discretos.
2. **Voladizo del carro transversal en pose 4 (`tool y = -130`)**: en la vista cenital de la pose 4, el bloque del carro transversal sobresale ~35 mm por delante del borde frontal del delantal al estar totalmente retirado. Las guías de cola de milano siguen sujetándolo, pero no hay cubierta telescópica ni extensión trasera del puente.
3. **Nervios y detalles internos del cabezal/contrapunto**: la cara delantera del cabezal resuelve bien la transición con el bisel y los tornillos, pero la unión lateral entre el capó curvo superior y la cubierta de correas izquierda es algo escalonada; tampoco hay escala lineal óptica ni fuelle protector en las guías ni en el husillo de bolas.
4. **Cercanía al límite de mallas**: el GLB usa `54` de las `60` mallas permitidas (por el número de materiales distintos repetidos entre los 6 nodos). Si se añaden nuevos detalles en el futuro, convendrá reutilizar materiales antes de crear otros nuevos.
5. **Textura/grabado de cuadrantes**: los collares graduados y la placa frontal del cabezal/delantal carecen de rayado fino de escalas (para respetar la regla de no incluir texto y mantener ligero el GLB).
