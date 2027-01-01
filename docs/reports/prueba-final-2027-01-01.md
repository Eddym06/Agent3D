# Prueba final única (1-1-2027)

## Hecho
- **`checks.final`**, y «Prueba final» arriba del banco Revisar. Junta lo que ya sabía mirar cada parte y contesta sí, no o «no se pudo mirar todo»: choques y paredes, movimiento y fuerza de los motores, resistencia y pandeo, requisitos, montaje e impresión. Si falta un cálculo de resistencia, lo hace.
- **Nunca dice que sí por defecto.** Sin estudio de resistencia, sin requisitos escritos o sin pasos de montaje, la respuesta es que no se pudo mirar, y cada apartado dice el comando que lo resuelve (`needs`). Un estudio sin factor pedido tampoco aprueba.
- **`checks.not_needed`** quita un apartado con su motivo, que queda escrito en la respuesta. Lo decide la persona. Cuenta al momento, sin repetir la prueba.
- La respuesta se guarda con el proyecto y se marca como desfasada si cambia el diseño.
- **Paredes finas según la impresora.** El aviso, `verify.run` y la prueba final usan la boquilla de la impresora elegida; sin impresora, 0,4 mm.
- **Borrar un muelle o un motor del texto lo quita de la junta.** El puesto a mano se queda.
- El resumen de ayuda de ForgeDown puede llegar a 12 000 letras.

## Comprobado
- Prensa de ejemplo: «No», en 8 s. El husillo choca con su soporte al avanzar la mandíbula más de 24 mm; puesta a −26 mm se mete 2 mm.
- Con Gmsh y CalculiX: un brazo de PETG de 10 × 10 mm del que se tira con 50 N pasa y con 5 kN falla.
- En el navegador, claro y oscuro: respuesta, apartados, quitar uno con su motivo, y consola sin errores.

## Límites
- Une comprobaciones aproximadas y no es una certificación. No mira electrónica, programa, calor, fatiga, golpes ni uso indebido.
- El movimiento se mira junta a junta y despacio.
- En la impresión, lo que necesita soportes es un aviso y no un fallo, salvo que se hayan quitado los soportes. Sin impresora elegida se supone una cama de 256 mm, y una pieza que no quepa en ella queda sin decidir.

## Sin comprobar
El panel en inglés, el tamaño de la cama leído de OrcaSlicer (no está instalado aquí) y un proyecto grande con muchos estudios.
