# Encargo: motor-tt

El motor amarillo de los carritos. Quien lo haya tenido en la mano debe reconocerlo al instante. Lee antes `.agents/skills/componentes-electronicos/SKILL.md` y sus `references/`, y mira `componentes/motor-130/modelo.mjs`: el motor de dentro es ese.

**De 5 a 10 minutos y 3 vueltas como mínimo.** Mira primero el plano y las dos fotos que se te dan aparte: `i0.png` (plano), `i1.png` y `i2.png`.

## Dónde
Solo dentro de `modelos/componentes/motor-tt/`. No cambies `ficha.json` ni otras carpetas o programas. No instales ni descargues nada, no hagas commit, no uses subagentes y no cierres programas que no hayas abierto tú.

## Cómo es
Las medidas, el origen, los pines, las marcas y los nodos de `ficha.json` mandan.
- **Reductora:** caja de plástico amarillo vivo, algo satinado, en dos mitades con su junta fina a media altura (z = -9,3). Esquinas redondeadas solo en el lado de la oreja. Dos agujeros M3 que la cruzan **de verdad**, dos tornillos de cierre pequeños hundidos, y el tope redondo en la cara de atrás. Alrededor del eje, un cerco.
- **Oreja:** lengüeta amarilla fina en el extremo, con su agujero real.
- **Cuello:** el amarillo sigue más estrecho y abraza el motor: curvo por los lados y plano por delante y por detrás. A cada cara plana, un saliente donde engancha el fleje.
- **Motor:** se ve un tramo de lata de acero cincado, con dos lados curvos y dos planos, y luego la tapa trasera de plástico negro con su centro redondo.
- **Fleje:** tira de plástico transparente en U: pasa por detrás de la tapa y sube por las dos caras planas, con una ventana en cada punta por donde asoma el saliente amarillo. Tiene que verse lo de debajo.
- **Terminales:** dos lengüetas de cobre estañado en la tapa, con un muñón corto de cable soldado, rojo en M2 y negro en M1. El cable largo no se modela.
- **Eje (`eje`):** blanco, de lado a lado, con dos planos en cada punta y su agujerito central real. Gira entero sin tocar la caja: el paso de la caja tiene que ser un hueco real.

**Sin marcas, logotipos ni letras.**

## Errores que no se aceptan
Partes que flotan o se atraviesan, caras invertidas, superficies en el mismo plano que parpadean, agujeros pintados, aristas vivas sin bisel y plástico liso sin variación.

## Entrega
1. Desde `modelos/`: `node componentes/motor-tt/modelo.mjs` y `node ver-componente.mjs componentes/motor-tt/modelo.glb`. Debe decir **CUMPLE**. Si la ficha pide algo imposible, no lo cambies: dilo.
2. **Abre y mira** `vistas.jpg` y `detalle.jpg` junto a las fotos, anota los tres peores defectos y corrígelos. Repite.
3. `NOTAS.md`, media página: medidas, estimado y qué quedó flojo.

Al acabar, di en una línea cuánto tardaste, el peso en kB y lo peor que le queda.
