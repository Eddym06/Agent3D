# Encargo: modelo 3D de un torno CNC de bancada

Para Agent3D, un programa que enseña cómo se fabrica cada pieza. La barra gira en el plato y se ve cómo la cuchilla la va dejando a medida. El torno actual son cajas y cilindros; queremos uno que parezca foto de producto.

## Qué entregas, solo dentro de `torno/`
`modelo.mjs` (Node + three.js, se ejecuta con `node torno/modelo.mjs`), `modelo.glb` y `NOTAS.md` (medidas estimadas y qué quedó flojo).
Reutiliza el módulo `.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs` importándolo. Mira esa skill para el método, los materiales y la crítica visual, pero el contrato de nodos es el de aquí. Si necesitas piezas nuevas, ponlas en `torno/piezas.mjs`.

## Contrato (`node ver-maquina.mjs torno/modelo.glb` lo comprueba con `torno/ficha.json`)
Milímetros, Z arriba, frente (operario) en -Y. El eje de giro es paralelo a X, a z=300, y la pieza sale del plato hacia +X. Seis nodos raíz, sin girar ni escalar:
- `base` en (0,0,0): bancada, cabezal, motor, guías, bandeja de virutas, panel de control, patas. Suelo en z=0.
- `chuck` en (0,0,300): plato de 160 mm que gira alrededor de X. Su cara delantera es x=0 y todo queda en x<=0. Lleva las tres ranuras radiales en T.
- `jaw` en (0,0,300): UNA garra, la que apunta a +Z. Su superficie de agarre está en z=0 y el cuerpo escalonado sube en +Z; el programa la copia a 120° y la separa el radio de la barra (8 a 60 mm).
- `carriage` en (0,0,300): carro longitudinal, corre en X de 30 a 400 sobre las guías. Su x=0 coincide con la punta de la cuchilla.
- `tool` en (0,0,300): carro transversal, torreta y cuchilla. La PUNTA de la cuchilla es el origen (0,0,0), y todo lo demás queda en y<=0. Llega desde -Y. Se mueve en X con el carro y en Y hacia el eje. Plaquita de metal duro bien reconocible.
- `tail` en (0,0,300): contrapunto con punto giratorio. La punta es el origen y el cuerpo va hacia +X. Corre sobre las guías.
La ficha dice poses, límites de cada nodo y qué partes no pueden chocar. Máximo 150.000 triángulos, 60 mallas y 6 MB.
La barra, la pieza y las virutas las dibuja el programa: no las pongas en el modelo.

## Cómo debe verse
- Torno CNC compacto y moderno, abierto, sin carenado que tape: lo importante es ver plato, pieza y cuchilla desde delante y desde arriba. Bancada de fundición con forma de verdad, guías prismáticas rectificadas, husillo de bolas, cabezal con transiciones curvas, plato con sus tornillos, torreta de cambio rápido, contrapunto con volante o cilindro.
- Colores sobrios: carcasa gris claro cálido en dos tonos, fundición oscura, acero rectificado, un acento discreto. Sin marcas, letras ni logotipos. Nada descargado.
- Sin piezas flotando, sin caras negras ni parpadeos. Lo que se desliza tiene que apoyar de verdad en sus guías en todas las poses.

## Método
Genera, comprueba, ABRE `torno/vistas.jpg` y `torno/detalle.jpg`, critícalas como director de arte y como tornero, corrige y repite: mínimo tres vueltas. No termines hasta que diga CUMPLE y te convenza.
No toques nada fuera de `torno/`, ni `torno/ficha.json`. No instales nada. Termina con un resumen corto y sincero.
