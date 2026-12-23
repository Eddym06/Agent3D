# Continuar Agent3D

Traspaso del 23-12-2026 para el Claude que siga. Lee esto primero; después `CLAUDE.md`, `docs/architecture.md`, `docs/ownership.md`, `docs/design.md` y `docs/scope-2.md`.

## Qué pidió el usuario
Agent3D: visor, ensamblador y simulador 3D que usan por igual una persona (interfaz) y una IA (herramientas), con calidad de producto premium. Se integrará en **su propio harness, que no es Claude Code** y llama a modelos por API. El diseño CAD lo hace otra herramienta: Agent3D recibe STEP + JSON y guarda `.a3d`.

- Repo: https://github.com/Eddym06/Agent3D.git, rama `main`. Commit y push de cada integración verificada.
- Un orquestador y dos subagentes en paralelo (sonnet u opus; sonnet para lo sencillo), cada uno en su worktree y rama.
- El usuario habla español. Textos y documentación, en español.
- Autorizó las descargas que necesite el proyecto («descarga lo que necesites»). Preguntar antes de algo destructivo o de pago.

**Reglas que puso:** nunca `push --force`; sin secretos, binarios pesados ni dependencias en el repo; sin líneas de atribución en los commits; no usar Playwright; `tgrep` para buscar en el repo, nunca `grep` ni `rg`; nada se marca como hecho sin evidencia y se dice lo que no se probó; no copiar código, assets ni marca de terceros; licencias en `docs/LICENSES.md`. Fuera de alcance: aerodinámica, termodinámica, exportar geometría, electrónica y circuitos.

## Dónde está cada cosa

| Rama | Contenido |
|---|---|
| `main` | Fases 0, 1, 2, 3, 4 y 9; contratos del alcance añadido; versiones a medias |
| `agente-b` | Fases 5 y 6 terminadas por B (juntas, simulación MuJoCo, importadores URDF/JSON/Fusion, pasos de armado, lista de materiales). **Sin revisar ni integrar.** Informe: `docs/reports/B-1.md` de esa rama |
| `agente-a` | Profundidad de choque corregida, con 10 pruebas nuevas. **Sin revisar ni integrar.** De las manos (fase 7) no hay código, solo un diseño en `docs/reports/A-2.md` de esa rama. Tras fusionar, ejecutar `agent3d skill` |

En otra máquina: `git fetch`, y `git worktree add .worktrees/a agente-a` (igual con `b`).

B terminó y paró. Según su informe: 173 de 174 pruebas de backend (la que falla se arregla con `agent3d skill` tras fusionar) y 58 de 58 de frontend. No probó el navegador tras su última fusión, ni Fusion y SolidWorks reales, ni conjuntos de más de 14 piezas. Para las manos dejó `frontend/src/plugins/steps/progress.ts` (`stepProgress`).

## Hecho y en `main`
- Importar STEP + JSON, visor, árbol, propiedades, entornos, corte, explosión, cámaras.
- Mover, girar, encajar, choques, bloquear, volver al montaje.
- MCP (HTTP y stdio), herramientas para OpenAI, Anthropic y Gemini desde la misma fuente, capturas, cursor del agente, notas, puntos de control.
- Impresión con OrcaSlicer 2.5.4: orientar, revisar, laminar, visor por capas. Probado con perfiles de Bambu, Creality y Prusa.
- Skill del harness: núcleo, integración, errores, límites y flujos de importar, revisar, imprimir e iterar. `agent3d skill` regenera la referencia y una prueba impide citar cosas que no existen.
- Contratos nuevos: `EntityRef`, `SavedView`, `Stroke`, `Cable`, `Purchase`, `Part.supply`, `Step.cables`, `GeometryStore.add_mesh` (STL y 3MF) y versiones dentro del `.a3d`.

## Siguiente paso exacto
1. **Integrar `agente-b`:** revisar el diff, fusionar en `main`, `agent3d skill`, todas las pruebas, y probar en el navegador los bancos Mover y Armar con `examples/prensa` y el ejemplo de biela-manivela. Comprobar que `joints.set_value` conserva `merge=True`: el arrastre por junta de A lo necesita para deshacer en un paso.
2. **Integrar `agente-a`** igual. Si las manos están a medias, terminarlas: requisitos en «Falta».
3. **Terminar Versiones (función 6).** El backend está en `backend/agent3d/plugins/versions` con pruebas. Falta `frontend/src/plugins/versions`: panel con historial (guardar, renombrar, restaurar, borrar con confirmación) y comparación en 3D. Lee `session.ext.versions = {base, blend}` y `GET /api/x/versions/{id}/parts` (poses y listas added, removed, changed). Idea: atenuar lo igual con `setTransientVisibility`, dibujar lo antiguo con `addLayer` y `decodeMesh` de `viewer/mesh.ts`, y un deslizador antes/ahora. Refrescar la lista con el evento `versions.changed`.

## Falta

