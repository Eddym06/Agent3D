# Simulador de deformaciones de impresión 3D

**Estado: planeado, sin empezar (24-12-2026).** El dueño del proyecto lo quiere hacer; va después de la robótica. No hay código todavía.

## Para qué
Saber antes de gastar plástico cuánto se deforma una pieza al imprimirla, dónde se despega y qué cambiar. Con eso se pueden imprimir formas difíciles y subir la velocidad hasta donde la pieza aguante. Quien lo usa es la IA: pide el cálculo, compara y propone; la persona mira y decide.

## Qué pasa de verdad
Cada capa entra caliente, se enfría y encoge, pero la de abajo, ya fría, no la deja. Esa tensión se acumula, dobla la pieza y levanta las esquinas. Al soltarla de la cama se deforma otro poco. Influyen el plástico, la temperatura de boquilla, cama y ambiente, el ventilador, el tiempo entre capas, la forma y el agarre a la cama.

## Lo que ya hay
- `plugins/print/gcode.py`: lee el G-code (cada cordón con su sitio, ancho, alto y tipo, por capas).
- `plugins/print/motion.py`: planifica como el firmware y da cuándo pasa la boquilla por cada sitio.
- `plugins/print/explore.py` (`print.explore`): lamina varias combinaciones y elige las tres mejores. Hoy no sabe de deformación.
- `plugins/fea/`: malla con Gmsh, cálculo lineal propio en memoria y CalculiX para lo demás. Admite piezas esculpidas.
- `plugins/fits/`: probetas y registro de qué salió bien con cada impresora. El mismo patrón sirve para calibrar.

## Lo que falta
- Datos térmicos de cada plástico en `core/materials.py`: dilatación, temperatura de reblandecimiento, conductividad, calor específico y rigidez según la temperatura. Con su fuente.
- Añadir material al cálculo capa a capa.
- Agarre a la cama y su fallo.

## Pasos
1. **Mapa de riesgo, en segundos.** Tiempo por capa, superficie apoyada, esquinas, masas gruesas, voladizos y puentes. Solo ordena zonas por peligro; no da milímetros.
2. **Deformación por capas, en milímetros.** Grupos de capas que se activan en orden, cada uno con su encogimiento (método de deformación inherente). Después, soltar la pieza de la cama. Objetivo: un resultado en minutos.
3. **Calibración.** Una pieza de prueba que se imprime y se mide con un calibre; los datos se guardan por impresora, plástico y perfil.
4. **Compensación.** Deformar la pieza al revés, volver a calcular y repetir hasta que quede dentro de la tolerancia. Las caras de unión y los agujeros no se tocan sin decirlo.
5. **Optimización.** `print.explore` descarta lo que se deforma demasiado y busca velocidad, temperatura, ventilador, orientación y borde con ese límite.

## Cómo se sabrá que vale
- Contra cuentas a mano: una tira de dos capas con distinto encogimiento se curva según la fórmula de Timoshenko; una pieza sujeta por todas partes tiene la tensión `E·α·ΔT`.
- El resultado apenas cambia al partir las capas más finas.
- Contra piezas impresas y medidas, incluidas algunas que no se usaron para calibrar. **Sin esto no se presentan los milímetros como fiables.**

## Límites que se dicen siempre
- Sin calibrar sirve para comparar opciones, no para dar milímetros. Todo sale como borrador.
- Cada bobina, humedad e impresora cambia el resultado.
- No ve atascos, capas que no pegan ni fallos de la máquina.

## Referencias
- [Estudio de 2025 con PLA desde el G-code](https://mdpi.com/1996-1944/18/19/4537): activación en el tiempo, enfriado y despegue; alrededor de un 10,6 % de diferencia con lo medido. Usa programas comerciales.
- [OpenAM-SimCCX](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12608665/): activación por capas con CalculiX, abierto, para sinterizado y no para FDM. Comprobar su licencia antes de mirar código.
- Por decidir al empezar: si se activa material con CalculiX o con el cálculo propio en memoria.
