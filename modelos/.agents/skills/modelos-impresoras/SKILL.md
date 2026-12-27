---
name: modelos-impresoras
description: Construye modelos 3D procedurales en GLB de impresoras 3D (i3 y CoreXY) para el simulador Agent3D con Node y Three.js, cumpliendo el contrato de ver.mjs y el estándar visual de producto real. Úsala cuando te pidan modelar, añadir o retocar una impresora del catálogo a partir de su nombre y ficha.json.
---

# Modelos 3D de impresoras para Agent3D

## Entregables y límites
Las órdenes se ejecutan desde `modelos/`, que es donde está `ver.mjs`.

Trabaja **solo** dentro de `<carpeta>/` del modelo pedido (no edites `ver.mjs`, `ficha.json`, `package.json` ni otras carpetas; no instales paquetes: `three` ya está instalado). Entrega exactamente tres archivos en `<carpeta>/`:
1. `modelo.mjs` — script Node ejecutable desde la raíz con `node <carpeta>/modelo.mjs`. Todo sale del código con medidas nombradas; **nada descargado** (ni mallas ni texturas), **sin marcas, logotipos ni letras**.
2. `modelo.glb` — resultado binario exportado desde `modelo.mjs`.
3. `NOTAS.md` — una página: medidas reales usadas, medidas estimadas y qué quedó flojo.

## Datos de entrada (`ficha.json`)
Lee `<carpeta>/ficha.json` antes de diseñar:
- `estructura`: `"i3"` o `"corexy"` (obligatorio).
- `cama`: `[BW, BD, BH]` en mm, zona imprimible útil (obligatorio).
- `boquilla`: mm que sobresale la boquilla libre bajo el cabezal (obligatorio).
- `barra`: altura mínima en Z de `beam` sobre la punta de la boquilla (obligatorio).
- `exterior`: `[W, D, H]` en mm, envolvente aproximada (opcional).

**Si falta un dato**: pregúntalo si puedes interactuar; si debes terminar sin preguntar (o faltan cotas secundarias como altura de cama `F` o dimensiones de pantalla), **márcalo explícitamente como estimado en `NOTAS.md`** — nunca inventes medidas en silencio.

## Contrato técnico resumido
Detalle exacto de fórmulas y colisiones en [references/estructuras-y-reglas.md](references/estructuras-y-reglas.md).
- **Unidades y ejes**: milímetros sin escalar a metros; `+Z` arriba, `+X` derecha, frente mirando a `-Y`.
- **Cuatro nodos raíz exactos** (sin rotar ni escalar):
  - `base` en `(0, 0, 0)`: estructura fija, suelo en `z = 0`.
  - `plate` en `(0, 0, F)`: cama y carro; cara superior en `z = 0` sin nada sobresaliendo en la zona útil.
  - `beam` en `(0, 0, F)`: carro/barra del eje X (siempre `z >= barra`).
  - `head` en `(0, 0, F)`: cabezal; punta de boquilla en `(0, 0, 0)` (punto más bajo). Bajo `z = boquilla` solo existe la boquilla (`r <= 6 mm`). Radio compacto (`~73 mm` o menos) y **boquilla visible desde delante y desde `35°` arriba**.
- **Estructuras**:
  - `i3`: `plate` corre en `Y`, `head` en `X` y `Z`, `beam` sube con `head` en `Z`. `F` = altura de la cama sobre el suelo.
  - `corexy`: `plate` baja en `Z` desde `F` (`F - z`), `head` corre en `X` e `Y`, `beam` solo en `Y`. `F` = altura de la cama **arriba del todo**. Si la impresora es cerrada, **el interior y la boquilla deben verse desde delante**: puerta y tapa de vidrio realmente transparente (`glassClear`, `opacity: 0.12`) o abiertas.
- **Presupuesto**: `<= 150.000` triángulos, `<= 60` mallas (fusiona por material dentro de cada nodo) y `<= 6 MB`.

## Kit reutilizable (`scripts/kit-impresora.mjs`)
Importa desde `../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs` (como hace `bambu-a1/modelo.mjs`):
- Exportación en Node sin DOM: `exportarGLB(scene, outPath)` (incluye `FileReader`, `OffscreenCanvas` y PNG puro).
- Fusión ligera: `crearColector()` une por material y aplica `mergeVertices` para evitar GLB hinchados.
- Formas de producto: `extruirZ/X/Y`, `revolucionZ`, `tapaAbombada` (doble curvatura real), `tuboCurvo`, `cajaRedondeada`, `rectRedondeado`, `huecoRectRedondeado`.
- Mecánica y materiales: `crearMaterialesBase` (paleta clara + `glassClear` nítido `opacity: 0.12`), `crearMaterialesOscuros` (paleta grafito oscura neutra sin dominante azul), `crearTexturasPEI`, `crearTexturaCepillado`, `addTornilloAllen`, `addGuiaLinealMGNX`, `addCorreaGT2Y`, `addPoleaConBridas`, `addRotorVentilador`, `addHusilloZ`.

## Método obligatorio (mínimo 3 vueltas)
1. Genera el GLB y valida con `node ver.mjs <carpeta>/modelo.glb`.
2. **Abre y mira** `<carpeta>/vistas.jpg` y `<carpeta>/detalle.jpg` en cada vuelta.
3. Critícalas como director de arte usando [references/critica-y-errores.md](references/critica-y-errores.md), corrige y repite **al menos 3 vueltas completas** hasta que `ver.mjs` imprima `CUMPLE` y las imágenes convenzan sobre fondo claro y oscuro.

## Qué NO comprueba `ver.mjs` (revísalo tú a ojo)
- **Choque de `beam` contra `base`**: travesaño superior al máximo `Z` (en `i3`), o casquillos/bloques/poleas del carro Y contra soportes, poleas fijas o motores traseros en `Y = ±hy` (en `corexy`).
- **Piezas flotantes o bisagras con luz**: patas, soportes de pantalla, cables/tubos cortados en el aire.
- **Z-fighting / parpadeo coplanar** y **normales invertidas** (caras negras).
- **Visibilidad real del interior y la boquilla** (especialmente a `35°` y a través de vidrios en `corexy`).
- **Acabado de producto**: tonos que no se quemen en fondo claro, juntas/cambios de sección y credibilidad de materiales.
