# Informe: tanda 3, lote 1 (movimiento)

Se completaron las **8 piezas** del lote 1 siguiendo `modelos/.agents/skills/componentes-electronicos/SKILL.md` y sus referencias. Todas cumplen `node modelos/ver-componente.mjs` (**CUMPLE**) y respetan los límites de `ENCARGO-tanda-3.md` (`≤ 30 000` triángulos, `≤ 12` mallas, `≤ 900 kB`).

## Resumen por pieza

| ID | Resultado | Triángulos | Mallas | Tamaño | Vueltas | Tiempo aprox. | Fuentes principales (planos/datos) | Lo más flojo que queda |
|---|---|---|---|---|---|---|---|---|
| `motor-n20-encoder` | CUMPLE | 8 690 | 12 | 473 kB | 3 | ~4 min | [Pololu 4788](https://www.pololu.com/product/4788), Core Electronics (fuente inexistente, sin verificar) | Tren de engranajes representativo sin relación exacta por módulo único; sin mazo externo. |
| `motor-jgb37-520` | CUMPLE | 9 480 | 12 | 448 kB | 3 | ~3 min | The Engineering Projects (fuente inexistente, sin verificar), [Direnc](https://www.direnc.net/jgb37-520-12v-dc-motor-with-encoder-30-1) | Tornillos traseros discretos al ras; mazo de 6 cables representado corto. |
| `driver-a4988` | CUMPLE | 11 884 | 10 | 525 kB | 3 | ~3 min | [Pololu 1182](https://www.pololu.com/product/1182) | Sin serigrafía individual en las `R100` por tamaño; chip `A4988` oculto bajo el disipador montado. |
| `motor-brushless-2212` | CUMPLE | 15 896 | 12 | 723 kB | 3 | ~2 min | RhydoLabz (fuente inexistente, sin verificar), [iFutureTech](https://www.ifuturetech.org/product/a2212-1000kv-brushless-motor/) | Leve moteado en el centro exacto inferior de la cruceta (`z = -0.02`); bobinas lisas sin espiras individuales. |
| `esc-30a` | CUMPLE | 4 868 | 11 | 172 kB | 3 | ~2 min | QuadMeUp (fuente inexistente, sin verificar), [Voltaat](https://www.voltaat.com/products/30a-brushless-esc-simonk-firmware) | Electrónica interna cubierta por la funda amarilla salvo en los extremos; cables acortados. |
| `ventilador-4010` | CUMPLE | 9 828 | 10 | 570 kB | 3 | ~2 min | [Same Sky / Mouser CFM-4010](https://www.mouser.com/datasheet/2/670/cfm-4010-1312572.pdf), [Fandis](https://www.fandis.com/en/products/axial-fans) | Aspas extruidas con paso fijo sin alabeo variable raíz-punta; variante de 2 hilos (sin tacómetro). |
| `bomba-agua` | CUMPLE | 3 554 | 7 | 110 kB | 3 | ~2 min | [Seeed / Mouser 101020030](https://www.mouser.lt/datasheet/2/744/Seeed_101020030-1217492.pdf), [Cytron](https://www.cytron.io/p-mini-submersible-water-pump-3v-6v) | Voluta de revolución simplificada sin caracol asimétrico marcado; sin manguera ni ventosas. |
| `solenoide-jf0530b` | CUMPLE | 5 772 | 9 | 227 kB | 3 | ~2 min | [HobbyTronics](https://www.hobbytronics.co.za/jf-0530b-dc12v-solenoid), [TinyTronics](https://www.tinytronics.nl/en/mechanics-and-actuators/solenoids/push-pull-solenoid-12v-jf-0530b) | El muelle viaja con `embolo` en vez de comprimirse contra el casquillo; sin rótulo sobre la bobina azul. |

## Incidencias técnicas resueltas
- Se respetó la regla de **no modificar el kit común** (`kit-electronica.mjs`):
  - `cilindro()` viene orientado en `+Y`, por lo que se usaron helpers locales `cilindroZ()` / `cilindroX()` cuando hacía falta orientar en `Z` o `X`.
  - `tuboCurvo()` espera arrays `[x, y, z]` y no `THREE.Vector3`, lo que también afecta a `addMuelle()` del kit común; en `solenoide-jf0530b` se añadió `addMuelleLocal()` dentro del propio `modelo.mjs` para no tocar el kit.
  - En `ventilador-4010` se restó `2 × bevelSize` al contorno `ExtrudeGeometry` para conservar exactamente los `40,0 × 40,0 mm`.
- No se tocó `backend/`, `frontend/`, `docs/`, `library/` ni el kit común; no se ejecutó `scripts/componente.py`, no se instaló nada y no se hicieron commits.
