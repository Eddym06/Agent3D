# Archivos para el taller: STL, 3MF, DXF y SVG

Hoy solo se exporta STEP (`shape.export`) y el 3MF ya laminado para la impresora. Haz el plugin `exports`:

- **`export.model`: STL y 3MF.** Piezas elegidas o todas, colocadas como en el montaje o cada una en sus ejes. En 3MF, un objeto por forma, con su nombre, su color y la unidad en mm; las copias comparten la forma. En STL, que no guarda nombres ni unidades, una pieza por archivo o todas juntas, a elegir, y se dice que va en mm. Tolerancia de la malla en mm, con un valor bueno para imprimir. Vale también para piezas que vienen de malla. Una malla abierta se avisa.
- **`export.outline`: DXF y SVG a escala 1:1 en mm.** El contorno de una cara plana de una pieza, con sus huecos, para láser, chorro de agua o papel. Si no se da la cara, se propone la plana más grande y se dice cuál. Rectas y arcos exactos siempre que lo sean; una curva que se aproxima lo dice. Visto desde fuera de la pieza, sin espejo. En capas: corte, plegado y grabado.
- **Chapa de ForgeDown:** exporta el desplegado con sus líneas de plegado, no una cara. Si el proyecto no guarda el desplegado, rehazlo desde el texto del diseño.

Los archivos van a la carpeta de exportes, sin pisar ninguno, y el resultado da su ruta, su enlace, su tamaño y lo que se quedó fuera con el motivo. Ponlos en `toolset.py` junto a lo que más se parezca.

La pantalla la hace otra persona: no toques `frontend/`.

Hecho cuando la prensa de `examples/prensa` sale entera en STL y 3MF y vuelve a leerse con el mismo tamaño y volumen, y la muestra de chapa de ForgeDown sale en DXF con el mismo contorno y los mismos agujeros que su desplegado.
