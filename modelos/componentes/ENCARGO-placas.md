# Encargo: las placas que más se usan

Tu Arduino Uno quedó de primera y tu skill funciona: otra IA que no la conocía hizo con ella el servo MG996R. Ahora, las demás placas. Sigue `modelos/.agents/skills/componentes-electronicos/SKILL.md` **entera**: esta vez haces también la ficha electrónica y la `forma.forge`.

Trabaja solo en el grupo que te digan. Otro agy hace el otro grupo a la vez: no toques sus carpetas, ni el kit, ni la skill, ni ningún archivo común (pruebas, `docs/`, `library.ts`). Lo que le falte al kit, ponlo en tu `modelo.mjs`.

## Grupo A: Arduino
| TIPO | ID | Placa |
|---|---|---|
| `arduino_nano` | `arduino-nano` | Nano clásica, ATmega328P, con sus dos tiras macho soldadas hacia abajo |
| `arduino_mega` | `arduino-mega` | Mega 2560 R3 |
| `arduino_leonardo` | `arduino-leonardo` | Leonardo, ATmega32U4, con tiras hembra |
| `arduino_uno_r4_wifi` | `arduino-uno-r4-wifi` | Uno R4 WiFi, con su matriz de 12 × 8 LED y el módulo ESP32-S3 |

## Grupo B: ESP32
| TIPO | ID | Placa |
|---|---|---|
| `esp32_devkit_v1` | `esp32-devkit-v1` | ESP32 DevKit V1 de 30 pines con módulo WROOM-32 |
| `esp32_s3_devkitc` | `esp32-s3-devkitc` | ESP32-S3-DevKitC-1, 44 pines y dos USB-C |
| `esp32_c3_supermini` | `esp32-c3-supermini` | ESP32-C3 SuperMini |
| `esp32_cam` | `esp32-cam` | ESP32-CAM con su cámara OV2640 y ranura microSD |
| `esp32_p4_function_ev` | `esp32-p4-function-ev` | ESP32-P4-Function-EV-Board, la oficial de Espressif |
| `esp32_p4_wifi6` | `esp32-p4-wifi6` | Waveshare ESP32-P4-WIFI6: el P4 con un ESP32-C6-MINI-1 al lado para el Wi-Fi 6 (https://docs.waveshare.com/ESP32-P4-WIFI6) |

## Datos
- Mira fotos y el plano acotado de cada placa en la página del fabricante **antes** de dibujar. Puedes leer páginas web; no guardes nada de ellas en el repositorio ni instales nada.
- El **nombre, el orden y el sitio de cada pin** es lo que más importa: con ellos se cablea. Comprueba el orden en dos sitios. Un pin mal puesto es peor que un detalle feo.
- `source` solo con direcciones que hayas leído y que contengan esa cifra. Lo demás, `assumed`.
- Nombres de pin: los impresos. En las Arduino, `D0`…`D13` y `A0`…; en las ESP32, `GPIO0`…. Repetidos: `GND`, `GND2`, `GND3` (sin puntos), y únelos en `joined`.
- En la ficha electrónica: `kind: "board"`, `board` con el FQBN real de arduino-cli si lo conoces, `mass_g`, y en cada pin su `role`; `bus` en el I2C por defecto; `volts` en las salidas de alimentación. En los pines que solo son de entrada o que no conviene usar (arranque, flash), dilo en su `text`.
- Los pines que miran hacia abajo salen hacia -Z: ponles `"out": [0, 0, -1]`.

## Modelo
- Mismo nivel que el Uno: huecos de verdad en los conectores, blindaje metálico de los módulos con sus letras, antena de pista, botones en su nodo, textos legibles y **ningún rótulo tapado**. Nada de marcas ni logotipos; el nombre del chip sí.
- Color real de cada placa. Rugosidad de la máscara, 0,5 o más.
- Luces con material propio: `led_on`, y `led_l` si tiene LED de usuario.
- Hasta 70 000 triángulos, 24 mallas y 900 kB ya empaquetado. 3 vueltas como mínimo por placa.

## Al terminar cada placa
`ver-componente.mjs` y `scripts/componente.py TIPO` dicen **CUMPLE**, con el modelo ya empaquetado en `frontend/`. Python: `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python.exe`, desde la raíz de esta copia. Termina una antes de empezar la siguiente.

No hagas commit. No uses subagentes. No preguntes nada. Cierra solo lo que abras. Al acabar, di por cada placa: si cumple, cuánto pesa, en qué pines tienes dudas y lo peor que le queda.
