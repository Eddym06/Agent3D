# Arquitectura

```
 persona ─ interfaz (React + three.js) ─┐
                                        ├─ POST /api/commands/{nombre} ─ Bus ─ plugin ─ Documento
 IA ─ MCP o function calling ───────────┘                                 │
          ▲                                                               ▼
          └──────────────── eventos por WebSocket ◄──────────────── EventHub / trabajos
```

- `core/models.py` es el contrato. Tras cambiarlo: `agent3d contracts` y `pnpm contract`.
- **Document** (se guarda y se deshace) y **Session** (vista compartida, no se deshace).
- **Unidades:** mm, grados, kg, kg/m³, N, N·m, MPa, s. Z arriba. Cuaterniones `[x, y, z, w]`. Poses absolutas. MuJoCo usa `[w, x, y, z]` y metros: convierte en la frontera.
- **.a3d:** ZIP con `manifest.json`, `geometria.step`, `mallas/<geometría>.a3dm`, `anotaciones/`, `resultados/`. Al abrir se valida todo y nunca se ejecuta contenido del proyecto.
- **Entrada de CAD:** STEP + JSON según `contracts/input.schema.json`. Ejemplo en `examples/prensa/`.

## Varias IA a la vez
- Quien llama va en `by` y viaja con cada cambio, evento y trabajo. Sin equipo está vacío.
- Un comando `edit` calcula sobre una copia **sin bloquear** y se guarda después; si el proyecto cambió, se junta o se repite. Por eso no debe tener efectos fuera de `ctx.doc`: puede ejecutarse más de una vez. Sus `ctx.emit` salen solo si se guarda.
- Un comando que no edita pero tarda lleva `blocking=True`: tampoco bloquea.
- `Runtime.save` es el único sitio donde cambia el documento. Un plugin añade una comprobación en `app.guards`; el equipo (`plugins/team`) es una de ellas.

## Trampas al desarrollar
- Tras un `git pull`, `pnpm build`: el puerto 8100 sirve la interfaz compilada. El servidor avisa si está desfasada.
- `main.tsx` no puede llevar `import.meta.glob`: Vite lo adelanta y las hojas de los plugins se cargarían antes que las de la base. Hay una prueba que lo vigila.
- Orca, sin interfaz, supone siempre «Cool Plate». Hay que decirle la cama (`--curr-bed-type`) o calienta mal.
- En Linux sin pantalla hace falta EGL para dibujar sin navegador. El CI de Windows no tiene OpenGL: las pruebas que dibujan se saltan o lo toleran allí.
- MCP de Chrome DevTools: abre un Chrome aparte con `--remote-debugging-port=9223 --user-data-dir=<carpeta vacía>` y conéctalo a él. No abras ni copies el perfil personal de nadie.

## Avisos en dos idiomas
El servidor y la IA hablan en español. Con la interfaz en inglés, `src/core/avisos.ts` cambia los avisos al mostrarlos, sin tocar los datos, con la tabla `avisos.en.json`. La tabla se mantiene con `scripts/avisos.py`: `faltan` dice qué textos no tienen traducción. Los textos de la interfaz van aparte, con `t()`.

## Añadir una función

Backend, `agent3d/plugins/<id>/__init__.py`:

```python
class PaintParams(Params):
    parts: list[str] = Field(description="Piezas a pintar")
    color: str

@command("parts.paint", "Pintar piezas", kind="edit", targets=lambda p: p.parts, examples=[{"parts": ["p_1"], "color": "#ff0000"}])
def paint(ctx: Context, p: PaintParams) -> dict:
    """Cambia el color. Esta descripción es la que lee la IA: di qué hace, unidades y límites."""
    for pid in p.parts:
        ctx.part(pid).color = p.color
    return {"painted": len(p.parts)}
```

Con eso ya existe como botón posible, endpoint, herramienta MCP y función. Cálculos largos: `job=True`, `ctx.job.progress(0.4, "Mallando")`, `ctx.job.check()`, `ctx.job.run_process([...])`, caché con `ctx.app.jobs.cache_key/cache_path`. Descargas: `with Downloads(ctx.job, [(nombre, bytes)]) as d: d.fetch(...)` de `core/downloads.py`; la isla sale sola. Para aplicar cambios al terminar, `ctx.commit(lambda doc: ...)`. Datos persistentes propios en `doc.ext["<id>"]`; binarios en `app.project.results["<id>/archivo"]`; rutas binarias extra con `router` → `/api/x/<id>/...`. Emite eventos propios con `ctx.emit("<id>.algo", {...})`.

La IA no ve un comando nuevo suelto si se parece a otros: añádelo a su grupo en `plugins/agent/toolset.py`. Una prueba limita el total de herramientas.

Frontend, `src/plugins/<id>/index.ts` con `export default definePlugin({...})`: bancos, paneles, herramientas de vista, acciones con atajo, `onScene`, `onEvent`, textos en `messages`. Lee de `useStore`, cambia solo con `run()`/`runJob()`, dibuja solo con `SceneApi` y componentes de `src/ui`.
