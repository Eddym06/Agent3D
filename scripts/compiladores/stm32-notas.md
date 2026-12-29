<!-- Texto de la publicación `compiladores-stm32-1`. Se publica solo con el visto bueno de la persona. -->
# Compilador de STM32 recortado para Agent3D

**No es el paquete oficial.** Es [xPack GNU Arm Embedded GCC 14.2.1-1.1](https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/tag/v14.2.1-1.1) para Windows x64, al que Agent3D quitó archivos el 29-12-2026 para que ocupe menos: 27 MB en vez de 323. **Ningún archivo que queda está modificado.** Solo sirve para Cortex-M3, como la Blue Pill (STM32F103), y Cortex-M4 con decimales por hardware, como la Black Pill (STM32F401 y F411).

Se quitaron las bibliotecas de los demás procesadores, el depurador y su Python, Fortran, la cobertura, los manuales y lo que sirve para construir el propio GCC. El detalle está en `RECORTE.txt`, dentro del paquete, y lo hace [`scripts/compiladores/stm32.py`](https://github.com/Eddym06/Agent3D/blob/main/scripts/compiladores/stm32.py): con el paquete oficial, cualquiera puede repetirlo y obtener el mismo archivo.

Agent3D lo descarga cuando pones una de esas placas en tu circuito. No hay que bajar nada de aquí a mano. Si algo falla, avisa a Agent3D, no a xPack ni a Arm.

## Licencias y código fuente
GCC y binutils son GPL-3.0; las bibliotecas de GCC llevan además la GCC Runtime Library Exception, que permite usarlas en programas con cualquier licencia. Newlib, GMP, MPFR, MPC, ISL, libiconv y zstd llevan las suyas. Todos los textos van en `distro-info/licenses`.

| Archivo | Qué es |
|---|---|
| `agent3d-gcc-arm-14.2.1-1.1-cortex-m3-m4f-win-x64.tar.xz` | El compilador recortado |
| `agent3d-gcc-arm-14.2.1-1.1-cortex-m3-win-x64.tar.xz` | El anterior, solo Cortex-M3 (28-12-2026). Lo usan las copias de Agent3D de antes |
| `arm-gnu-toolchain-src-snapshot-14.2.rel1.tar.xz` | Código fuente de Arm: GCC, binutils, newlib, GMP, MPFR, MPC, ISL y libiconv |
| `xpack-arm-none-eabi-gcc-14.2.1-1.1-guiones.tar.gz` | Guiones con los que xPack lo construye |
| `xpack-xbb-helper-3.1.0-guiones-y-parches.tar.gz` | Los demás guiones de xPack y sus parches, también el de GCC |
| `SHA256SUMS.txt` | Sumas de comprobación |

El soporte de la placa no está aquí: trae archivos USB de STMicroelectronics (SLA0044) que no permiten redistribuirse con licencia libre. Agent3D lo baja de stm32duino.

---

**English.** This is not the official package. It is xPack GNU Arm Embedded GCC 14.2.1-1.1 for Windows x64 with files removed by Agent3D on 2026-12-29 (27 MB instead of 323). No remaining file was modified. It only targets Cortex-M3 and Cortex-M4F; the older package, Cortex-M3 only, stays for earlier copies of Agent3D. GCC and binutils are GPL-3.0, with the GCC Runtime Library Exception for its libraries; every licence is in `distro-info/licenses`, and the complete corresponding source, build scripts and patches are attached to this release. Report problems to Agent3D, not to xPack or Arm.
