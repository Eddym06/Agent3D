# Tarea 28: leer una placa de KiCad

`backend/agent3d/plugins/electronics/kicad.py`. Los archivos `.kicad_pcb` y `.kicad_sch` son texto con paréntesis: léelos directamente. No puedes lanzar `kicad-cli`. Hay ejemplos de verdad en la carpeta `AGENT3D_KICAD_DEMOS`: pruébalos todos, solo para leer; no copies ninguno al repositorio.
- De la placa: contorno y grosor, agujeros, piezas (referencia, valor, huella, cara, sitio y giro, propiedades), pads con su red, pistas con ancho, largo, capa y red, vías y zonas. KiCad tiene la Y hacia abajo; aquí es Z arriba: comprueba el giro y la cara de atrás con piezas asimétricas.
- Del esquema, si está al lado: valores y propiedades `Sim.*`.
- Cada pieza se empareja con un tipo nuestro: por la propiedad `Agent3D`; por el número de parte en las fichas; por `Sim.Device`; o por prefijo y valor (R 4k7, C 100n, L, D, Q…). Los valores se leen en todas sus formas: `4k7`, `4.7k`, `0R1`, `100n`, `10uF`. Lo que no se reconoce entra igual, conectado y marcado «sin simular», y sale en una lista. Nunca se adivina un transistor.
- `electronics.import_board`: mete la placa en el proyecto como una pieza con su contorno, su grosor y sus agujeros, y su circuito en el montaje, con las conexiones de KiCad. Los conectores y pines quedan accesibles para cablear. Repetirlo con la placa cambiada actualiza sin perder el programa, los cables de fuera ni lo que añadió la persona, y cuenta qué cambió.
- Guarda de dónde salió y su huella, para saber si cambió en KiCad. No guardes rutas del equipo en el proyecto: solo el nombre del archivo.
- Archivo roto, gigante o de una versión que no conoces: error claro. No ejecutes nada de él.
Para las pruebas escribe tú placas pequeñas de texto. Da el recuento de piezas, redes y pads de cada demo y comprueba que cuadran contando de otra forma.
