# Driver paso a paso DRV8825

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/driver-drv8825/modelo.glb`: **CUMPLE** (`fallos: []`).
- Presupuesto: **6 088 triángulos**, **10 mallas**, **296 kB** (topes: 30 000 / 12 / 900 kB).
- `verificar.py` sobre `datos-oficiales/driver-drv8825.json`: **12/12 citas enteras** (0 a medias, 0 no halladas, 0 direcciones sin abrir).
- Caja envolvente: `[-7.62, -10.16, -8.5]` a `[7.62, 10.16, 7.95]` mm.

## Medidas y fuentes
- **Placa**: 15,24 × 20,32 × 1,6 mm (formato StepStick), paso 2,54 mm, filas separadas 12,7 mm (`X = ±6,35`), PCB morada con disipador de aluminio de 5 aletas (9,0 × 9,0 × 5,2 mm).
- **Fuente oficial**: [Pololu DRV8825 #2133](https://www.pololu.com/product/2133).
- **Discrepancia registrada**: la primera revisión (`md20a`) de Pololu llevaba resistencias de sensado de 50 mΩ; las placas moradas actuales llevan `R100` (**0,100 Ω**), donde `Current Limit = VREF × 2`.
- **Estimado**: altura exacta del disipador adhesivo y colocación de MLCC/resistencias auxiliares.

## Pines (2×8, paso 2,54 mm)
- **Izquierda** (`X = -6,35`, de `+Y` a `-Y`): `EN`, `M0`, `M1`, `M2`, `RST`, `SLP`, `STEP`, `DIR`.
- **Derecha** (`X = +6,35`, de `+Y` a `-Y`): `VMOT`, `GND`, `B2`, `B1`, `A1`, `A2`, `FLT`, `GND2`.
  *(A diferencia del A4988, `FLT` ocupa el sitio de `VDD` porque el DRV8825 genera su propia lógica interna; además el potenciómetro `VREF` está en el extremo `-Y` junto a `DIR`/`FLT`.)*

## Serigrafía y detalles incluidos
- Cara superior (`+Z`): disipador plateado de 5 aletas sobre cinta térmica, chip `DRV8825` `HTSSOP-28`, potenciómetro `VREF` con ranura Phillips y rótulo `VREF`, resistencias `R100` (`1206`) y MLCC. Sin marcas comerciales.
- Cara inferior (`-Z`): rótulos legibles de los 16 pines (`B2`, `B1`, `A1`, `A2`, `FLT`, `M0..M2`...) y `DRV8825`.

## Lógica
- **Alimentación**: `VMOT` de **8,2 V a 45 V**. No requiere `VDD` externo. Corriente máx. **1,5 A** por fase sin disipador y **2,2 A** con disipador/ventilación.
- **Límite de corriente**: `I_max = VREF × 2` (con resistencias `R100 = 0,100 Ω`).
- **Control**:
  - `EN`: activo a nivel bajo (*pull-down* interno de 100 kΩ → habilitado por defecto).
  - `RST` y `SLP`: activos a nivel bajo; **ambos deben estar en `HIGH`** (2,2–5,25 V) para operar. La placa une `SLP` con `FLT` mediante una resistencia de **10 kΩ**.
  - `STEP`: cada flanco de subida avanza 1 micropaso en el sentido indicado por `DIR` (ambos con *pull-down* interno de 100 kΩ).
  - `FLT`: salida de fallo activa a nivel bajo (protección por sobrecorriente o temperatura), protegida con resistencia serie de **1,5 kΩ** (segura si se conecta a lógica como en un zócalo A4988).
- **Tabla de micropasos (`M2`, `M1`, `M0`, con *pull-down* interno de 100 kΩ)**:
  - `L L L`: paso completo (1/1)
  - `L L H`: 1/2
  - `L H L`: 1/4
  - `L H H`: 1/8
  - `H L L`: 1/16
  - `H L H`, `L H H`*, `H H H`: **1/32** *(verificar nota de Pololu: la tabla web muestra `H L H`, `L H H` y `H H H` como 1/32 en el recorte HTML; en el datasheet TI `M2=H, M1=H, M0=L` y `M2=H, M1=L, M0=H` y `H H H` son 1/32).*
- **Librerías habituales**: `AccelStepper` (`DRIVER` mode) o `StepperDriver` (laurb9, clase `DRV8825`).
- **Casos a probar (incluidos fallos)**:
  - `RST` o `SLP` en `LOW` (o desconectados) → driver deshabilitado, motor sin par.
  - `EN = HIGH` → bobinas apagadas; `EN = LOW` o flotante → habilitado.
  - Comprobar micropasos `1/1`, `1/2`, `1/4`, `1/8`, `1/16` y `1/32` contando pulsos por vuelta (200 × divisor en un NEMA17 de 1,8°).
  - Cambio de `DIR` invierte el sentido de avance.
  - Fórmula de corriente `I_max = VREF × 2` y disparo de `FLT = LOW` en sobrecorriente/sobretemperatura.
  - `VMOT < 8,2 V` (subtensión) o `VMOT > 45 V` (sobretensión).

## Qué quedó más flojo y vueltas de mejora
- **Vuelta 1**: `6 088` tris, `10` mallas, `296 kB`, CUMPLE a la primera.
- **Más flojo**: no se incluyó el condensador electrolítico externo de `VMOT` (va aparte en la placa portadora / RAMPS) ni las letras de cada pin en la cara superior. El PDF de TI DRV8825 no se pudo verificar con `verificar.py` por falta de `pdftotext`.
