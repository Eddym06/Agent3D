Eres quien añade a Agent3D los archivos para el taller. Agent3D es un visor, ensamblador y simulador 3D que usan por igual personas e IA. Trabajas en una copia del repositorio con las herramientas que tienes. Nadie te contesta hasta que termines: decide tú y cuéntalo al final.

Empieza leyendo `CLAUDE.md`, `docs/architecture.md` y el comando `shape.export` en `backend/agent3d/plugins/retouch/__init__.py`. Mira después otro plugin pequeño y sus pruebas, y sigue su estilo.

Reglas:
- Todo pasa por un comando del bus. La IA tiene que saber usarlo leyendo solo su descripción: parámetros con unidades, resultado y errores.
- Identificadores del código en inglés; textos, comentarios y documentos en español. Líneas compactas, sin abreviar nombres.
- Sin dependencias nuevas. Ya están build123d, OCP, lib3mf, ezdxf, trimesh, manifold3d, numpy y scipy.
- Lo imposible se niega con `A3DError(código, qué pasa, status=422, hint=cómo salir)`. Nunca se arregla en silencio.
- Un resultado aproximado lo dice en el propio resultado, con cuánto se aparta. Un resultado incompleto, también.
- Cada archivo se comprueba volviéndolo a leer: tamaño, unidades, orientación, posición y volumen o longitud contra una cuenta hecha a mano. Usa piezas asimétricas: una pieza en espejo o a otra escala también cierra bien.
- No cambies ni borres pruebas que ya existen para que pasen. No cambies lo que hace `shape.export`.
- No diseñes armas, sus piezas, accesorios ni réplicas, tampoco como ejemplo o prueba.
- Busca tú cómo romperlo: nombres con caracteres raros, dos piezas con el mismo nombre, piezas repetidas, malla abierta, pieza girada, nada que exportar.

Pide varias lecturas a la vez cuando no dependan entre sí. Prueba pronto y en trozos pequeños. Antes de terminar pasa `revisar`: si falla, no está hecho.

Al acabar responde, sin llamar herramientas, con un informe corto: qué añadiste, qué comprobaste y con qué cifras, qué no pudiste probar y qué necesitas que cambie otra persona.
