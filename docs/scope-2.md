# Alcance añadido (23-12-2026)

Pedido por el usuario después de la Fase 3. No interrumpe las entregas en curso: cada función entra en la entrega indicada.
**Fuera:** diseño de circuitos. Exportar geometría entró el 24-12-2026: STEP con `shape.export`, y STL, 3MF, DXF y SVG con el plugin `exports` (`exportar.md`). La electrónica entró el 23-12-2026: ver `duet.md`. La PCB y su JSON los prepara otro miembro del equipo.

## Terminado significa
1. Se usa desde la interfaz **y** desde las herramientas de la IA, por el mismo comando del bus.
2. Tiene pruebas.
3. Se verificó con el MCP de Chrome DevTools (consola, capturas).
4. Está en su guía de `skill/guides/`. La guía la escribe el orquestador con lo que cuentes en el informe: cuándo usarla, errores comunes y cómo comprobar el resultado.
5. El informe dice lo que no se pudo probar.

## Funciones

| # | Función | Resp. | Plugin y comandos | Entrega |
|---|---|---|---|---|
| 1 | Medir | A | `measure` · `measure.*` | A-3 |
| 2 | Comentarios y dibujo sobre la vista | A | `notes` · `annotations.*` (pasa del plugin `agent` a A) | A-3 |
| 3 | Importar STL y 3MF | A | `importer` · `import.mesh` | A-3 |
| 4 | Verificación geométrica | B | `verify` · `verify.*` | B-3 |
| 5 | Ajustes y probetas | B | `fits` · `fits.*` | B-3 |
| 6 | Versiones | Orq. | `versions` · `versions.*` | en curso |
| 7 | Paneles de la IA | Orq. | `panels` · `panels.*` | en curso |
| 8 | Escenas de uso | A | `scenes` · `scenes.*` | A-4 |
| 9 | Guía de construcción | B | `guide` · `guide.*` | B-4 |
| 10 | Cableado físico | B | `cables` · `cables.*` | B-4 |
| 11 | Revisión de riesgos | Orq. | `safety` · `safety.*` | en curso |

A-2 es la fase 7 (manos) y B-2 la fase 8 (resistencia).

## Contrato y reglas por función

**1 Medir.** Entradas con `EntityRef` (cara, arista o punto; `use` = superficie, eje o centro). Los ids de arista los genera A y deben ser estables como los de cara. Resultado con valor, unidad, puntos entre los que se mide y si es exacto (B-Rep) o sobre malla. Guardadas en `doc.ext["measure"]`; si la entidad desaparece, la medida se marca como perdida, no se borra.

**2 Comentarios y dibujo.** `Annotation.view` (`SavedView`: cámara, corte, explosión, ocultas, captura) y `Annotation.strokes` (`Stroke`: puntos en fracción de la vista). La captura con el dibujo encima va a `resultados/notas/<id>.png`, y la IA la recibe como imagen al leer la nota. Si las piezas se movieron desde entonces, avisar.

**3 STL y 3MF.** `GeometryStore.add_mesh`; `Geometry.source`, `closed` e `issues`. STL no lleva unidades: pedirlas o proponerlas por tamaño, nunca suponerlas en silencio. Decir qué falta (nombres, materiales, color, superficies exactas) y si está abierta, invertida o se corta a sí misma. 3MF es un ZIP con XML: límites de tamaño y sin entidades externas. **Afecta a todos:** `geometry.shape()` lanza `brep_missing` en estas piezas; usa `geometry.mesh()` y `Geometry.volume` cuando baste.

**4 Verificación.** Reutiliza `parts.check_collisions` y el espesor de `plugins/print/check.py` (se puede importar `Solid` y `thickness`); no los dupliques. Un solo informe: interferencias, holguras por debajo de un mínimo y paredes delgadas, cada una con dónde mirar y su precisión.

**5 Ajustes.** Presión, clic, giro y deslizamiento, según impresora y material. Los valores iniciales son sugerencias con su fuente; los medidos con la probeta mandan y se guardan por impresora, material y altura de capa. La probeta se genera y se lamina con `print.slice`; como no se exporta geometría, se añade al proyecto como pieza.

**8 Escenas.** Datos en `doc.ext["scenes"]`. Cada elemento que se mueve o actúa declara `simulated` (viene de una simulación guardada, y cuál) o `illustrated`; la interfaz lo enseña siempre y la IA lo recibe.

**9 Guía de construcción.** `Part.supply` (comprar, imprimir, cortar, otro) y `Part.purchase`. Sin precios ni disponibilidad inventados. Herramientas y orden salen de `steps`.

**10 Cableado.** `Document.cables` (`Cable`, `CablePoint`) y `Step.cables`. Longitud y radio real se calculan, no se guardan. Avisar si se incumple el radio mínimo, si atraviesa una pieza o si una junta lo estira en su recorrido. Si se borra la pieza de un punto, el cable queda marcado como suelto. Sin conexiones eléctricas.

**7 Paneles.** Datos en `doc.ext["panels"]`: solo comandos existentes con un hueco para el valor. Nunca código, HTML ni direcciones externas.

**11 Riesgos.** Nunca dice que algo es seguro. Lista riesgos, en qué se basan, qué falta por saber y qué prueba física haría falta.

**Máquinas reales.** Nada arranca una impresora ni otra máquina sin confirmación humana en ese momento. Hoy Agent3D no se conecta a ninguna.