**Del encargo original**
- [ ] Fase 7, manos (A): gestos pellizcar, sujetar, girar, destapar y presionar, sincronizados con los pasos de B. Animación guiada, no agarre físico, y hay que decirlo. Interruptor para ocultarlas y respeto a «reducir movimiento».
- [ ] Fase 8, resistencia (B, B-2): Gmsh + CalculiX **como procesos externos, nunca importados**. Materiales, fijaciones y cargas sobre caras, lineal y luego plasticidad y elásticos, mapa de colores, deformada animada, y validación contra soluciones analíticas (viga en voladizo). CalculiX para Windows está en conda-forge: `win-64/calculix-2.24-pl5321h7abefab_0.conda`, sha256 `301f8970959e44ec212791632bb1c77726e0a0ed482f2d80fda9b295f91f2ea3`. Necesita también arpack (nompi), libblas, liblapack, libgfortran, libgcc, libwinpthread y ucrt. Instalar dentro del proyecto en `.tools/` (ignorado por git). No descargado ni probado aún.
- [ ] README completo: instalación en Windows, uso, integración en el harness y ejemplo por API. `examples/api/agente_minimo.py` solo se probó en su demo fija, no con un modelo real.
- [ ] Revisión de producto con un subagente sonnet usando las skills `analisis-de-producto` y `ui-ux-de-producto`; aplicar lo bueno.
- [ ] Prueba completa de extremo a extremo, como persona y como IA.

**Alcance añadido** (contrato y reglas de cada una en `docs/scope-2.md`)
- [ ] A-3: 1 medir · 2 comentarios y dibujo sobre la vista · 3 importar STL y 3MF
- [ ] A-4: 8 escenas de uso
- [ ] B-3: 4 verificación geométrica · 5 ajustes y probetas
- [ ] B-4: 9 guía de construcción · 10 cableado físico
- [ ] Orquestador: 6 versiones (falta la interfaz) · 7 paneles creados por la IA · 11 revisión de riesgos (sin empezar las dos)
- [ ] `skill/guides/`: importar, ensamblar, ajustes, impresión, esfuerzos, simulación, vista, paneles, escenas, cableado, versiones, seguridad y errores. Cada una con cuándo usarla, pasos, herramientas, errores comunes y cómo comprobar. Cargadas solo cuando hagan falta. Ninguna máquina real se arranca sin confirmación humana.
- [ ] Validar las guías con un subagente sin contexto que solo tenga la skill y las herramientas, y corregir lo que no entienda.

A y B **no han recibido todavía** el alcance añadido: hay que dárselo al empezar su siguiente entrega.

**Diseño pensado para 7 y 11**
- *Paneles:* datos en `doc.ext["panels"]`. Controles que ejecutan un comando existente con un hueco para el valor, y cifras que salen de un comando de consulta y una ruta de su resultado. Validar al crear: solo comandos `edit` y `session` sin `confirm` para controles, y `query` para cifras. `panels.set` y `panels.read` sirven igual a la interfaz y a la IA. Nunca código, HTML ni direcciones externas. Un comando `edit` no puede ejecutar otro dentro con `bus.execute`; usa `ctx.run` o que `panels.set` sea `control`.
- *Riesgos:* contexto declarado (carga peso, para niños, edad, partes móviles…) más reglas sobre geometría, juntas y materiales: piezas pequeñas, atrapamientos, piezas impresas que cargan, falta de análisis. Cada riesgo con su motivo, qué falta por saber y qué prueba física haría falta. Nunca «es seguro».

## Cómo probar
```powershell
cd backend; uv sync --group dev --python 3.13; .venv/Scripts/python -m pytest; .venv/Scripts/ruff check agent3d tests
cd frontend; pnpm install; pnpm typecheck; pnpm test
```
- Servidores: `.claude/launch.json` (`api` en 8100, `web` en 5180). A usa 8110/5181 y B 8120/5182.
- **MCP de Chrome DevTools:** abre un Chrome aparte con `--remote-debugging-port=9223 --user-data-dir=<carpeta vacía>` y conecta con `attach_to_running_chrome`. No abras ni copies el perfil personal del usuario. La conexión se comprobó, pero **ninguna pantalla se ha verificado aún con ese MCP**: hasta ahora se usó el navegador integrado, y A un Chrome headless propio.
- OrcaSlicer está en `~/Agent3D/herramientas/orcaslicer-2.5.4/` de esta máquina. En otra, `print.install_slicer` lo descarga y verifica; sin él se saltan las pruebas de laminado real.

## Fallos conocidos y sin probar
- Rendimiento (200 piezas, 1,1 M de triángulos, Intel Arc integrada): media de 89 a 161 fps al orbitar, con fotogramas sueltos por debajo de 60 en lienzos grandes; una medida anterior dio 58–59 fps en los casos más exigentes. Sin medir en NVIDIA.
- Sin probar: táctil, lector de pantalla, otros navegadores e interfaz en inglés en pantalla.
- Prensa de ejemplo (`agente-b`): al cerrar unos 20 mm con la palanca a unos 46°, «Pomo izquierdo» choca con «Base». Es un defecto del diseño del ejemplo, no del detector.
- La primera simulación de la prensa tarda 35–41 s; después usa caché.
- Los errores del servidor salen solo en español.
- Al principio se actualizaron paquetes globales de Python del usuario (pillow 11.3.0→13.0.0, platformdirs 4.9.2→4.16.0, webcolors 25.10.0→24.8.0), y pillow choca con su streamlit. Se le avisó y no respondió.
