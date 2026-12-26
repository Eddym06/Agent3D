# Rehacer el LiDAR D500

La ficha `backend/agent3d/plugins/electronics/library/lidar_d500/ficha.json` ya está corregida con el plano del fabricante: no la toques. Rehaz `modelos/componentes/lidar-d500/` (modelo, ficha de modelo, NOTAS) y `forma.forge`. Tu versión llenó de cuerpo toda la caja de 54 × 46 mm, y eso son las orejas.

**Mira antes** la foto https://www.waveshare.com/w/upload/1/1c/D500_LiDAR_Kit.png y el plano https://www.waveshare.com/w/upload/f/f3/D500_LiDAR_Kit_Size00.png (sin guardarlos).

- Cuerpo cuadrado de 38,59 mm con esquinas redondeadas, centrado en el eje de giro, paredes con 2° de inclinación, y un escalón fino a unos 19 a 22,2 mm de alto. Cuatro tornillos phillips hundidos en las esquinas de arriba.
- Tres orejas bajas (unos 3,5 mm de alto) con agujero de 2,5 mm: en (0, +23,4), (-23,4, -8,55) y (+23,4, -8,55).
- Cabeza de 35,29 mm de diámetro y 12,6 de alto (de z 22,2 a 34,8), 2° de inclinación, negro muy brillante, lisa y sin nada en la tapa salvo una flecha triangular pequeña grabada cerca de +X. Nodo `cabeza`.
- Conector blanco crudo de 4, hundido en la cara -Y, centrado a z 5,3, paso 1,5 mm.
- Nada de discos plateados, luces ni rótulos: el de verdad no los tiene. Todo negro; el cuerpo, satinado, y la cabeza, brillante.

Tres vueltas, comparando cada vez con la foto. **CUMPLE** en `ver-componente.mjs` y `scripts/componente.py lidar_d500` (Python: `C:/Users/eddym/Downloads/Agent3D/backend/.venv/Scripts/python.exe`). Otro agy corrige placas en esta copia: no toques nada más. Sin commit, sin subagentes, sin preguntas.
