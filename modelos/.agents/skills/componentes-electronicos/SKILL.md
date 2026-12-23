---
name: componentes-electronicos
description: Construye modelos 3D procedurales en GLB de componentes electrónicos para Agent3D (sensores, LED, botones, potenciómetros, relés, OLED, motores, drivers, zumbadores) con Node y Three.js, cumpliendo el contrato de ver-componente.mjs y un acabado fiel de producto real. Úsala cuando te pidan modelar o añadir un componente electrónico a partir de su hoja de datos o ficha.json.
---

# Modelos 3D de componentes electrónicos para Agent3D

Los componentes se ven de cerca (a un palmo) junto a una placa Arduino, y a veces hay treinta a la vez en escena. Deben ser **reconocibles al instante, sobrios, elegantes y ligeros**.

## Entregables y límites
Trabaja **solo** dentro de `componentes/<nombre>/` (no edites `ver-componente.mjs`, `ficha.json`, `package.json`, `modelos-impresoras` ni otras carpetas; no instales paquetes: `three` ya está instalado). Entrega tres archivos en `componentes/<nombre>/`:
1. `modelo.mjs` — ejecutable con `node componentes/<nombre>/modelo.mjs`. Todo sale del código con medidas nombradas; **nada descargado**, **sin marcas, logotipos ni nombres comerciales**. Sí va la **serigrafía funcional** (pines, polaridad, `T`/`R`, `U1`, `+`/`-`, etc.).
2. `modelo.glb` — resultado binario exportado con `exportarGLB`.
3. `NOTAS.md` — una página: resultado de verificación, medidas reales usadas, medidas estimadas, serigrafía añadida y qué quedó flojo.

## Contrato (`ver-componente.mjs`)
- **Unidades y origen**: milímetros (`1 unidad = 1 mm`). Origen, orientación y ejes exactos de `ficha.json`.
- **Nodo raíz `body`**: contiene las mallas fijas, sin rotar ni escalar, fusionadas por material.
- **Pines**: un nodo vacío (`THREE.Object3D`) llamado `pin_NOMBRE` en las coordenadas exactas de `ficha.json`. Debe haber metal de verdad a `<= 0.6 mm` de esa punta (apunta a `0.0 mm`).
- **Marcas**: un nodo vacío con el nombre exacto de cada clave en `marcas` (p. ej. `emisor`, `receptor`, `pantalla`). El simulador engancha ahí ondas, haces o etiquetas; **NO modeles ondas, conos de ultrasonido ni cables**.
- **Límites de caja**: cada `[eje, min, max]` de `limites` se respeta con tolerancia `0.02 mm`.
- **Presupuesto**: los `maximos` de la ficha (`triangulos`, `mallas`, `kB`). En módulos típicos como HC-SR04: `<= 30 000` triángulos, `<= 12` mallas (`1 material = 1 malla` dentro de `body`) y `<= 1 500 kB`.

## Cómo escribir `ficha.json` para un componente nuevo
Parte de la hoja de datos oficial o de una medición mecánica real y deja trazabilidad explícita:
```json
{
  "componente": "descripción breve en español",
  "unidades": "mm",
  "origen": "posición del origen y hacia dónde miran frente y pines",
  "medidas": { "placa": [W, H, T], "paso_pines": 2.54 },
  "limites": [["x", -W/2-0.1, W/2+0.1], ["y", -Ymin, Ymax], ["z", -Zmin, Zmax]],
  "nodos": { "body": { "en": [0, 0, 0] } },
  "pines": { "VCC": { "en": [x, y, z], "sale": [dx, dy, dz] } },
  "marcas": { "centro": { "en": [x, y, z], "mira": [dx, dy, dz] } },
  "mueve": [],
  "luces": [],
  "maximos": { "triangulos": 30000, "mallas": 12, "kB": 1500 },
  "fuentes": { "placa, pines": "hoja de datos del fabricante (tabla de dimensiones)" },
  "estimado": ["cotas que no aparezcan en la hoja de datos"]
}
```
- **`fuentes`**: indica siempre qué cota sale de qué hoja de datos o soporte comercial.
- **`estimado`**: enumera toda cota secundaria deducida o visual (nunca la presentes como medida oficial).
- **Cuándo usar `mueve`**: solo si una pieza del componente se desplaza físicamente en la simulación (botón pulsable, eje de potenciómetro, brazo de servo, conmutador deslizante; un relé sellado no hace falta). Pon esa pieza en **su propio nodo raíz** declarado en `nodos` (p. ej. `"eje": {"en": [0, 0, z]}`) y declara en `mueve`:
  `{"nodo": "eje", "gira": [0, 0, 1], "de": -135, "a": 135}` o `{"nodo": "boton", "corre": [0, 0, -1], "de": 0, "a": 0.6}`.
  `ver-componente.mjs` recorre `0..100 %` buscando choques contra el resto del modelo.
