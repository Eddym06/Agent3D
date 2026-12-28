# Informe: tanda 3, lote 3 (pendientes del plan)

Se completaron las **5 piezas** del lote 3 siguiendo `modelos/.agents/skills/componentes-electronicos/SKILL.md` y sus referencias. Todas cumplen `node modelos/ver-componente.mjs` (**CUMPLE**) tras un mínimo de **3 vueltas** cada una y respetan los límites de `ENCARGO-tanda-3.md` (`≤ 30 000` triángulos, `≤ 12` mallas, `≤ 900 kB`).

## Resumen por pieza

| ID | Resultado | Triángulos | Mallas | Tamaño | Vueltas | Tiempo aprox. | Fuentes principales (planos/datos) | Lo más flojo que queda |
|---|---|---|---|---|---|---|---|---|
| `paso-a-paso-28byj48` | CUMPLE | 8 044 | 12 | 294 kB | 3 | ~4 min | [Cookie Robotics 28BYJ-48](https://cookierobotics.com/042/), [Mouser 28BYJ-48 PDF](https://www.mouser.com/datasheet/2/758/stepd-01-data-sheet-1143075.pdf) | Cable de 5 hilos acortado (`~20 mm`) para encuadre; sin grabado troquelado en la tapa metálica. |
| `driver-uln2003` | CUMPLE | 11 316 | 12 | 443 kB | 3 | ~3 min | [TI ULN2003A PDF](https://www.ti.com/lit/ds/symlink/uln2003a.pdf), HandsOn ULN2003 PDF (fuente inexistente, sin verificar) | Chip soldado directo (algunos lotes usan zócalo DIP-16); LEDs sin bisel curvo extra para no superar 12 mallas. |
| `rele-modulo` | CUMPLE | 6 768 | 12 | 309 kB | 3 | ~3 min | SRD-05VDC-SL-C PDF (fuente inexistente, sin verificar), HandsOn 1Ch Relay PDF (fuente inexistente, sin verificar) | Variante compacta de 3 pines (sin puente H/L); cavidades laterales de la borna cerradas con fondo oscuro. |
| `zumbador` | CUMPLE | 5 082 | 9 | 188 kB | 4 | ~3 min | [Joy-IT KY-006](https://sensorkit.joy-it.net/en/sensors/ky-006), Components101 KY-006 (fuente inexistente, sin verificar) | Cápsula lisa sin textura moldeada superior; los 2 taladros de esquina no existen en todas las variantes. |
| `oled-ssd1306` | CUMPLE | 5 826 | 11 | 284 kB | 3 | ~3 min | [SSD1306 PDF](https://cdn-shop.adafruit.com/datasheets/SSD1306.pdf), [LCDWiki 0.96" OLED](https://www.lcdwiki.com/0.96inch_OLED_Module_MC096GX) | Material `pantalla` liso sin rejilla de píxeles (preparado para proyección dinámica); el lazo FPC sobresale hasta `y = -15.35`. |

## Notas de cumplimiento
- Se respetó tocar únicamente `modelos/componentes/<ID>/` de las 5 piezas del lote 3 y este informe (`INFORME-tanda-3-lote-3.md`). No se modificaron `backend/`, `frontend/`, `docs/`, `library/` ni el kit común (`kit-electronica.mjs`), no se ejecutó `scripts/componente.py`, no se instalaron dependencias y no se hicieron commits.
- Ningún modelo incluye marcas comerciales, logotipos ni nombres comerciales; solo referencias técnicas de chip/formato (`ULN2003A`, `817`, `SSD1306`, `5VDC`, `10A 250VAC`) y serigrafía funcional de pines.
- Materiales de iluminación/pantalla verificados en `ficha.json`: `led_a..led_d` (`driver-uln2003`), `led_pwr` y `led_on` (`rele-modulo`), y `pantalla` (`oled-ssd1306`).
- Nodo móvil verificado sin colisiones en todo el recorrido `0..360°`: `eje` (`paso-a-paso-28byj48`).
