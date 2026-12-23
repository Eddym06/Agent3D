# Decisiones técnicas

1. **Estado autoritativo en el servidor.** La interfaz y la IA envían comandos a un solo bus; el servidor publica parches. Arrastrar o animar usa poses temporales locales y solo al soltar se envía un comando.
2. **Deshacer por instantáneas.** Cada edición trabaja sobre una copia del documento y se valida antes de aplicarse. Las geometrías son inmutables y se comparten, así que copiar es barato y ninguna acción necesita escribir su inversa.
3. **Vista separada del documento.** Selección, cámara, explosión y sección viven en `Session`: se comparten con la IA pero no ensucian el historial.
4. **Identificador de cara por huella geométrica** (tipo, área, centro, normal). Una cara que no cambia conserva su id al reimportar. Dentro de un .a3d se guardan los ids y se emparejan al abrir. Límite: si la cara cambia de forma, cambia de id.
5. **nanocct en vez de OCP.** build123d 0.15 ya usa ese binding de OpenCascade. No añadir `cadquery-ocp`: habría dos copias del núcleo.
6. **Gmsh y CalculiX como procesos externos**, por licencia (AGPL/GPL), por poder cancelarlos y porque un fallo suyo no tumba el servidor. CalculiX 2.24 tiene compilación para Windows en conda-forge, así que **no hace falta WSL2**.
7. **three.js directo, sin react-three-fiber.** El visor se comparte con simulación, resultados y manos mediante `SceneApi`; un bucle propio bajo demanda evita dibujar cuando nada cambia.
8. **Plugins descubiertos por carpeta** en backend (`agent3d/plugins/*`) y frontend (`src/plugins/*/index.ts`). No hay lista central que editar. Los comandos se consultan en `/api/commands` y no se vuelcan a un archivo, para evitar conflictos entre ramas.
9. **Pruebas sin xdist por defecto.** Importar OpenCascade y MuJoCo en cada proceso cuesta más que ejecutar la suite en serie.
10. **Python 3.12 o 3.13 con uv**, en `backend/.venv`. Nunca en el Python del sistema.
11. **Perfiles `.opc` de OrcaSlicer.** Desde la 2.5 el programa no trae los perfiles en JSON sino en una caché binaria documentada. La leemos con un lector propio (`plugins/print/opc.py`), con CRC y versión comprobados, y resolvemos la herencia nosotros porque la línea de comandos no lo hace. Si Orca cambia el formato, el error lo dice; con versiones anteriores se usan sus JSON.
12. **Versiones dentro del `.a3d`.** Copias del documento en `versiones/`, con las geometrías compartidas. Fuera del historial de deshacer, para que sobrevivan al cierre.
13. **Mallas sin B-Rep.** STL y 3MF se guardan como malla (`Geometry.source = "mesh"`), sin convertirlas en STEP facetado: sería lento y parecería exacto sin serlo.
14. **Chrome DevTools con perfil vacío.** Las pruebas abren un Chrome aparte con `--remote-debugging-port=9223` y su propia carpeta de datos, y el MCP se conecta a él. Nunca se copia ni se abre el perfil personal.
15. **Paneles de la IA sin código.** Un control ejecuta un comando que ya existe con un hueco para el valor; una cifra sale de una consulta y un camino. Se valida todo al crearlo y no se admiten HTML ni direcciones: un panel guardado en un proyecto ajeno no puede hacer nada que la persona no pudiera pulsar.
16. **Riesgos con contexto declarado.** Las reglas miran geometría, juntas y materiales, pero lo que cambia la gravedad (niños, personas debajo, comida, calor) lo dice la persona. Lo que no se sabe se pregunta, y lo que no se miró se enumera. Ningún resultado dice «seguro».
17. **Gmsh y CalculiX de conda-forge**, con versión y sha256 fijos, en la carpeta de Agent3D. Gmsh no está en `pyproject.toml`: su licencia es GPL y solo se ejecuta como programa.
18. **Lo que mueve la vista la devuelve.** Armar y Resistencia encuadran por su cuenta; al salir, `keepView` restaura la vista de la persona.
19. **Qué se imprime vive en el proyecto** (`ext.print`), no en el navegador: la persona y la IA laminan lo mismo. Lo comprado empieza fuera.
20. **Un trabajo contesta como su herramienta.** Para la IA, `jobs_wait` devuelve el resultado o el error de lo que se lanzó, sin sobres. Las capturas de más de 600 KB viajan en JPEG: algunos clientes MCP cortan los mensajes de 1 MB.
21. **Las descripciones citan herramientas, no comandos.** El código escribe `parts.snap`; a la IA le llega `parts_snap`. Solo los paneles usan el nombre con punto.
