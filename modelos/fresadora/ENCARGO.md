# Encargo: modelo 3D de una fresadora CNC de pórtico, mesa fija

Para Agent3D, un programa que enseña cómo se fabrica cada pieza. El bloque está quieto en la mordaza y la herramienta se mueve encima, arrancando material. Tiene que parecer foto de producto y ser de la misma familia que `torno/`: mira `torno/vistas.jpg`, `torno/ENCARGO.md` y `torno/modelo.mjs`, y reutiliza `torno/piezas.mjs` y el kit de `.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs` importándolos (mismos colores, fundición, acero y acento azul petróleo).

## Qué entregas, solo dentro de `fresadora/`
`modelo.mjs`, `modelo.glb` y `NOTAS.md`. Piezas nuevas en `fresadora/piezas.mjs`.

## Contrato (`node ver-maquina.mjs fresadora/modelo.glb`, con `fresadora/ficha.json`)
Milímetros, Z arriba, frente en -Y. Siete nodos raíz, sin girar ni escalar:
- `base` en (0,0,0): bancada, mesa con ranuras en T, guías lineales del eje Y a los lados, bandeja, panel de control en brazo, patas. Suelo en z=0.
- `vise` en (0,0,250): mordaza autocentrante de precisión, fija a la mesa. La superficie donde se apoya la pieza es z=0 y todo queda por debajo.
- `jaw` en (0,0,250): UNA mordaza móvil. Su cara de agarre está en y=0 y el cuerpo va hacia +Y; sube como mucho a z=18. El programa la copia girada 180° alrededor de Z y separa cada una de 4 a 70 mm. Tiene que apoyar en `vise` en todo ese recorrido.
- `gantry` en (0,0,250): puente con sus dos columnas; corre en Y de -110 a 110 sobre las guías de `base`. Libra por debajo una pieza de 140 x 140 x 100 mm.
- `saddle` en (0,0,250): carro del puente; corre en X de -150 a 150 y sigue al puente en Y.
- `spindle` en (0,0,250): cabezal con motor, eje Z y mangueras de refrigerante; sigue al carro y sube de 62 a 220. Todo por encima de z=12.
- `holder` en (0,0,250): portaherramientas con pinza y tuerca, que gira alrededor de Z. Su cara inferior es z=0, con agujero para la herramienta. Se mueve con `spindle`.
La herramienta, el bloque y las virutas los dibuja el programa: no los pongas. Máximo 150.000 triángulos, 60 mallas y 6 MB.
Nada puede atravesarse en ningún punto del recorrido, y lo que se desliza apoya siempre en sus guías.

## Cómo debe verse
Abierta, sin carenado que tape: bloque, herramienta y mordaza visibles desde delante y desde arriba a 35 grados. Puente rígido de fundición con forma, no una viga lisa; guías lineales con patines, husillos de bolas, cadenas portacables, motores, husillo con refrigeración. Sin marcas, letras ni logotipos. Nada descargado.

## Método
Genera, comprueba, ABRE `fresadora/vistas.jpg` y `fresadora/detalle.jpg`, critícalas como director de arte y como fresador, corrige y repite: mínimo tres vueltas. No termines hasta que diga CUMPLE y te convenza.
No toques nada fuera de `fresadora/`, ni su `ficha.json`. No instales nada. Termina con un resumen corto y sincero.
