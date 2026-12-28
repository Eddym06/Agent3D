# Informe — Tanda 4, Lote 1

Piezas completadas: `antena-nrf24l01`, `nfc-pn532`, `protoboard-830`.
Las tres pasan `node modelos/ver-componente.mjs` con **`CUMPLE`** dentro de los límites (`≤ 30 000` triángulos, `≤ 12` mallas, `≤ 900 kB`). No se tocó `backend/`, `frontend/`, `docs/`, el kit común ni carpetas de otras piezas.

| Pieza | Estado | Triángulos | Mallas | Tamaño (kB) | Citas `verificar.py` |
|---|---|---:|---:|---:|---|
| `antena-nrf24l01` | CUMPLE | 6 782 | 12 | 322 | 21 / 21 cita entera (HTTP 200) |
| `nfc-pn532` | CUMPLE | 7 016 | 11 | 386 | 14 / 14 cita entera (HTTP 200) |
| `protoboard-830` | CUMPLE | 4 894 | 8 | 386 | Sin URL HTTP 200 verificable (406 en BusBoard) |

---

## 1. `antena-nrf24l01`
- **Entregables**: `modelos/componentes/antena-nrf24l01/` (`ficha.json`, `modelo.mjs`, `modelo.glb`, `NOTAS.md`, `vistas.jpg`, `detalle.jpg`) y `modelos/componentes/datos-oficiales/antena-nrf24l01.json`.
- **Fuentes verificadas**:
  - Nordic Semiconductor nRF24L01+ Product Specification v1.0: `https://cdn.sparkfun.com/assets/3/d/8/5/1/nRF24L01P_Product_Specification_1_0.pdf` (`21/21` citas halladas).
- **Métricas**: `6 782` triángulos, `12` mallas, `322 kB`.
- **No encontrado**: PDF oficial accesible de Skyworks `RFX2401C` (404) y plano mecánico oficial de fabricante único para el módulo genérico PA+LNA.
- **Lo más flojo**: las corrientes del amplificador externo PA+LNA (`~115 mA` TX, `~45 mA` RX) quedan documentadas como contraste comercial sin verificación directa sobre hoja PDF de Skyworks; tampoco se añadió carcasa de blindaje metálica opcional para dejar visibles el chip `nRF24L01+` y el `RFX2401C`.

## 2. `nfc-pn532`
- **Entregables**: `modelos/componentes/nfc-pn532/` (`ficha.json`, `modelo.mjs`, `modelo.glb`, `NOTAS.md`, `vistas.jpg`, `detalle.jpg`) y `modelos/componentes/datos-oficiales/nfc-pn532.json`.
- **Fuentes verificadas**:
  - Elechouse PN532 NFC RFID Module User Guide V3: `https://www.elechouse.com/elechouse/images/product/PN532_module_V3/PN532_%20Manual_V3.pdf` (`14/14` citas halladas).
- **Métricas**: `7 016` triángulos, `11` mallas, `386 kB`.
- **No encontrado**: hojas PDF oficiales de NXP (`PN532_C1.pdf` y `141520.pdf` devolvieron HTTP 404 en `nxp.com` durante la sesión).
- **Lo más flojo**: la dirección I2C (`0x24` 7 bits / `0x48` 8 bits), consumos internos del chip NXP y códigos de comando (`0x02`, `0x14`, `0x4A`) quedaron documentados en `NOTAS.md` a partir de búsqueda web, sin cita verificable por `verificar.py` contra el PDF de NXP. Falta la fila auxiliar de paso `1,27 mm` presente en algunas variantes V3.

## 3. `protoboard-830`
- **Entregables**: `modelos/componentes/protoboard-830/` (`ficha.json`, `modelo.mjs`, `modelo.glb`, `NOTAS.md`, `vistas.jpg`, `detalle.jpg`) y `modelos/componentes/datos-oficiales/protoboard-830.json`.
- **Fuentes**: resumen web de BusBoard Prototype Systems `BB830` (`https://www.busboard.com/BB830`).
- **Métricas**: `4 894` triángulos, `8` mallas, `386 kB`, **`830` nodos `pin_` exactos** sincronizados entre `modelo.glb` y `ficha.json`.
- **No encontrado**: `busboard.com` devolvió HTTP 406 a peticiones automatizadas (`urllib`), por lo que no se pudieron verificar citas automáticas con `verificar.py`.
- **Lo más flojo**: los 830 agujeros se representan con cavidad oscura plana y lámina metálica interior (en lugar de huecos extruidos 3D) para mantener la geometría ligera (`4 894` tris). Se modeló la variante de carriles de alimentación divididos (típica MB-102) y se documentó también la variante continua en `NOTAS.md`.
