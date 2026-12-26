# Encargo: modelo 3D de una cortadora láser de pórtico

Para Agent3D, un programa que sigue el archivo de corte y enseña cómo sale cada pieza de la plancha. La de ahora es una caja gris con una barra y el dueño la encuentra fea: **diséñala tú de cero**. Tiene que parecer foto de producto y ser de la misma familia que `fresadora/` y `torno/`: mira `fresadora/vistas.jpg` si está, `fresadora/modelo.mjs` y `fresadora/NOTAS.md`, y reutiliza `fresadora/piezas.mjs`, `torno/piezas.mjs` y `.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs` importándolos (mismos colores, acabados y acento azul petróleo).

## Qué entregas, solo dentro de `laser/`
`modelo.mjs`, `modelo.glb` y `NOTAS.md`. Piezas nuevas en `laser/piezas.mjs`.

## Contrato (`node ver-maquina.mjs laser/modelo.glb`, con `laser/ficha.json`)
Milímetros, Z arriba, frente en -Y. Tres nodos raíz, sin girar ni escalar:
- `base` en (0,0,0): bancada baja, patas, cama de lamas o de panal, guías lineales del eje Y a los lados, bandeja de recortes, extracción de humos, paro de emergencia y panel. Suelo en z=0. **La plancha se apoya en z=100**: dentro de x ±205 e y ±205 nada sube de ahí, y la cama llega justo a esa altura. Entre las lamas se tiene que ver hueco: por ahí caen los recortes.
- `gantry` en (0,0,100): puente con sus dos carros laterales; corre en Y de -200 a 200 sobre las guías de `base`. Encima de la cama, libre desde z=35.
- `head` en (0,0,100): carro y cabezal láser; corre en X de -200 a 200 por el puente, lo sigue en Y y sube de 0 a 20. Lente, tobera cónica de latón, boquilla de aire asistido con su manguera, aletas y ventilador. La **punta de la tobera está en (0,0,4)**, con agujero, y nada baja de z=4. El haz sale recto hacia abajo por x=0, y=0.
El haz, el brillo, la plancha y los recortes los dibuja el programa: no los pongas. Máximo 100.000 triángulos, 50 mallas y 4 MB.
Nada puede atravesarse en ningún punto del recorrido, y lo que se desliza apoya siempre en sus guías.

## Cómo debe verse
Abierta y baja: la plancha y el punto de corte se ven siempre desde delante y desde arriba a 35 grados. El cabezal, estrecho por abajo, que no tape lo que corta. Puente esbelto de perfil de aluminio, con guía, correa dentada, motores, cadena portacables y finales de carrera. Cantos biselados, tornillos de verdad y materiales distintos: aluminio anodizado, chapa pintada, latón y goma. Proporciones de máquina de taller de unos 700 x 650 mm, no de juguete. Sin marcas, letras ni logotipos. Nada descargado.

## Método
Genera, comprueba, ABRE `laser/vistas.jpg` y `laser/detalle.jpg`, critícalas como director de arte y como quien corta con láser cada día, corrige y repite: mínimo tres vueltas. No termines hasta que diga CUMPLE y te convenza.
No toques nada fuera de `laser/`, ni su `ficha.json`. No hagas commit. No instales nada. No uses subagentes. No preguntes. Cierra solo lo que abras. Termina con un resumen corto y sincero: qué cumple, cuánto pesa y lo peor que le queda.
