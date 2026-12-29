<!-- Texto de la publicación `compiladores-esp32-1`. Se publica solo con el visto bueno de la persona. -->
# Compiladores de ESP32 recortados para Agent3D

**No son los paquetes oficiales.** Son el [GCC de Espressif 14.2.0_20260121](https://github.com/espressif/crosstool-NG/releases/tag/esp-14.2.0_20260121) para Windows x64, al que Agent3D quitó archivos el 28-12-2026 para que ocupe menos. **Ningún archivo que queda está modificado.** Sirven para programar con Arduino el ESP32, el S3, el C3 y el P4; para otros chips hace falta el oficial.

| Para | Recortado | Oficial |
|---|---|---|
| ESP32 y ESP32-S3 | 28 MB | 414 MB |
| ESP32-C3 y ESP32-P4 | 37 MB | 706 MB |

Se quitaron las bibliotecas de los demás chips, las que llevan RTTI (Arduino compila sin él), picolibc, la cobertura, los manuales, lo que sirve para construir el propio GCC y dos DLL que ningún programa usa. El detalle está en `RECORTE.txt`, dentro de cada paquete, y lo hace [`scripts/compiladores/esp32.py`](https://github.com/Eddym06/Agent3D/blob/main/scripts/compiladores/esp32.py): con el paquete oficial, cualquiera puede repetirlo y obtener el mismo archivo.

Agent3D los descarga solo cuando hacen falta y pide permiso antes. No hay que bajar nada de aquí a mano. Si algo falla, avisa a Agent3D, no a Espressif.

## Licencias y código fuente
GCC y binutils son GPL-3.0; las bibliotecas de GCC llevan además la GCC Runtime Library Exception, que permite usarlas en programas con cualquier licencia. Newlib, GMP, MPFR, MPC, ISL, zlib y zstd llevan las suyas. Todos los textos van en `share/licenses`.

| Archivo | Qué es |
|---|---|
| `agent3d-gcc-xtensa-14.2.0-20260121-esp32-s3-win-x64.tar.xz` | El compilador recortado de ESP32 y S3 |
| `agent3d-gcc-riscv-14.2.0-20260121-esp32-c3-p4-win-x64.tar.xz` | El compilador recortado del C3 y del P4 |
| `agent3d-gcc-riscv-14.2.0-20260121-esp32-c3-win-x64.tar.xz` | El anterior, solo para el C3: lo siguen bajando las copias de Agent3D sin poner al día |
| `espressif-gcc-…`, `espressif-binutils-gdb-…`, `espressif-newlib-…`, `espressif-picolibc-…` | Código fuente de Espressif, en la etiqueta exacta de esta versión |
| `gmp-…`, `mpfr-…`, `mpc-…`, `isl-…`, `zlib-…`, `zstd-…` | Código fuente de las bibliotecas que GCC lleva dentro |
| `crosstool-NG-esp-14.2.0_20260121-src.tar.xz` | Guiones, parches y datos de los chips con los que Espressif lo construye |
| `configuracion-…-esp-elf-14.2.0_20260121.config` | La configuración exacta de cada compilador, la que trae el oficial. Solo se quitaron unas claves internas de Espressif que iban en las direcciones; las mismas ramas están en su GitHub |
| `SHA256SUMS.txt` | Sumas de comprobación |

Las bibliotecas de los chips, el soporte de Arduino y `esptool` no están aquí: Agent3D los baja del GitHub de Espressif.

---

**English.** These are not the official packages. They are Espressif's GCC 14.2.0_20260121 for Windows x64 with files removed by Agent3D on 2026-12-28 (28 and 37 MB instead of 414 and 706). No remaining file was modified. They target ESP32, ESP32-S3, ESP32-C3 and ESP32-P4 with Arduino. GCC and binutils are GPL-3.0, with the GCC Runtime Library Exception for its libraries; every licence is in `share/licenses`, and the complete corresponding source, build scripts, configuration and patches are attached to this release. Report problems to Agent3D, not to Espressif.
