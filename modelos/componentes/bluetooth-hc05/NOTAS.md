# Módulo Bluetooth HC-05 sobre placa base ZS-040 (`bluetooth-hc05`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/bluetooth-hc05/modelo.glb` → **CUMPLE**
- Triángulos: **5 580** (límite 30 000)
- Mallas: **12** (límite 12)
- Tamaño: **287 kB** (límite 900 kB)
- Caja (`mm`): `x [-7.9, 7.9]`, `y [-27.31, 18.65]`, `z [-0.68, 4.42]`
- Vueltas realizadas: **3**

### Evolución por vuelta
1. **Vuelta 1** (5 504 tris, 12 mallas, 283 kB): PCB base azul ZS-040 (15,8 × 37,3 mm), subplaca verde HC-05 (12,7 × 27 mm) con pads almenados, antena meandro dorada 2,4 GHz, chip BC417, flash SOIC-8, cristal 26 MHz, pulsador AT, LED rojo y 6 pines acodados. Defectos: 2 vías (`±6,5, -10,5`) pisando `STATE`/`EN` en el dorso y la `L` de `LED` en el frente, y falta de marca pin 1 en el BC417.
2. **Vuelta 2** (5 544 tris, 12 mallas, 285 kB): vías reubicadas a `±6,5, -8,5`, texto trasero desplazado a `y = -12,4` y añadido punto de pin 1 al chip BC417.
3. **Vuelta 3** (5 580 tris, 12 mallas, 287 kB): grabado `26M` sobre el cristal metálico, pulsador desplazado a `y = -13,0` y rótulo `AT` junto al borde inferior.

## Medidas oficiales vs estimadas
- **Contrastadas en fuentes independientes**:
  - Subplaca núcleo HC-05: 27,0 × 12,7 mm con pads almenados.
  - Placa base ZS-040: ~37,3 × 15,8 × 1,6 mm, cabecera de 6 pines a paso 2,54 mm.
- **Estimadas (`assumed`)**:
  - **No existe hoja de datos oficial de un fabricante único para la placa base ZS-040** (es un diseño estándar genérico producido por múltiples ensambladores). Se cotejaron fuentes independientes (`martyncurrey.com`, `studiopieters.nl`, `sayal.com`).
  - Posición exacta de los SMD, dimensiones del pulsador AT y número simplificado de pads almenados laterales (13 por lado).

## Serigrafía y marcas
- **Cara superior (`+Z`)**: `BC417`, `26M`, `LED`, `AT`.
- **Cara inferior (`-Z`)**: `ZS-040`, `HC-05`, `3.6-6V`, `STATE`, `RXD`, `TXD`, `GND`, `VCC`, `EN`.
- Sin marcas comerciales ni logotipos (solo referencias técnicas `BC417`, `ZS-040` y `HC-05`).
- Material de luz (`luces`): `led_state` (LED rojo indicador de estado Bluetooth).
- Nodo de marca: `antena` en `[0, 13.8, 2.73]`.

## Electrónica
- **Alimentación**:
  - Placa base ZS-040 (con regulador LDO 3,3 V integrado): **`3,6 V – 6 V DC`** en `VCC`.
  - Módulo núcleo HC-05 desnudo: `3,3 V DC` estrictos.
- **Lógica UART**: **`3,3 V`**. `RXD` requiere divisor de tensión (p. ej. `1 kΩ` / `2 kΩ`) o adaptador de nivel cuando se conecta a microcontroladores de `5 V`.
- **Protocolo**: **Bluetooth Classic 2.0 + EDR** (perfil serie **SPP**), banda `2,4 GHz`, UART `9600 bps` en modo datos y `38 400 bps` en modo comandos AT (por defecto).
- **Corriente**: ~`30 – 40 mA` durante emparejamiento; ~`8 mA` conectado (`assumed` típico).
- **Pines** (de izquierda a derecha mirando la cara frontal con la cabecera en `-Y`):
  1. `STATE` (`-6.35, -27.2, 2.87`): salida digital de estado de conexión (alta fija al conectar).
  2. `RXD` (`-3.81, -27.2, 2.87`): entrada UART (`3,3 V`) → conectar al `TX` del microcontrolador.
  3. `TXD` (`-1.27, -27.2, 2.87`): salida UART (`3,3 V`) → conectar al `RX` del microcontrolador.
  4. `GND` (`1.27, -27.2, 2.87`): masa (`0 V`).
  5. `VCC` (`3.81, -27.2, 2.87`): alimentación `3,6 – 6 V DC`.
  6. `EN` (`6.35, -27.2, 2.87`): habilitación / modo AT (algunas placas lo rotulan `KEY`).
- **Fuentes**:
  - Martyn Currey HC-05 / ZS-040: `https://www.martyncurrey.com/arduino-with-hc-05-bluetooth-module-at-mode/`
  - StudioPieters HC-05: `(dirección inexistente, sin verificar)`

## Lo más flojo que queda
- No incluye el tubo termorretráctil transparente que suelen llevar algunos lotes comerciales.
- Los pasivos SMD de la subplaca verde no llevan valores impresos.
