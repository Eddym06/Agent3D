# Encargo: rehacer la Blue Pill (STM32F103C8)

La placa ya funciona en Agent3D, pero el dueño quiere que la rehagas tú, **y que el conector se vea bien**. Sigue la skill `modelos/.agents/skills/componentes-electronicos` en lo que toca al **modelo 3D**. Busca varias fotos y un plano acotado de la placa real y compáralos con tu lámina: **tres vueltas como mínimo**. No preguntes nada, no uses subagentes y no hagas commit.

**Solo esta carpeta:** `modelo.mjs`, `modelo.glb`, `NOTAS.md`, `INFORME.md`, `vistas.jpg`, `detalle.jpg`, y en `ficha.json` solo puedes añadir `maximos`, `nodos` y `luces`. No toques nada fuera. Puedes empezar de cero o partir de `modelo.mjs`.

## Lo que no puede cambiar
- Los 40 pines de `ficha.json`: nombres y posiciones exactas, con sus nodos vacíos `pin_NOMBRE`. Origen en el centro de la placa, cara inferior en z = 0, `+Z` arriba y el USB hacia `-X`. Placa de 53,0 × 22,8 × 1,6 mm.
- Los materiales de las dos luces: `led_on` (rojo, PWR) y `led_l` (verde, PC13). Agent3D los enciende por su nombre.

## Lo que hoy está flojo
1. **El conector micro-USB es casi una caja gris.** Es lo más importante: carcasa de chapa doblada con su boca trapezoidal hueca, grosor de chapa visible, labio, lengüeta interior negra con sus cinco contactos, ranuras y pestañas de arriba, patillas soldadas a la placa y los cinco contactos traseros. Que asome del borde como en la real.
2. **Letreros pegados:** B12-B15, A10-A15, B10-B11 y C13-C15 se tocan. Que se lean todos, como en la placa real.
3. **Patas del chip LQFP48:** en ala de gaviota, bajando hasta su soldadura, y el cuerpo a su altura real.
4. **Cara de abajo vacía:** pistas, vías, serigrafía y lo que lleve de verdad (regulador de 3,3 V y sus condensadores, si en la real van ahí: compruébalo).
5. El conector de programación de cuatro pines, los puentes BOOT, el pulsador y los dos cristales, al mismo nivel que el USB.

## Reglas
- Hasta 40 000 triángulos, 20 mallas y 900 kB: ponlo en `maximos`.
- Sin marcas ni logotipos; en el chip sí va su referencia. Sin descargar ni guardar nada de internet; puedes leer páginas.
- Cada medida con su fuente real en NOTAS, o marcada como estimada. Nunca inventes una dirección.
- `node modelos/ver-componente.mjs modelos/componentes/stm32-bluepill/modelo.glb` en `CUMPLE`. Mira las dos láminas en cada vuelta, y haz un primer plano del USB.
- Cierra solo lo que abras. Al final, `INFORME.md`: fuentes, qué cambió en cada vuelta, triángulos, mallas y kB, y lo más flojo que queda.
