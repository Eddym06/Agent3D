# ForgeDown

El lenguaje de diseño de Agent3D. Una pieza es un texto corto con sus medidas y sus pasos; la geometría se rehace a partir de él. Lo escribe sobre todo la IA; la persona mira, pide y mueve medidas.

```
forgedown 1
part "Separador" {
  param alto = 8 mm in 4..20 "Alto"
  cuerpo = add cylinder d 12 mm h alto at [0, 0, 0]
  paso   = hole M5 on cuerpo.top
}
```

| Quieres | Lee |
|---|---|
| Escribir o entender un diseño | [lenguaje.md](lenguaje.md) |
| Consultar una operación | [referencia.md](referencia.md), que se genera sola |
| **Añadirle algo al lenguaje** | [ampliar.md](ampliar.md) |
| Saber qué falta y en qué orden | [hoja-de-ruta.md](hoja-de-ruta.md) |
| Ver diseños completos | `examples/forgedown/*.forge` |
| Usarlo desde Agent3D como IA | `skill/guides/forgedown.md` |

## Por qué es así
- **Texto que describe, no un programa.** Abrir un diseño ajeno no ejecuta nada: hay fórmulas, pero no archivos, red ni bucles.
- **Las caras se piden por su nombre.** `pie.top` sigue siendo esa cara aunque cambien las medidas o una ranura la parta. Señalarlas por un punto fijo falló en 99 de 100 variantes de la misma pieza; por su nombre, en ninguna.
- **Nada se adivina.** Falta una unidad, desaparece una cara o un radio no cabe: se dice la línea y qué hacer. La pieza anterior queda intacta.
- **Cada suma y resta se comprueba.** El volumen se calcula por dos caminos; si no cuadran, el paso se niega.

## De dónde salen las ideas
Se estudiaron Partdown (el lenguaje de Claude 3D Builds), FreeCAD, KCL y AIDL. De Partdown vienen las medidas con unidad y margen y las caras con nombre; de FreeCAD, seguir cada cara por el historial de las operaciones. La gramática, el código y los textos son propios. FreeCAD no se usa como motor: comparte núcleo geométrico con Agent3D (OpenCascade), así que solo añadiría peso.

## Texto o JSON
Se probaron los dos con DeepSeek, con la misma ayuda y el mismo motor: seis piezas, dos veces cada una. La forma se comparó con una de referencia, también tras cambiar las medidas.

| | Texto | JSON |
|---|---|---|
| Piezas correctas | 12 de 12 | 12 de 12 |
| A la primera | 10 | 10 |
| Tokens escritos por pieza, de media | 7000 | 5300 |

Empatan en acierto y el JSON gastó menos, aunque con mucha variación y pocas pruebas. Se eligió el texto porque se comenta, se compara entre versiones y se corrige una línea sin repetir el resto. Una de las dos segundas vueltas del texto fue por cómo el banco de pruebas recortaba la respuesta, no por el lenguaje.

Después diseñó de verdad, dentro de Agent3D, un soporte de pared para auriculares: 17 turnos, 0,019 $, 49 g, 30 de 30 combinaciones de medidas válidas, y el cambio «15 mm más largo y bordes más suaves» sin rehacer la pieza. No se imprimió ni se calculó su resistencia. Está en `examples/forgedown/auriculares.forge`.

La primera ronda sirvió para corregir el lenguaje: `ring` pedía el diámetro y el modelo daba el radio, y no se podían unir parejas de aristas. **Si una IA se equivoca dos veces en lo mismo, se cambia el lenguaje antes que la guía.**
