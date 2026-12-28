# Encargo: datos oficiales de pines y cifras, ficha por ficha

Para cada tipo de tu lote, lee `backend/agent3d/plugins/electronics/library/TIPO/ficha.json` e investiga en internet de dónde sale de verdad cada dato.

## Orden de preferencia de las fuentes
1. Hoja de datos del fabricante del chip o de la pieza (Bosch, Sensirion, Texas Instruments, Analog Devices, ST, AMS/OSRAM, Allegro, Avia, Solomon Systech, Titan Micro, Worldsemi, NXP, u-blox...).
2. Si es una placa de un fabricante principal (Adafruit, SparkFun, Pololu, DFRobot, Seeed), su página o su guía.
3. Solo si es un módulo genérico sin fabricante (relé, teclado, motor N20, módulos KY...): saca las conexiones y lo que haga falta de una tienda o ficha de venta, y dilo con "origen": "tienda".

## Reglas que no se negocian
- **Abre cada dirección antes de anotarla.** Si no respondió o no la leíste, no existe para este encargo. La vez anterior 41 de 144 direcciones eran inventadas; esta vez se comprobarán todas una por una.
- Para cada dato anota la frase o la fila de tabla exacta que leíste (`cita`) y, en un PDF, la página.
- Si no lo encuentras, escribe "no encontrado". Eso es un resultado válido; inventar no.
- **No modifiques ninguna ficha, ni código, ni hagas nada con git.** Solo escribes en `modelos/componentes/datos-oficiales/`.
- No pases datos personales a ninguna web. No te registres, no inicies sesión, no ejecutes nada descargado.

## Qué entregar: un archivo `modelos/componentes/datos-oficiales/TIPO.json` por tipo
```json
{
  "tipo": "bmp280",
  "pines": [{"nombre": "VCC", "que_es": "...", "url": "https://...", "cita": "...", "pagina": 12, "origen": "fabricante"}],
  "cifras": [{"campo": "ruta del campo en ficha.json", "valor_ficha": 0, "valor_fuente": 0, "unidad": "mA", "url": "https://...", "cita": "...", "pagina": 1, "origen": "fabricante"}],
  "protocolo": [{"dato": "dirección I2C, registros, órdenes, tiempos...", "url": "https://...", "cita": "...", "pagina": 1}],
  "discrepancias": ["en qué contradice la fuente a la ficha actual"],
  "no_encontrado": ["..."]
}
```
`origen` es "fabricante", "placa" (fabricante principal de la placa) o "tienda".

## Lotes
1. bmp280, sht31, ina219, tcs34725, ds3231, vl53l0x, ds18b20, hx711, load_cell_5kg
2. oled_ssd1306, tm1637, neopixel_ring16, rfid_rc522, gps_neo6m, bluetooth_hc05, driver_a4988, driver_uln2003, esc_30a
3. stepper_28byj48, stepper_nema17, motor_brushless_2212, motor_n20_encoder, motor_jgb37_520, solenoid_jf0530b, water_pump, fan_4010, encoder_ky040
4. relay_module, buzzer_ky006, keypad_4x4, regulator_lm2596, charger_tp4056, rocker_switch, battery_18650_2, battery_lipo_2s, dht11
5. soil_capacitive, soil_resistive, water_level, gas_mq2, flame, sound_ky037, joystick_ky023, hall_a3144, vibration_sw420

Al terminar tu lote escribe `modelos/componentes/datos-oficiales/RESUMEN-lote-N.md`: qué encontraste, qué no y las discrepancias.
