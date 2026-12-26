# Informe: SG90 y pantalla LCD 1602 por I2C

## Resumen
Se crearon los modelos procedurales, las fichas actualizadas, las formas `forma.forge`, el empaquetado a la biblioteca de la aplicación, el pintado en vivo de la `pantalla` en `library.ts` y la limpieza de `models.ts` para `servo_sg90` y `lcd1602_i2c`.

## Fuentes consultadas (hojas de datos, planos y referencias)
- **SG90**:
  - Hoja y plano mecánico (Rapid Online): `https://static.rapidonline.com/pdf/37-1330t.pdf` (23 × 12,2 × 29 mm, 9 g, 1,8 kgf·cm a 4,8 V, 0,1 s/60°, banda muerta 10 µs).
  - Hoja SG90 (NKUST): `https://bit.nkust.edu.tw/~csshieh/teach/111A/mc/datasheet/SG90.pdf` (centro 1500 µs).
  - Referencia adicional de medidas y variantes: `https://www.handsontec.com/` y `https://www.rotorama.com/` (referencias generales encontradas en búsqueda).
- **LCD 1602 por I2C**:
  - Hoja técnica y plano mecánico ACM1602KC: `https://datasheet.sic-components.com/acm1602kc.pdf` (80 × 36 × 12,5 mm, ventana 64,5 × 16,4 mm, consumo 1,5 mA lógica y 15 mA luz).
  - Referencia de adaptador I2C PCF8574 y peso típico (35–37 g): hojas y fichas públicas de `handsontec.com`, `bastelgarage.ch` y `sunfounder.com`.

## 1. `servo_sg90` (`modelos/componentes/sg90/`)
- Carcasa azul translúcida (`opacity: 0.62`), motor cilíndrico metálico con eje, potenciómetro, PCB verde inferior y tres engranajes dentados de plástico blanco (sin latón ni rodamiento).
- Mismos nodos que `mg90s`: `body`, `eje`, `brazo`, `pin_GND`, `pin_VCC`, `pin_SIG` y marcas `tornillo_1`, `tornillo_2`, `salida`.
- Bloque `servo` en `backend/agent3d/plugins/electronics/library/servo_sg90/ficha.json` actualizado al formato de dos tensiones (`[4.8, 6.0]`); para 6 V se repiten las cifras de 4,8 V como supuesto prudente en `figures`.
- `forma.forge` añadido en `backend/agent3d/plugins/electronics/library/servo_sg90/forma.forge` (9,0 g totales, junta `giro` de `-90°` a `+90°`).
- **Vueltas de revisión visual**:
  1. Primera vuelta: `CUMPLE` (8 712 tris, 16 mallas, 446 kB). Interior algo plano y azul ligeramente opaco.
  2. Segunda vuelta: `CUMPLE` (10 420 tris, 16 mallas, 553 kB). Engranajes blancos dentados reales y azul más limpio (`opacity: 0.62`).
  3. Tercera vuelta: `CUMPLE` (10 580 tris, 16 mallas, 559 kB → **257 kB** empaquetado). Añadidos eje del motor, cubos en engranajes y holgura de la PCB inferior respecto a los tornillos.

## 2. `lcd1602_i2c` (`modelos/componentes/lcd1602-i2c/`)
- Placa verde de 80 × 36 × 1,6 mm con canto FR-4, 4 taladros metalizados en las esquinas (75 × 31 mm, Ø 3,2 mm), 16 agujeros metalizados arriba con serigrafía `1` y `16`, marco metálico negro de 71,3 × 26,4 mm con 6 pestañas dobladas y difusor blanco lateral.
- Nodo aparte `pantalla`: plano de 64,5 × 16,4 mm en `z = 7,6` (geometría trasladada, nodo en origen), UV 0..1 con texto al derecho.
- Nodo aparte `adaptador`: PCB negra de 41,5 × 19,0 × 1,6 mm con chip PCF8574 (SOIC-16), potenciómetro azul con cruceta, puente de la retroiluminación, pads A0/A1/A2, SMD y 4 pines acodados saliendo por `-X` hasta `x = -41`, `z = -5`.
- `forma.forge` añadido con los cuatro taladros de Ø 3,2 mm y masa `36 g` (también añadida como supuesta en `ficha.json`).
- **Vueltas de revisión visual**:
  1. Primera vuelta: `NO CUMPLE` por altura del puente (`z = -12,85` vs límite `-11,5`). Detectados rótulos `1`/`16` cerca del marco.
  2. Segunda vuelta: `CUMPLE` (11 238 tris, 13 mallas, 587 kB). Puente ajustado (`z = -11,05`), rótulos `1`/`16` despejados y `GND/VCC/SDA/SCL` separados de soldaduras.
  3. Tercera vuelta (+ ajuste final): `CUMPLE` (11 302 tris, 17 mallas, 595 kB → **274 kB** empaquetado). Separación de `adaptador` en su propio nodo y ajuste de serigrafía `A0` para eliminar cualquier solape con el SOIC-16.

## 3. Cambios en la aplicación
- `frontend/src/plugins/electronics/library.ts`: para `kind === "lcd"`, busca el nodo `pantalla`, crea la textura con `CanvasTexture` y la pinta en vivo con `drawLcd`; registra textura y material para liberarlos al quitar el componente.
- `frontend/src/plugins/electronics/models.ts`: eliminadas las funciones de reserva `servo()` y `lcd()` y los imports que ya no se usan.
- `docs/LICENSES.md`: añadidos `sg90` y `lcd1602-i2c` a la fila de modelos propios.

## 4. Verificación
- `node modelos/ver-componente.mjs modelos/componentes/sg90/modelo.glb` → `CUMPLE`.
- `node modelos/ver-componente.mjs modelos/componentes/lcd1602-i2c/modelo.glb` → `CUMPLE`.
- `scripts/componente.py servo_sg90` → `CUMPLE` (257 kB, 10 580 tris, 9,0 g).
- `scripts/componente.py lcd1602_i2c` → `CUMPLE` (274 kB, 11 302 tris, 36,0 g).
- `frontend/`: `pnpm typecheck` (`tsc --noEmit`) sin errores y `pnpm test` (`vitest run`) con **27 archivos / 196 pruebas** aprobadas.
- `backend/`: `pytest -q tests/electronics/test_components.py tests/electronics/test_own_types.py tests/forge/test_library.py` pasó salvo un fallo ajeno en `test_model_sheet_and_mounting_agree[esp32_p4_wifi6]` (código de salida `3221225477`, sin salida). Tanto `servo_sg90` como `lcd1602_i2c` pasaron.
- No se verificó en navegador vivo (sin MCP de navegador en este entorno).
- Sin marcas comerciales, sin archivos descargados, sin rutas de este equipo en los archivos creados.
