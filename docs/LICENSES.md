# Licencias de dependencias

Comprobadas el 23-12-2026 en PyPI, npm, GitHub y Anaconda. Quien añade una dependencia añade su fila.
Agent3D es AGPL-3.0-only con los términos de [NOTICE.md](../NOTICE.md); lo que aquí figura como «Propio» lleva esa licencia. Las de terceros se repasaron paquete a paquete el 28-12-2026, según lo que declara cada uno.

## Se distribuyen o se importan
| Dependencia | Licencia | Uso |
|---|---|---|
| build123d | Apache-2.0 | Geometría B-Rep |
| nanocct (OpenCascade) | Apache-2.0 el binding; incluye OCCT (LGPL-2.1 con excepción) y bibliotecas permisivas | Núcleo CAD, enlazado como biblioteca aparte |
| Dentro de nanocct: FreeImage, FreeType, libjpeg, libtiff, libpng, zlib y otras | FreeImage: FIPL, que no es compatible con la GPL (sus autores también lo ofrecen con GPL-2.0 y GPL-3.0); el resto, permisivas. NOTICE.md permite expresamente la combinación | Imágenes y letras de OpenCascade. Sus textos van en `nanocct-*.dist-info/licenses` |
| Entorno de ejecución de Visual C++ | De Microsoft, redistribuible | Lo piden nanocct, mujoco, coacd y lib3mf |
| ocpsvg 0.8.0 | Apache-2.0: lo dicen su archivo LICENSE y su repositorio; los metadatos del paquete no | Llega con build123d |
| certifi | MPL-2.0 | Certificados para descargar |
| Las demás que llegan con las de esta tabla | MIT, BSD, Apache-2.0 o PSF | El instalador reúne sus textos en `licencias` |
| mujoco | Apache-2.0 | Dinámica |
| coacd | MIT | Descomposición convexa |
| python-fcl | BSD | Detección de choques |
| trimesh | MIT | Mallas |
| manifold3d | Apache-2.0 (PyPI no la declara) | Booleanas de mallas |
| fastapi, mcp, pydantic | MIT | API y herramientas |
| httpx | BSD-3-Clause | Descarga verificada de OrcaSlicer |
| uvicorn, numpy, scipy, networkx | BSD-3-Clause | Servidor y cálculo |
| pillow | MIT-CMU | Imágenes |
| three, three-mesh-bvh (también en `modelos/`), react, zustand, motion, uplot, vite, vitest | MIT | Interfaz |
| typescript | Apache-2.0 | Compilación |
| cryptography (ya llegaba con `mcp`) | Apache-2.0 o BSD-3-Clause | Certificado propio de la página del móvil |
| pywin32 (llega con `mcp` en Windows) | PSF | COM con SolidWorks, en un proceso aparte |
| avr8js 0.21.1 | MIT (npm y su archivo LICENSE) | Emulador del Arduino Uno, en un proceso aparte de Node |
| @phosphor-icons/react | MIT | Iconos |
| @mediapipe/tasks-vision 0.10.35 | Apache-2.0 | Reconocer las manos en el navegador, en el taller de gestos; su WebAssembly (unos 11 MB) va en la compilación de la web |
| Archivo, Spline Sans Mono | OFL-1.1 | Tipografías |