- **Cuándo usar `luces`**: solo si una parte emite luz controlada por el circuito (diodo LED, LED indicador de potencia/TX/RX en un módulo, retroiluminación). Pon los nombres de esos materiales en `"luces": ["led_estado"]` y dales un `MeshStandardMaterial({ name: "led_estado", ... })` propio; el verificador los enciende y apaga automáticamente en las capturas.

## Kit reutilizable (`scripts/kit-electronica.mjs`)
Importa desde `../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs` (el kit importa y reexporta `exportarGLB` y `crearColector` desde `modelos-impresoras`, sin copiarlos):
- **Paleta calibrada (12 materiales)**: `crearMaterialesElectronica({ pcbColor, traceColor })` (`pcbMask`, `pcbTrace`, `pcbEdge` FR-4, `silkWhite`, `aluminumCap`, `grilleMetal`, `piezoCone`, `cavityDark`, `solderSilver`, `icBlack`, `darkPlastic`, `smdCapTan`). Si añades un material de `luces`, funde o elimina otro no usado para respetar `maximos.mallas`.
- **Placa y trazado**: `addPlacaPCB` (sándwich FR-4 + máscara + taladros metalizados PTH), `addPista` (quad plano con codo solapado), `addVia`, `addPadPlano`, `addMarcoSerigrafia`, `addAroSerigrafia`.
- **Serigrafía por trazos**: `addSerigrafia(col, mat, texto, { face: "top" | "bot", rotZ, align, height, stroke })` con alfabeto completo `A-Z`, `0-9`, `+`, `-`, `.`, `/`. En `face: "bot"` espeja X automáticamente para leerse derecha al voltear la placa.
- **Conectores y soldaduras**: `addTiraPinesRecta`, `addTiraPinesAcodada` (codo 90°, bloques chaflanados, puntas piramidales de caras planas), `addSoldadura` (menisco cóncavo).
- **Componentes estándar**: `addSOIC` (8, 14, 16... con patas *gull-wing* y marca pin 1), `addResistorSMD`, `addCapacitorSMD`, `addLedSMD` (`0603`, `0805`, `1206`), `addTransistorSOT23`, `addCristalHC49`, `addRejillaMetalica`.

## Método obligatorio (mínimo 3 vueltas)
1. Genera `modelo.glb` y valida con `node ver-componente.mjs componentes/<nombre>/modelo.glb`.
2. **Abre y mira** `vistas.jpg` y `detalle.jpg` en cada vuelta.
3. Critícalas como director de arte y como electrónico con [references/errores-y-critica.md](references/errores-y-critica.md).
4. Mide tú que las piezas no se solapen ni floten, corrige y repite **al menos 3 vueltas** hasta leer `CUMPLE` y que convenza en fondo claro y oscuro.

## Qué NO comprueba `ver-componente.mjs` (revísalo tú)
- Solapes entre piezas estáticas dentro de `body` (p. ej. SMD pisando pads de cápsula o serigrafía cruzando pistas/vías).
- Piezas flotantes (cristal despegado, patas *gull-wing* inclinadas al revés o sin tocar el pad).
- Caras invertidas por orden de recorrido en `LatheGeometry` / `revolucionZ` o cilindros interiores.
- Legibilidad, sentido correcto (espejo en el dorso) y ausencia de marcas comerciales en la serigrafía.
- Z-fighting en capas coplanares (máscara, pistas, serigrafía, pads).
