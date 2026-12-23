# Imprimir en 3D

**Cuándo:** preparar piezas para la impresora. Agent3D lamina y entrega el archivo; **no envía nada a ninguna máquina**. Quien pulsa «imprimir» es siempre una persona, delante de su impresora.

## Pasos
1. `print_slicer`. Si falta OrcaSlicer, `print_install_slicer` lo descarga: pide permiso. Sin él puedes orientar y revisar, pero no elegir perfil ni laminar.
2. Pregunta impresora y material si no constan. `print_profiles` da los nombres exactos.
3. `print_parts` dice qué va a la cama; `print_include` lo cambia. Lo comprado empieza fuera. Deja fuera también tornillos y piezas de metal.
4. `print_orient` busca la mejor postura. Si la pieza trabaja a tracción, decide tú: las capas se separan antes que un filamento continuo.
5. `print_check` con el material real. Trata primero los avisos `high`.
6. `print_slice`. Da tiempo, gramos, soportes y placas, con qué perfil, y para qué cama (`plate`) y a qué temperatura. Si no indicas `plate` usa la que suele traer esa impresora: confirma con el usuario que es la que tiene puesta.
7. Entrega el archivo, recomienda mirar la primera capa y, si es un ajuste, imprimir antes una [probeta](ajustes.md).

## Errores comunes
- **Laminar con el perfil de otra impresora** porque se parece.
- **Laminar para otra cama:** cambia la temperatura y la pieza se despega, o se pega de más. No todos los filamentos sirven en todas (`plate_unsupported`).
- **`too_big`:** otra orientación, otra impresora o dividir la pieza en el CAD.
- **Dar por resistente una pieza** porque la revisión salió limpia: esa revisión no mira resistencia.
- **Arrancar, calentar o mover una máquina real**, aunque otra herramienta tuya lo permita, sin que la persona lo confirme en ese momento.

## Comprobar
Ningún aviso `high` sin explicar, y tiempo y gramos razonables para el tamaño. Di siempre impresora, perfil, filamento y cama.
