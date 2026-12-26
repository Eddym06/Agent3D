# Notas: portapilas-2

## Verificación
- **Estado**: `CUMPLE` (con `ver-componente.mjs`).
- **Triángulos**: 7 204 (máximo: 30 000).
- **Mallas**: 6 (máximo: 18).
- **Peso**: ~283 kB (máximo: 1 500 kB).
- **Caja**: `[-33.00, -16.00, 0.00]` a `[29.25, 16.00, 14.97]` mm.
- **Variantes revisadas por separado (`--solo`)**:
  - `contactos_serie` (`["+X", "-X"]`): celda 1 y 2 unidas en `+X`; `NEG` sale de celda 1 en `-X` y `POS` de celda 2 en `-X`.
  - `contactos_paralelo` (`["+X", "+X"]`): todos los positivos unidos en `+X` con retorno lateral a `POS` en `-X`, todos los negativos unidos en `-X`.

## Medidas usadas (de `ficha.json`)
- Cuerpo exterior: 58,5 × 32,0 mm, altura pared 14,65 mm (relieves hasta 14,97 mm).
- Paso entre pilas: 15,5 mm (`y = -7,75` y `+7,75`), `z = 8,3`.
- Base: 1,5 mm con 2 agujeros avellanados reales de Ø 3,2 mm en `[-15, 0]` y `[15, 0]`; el tabique central lleva arcos de despeje para no tapar las cabezas de tornillo.
- Pines `POS` y `NEG` en `[-33, ±2, 4]`.

## Medidas estimadas
- Generado con `../portapilas-1/comun.mjs`: mismas paredes, pestañas, escotaduras, muelles cónicos y chapas de níquel.

## Qué quedó flojo
- El retorno lateral metálico de la variante `paralelo` queda visible por dentro de la pared trasera.
- Las dos variantes ocupan el mismo volumen cuando se exporta el archivo completo sin `--solo` (comportamiento esperado para que la app active solo una).
