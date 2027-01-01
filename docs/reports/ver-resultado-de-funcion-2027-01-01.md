# Ver el resultado de una prueba de función (1-1-2027)

La IA escribe las pruebas; la persona lee y decide. El dueño aprobó solo esta mitad del boceto: crear pruebas a mano queda fuera.

## Hecho
- En Revisar, al abrir un requisito de función sale una línea por condición: qué se pedía, qué salió y, si falla, cuándo y en qué vuelta. La que falla va en negrita y con su cifra en rojo.
- «Ver el fallo» abre la simulación guardada en el banco Mover, parada en el primer instante que falla.
- Si dos piezas se atraviesan, sale la primera, aunque las condiciones se cumplan.
- Sin medir, o si el diseño cambió, se lee lo que se pide y nada más: una cifra vieja engañaría.
- `checks.run` y `checks.list` dan ahora `at` y `crossed` en estos requisitos: la IA también sabe a qué instante ir.

## Arreglado de paso
Al entrar en Mover se carga la última simulación. Si en ese momento alguien pedía otra, la última podía quitarla al acabar de bajar (`motion/state.ts`).

## Qué mirar en un navegador
1. Abre `examples/prensa/prensa.a3d`. Pide a la IA una simulación con las piezas en su montaje que lleve «Avance de la mandíbula» a -30 mm en 2 s, y un requisito `function` con ella, dos vueltas y cuatro condiciones, alguna que no se cumpla.
2. En Revisar, pulsa «Comprobar» y abre el requisito. Cifras alineadas a la derecha y nombres largos que bajan de línea sin taparlas.
3. Pulsa «Ver el fallo». Tiene que pasar a Mover, parado en el segundo que dice el botón, con las piezas resaltadas.
4. Repítelo con otra simulación más nueva en la lista: tiene que salir la del requisito.
5. Cambia una medida y vuelve a Revisar: las condiciones siguen, sin cifras ni botón.
6. Todo en claro y oscuro, a 1440×900 y 1100×700, en la hoja estrecha de menos de 860 px, en inglés y solo con teclado. Consola limpia.