## Imágenes y modelos de la demo en vivo
Todos de Poly Haven, CC0 1.0 (dominio público, sin obligación de citar; comprobado el 23-12-2026 en https://polyhaven.com/license). Van reducidos en `frontend/src/plugins/scenes/library/` (unos 13 MB en total; se descargan solo al abrir la demo y solo los que usa ese lugar). `scripts/biblioteca.py` prepara los nuevos a partir de sus originales. La ficha de cada objeto repite su licencia y su origen. La mano, la manga, los tablones, los listones y el resto de formas son propios.

| Recurso | Licencia | Uso |
|---|---|---|
| https://polyhaven.com/a/teak_veneer | CC0 1.0 | Madera del banco |
| https://polyhaven.com/a/cherry_veneer | CC0 1.0 | Madera de tacos y calzo |
| https://polyhaven.com/a/painted_brick | CC0 1.0 | Pared (color cambiado) |
| https://polyhaven.com/a/artist_workshop | CC0 1.0 | Luz HDR del taller |
| https://polyhaven.com/a/flathead_screwdriver | CC0 1.0 | Destornillador |
| https://polyhaven.com/a/measuring_tape_01 | CC0 1.0 | Cinta métrica |
| https://polyhaven.com/a/medical_tape | CC0 1.0 | Rollo de cinta |
| https://polyhaven.com/a/combination_wrench | CC0 1.0 | Llaves |
| https://polyhaven.com/a/cross_pein_hammer | CC0 1.0 | Martillo |
| https://polyhaven.com/a/hand_plane_no4 | CC0 1.0 | Cepillo |
| https://polyhaven.com/a/industrial_pipe_lamp | CC0 1.0 | Lámpara |
| https://polyhaven.com/a/metal_toolbox | CC0 1.0 | Caja de herramientas |
| https://polyhaven.com/a/small_oil_can_01 | CC0 1.0 | Aceitera |
| https://polyhaven.com/a/oil_tin | CC0 1.0 | Lata |
| https://polyhaven.com/a/potted_plant_04 | CC0 1.0 | Planta |
| https://polyhaven.com/a/handsaw_wood | CC0 1.0 | Serrucho |
| https://polyhaven.com/a/adjustable_wrench | CC0 1.0 | Llave inglesa |
| https://polyhaven.com/a/pliers | CC0 1.0 | Alicates |
| https://polyhaven.com/a/vintage_hand_drill | CC0 1.0 | Berbiquí |
| https://polyhaven.com/a/rusted_hacksaw | CC0 1.0 | Sierra de arco |
| https://polyhaven.com/a/oak_veneer_01 | CC0 1.0 | Tablero del escritorio |
| https://polyhaven.com/a/painted_plaster_wall | CC0 1.0 | Pared del escritorio y de la sala, y encimera de la cocina |
| https://polyhaven.com/a/lythwood_room | CC0 1.0 | Luz HDR del escritorio, de día |
| https://polyhaven.com/a/hotel_room | CC0 1.0 | Luz HDR del escritorio, de noche |
| https://polyhaven.com/a/desk_lamp_arm_01 | CC0 1.0 | Flexo |
| https://polyhaven.com/a/alarm_clock_01 | CC0 1.0 | Despertador |
| https://polyhaven.com/a/binder_notebook | CC0 1.0 | Cuadernos |
| https://polyhaven.com/a/book_encyclopedia_set_01 | CC0 1.0 | Libros |
| https://polyhaven.com/a/stationery_supplies | CC0 1.0 | Portalápices, lápices, bolígrafos y goma |
| https://polyhaven.com/a/office_notepads | CC0 1.0 | Notas adhesivas y bloc |
| https://polyhaven.com/a/standing_picture_frame_01 | CC0 1.0 | Portarretratos |
| https://polyhaven.com/a/clipboard | CC0 1.0 | Portapapeles |
| https://polyhaven.com/a/hanging_picture_frame_01 | CC0 1.0 | Cuadro |
| https://polyhaven.com/a/long_white_tiles | CC0 1.0 | Azulejo de la cocina |
| https://polyhaven.com/a/laminate_floor_02 | CC0 1.0 | Suelo de la cocina |
| https://polyhaven.com/a/bananas | CC0 1.0 | Plátanos |
| https://polyhaven.com/a/croissant | CC0 1.0 | Cruasán |
| https://polyhaven.com/a/food_apple_01 | CC0 1.0 | Manzana |
| https://polyhaven.com/a/food_lime_01 | CC0 1.0 | Lima |
| https://polyhaven.com/a/brass_pan_01 | CC0 1.0 | Sartén |
| https://polyhaven.com/a/jug_01 | CC0 1.0 | Jarra |
| https://polyhaven.com/a/pot_enamel_01 | CC0 1.0 | Olla |
| https://polyhaven.com/a/vintage_electric_kettle | CC0 1.0 | Hervidor |
| https://polyhaven.com/a/wooden_bowl_01 | CC0 1.0 | Cuenco |
| https://polyhaven.com/a/wooden_cutting_board | CC0 1.0 | Tabla de cortar |
| https://polyhaven.com/a/wooden_spoon | CC0 1.0 | Cuchara de madera |
| https://polyhaven.com/a/herringbone_parquet | CC0 1.0 | Suelo de la sala |
| https://polyhaven.com/a/sofa_02 | CC0 1.0 | Sofá |
| https://polyhaven.com/a/modern_arm_chair_01 | CC0 1.0 | Sillón |
| https://polyhaven.com/a/modern_wooden_cabinet | CC0 1.0 | Aparador |
| https://polyhaven.com/a/wooden_bookshelf_worn | CC0 1.0 | Estantería |
| https://polyhaven.com/a/throw_pillows_01 | CC0 1.0 | Cojines |
| https://polyhaven.com/a/side_table_01 | CC0 1.0 | Mesita |
| https://polyhaven.com/a/Ottoman_01 | CC0 1.0 | Puf |
| https://polyhaven.com/a/potted_plant_01 | CC0 1.0 | Planta de interior |
| https://polyhaven.com/a/fancy_picture_frame_01 | CC0 1.0 | Cuadro clásico |
| https://polyhaven.com/a/ceramic_vase_01 | CC0 1.0 | Jarrón |
| `modelos/componentes/{arduino-*,esp32-*,lidar-d500,hc-sr04,sharp-gp2y0a21,ir-obstacle-fc51,line-tcrt5000,pir-hc-sr501,dht22,light-ldr,imu-mpu6050,limit-switch,mg90s,mg996r,sg90,lcd1602-i2c,pila-aa,portapilas-1,portapilas-2,portapilas-4,motor-130,l298n,motor-n20-encoder,motor-jgb37-520,encoder-ky040,humedad-suelo-capacitivo,humedad-suelo-resistivo,nivel-agua,gas-mq2,llama,microfono,joystick-ky023,hall-a3144,vibracion-sw420,dht11,ventilador-4010,bomba-agua,portapilas-18650,lipo-2s,interruptor,driver-a4988,driver-uln2003,paso-a-paso-28byj48,nema17,motor-brushless-2212,esc-30a,solenoide-jf0530b,motor-tt,rele-modulo,zumbador,teclado-4x4,regulador-lm2596,cargador-tp4056,bmp280,sht31,ina219,color-tcs34725,rtc-ds3231,vl53l0x,ds18b20,hx711,celda-carga-5kg,oled-ssd1306,tm1637,neopixel-anillo,gps-neo6m,bluetooth-hc05,rfid-rc522}` | Propio (hecho con agy) | Componentes electrónicos |
| `modelos/laser` | Propio (hecho con agy) | Cortadora láser |
| `modelos/haas`, `modelos/componentes/stm32-bluepill` | Propio (hecho con agy) | Fresadora vertical inspirada en una Haas VF-2, sin su logotipo, y placa Blue Pill |
| `modelos/objetos/laptop` | Propio (hecho con agy) | Portátil |
| `modelos/objetos/rug` | Propio (hecho con agy) | Alfombra |
| `modelos/objetos/window` | Propio (hecho con agy) | Ventana |
| `modelos/objetos/curtains` | Propio (hecho con agy) | Cortinas |
| `modelos/objetos/tv` | Propio (hecho con agy) | Televisor |
| `modelos/objetos/floor_lamp` | Propio (hecho con agy) | Lámpara de pie |
| `modelos/objetos/faucet` | Propio (hecho con agy) | Grifo |
| `modelos/objetos/sink` | Propio (hecho con agy) | Fregadero |
| `modelos/objetos/microwave` | Propio (hecho con agy) | Microondas |
| `modelos/objetos/wall_cabinet` | Propio (hecho con agy) | Armario de pared |
| `modelos/objetos/fridge` | Propio (hecho con agy) | Nevera |
| `modelos/objetos/mug` | Propio (hecho con agy) | Taza |
| `modelos/objetos/mouse` | Propio (hecho con agy) | Ratón |
| `modelos/objetos/keyboard` | Propio (hecho con agy) | Teclado |
| `modelos/objetos/monitor` | Propio (hecho con agy) | Monitor |

## Jardín de la Demo

Comprobado el 24-12-2026. El jardín reutiliza la teca ya procesada del taller. No requiere originales adicionales.

| Archivo o recurso | Licencia | Uso |
|---|---|---|
| [teak.webp](https://polyhaven.com/a/teak_veneer) | CC0 1.0 | Tablones y listones |
| [madera_nor.webp](https://polyhaven.com/a/teak_veneer) | CC0 1.0 | Relieve de la veta |
| [clara.webp](https://polyhaven.com/a/cherry_veneer) | CC0 1.0 | Calzo del diseño |
| [sky.ts](../frontend/src/plugins/scenes/library/sky.ts) | MIT, obra original | Cielo, luz, piedra, madera y distribución |
| [planting.ts](../frontend/src/plugins/scenes/places/builders/planting.ts) | MIT, obra original | Árbol, hiedra, césped y flores generados al abrir |
| [pets.ts](../frontend/src/plugins/scenes/library/actors/pets.ts) | MIT, obra original | Piel, esqueleto y poses del atigrado y del collie |
| [gardener.ts](../frontend/src/plugins/scenes/library/actors/gardener.ts) | MIT, obra original | Costura por secciones, huesos y movimiento de la jardinera |
| [cast.ts](../frontend/src/plugins/scenes/library/actors/cast.ts) | MIT, obra original | Recorridos y comportamiento |
| [preview.ts](../frontend/src/plugins/scenes/library/preview.ts) | MIT, obra original | Miniaturas generadas con las mallas del catálogo |
| [Catalog.tsx](../frontend/src/plugins/scenes/demo/Catalog.tsx) | MIT, obra original | Selección y colocación |
| [made.ts](../frontend/src/plugins/scenes/library/made.ts) | MIT, obra original | Modelos generados en milímetros |

## Modelos que se descargan con permiso (no van en el repo)
| Modelo | Licencia | Cómo se usa |
|---|---|---|
| MediaPipe Hand Landmarker float16-1, 7,8 MB | Apache-2.0, según su ficha | `gestures.install_model` lo baja de Google una vez, con sha256 fijo en `plugins/gestures/model.lock.json`, a `~/Agent3D/herramientas` |

## Lo que va dentro del instalador de Windows
Además de las bibliotecas de arriba: Python (PSF-2.0) y Node.js (MIT, con avisos de terceros). Sus textos se copian en la carpeta de licencias al construirlo (`scripts/instalador/construir.py`).

## Programas externos (nunca se importan ni se incluyen en el repo)
| Programa | Licencia | Cómo se usa |
|---|---|---|
| ngspice 46 (biblioteca compartida que trae KiCad 10.0.4) | Sin confirmar: hay que comprobar la licencia que declara su distribución antes de redistribuirla | programa externo, no incluido; se carga con ctypes y se ejecuta en un proceso aparte |
| `kicad-cli` y los modelos 3D de KiCad 10 | KiCad: GPL-3.0-or-later. Modelos: CC-BY-SA 4.0 con la excepción de KiCad para usarlos en diseños; falta releerla antes de repartir nada que los lleve dentro | programa externo, no incluido; se ejecuta en un proceso aparte. Los modelos se leen del KiCad instalado y no se copian al repositorio ni al proyecto |
| Gmsh 4.15.0 | GPL-2.0-or-later (conda-forge) | Proceso aparte, intercambio por archivos |
| CalculiX 2.24 | GPL-2.0-or-later (conda-forge) | Proceso aparte, intercambio por archivos |
| zstd 1.5.2 | BSD-3-Clause (conda-forge) | Proceso aparte; solo descomprime los paquetes anteriores |
| SolidWorks (el instalado por el usuario) | Comercial, de Dassault Systèmes; la licencia es del usuario | Se abre por COM, oculto y en solo lectura. Nada suyo se incluye: ni sus ejemplos ni su geometría |
| OrcaSlicer 2.5.4 | AGPL-3.0 | Proceso aparte; se detecta el instalado antes de ofrecer descargarlo |
| esp-emu 1.6.0, versión WebAssembly | Apache-2.0: lo dicen el repositorio, el archivo LICENSE y el `package.json` que van dentro del paquete | Proceso aparte de Node; descarga oficial con sha256 fijo en `plugins/firmware/tools.lock.json` |
| arduino-cli 1.6.1 | GPL-3.0 | Proceso aparte; se detecta el instalado antes de ofrecer descargarlo, con sha256 fijo en `plugins/firmware/arduino.lock.json` |
| Núcleo `arduino:avr` 1.8.6, con avr-gcc | LGPL-2.1 el núcleo; GPL-3.0 con excepción de biblioteca el compilador | Los descarga arduino-cli de los servidores de Arduino, que comprueba sus sumas |
| STM32-Bluepill-emu, commit `1ac029b` | MIT | Proceso aparte de Node; solo su núcleo en WebAssembly, con su `LICENSE` y sha256 fijo en `plugins/firmware/stm32.lock.json` |
| stm32-emu 2.1.0 (danish9661) | MIT | Proceso aparte de Node; se baja de npm con sha256 fijo en `plugins/firmware/stm32.lock.json`. Solo su núcleo en WebAssembly, su `LICENSE` y las descripciones de registros del F401 y el F411 |
| xPack GNU Arm Embedded GCC 14.2.1-1.1, recortado a Cortex-M3 y M4F | GPL-3.0 GCC y binutils, con la excepción de biblioteca de GCC; el resto, en `distro-info/licenses` | Proceso aparte. Lo distribuye Agent3D en su publicación `compiladores-stm32-1`, sin modificar ningún archivo, con las licencias, una nota de lo que se quitó y al lado el código fuente de Arm y los guiones y parches de xPack (GPL-3.0, sección 6d). Lo hace `scripts/compiladores/stm32.py`. **Mientras esa publicación exista, el código fuente tiene que seguir ahí** |
| Soporte de STM32 para Arduino (stm32duino) 3.1.0 | LGPL-2.1, BSD, Apache-2.0 y MIT; los archivos USB de ST son SLA0044, que no es libre y no deja redistribuirlos con licencia libre | **No se redistribuye.** Se baja del oficial, con permiso y sha256 fijo, y se recorta en el equipo |
| GCC de Espressif 14.2.0_20260121 para ESP32, S3, C3 y P4, recortado | GPL-3.0 GCC y binutils, con la excepción de biblioteca de GCC; el resto, en `share/licenses` | Proceso aparte. Lo distribuye Agent3D en su publicación `compiladores-esp32-1`, sin modificar ningún archivo, con las licencias, una nota de lo que se quitó y al lado el código fuente de Espressif en su etiqueta exacta, el de las bibliotecas que lleva dentro, los guiones y la configuración (GPL-3.0, sección 6d). Lo hace `scripts/compiladores/esp32.py`. **Mientras esa publicación exista, el código fuente tiene que seguir ahí** |
| Bibliotecas de ESP32, S3, C3 y P4 para Arduino 3.3.11 (Espressif) | Unas cuarenta piezas: casi todas Apache-2.0 y MIT; la de Zigbee (ZBOSS) lleva licencia propia, que prohíbe descompilarla, y las de voz solo valen en chips de Espressif. El paquete no trae sus textos | **No se redistribuyen.** Se bajan del GitHub de Espressif, con permiso y sha256 fijo, y solo las del chip que se usa |
| Soporte de Arduino para ESP32 3.3.11 | LGPL-2.1 | **No se redistribuye.** Se baja del oficial, con permiso y sha256 fijo, y se recorta en el equipo |
| rp2040js 1.4.4 (Wokwi) | MIT | Proceso aparte de Node; se baja de npm con sha256 fijo en `plugins/firmware/pico.lock.json` |
| Memoria de arranque del RP2040 (`bootrom.ts`) | BSD-3-Clause, de Raspberry Pi, salvo sus rutinas de coma flotante (Mark Owen): solo para usarlas en un RP2040, o GPL-2.0 | **No se redistribuye**, por esa parte. Se baja del repositorio de rp2040js, en un commit y con sha256 fijos |
| Soporte de Arduino para RP2040 (arduino-pico) 6.5.0, con el Pico SDK | LGPL-2.1; el SDK, BSD-3-Clause, y cada biblioteca la suya | **No se redistribuye.** Se baja del oficial, con permiso y sha256 fijo, y se recorta en el equipo |
| pico-quick-toolchain 5.0.0: GCC, picotool y Python 3.7 | GPL-3.0 GCC y binutils, con la excepción de biblioteca de GCC; BSD-3-Clause picotool; PSF Python | Proceso aparte. **No se redistribuye.** Se baja del oficial y GCC se recorta en el equipo |
| esptool 5.3.1 | GPL-2.0 o posterior | Proceso aparte. **No se redistribuye.** Se baja del oficial solo el trozo con `esptool.exe` y su licencia |
| Adafruit BMP280 3.0.0 | MIT | Biblioteca de Arduino; la descarga arduino-cli para que compilen los programas de sus componentes. Va dentro de los programas de prueba ya compilados |
| Adafruit SHT31 2.2.2, INA219 1.2.3, TCS34725 1.4.4, GFX 1.13.0, SSD1306 2.5.17 | BSD | Biblioteca de Arduino; la descarga arduino-cli para que compilen los programas de sus componentes. Va dentro de los programas de prueba ya compilados |
| Adafruit BusIO 1.17.4 y RTClib 2.1.4 | MIT | Biblioteca de Arduino; la descarga arduino-cli para que compilen los programas de sus componentes. Va dentro de los programas de prueba ya compilados |
| Adafruit Unified Sensor 1.1.15 | Apache-2.0 | Biblioteca de Arduino; la descarga arduino-cli para que compilen los programas de sus componentes. Va dentro de los programas de prueba ya compilados |
| VL53L0X 1.3.1 (Pololu) | La de su paquete (LICENSE.txt), permisiva con partes de ST | Biblioteca de Arduino; la descarga arduino-cli para que compilen los programas de sus componentes. Va dentro de los programas de prueba ya compilados |
| OneWire 2.3.8, DallasTemperature 4.0.6 y HX711 0.6.6 | MIT | Biblioteca de Arduino; la descarga arduino-cli para que compilen los programas de sus componentes. Va dentro de los programas de prueba ya compilados |
| MFRC522 1.4.12 | Unlicense (dominio público) | Biblioteca de Arduino; la descarga arduino-cli para que compilen los programas de sus componentes. Va dentro de los programas de prueba ya compilados |
| TM1637 1.2.0 y Adafruit NeoPixel 1.15.5 | LGPL-3.0 | Biblioteca de Arduino; la descarga arduino-cli para que compilen los programas de sus componentes. Va dentro de los programas de prueba ya compilados |
| TinyGPSPlus 1.0.3 | LGPL-2.1-or-later | Biblioteca de Arduino; la descarga arduino-cli para que compilen los programas de sus componentes. Va dentro de los programas de prueba ya compilados |
| Servo 1.3.0 | LGPL-2.1-or-later | Biblioteca de Arduino; la descarga arduino-cli |
| LiquidCrystal I2C 1.1.2 | Sin licencia declarada en su paquete | La descarga arduino-cli para que compilen los programas que ya la usan. Ni su código ni un binario que la lleve se incluyen en el repositorio: el ejemplo usa `pantalla.h`, propia |

Las bibliotecas que acompañan a Gmsh y CalculiX, con su versión, licencia y sha256, están en `backend/agent3d/plugins/fea/tools.lock.json`; al instalarlos se copian sus textos de licencia y un `ORIGEN.txt`.

El paquete de esp-emu lleva dentro la ROM de los chips y bibliotecas de terceros, y no trae una lista de avisos aparte. Para usarlo basta; antes de redistribuirlo con Agent3D habría que pedírsela a Espressif.

`backend/tests/firmware/prueba_e0.*` son programas de prueba ya compilados a partir de `prueba_e0.ino`. Contienen el núcleo de Arduino y la biblioteca Servo (LGPL-2.1) y, el de ESP32, partes de ESP-IDF (Apache-2.0). Lo mismo vale para `backend/tests/electronics/banco.uno.hex`, para `backend/tests/electronics/esp32.esp32.bin.gz` (núcleo de Arduino para ESP32, LGPL-2.1, y ESP-IDF, Apache-2.0) y para el programa ya compilado que va dentro de `examples/electronica-servo/electronica-servo.a3d`; su código está al lado.

Mantenerlos como procesos separados reduce el alcance de sus licencias, pero esto no es asesoría legal: si Agent3D se distribuye o se ofrece como servicio, conviene que lo revise un profesional.
