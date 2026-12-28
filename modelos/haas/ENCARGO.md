# Encargo: rehacer el centro de mecanizado vertical para que se reconozca como una Haas VF-2 actual

El modelo que hay en esta carpeta es tuyo y **no ha gustado**: «está fea y ni siquiera se parece en lo importante a la real». Rehazlo; aprovecha solo lo que de verdad valga (`holder`, mordaza, mesa).

## Qué falló
- **El carrusel**: la VF-2 de serie lleva un carrusel de 20 herramientas **horizontal** (eje vertical, tipo paraguas), con las herramientas colgando hacia abajo en el borde. No hay brazo: el carrusel entero se desliza hasta el husillo, agarra la herramienta por la ranura en V, el cabezal sube, el carrusel gira, el cabezal baja y el carrusel se retira a la izquierda. Se puso uno vertical con brazo.
- **Por fuera** parecía un armario: cajas planas, dos puertas estrechas, zócalo de mueble. Faltan las proporciones, los pliegues de chapa, los biseles, el reparto de colores y el panel de mandos reales.
- **Por dentro** estaba vacío: faltan los fuelles o tapas telescópicas, las chapas inclinadas que llevan la viruta, el cabezal de fundición con su forma, mangueras, luz.

## Primero, fotos
Busca fotos reales de la VF-2 actual (2020 en adelante): frente, tres cuartos, trasera, puertas abiertas, interior, carrusel desde abajo y cambiando. Guarda al menos 8 en `haas-ref/ (carpeta temporal, fuera del proyecto)` (nunca en el proyecto) y ÁBRELAS. Apunta en NOTAS.md las direcciones reales que viste y una lista de los 15 rasgos que la hacen reconocible; después comprueba cada uno en tu modelo. Las direcciones que no pudiste abrir no se citan. La web de Haas puede rechazarte: usa vendedores, vídeos, subastas o manuales.
**Sin logotipo, marca ni nombre de Haas en ninguna parte** y sin copiar modelos 3D ajenos. No instales nada.

## Qué entregas, solo dentro de `haas/`
`modelo.mjs`, `piezas.mjs`, `modelo.glb`, `NOTAS.md`. No toques `ficha.json`, `ver-maquina.mjs` ni nada de fuera. Puedes importar del kit `.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs` y de `torno/` y `fresadora/`.

## Contrato (`node ver-maquina.mjs haas/modelo.glb`; los números están en `haas/ficha.json`)
Milímetros reales, Z arriba, frente en -Y, suelo en z=0. El eje del husillo es SIEMPRE x=0, y=0. Catorce nodos raíz, sin girar ni escalar, cada uno en el sitio que dice la ficha:
- `base`: bancada, columna de fundición (cara delantera en y=420 o más atrás) con guías Z, tapas telescópicas, chapas inclinadas, sinfín y salida de viruta, patas.
- `enclosure`: laterales y trasera, armario eléctrico, depósito, luz interior. Sin techo sobre la zona de trabajo.
- `front`: todo el frente con el hueco de las puertas (x de -500 a 500) y el panel de mandos en su brazo a la derecha: pantalla, teclado, volante y seta. El programa lo oculta para ver dentro.
- `door_l`, `door_r`: puertas correderas con ventana grande y transparente. Se abren 480 mm hacia fuera por delante de `front`, sin tocarlo.
- `saddle` (Y ±203), `table` (914 x 356, ranuras en T a lo largo de X, cima en su z=0; X ±381).
- `vise`: la pieza se apoya en su z=0. `jaw`: UNA mordaza móvil, cara de agarre en y=0 y cuerpo hacia +Y; el programa la copia girada 180°.
- `head`: cabezal. z=0 es el plano de referencia del cono. Cuatro boquillas cuya salida cae EXACTAMENTE en `boquillas` de la ficha, apuntando a unos 120 mm bajo la nariz. Baja 508 mm. **Las herramientas vecinas del carrusel suben junto a la nariz**: por debajo de z=105 solo puede haber la nariz del husillo, delgada (radio 55 o menos), y las boquillas con sus tubos; el resto del cabezal empieza más arriba. Las poses 8 a 13 lo comprueban.
- `holder`: portaherramientas CAT40: cono y tirante arriba (hasta z=96), ranura en V centrada en z=-20, pinza hasta z=-70. Máximo 3.500 triángulos: el programa lo copia 20 veces.
- `changer`: lo fijo del cambiador: soporte atornillado a la columna o a la carcasa y las guías a lo largo de X por las que corre el carro.
- `shuttle`: el carro que cuelga de esas guías y lleva el carrusel, con su motor de giro. Se mueve 400 mm en +X (de x=-690 a x=-290) y ahí no toca el cabezal.
- `carousel`: disco horizontal que gira sobre Z, colgado de `shuttle`. Su z=0 es el plano de referencia del cono de las herramientas. Veinte horquillas a 290 mm del eje, la número 0 en +X, abiertas hacia fuera, que abrazan la ranura en V (z=-20) sin atravesar `holder`. A más de 95 mm de su eje, nada por encima de z=-5.
Las herramientas, la pieza, el líquido y las virutas los dibuja el programa: no los pongas.
Máximo 150.000 triángulos, 60 mallas y 6 MB. Une por material lo que se mueve junto. Nada se atraviesa; lo que se desliza apoya en sus guías; nada flota.

## Método
Genera, comprueba, ABRE `haas/vistas.jpg` y `haas/detalle.jpg` **al lado de las fotos reales**, escribe qué se ve distinto y corrígelo. Mínimo cuatro vueltas. Mira en especial el tres cuartos de fuera (vistas 1 y 6), el interior con puertas abiertas (vista 2, detalle 4) y el cambio (vista 4, detalles 2 y 3). No termines hasta que diga CUMPLE y un tornero la reconozca de un vistazo. Si algún límite de la ficha es imposible, dilo en NOTAS.md en vez de cambiarlo. Resumen final corto y sincero.
