# Proyectos entre versiones (1-1-2027)

Elegida por el dueño entre las mejoras propuestas el 1-1-2027.

## Qué pasaba
Del 23 al 31 de diciembre se añadieron acoples, acabados y muelles sin subir el número del formato, que seguía en 1. Comparando los ocho proyectos de `examples` con el modelo de datos de cada día, el del 31 de diciembre rechazaba dos, el del 30 tres y el del 24 cuatro, con «manifest.json no cumple el formato», como si estuvieran dañados. Los 18 proyectos antiguos del repositorio sí cumplen el formato de hoy.

## Hecho
- El formato pasa al 2. Un proyecto más nuevo dice «actualiza Agent3D», también en las copias de antes de este cambio, que ya sabían decirlo.
- `contracts/formatos.json` guarda la huella de cada número, y `agent3d contracts` se niega a seguir si cambia lo que se guarda sin subirlo. El CI ya lo ejecuta.
- Una prueba abre un proyecto de cada formato anterior y lo vuelve a guardar.
- Si solo hay campos de más, se pide actualizar aunque el número coincida.

## Por qué así (para `decisions.md`)
El contrato sigue rechazando lo que no conoce, para no guardar encima y perderlo. A cambio, un proyecto que no use nada nuevo tampoco se abre en un Agent3D anterior: se prefiere pedir que se actualice a abrirlo a medias.

## Límites
La huella no ve lo que cada plugin guarda en `ext`. Cuándo subir el número por eso está en `docs/architecture.md`, «El formato».
