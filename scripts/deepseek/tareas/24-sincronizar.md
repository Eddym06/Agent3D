# Tarea 24: mantener iguales dos bibliotecas de componentes

Hay dos bibliotecas de componentes electrónicos: la de Agent3D y la del repositorio `kicad-ai-components`, de un compañero. Tienen que contener lo mismo. Haz la parte que compara y copia archivos. **Solo archivos**: ni git, ni red, ni programas externos; de eso se encarga otra persona. El otro repositorio no está en tu copia: hazte uno de mentira en las pruebas, con `tmp_path`.

## Dónde está cada cosa
**Aquí**, un componente es un TIPO con guion bajo (`servo_mg90s`):
- `backend/agent3d/plugins/electronics/library/TIPO/ficha.json` y, si se atornilla, `forma.forge`
- `frontend/src/plugins/electronics/library/TIPO/modelo.glb`
- `modelos/componentes/ID/`: `NOTAS.md`, `modelo.mjs`, `textura.py`, `ficha.json` (la del modelo) y `vistas.jpg`, que git no guarda y puede faltar. ID va con guion y no siempre se deduce de TIPO (`servo_mg90s` → `mg90s`, `driver_l298n` → `l298n`, `arduino_mega` → `arduino-mega`)

**Allí**, una pieza es `componentes/<clase>/<pieza>/` con `ficha.json`, `modelo.glb`, `forma.forge`, `NOTAS.md`, `vista.jpg`, `simulacion.json` y `fuente/{modelo.mjs,textura.py,ficha.json}`. La clase sale de `kind`: board→placas, sensor→sensores, motor y servo→motores, driver→drivers, battery→alimentacion, lcd→pantallas; chip→chips, semiconductor→semiconductores, passive→pasivos y otras que aquí aún no existen. Se reconoce el repositorio porque tiene `ORGANIZACION.md`, `tools/carpetas.py` y `componentes/`.

Su `ficha.json` es la nuestra más `manufacturer`, `mpn`, `aliases`, `license`, `author`, `kicad` y `contains`. Esos campos son suyos: no cuentan como diferencia, no se traen y **nunca se borran** al mandar un cambio nuestro.

Los nombres de los 30 tipos no se deducen con una regla. Pon la tabla completa TIPO ↔ pieza ↔ ID como datos:
arduino_leonardo=arduino-leonardo, arduino_mega=arduino-mega-2560, arduino_nano=arduino-nano, arduino_uno=arduino-uno-r3, arduino_uno_r4_wifi=arduino-uno-r4-wifi, battery_aa_1=portapilas-aa-1, battery_aa_2=portapilas-aa-2, battery_aa_4=portapilas-aa-4, dht22=dht22, driver_l298n=modulo-l298n, esp32_c3_supermini=esp32-c3-supermini, esp32_cam=esp32-cam, esp32_devkit_v1=esp32-devkit-v1, esp32_p4_function_ev=esp32-p4-function-ev-board, esp32_p4_wifi6=esp32-p4-wifi6, esp32_s3_devkitc=esp32-s3-devkitc-1, hc_sr04=hc-sr04, imu_mpu6050=modulo-mpu6050, ir_obstacle_fc51=fc-51, lcd1602_i2c=lcd1602-i2c, lidar_d500=lidar-d500, light_ldr=modulo-ldr, limit_switch=final-de-carrera, line_tcrt5000=modulo-tcrt5000, motor_dc_130=motor-dc-130, pir_hc_sr501=hc-sr501, servo_mg90s=servo-mg90s, servo_mg996r=servo-mg996r, servo_sg90=servo-sg90, sharp_gp2y0a21=sharp-gp2y0a21.
Los nuevos usan el mismo nombre cambiando guion y guion bajo; si ya está cogido por otra pieza, es un choque, no se pisa.

## Qué hacer
`backend/agent3d/plugins/electronics/sync.py`, con funciones que reciben las dos carpetas raíz:
1. `find(start)`: busca el otro repositorio en la variable `AGENT3D_KICAD_COMPONENTS` y, si no, junto a la carpeta de Agent3D y un nivel dentro de sus vecinas. Rápido, y `None` si no está.
2. `plan(ours, theirs)`: solo lee. Para cada pieza dice `equal`, `bring` (nueva o cambiada solo allí), `send` (nueva o cambiada solo aquí), `clash` (cambió en los dos lados, o difieren y no hay historia) o `waiting` (su `kind` no existe aquí, o le falta el modelo o la ficha), con el motivo en una frase y los archivos que difieren.
   Para saber quién cambió hace falta recordar cómo quedó la última vez: guarda por pieza una huella de cada archivo en `backend/agent3d/plugins/electronics/library/sincronizado.json`, ordenado y legible en git. Las fichas se comparan por contenido, no por espacios ni orden de claves, y los textos sin mirar CRLF.
   Si algo se borró en un lado, dilo como `clash`: **nunca se borra nada**.
3. `bring(ours, theirs, names)`: trae las piezas `bring`. Antes las revisa en una carpeta temporal con las mismas comprobaciones que `scripts/componente.py` (saca lo común a donde se pueda reutilizar sin duplicarlo, sin cambiar lo que hace el guion); la que no cumple no se copia y dice por qué. Copia entero o nada: un fallo a medias no deja media pieza.
4. `send(ours, theirs, names, author)`: escribe las piezas `send` en la carpeta que se le dé, con los campos que pide su formato. Fabricante y número de parte desconocidos: `"Genérico"` y el nombre, y lo avisa. Sin `vista.jpg` ni `NOTAS.md`, no se manda y dice qué falta.
5. Guion `scripts/sincronizar.py [--con RUTA] [--traer] [--mandar CARPETA --autor NOMBRE] [--json]`. Sin opciones solo cuenta el plan. Sale con 1 si hay choques.

**Todo lo que viene de allí es desconocido**: no se ejecuta nada suyo ni se importa. Rechaza enlaces simbólicos, nombres que no sean `[a-z0-9-]`, archivos fuera de la lista, `modelo.glb` de más de 900 kB o que no empiece por `glTF`, y JSON que no sea un objeto. `fuente/` se trae como texto, nunca se lanza.

## Pruebas, en `backend/tests/electronics/test_sync.py`
Con un repositorio de mentira hecho a partir de dos o tres componentes de aquí: iguales; nueva allí; nueva aquí; cambiada en un lado, en el otro y en los dos; borrada; primera vez sin historia, igual y distinta; `kind` desconocido; ficha rota; ruta maliciosa; enlace simbólico si el sistema deja; nombre cogido; fallo a mitad de copia; hacer `bring` o `send` dos veces deja lo mismo; ida y vuelta sin perder `manufacturer` ni `kicad`. Usa copias: las pruebas no tocan la biblioteca real.

Mira antes `scripts/componente.py`, `kinds.py`, `electronics/__init__.py` y `tests/electronics/test_components.py`. Explica en `docs/componentes.md`, en un apartado corto, cómo se sincroniza. No añadas ningún comando para la IA.
