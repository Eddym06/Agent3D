# Notas: portapilas-4

## Verificación
- **Estado**: `CUMPLE` (con `ver-componente.mjs`).
- **Triángulos**: 15 320 (máximo: 30 000).
- **Mallas**: 7 (máximo: 22).
- **Peso**: ~551 kB (máximo: 1 500 kB).
- **Caja**: `[-33.00, -31.50, 0.00]` a `[29.25, 31.50, 14.97]` mm.
- **Variantes revisadas por separado (`--solo`)**:
  - `contactos_serie` (`["+X", "-X", "+X", "-X"]`): uniones 1-2 en `+X`, 2-3 en `-X`, 3-4 en `+X`; `NEG` de celda 1 y `POS` de celda 4 en `-X`.
  - `contactos_paralelo` (`["+X", "+X", "+X", "+X"]`): todos los positivos unidos en `+X` con retorno lateral a `POS` en `-X`, todos los negativos unidos en `-X`.
  - `contactos_mixto` (`["+X", "+X", "-X", "-X"]`): celdas 1||2 en `-X` (`NEG`), los cuatro contactos unidos en `+X` (puente serie), celdas 3||4 en `-X` (`POS`).

## Medidas usadas (de `ficha.json`)
- Cuerpo exterior: 58,5 × 63,0 mm, altura pared 14,65 mm (relieves hasta 14,97 mm).
- Paso entre pilas: 15,5 mm (`y = -23,25, -7,75, +7,75, +23,25`), `z = 8,3`.
- Base: 1,5 mm con 2 agujeros avellanados reales de Ø 3,2 mm en `[-15, -15,5]` y `[15, 15,5]`; los tabiques entre celdas 1-2 y 3-4 llevan arcos de despeje para dejar libre cada tornillo.
- Pines `POS` y `NEG` en `[-33, ±2, 4]`.

## Medidas estimadas
- Generado con `../portapilas-1/comun.mjs`: mismas paredes, pestañas, escotaduras, muelles cónicos y chapas de níquel.

## Qué quedó flojo
- El archivo completo suma las tres variantes en el mismo espacio (los 4 muelles y placas superpuestos hasta que la app muestra una sola variante).
- Los tres tabiques interiores llevan la misma escotadura superior y podrían llevar un ligero chaflán perimetral para capturar mejor la luz.
