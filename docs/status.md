# Estado

Actualizado: 23-12-2026.

| Fase | Responsable | Estado |
|---|---|---|
| 0 Base, contratos, diseño, shell | Orquestador | Hecha |
| 1–3 Importar, visor, ensamblar | A | Hecha e integrada. Informe: `docs/reports/A-1.md` |
| 5–6 Movimiento y pasos | B | Terminadas en `agente-b`; falta revisar e integrar |
| 4 Agente (MCP, API, cursor, capturas, notas) | Orquestador | Hecha |
| 7 Manos | A | En marcha |
| 8 Resistencia | B | Tras la 6 |
| 9 Impresión | Orquestador | Hecha. Laminado real probado con OrcaSlicer 2.5.4 (Bambu, Creality y Prusa). Sin enviar a impresoras |
| Skill del harness, README, revisión de producto | Orquestador | Pendiente |

## Alcance añadido
Detalle, contrato y criterio de terminado en `docs/scope-2.md`. Contratos ampliados: `EntityRef`, `SavedView`, `Stroke`, `Cable`, `Purchase`, `Part.supply`, `Step.cables`, geometrías de malla y versiones en el `.a3d`.

| Función | Responsable | Entrega | Estado |
|---|---|---|---|
| 1 Medir · 2 Comentarios y dibujo · 3 STL y 3MF | A | A-3 | Asignada |
| 8 Escenas de uso | A | A-4 | Asignada |
| 4 Verificación geométrica · 5 Ajustes y probetas | B | B-3 | Asignada |
| 9 Guía de construcción · 10 Cableado físico | B | B-4 | Asignada |
| 6 Versiones · 7 Paneles de la IA · 11 Riesgos | Orquestador | — | En marcha |
| Guías `skill/guides/` y su validación | Orquestador | — | Con cada integración |

A y B lo reciben al empezar su siguiente entrega; no se les interrumpe.

**Traspaso: lee `CONTINUAR.md`.** Versiones: backend hecho, falta la interfaz. Paneles y riesgos: sin empezar.

## Para retomar
Worktrees en `.worktrees/a` (rama `agente-a`) y `.worktrees/b` (rama `agente-b`). Los informes están en `docs/reports/`.
