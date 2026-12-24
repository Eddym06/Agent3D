# Versiones y vuelta atrás

**Cuándo:** antes de un cambio grande, al llegar a algo que funciona, o para enseñar qué cambió.

| Quieres | Usa |
|---|---|
| Deshacer lo último | `project_history(do="undo")` |
| Probar algo un momento | `project_history(do="checkpoint")` y `project_history(do="restore")`. Se pierde al cerrar el proyecto |
| Conservarlo | `versions(do="save")` con nombre y nota, y después `project_file(do="save")` |
| Saber qué cambió | `versions(do="compare")`, y `versions(do="show")` para verlo en 3D |
| Volver a una versión | `versions(do="restore")`. Se puede deshacer |

## Mejorar un diseño con método
1. Acuerda **qué es mejor** con un número: menos de 100 g, sin soportes, factor mayor que 3.
2. Mide el punto de partida y `versions(do="save")`.
3. Cambia **una** cosa cada vez: material, orientación o forma. La forma se cambia en el CAD y se vuelve a importar.
4. Repite la misma medición en las mismas condiciones y compara en una tabla corta.
5. Si empeora, `versions(do="restore")`. Para al cumplir el objetivo o tras tres intentos sin avance, y explica qué lo limita.

## Errores comunes
- **Comparar tras reimportar un STEP como proyecto nuevo:** los ids cambian y todo sale como quitado y añadido.
- **Olvidar `project_file(do="save")`:** la versión vive dentro del archivo. Un ejemplo no se sobrescribe: se guarda como copia en la carpeta del usuario; dale otro nombre con `path`.
- **Dejar la comparación abierta:** ciérrala con `versions(do="show")` y `version: null`.
- `versions(do="delete")` no se puede deshacer: pide permiso.

## Comprobar
`versions(do="list")` la muestra, y `versions(do="compare")` dice lo que esperabas y nada más.
