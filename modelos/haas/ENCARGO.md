# Encargo: centro de mecanizado vertical, como una Haas VF-2 actual

Para Agent3D, que enseña cómo se fabrica cada pieza de metal. Aquí la **mesa** lleva la pieza en X e Y, el **cabezal** sube y baja, y un **brazo** cambia la herramienta con un carrusel lateral. Tiene que parecer foto de producto y reconocerse al instante como una VF-2 moderna: carcasa clara y gris oscuro, dos puertas correderas con ventanas grandes, panel de control en brazo a la derecha, columna de fundición, mesa larga con ranuras en T. **Sin logotipo, marca ni nombre de Haas en ninguna parte.** Busca fotos y medidas de la máquina actual antes de empezar y apunta las direcciones reales en NOTAS.md.

Mira antes `fresadora/modelo.mjs`, `fresadora/piezas.mjs`, `torno/piezas.mjs` y el kit `.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs`: reutilízalos importándolos.

## Qué entregas, solo dentro de `haas/`
`modelo.mjs`, `piezas.mjs`, `modelo.glb`, `NOTAS.md`. No toques `ficha.json` ni nada de fuera. No instales nada ni descargues modelos.

## Contrato (`node ver-maquina.mjs haas/modelo.glb`; los números están en `haas/ficha.json`)
Milímetros reales, Z arriba, frente en -Y, suelo en z=0. El eje del husillo es SIEMPRE x=0, y=0. Quince nodos raíz, sin girar ni escalar, cada uno en el sitio que dice la ficha:
- `base`: bancada, guías Y (cima en z≈690), columna (su cara delantera en y=420 o más atrás, de z=700 hacia arriba) con guías Z, bandeja de virutas inclinada, sinfín y su salida, patas.
- `enclosure`: laterales y trasera de la carcasa, armario eléctrico detrás, luz interior. Sin techo sobre la zona de trabajo, para ver desde arriba. El programa puede ocultarla.
- `front`: panel frontal con el hueco de las puertas (x de -500 a 500), la cubierta del cambiador y el panel de control en brazo a la derecha con pantalla, teclado, volante y seta de emergencia. El programa la oculta para ver dentro.
- `door_l`, `door_r`: puertas correderas con ventana de verdad transparente. Se abren 480 mm hacia fuera por delante de `front`, sin tocarlo.
- `saddle`: carro que corre en Y ±203 sobre las guías. `table`: mesa de 914 x 356, cima en su z=0, con ranuras en T a lo largo de X; se mueve X ±381 e Y ±203.
- `vise`: mordaza de precisión sobre la mesa. La pieza se apoya en su z=0 y todo queda por debajo; su base está en z=-75. `jaw`: UNA mordaza móvil, cara de agarre en y=0 y cuerpo hacia +Y, hasta z=18; el programa la copia girada 180° y separa cada una de 4 a 75 mm.
- `head`: cabezal con motor, husillo y, en la nariz (z=0 es el plano de referencia del cono), cuatro boquillas de refrigerante cuya salida cae EXACTAMENTE en `boquillas` de la ficha, apuntando a unos 120 mm bajo la nariz. Baja 508 mm.
- `holder`: portaherramientas CAT40 de verdad: cono y tirante hacia arriba (hasta z=96), brida con ranura en V centrada en z=-20 (ahí agarra el brazo), pinza y tuerca hasta z=-70, con agujero abajo. El programa lo copia hasta 20 veces: máximo 3.500 triángulos.
- `changer`: cuerpo fijo del cambiador, sujeto a la columna: motor, caja de levas, eje del brazo, soporte del carrusel.
- `arm`: brazo doble en posición de agarre, alargado en X, con una garra a cada lado centrada a 280 mm de su eje, simétrico al girar 180° en Z. Las garras abrazan la ranura en V. Gira y baja 115 mm: su eje tiene que verse salir del `changer` también abajo.
- `carousel`: disco que gira sobre X, radio máximo 250, con 20 horquillas a 260 mm del eje.
- `pocket`: UNA funda de herramienta en posición de cambio (boca hacia abajo), que gira 90° en su z=0 para guardarse; la boca queda en z=-88. El programa la copia 20 veces: máximo 1.200 triángulos.
La herramienta, el bloque, el líquido y las virutas los dibuja el programa: no los pongas.
Máximo 150.000 triángulos, 60 mallas y 6 MB. Une por material lo que se mueve junto. Nada se atraviesa; lo que se desliza apoya en sus guías.

## Método
Genera, comprueba, ABRE `haas/vistas.jpg` y `haas/detalle.jpg`, critícalas como director de arte y como tornero, corrige y repite: mínimo tres vueltas. Mira en especial el cambio de herramienta (vista 4, detalles 2 y 3) y la zona de corte. No termines hasta que diga CUMPLE y te convenza. Si algún límite de la ficha es imposible, dilo en NOTAS.md en vez de cambiarlo. Resumen final corto y sincero.
