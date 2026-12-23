# Estado

Actualizado: 23-12-2026. Todo el encargo y el alcance añadido están hechos, en dos pull requests encadenados. Falta que Eddy los revise y los fusione.

| Pull request | Rama | Contenido |
|---|---|---|
| #1, a `main` | `pr1-integracion` | Movimiento, simulación, pasos de armado, profundidad de choque, versiones, paneles de la IA y revisión de riesgos |
| #2, encima del 1 | `pr2-alcance` | Manos, resistencia, medir, notas, STL y 3MF, escenas, verificación, ajustes, guía de construcción, cableado, guías de la skill, README y revisión de producto |

Orden: primero el 1; después el 2, que entonces apunta a `main`.

## Comprobado
- 403 pruebas de servidor y 112 de interfaz; el CI pasa en Windows (servidor) y Linux (interfaz). Tres pruebas se saltan: necesitan OrcaSlicer.
- Resistencia contra soluciones exactas y simulación contra casos conocidos: cifras en `docs/reports/B-1.md` y `B-2.md`.
- Los seis bancos en Chrome DevTools con perfil vacío, en claro y oscuro, a 1440×900 y 1100×700, con la consola limpia.
- De extremo a extremo sobre la versión compilada. Como persona: soltar un STEP, darle material, elegir caras con el ratón, calcular, revisar riesgos y guardar. Como IA, por MCP: leer lo que hizo la persona, medir, mirar, anotar, simular y deshacer, y comprobar que se le niega borrar sin permiso.
- Instalación desde cero siguiendo el README, en Linux.
- Las guías, con una IA sin contexto que solo tenía la skill y las herramientas: completó 13 encargos y lo que le costó se corrigió.

## Sin comprobar
- **Un Windows de verdad.** Solo el CI. Gmsh y CalculiX para Windows están preparados y sus descargas verificadas, pero no se han ejecutado allí.
- **Laminado con OrcaSlicer** en esta tanda; en la anterior sí, con perfiles de Bambu, Creality y Prusa. Tampoco se ha impreso ninguna probeta.
- **Fluidez.** Aquí se dibuja por software. Las últimas medidas con tarjeta gráfica están en `docs/reports/A-1.md` y son anteriores a las manos y las escenas.
- Táctil, lector de pantalla y navegadores que no sean Chrome.
- Juntas exportadas desde un Fusion o SolidWorks reales; STL y 3MF de programas de terceros.
- El agente de ejemplo con un modelo real: solo su demostración.

## Límites conocidos
- Los avisos que redacta el servidor (riesgos, impresión, resistencia) salen solo en español, también con la interfaz en inglés.
- La primera simulación de un conjunto tarda unos 15 s o más: calcula las formas de choque y las guarda.
- La revisión de riesgos usa los límites de las juntas y no ve si otra pieza frena antes. Lo avisa.
- En el ejemplo de la prensa, la palanca toca la mesa hacia los 46° y la cabeza del husillo hace tope a 24 mm, aunque su junta declara 32. Es del diseño del ejemplo.

## Ideas para después
Traducir los avisos del servidor, un modo de comparar dos resultados de resistencia lado a lado, y medir fluidez con las manos en un equipo con gráfica integrada.
