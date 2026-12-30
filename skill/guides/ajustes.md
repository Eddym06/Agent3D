# Ajustes y probetas

**Cuándo:** dos piezas **impresas** deben encajar, girar o deslizar, o se estrena impresora, material o altura de capa.

## Pasos
1. `fits(do="recommend")` con impresora, material y altura de capa. `basis` dice si está `measured` o solo `suggested`: díselo así al usuario.
2. Si es una sugerencia y el ajuste importa, `fits(do="create_coupon")` con una medida parecida a la real.
3. Imprime **solo** la probeta: `print_make(do="slice")` con sus dos piezas en `parts` y los mismos ajustes que usarás después.
4. Pregunta qué hueco funcionó. Se cuentan los puntos: el 1 está junto a la esquina cortada.
5. `fits(do="record")` con ese número. Desde entonces manda sobre la sugerencia.
6. `fits(do="check")` compara lo recomendado con las piezas del proyecto. La forma se corrige en el CAD.

## Errores comunes
- **Confundir por lado y en diámetro:** las holguras van por lado; el diámetro cambia el doble.
- **Anotar un hueco que nadie ha probado.** Nunca.
- **Aplicarlo a tornillos, rodamientos o piezas metálicas**, o usar la medida de otro material.
- Los huecos de la probeta se imprimen en vertical: si el agujero real va tumbado, no vale tal cual.

## Comprobar
`fits(do="recommend")` devuelve `measured`, y tras reimportar el CAD `fits(do="check")` sale sin diferencias.

## Todo el mecanismo a la vez
`fits(do="stack")` suma los errores de todas las piezas: que cada pareja encaje no prueba que entren todas juntas. Mira `assembles_percent`; si no llega, abre los ajustes de `critical_fits` lo que dice `extra_clearance_mm`, o afina la medida de `drivers`. En `gears`, `gap_needed_mm` es el `gap` de cada rueda. Los errores de partida son supuestos: con una pieza ya medida, da `position` y `size`.

## Con la deformación
`fits(do="check", warp=true)` da en `printed` el hueco más justo en el CAD y con las piezas ya curvadas. `verdict: "jams"` = se atasca: más holgura, eje más corto, otra postura o compensar la pieza con `fea_results(do="warp", compensate=…)`. Es un borrador y no sustituye a la probeta.
Si se imprimen ya montadas, añade `in_place=true`: `welded` son los huecos en vertical menores que una capa, que salen pegados.
