# Raspberry Pi Pico (RP2040)

## Verificación
- `node modelos/ver-componente.mjs modelos/componentes/raspberry-pi-pico/modelo.glb`: **CUMPLE** (`fallos: []`).
- Presupuesto: **14 118 triángulos**, **12 mallas**, **775 kB** (topes: 30 000 / 12 / 900 kB).
- `verificar.py` sobre `datos-oficiales/raspberry-pi-pico.json`: **18/18 citas enteras** (0 a medias, 0 no halladas, 0 direcciones sin abrir).
- Caja envolvente: `[-10.65, -25.5, -8.5]` a `[10.65, 26.8, 3.88]` mm.

## Medidas y fuentes
- **Placa**: 21,0 × 51,0 × 1,0 mm, paso 2,54 mm, filas separadas 17,78 mm (`X = ±8.89`), 4 agujeros de montaje Ø2,1 mm en `(±5,7, ±23,5)`. Referencia: [pico-datasheet.pdf](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf) (nota: el PDF no se pudo verificar automáticamente por falta de `pdftotext` en el equipo).
- **Orden de los 40 pines y SWD**: [pico.pinout.xyz](https://pico.pinout.xyz/) y [documentación oficial Raspberry Pi](https://www.raspberrypi.com/documentation/microcontrollers/pico-series.html).
  - Izquierda (pines 1..20, desde Micro-USB `+Y` hacia `-Y`): `GP0`, `GP1`, `GND`, `GP2`, `GP3`, `GP4`, `GP5`, `GND2`, `GP6`, `GP7`, `GP8`, `GP9`, `GND3`, `GP10`, `GP11`, `GP12`, `GP13`, `GND4`, `GP14`, `GP15`.
  - Derecha (pines 40..21, desde Micro-USB `+Y` hacia `-Y`): `VBUS`, `VSYS`, `GND7`, `3V3_EN`, `3V3`, `ADC_VREF`, `GP28`, `AGND`, `GP27`, `GP26`, `RUN`, `GP22`, `GND6`, `GP21`, `GP20`, `GP19`, `GP18`, `GND5`, `GP17`, `GP16`.
  - Depuración SWD (1×3 en `-Y`): `SWCLK`, `GND_SWD`, `SWDIO`.
- **Estimado**: posición exacta de SMD auxiliares (bobina SMPS, MLCC, resistencias de desacoplo) y largo de las tiras macho soldadas hacia `-Z` (8,5 mm desde cara inferior).

## Serigrafía y detalles incluidos
- Cara superior (`+Z`): `RP2040` sobre el QFN-56 girado 45°, `BOOTSEL` (debajo del pulsador móvil `boton_bootsel`), `SWD`. Sin marcas ni logotipos comerciales.
- Cara inferior (`-Z`): rótulos de los 40 pines legibles en el orden real (`3V3EN` sin guion bajo por compacidad).
- Luz `led_gp25` (material propio) para el LED de usuario interno en `GP25`.
- Botón `boton_bootsel` en nodo separado (recorrido `0..0,3 mm` en `-Z`).

## Lógica
- **Alimentación y regulador**:
  - `VBUS` (pin 40): 5 V desde el puerto USB Micro-B.
  - `VSYS` (pin 39): entrada de sistema de 2,0–5,0 V (1,8–5,5 V en hoja extendida) que alimenta el regulador buck-boost `RT6150B` hacia el carril `3V3` (pin 36, máx. recomendado `< 300 mA`).
  - `3V3_EN` (pin 37): llevarlo a `GND` apaga el regulador de 3,3 V y la placa entera.
  - `RUN` (pin 30): reinicio activo a nivel bajo del `RP2040`.
- **Periféricos y conexiones internas**:
  - `RP2040` dual-core ARM Cortex-M0+ hasta 133 MHz, 264 kB SRAM, 2 MB Flash QSPI.
  - Todos los GPIO funcionan a **3,3 V** (no toleran 5 V).
  - `GP25`: conectado al LED verde de usuario (`led_gp25`).
  - `GP24`: detección de alimentación `VBUS`.
  - `GP29` / `ADC3`: lectura de `VSYS / 3` mediante divisor.
  - `GP26`/`GP27`/`GP28`: canales analógicos `ADC0`/`ADC1`/`ADC2` (12 bits, referencia `ADC_VREF` / `AGND`).
  - Buses multiplexables por pin: `UART0`/`UART1`, `I2C0`/`I2C1`, `SPI0`/`SPI1`, `PWM0..7` (canales A/B).
- **Librerías habituales**: `arduino-pico` (Earle Philhower) o `Arduino Mbed OS RP2040` en Arduino IDE, `MicroPython` (`machine.Pin`, `ADC`, `PWM`, `I2C`, `SPI`), y C/C++ Pico SDK.
- **Casos a probar (incluidos fallos)**:
  - Encendido por `VBUS` (USB) y por `VSYS` (3,7 V LiPo / 5 V fuente externa).
  - Llevar `3V3_EN` a `GND` apaga el carril `3V3` y detiene `GP25`.
  - Llevar `RUN` a `GND` reinicia el firmware.
  - Conectar más de 3,3 V a un `GP*` debe marcar sobretensión / daño en GPIO.
  - Exceder 300 mA en `3V3` o alimentar por `SWD` (no tiene pin de alimentación).
  - Comprobar que `led_gp25` responde a escritura en `GP25` y no confunde con ningún pin del conector exterior.

## Qué quedó más flojo y vueltas de mejora
- **Vuelta 1**: `boton_bootsel` sufrió doble desplazamiento y flotaba junto al Micro-USB; `addSOIC` salió en cara inferior (`bot`) por defecto; Micro-USB apuntaba hacia `+X` en lugar de `+Y`; 1238 kB (>900 kB).
- **Vuelta 2**: corregidos `face: "top"` en Flash, `rotZ: Math.PI` en Micro-USB y origen `(0,0,0)` en `boton_bootsel`. Bajó a 934 kB; `BOOTSEL` quedaba tapado parcialmente por la bobina.
- **Vuelta 3**: `BOOTSEL` movido debajo del pulsador, pistas/vías y `curveSegs` optimizados: **775 kB, 14 118 tris, CUMPLE**.
- **Más flojo**: los bordes almenados (`castellated pads`) son pequeños bloques rectos en lugar de semitubos cóncavos; el PDF mecánico no se pudo comprobar con `verificar.py` por no tener `pdftotext`.
