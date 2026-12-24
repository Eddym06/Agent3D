# Entorno: jardín (`entorno/jardin`)

Relevo para quien siga. Rama desde `main` al día (`eab65b2`). Pull request en borrador.

## Fase 1 — Registro de entornos (hecho)

- `frontend/src/plugins/scenes/demo/places/` es ahora un registro:
  - `places/types.ts`: `Place` (lo que devuelve cada lugar: `group`, `props`, `still`, `block`, `studio`, `dispose`) y `PlaceModule` (`load()` y `build(...)`).
  - `places/index.ts`: `PLACES`, `placeIds()` y `buildPlace(id, data, renderer, dark)`. Cada lugar se importa bajo demanda; abrir la demo solo descarga los recursos del lugar elegido.
  - `places/shared.ts`: lo común que ya usaba el taller (`random`, `grain`, `LOOKS`).
  - `places/workshop/index.ts`: el taller entero, con `load()` y `build()` y el mismo dibujo que antes. Se borró `demo/workshop.ts`.
- `Demo.tsx` carga el lugar por `data.place`; `show.ts` recibe el lugar ya montado (`mountDemo(scene, data, place)`). El resto de `show.ts` (física, mano, puntero, calidad automática) no cambió.
- `types.ts`: `PlaceId = "workshop" | "garden"`.
- Backend `demo.py`: `DemoData.place: Literal["workshop", "garden"] = "workshop"`; `summary` devuelve `place`. Las demos guardadas sin `place` se siguen abriendo en el taller (pydantic aplica el valor por defecto; prueba nueva en `backend/tests/scenes/test_demo.py`).
- Textos: `demo.preparing` («Preparando la demo») y `demo.illustrated` ya no hablan solo del taller.
- Captura: `docs/reports/entornos/jardin/fase1-taller.webp` (1600×1000, navegador real vía `agent.look` con la escena viva: el taller se ve igual que antes del refactor).

### Comprobado
- `pnpm typecheck`, `pnpm vitest run src/plugins/scenes/demo/demo.test.ts` (4 pruebas, incluida la del registro), `pytest tests/scenes/test_demo.py` (10 pruebas), `ruff check`, `agent3d.cli skill --check` y `contracts --check`.
- Navegador real (Chromium del agente, 1280×800): abrir Demo con `examples/prensa/prensa.a3d`; el taller carga, los botones «Aprieta» / «Tira del taco» aparecen y la escena se ve igual. Consola: solo los 2 avisos de shader preexistentes (`THREE.WebGLProgram`, X3206/X3595).

### No probado en esta fase
- MCP de Chrome DevTools (no hay ninguno configurado en esta sesión); se usó el navegador del agente (Chromium real) y capturas con `agent.look`.
- 1100×700, teclado y movimiento reducido: pendiente para la fase 6.

## Fase 2 — Bloques, luz y cámara (siguiente)

- `places/garden/index.ts` con suelo, terraza, mesa, límites, luz y volúmenes simples a escala; captura para juzgar composición.
- Registrar `garden` en `places/index.ts` y quitar el `Partial` del mapa.
- Decidir en el backend `place` de `propose()` (diseño pequeño → mesa; grande → terraza) y `staging()` con bordes del jardín.

## Fases 3 a 6 (pendientes)

3. Materiales y objetos: texturas CC0 (Poly Haven), vegetación con hojas y briznas instanciadas, árbol con sombra moteada, cielo día/atardecer, objetos que se cogen (maceta, regadera, pala, pelota, guantes).
4. Personajes: gato y perro (SkinnedMesh + AnimationMixer, animaciones y comportamiento).
5. Añadir: catálogo único en servidor, comandos (`place`, `actors`, añadir/quitar), botón «Añadir» con categorías/búsqueda/miniaturas, arrastrar y quitar, deshacer.
6. Pulido: claro/oscuro, fluidez, defectos, pruebas y capturas finales.

## Cómo verlo

```powershell
# desde la raíz
cd backend; uv sync --group dev --python 3.13; cd ..
cd frontend; pnpm install; cd ..
$env:AGENT3D_HOME = "$PWD\.home"; backend\.venv\Scripts\python -m agent3d.cli serve --port 8140 --open examples/prensa/prensa.a3d
# en otra terminal
cd frontend; $env:AGENT3D_PORT = "8140"; $env:AGENT3D_WEB_PORT = "5184"; pnpm dev
```

Abre `http://localhost:5184` y pulsa la pestaña **Demo**.

## Licencias

Sin recursos nuevos en la fase 1. En la fase 3 se anotarán en `docs/LICENSES.md` las texturas Poly Haven (CC0) y todo lo propio.
