# El escritorio

25-12-2026, rama `escritorio`. Tercer lugar de la Demo, solo con datos (`places/desk.json`).

| De día | De noche | Con un diseño de 500 mm |
|---|---|---|
| ![Día](escritorio/dia.webp) | ![Noche](escritorio/noche.webp) | ![Grande](escritorio/grande.webp) |

**Hecho por agy** (Gemini Helium medio, unos 8 minutos en total): taza, ratón, teclado y monitor, entregados ya reducidos y con ficha. Encargo: `modelos/objetos/ENCARGO-escritorio.md`.

**Preparado de Poly Haven:** 17 objetos, el roble, la pared y dos luces. El escritorio descarga unos 3 MB.

**Nuevo en el sistema:** tablero de una pieza (`top: slab`), ventana que solo se nota por su sombra (`window`), objetos con pinza (`stands: clamp`), y en el preparador girar la veta, aclarar un color y quitar la dominante de un cielo.

## Fallo encontrado y corregido
El preparador perdía los puntos de apoyo al simplificar las formas de choque: la taza se volcó, el teclado cojeaba 6° y el metro del taller también se volcaba. Ahora los conserva. Dos pruebas nuevas lo vigilan: cada objeto se tiene en pie solo, y ningún objeto suelto empieza tocando a otro.

## Comprobado
- Prensa, barrera con Arduino, biela y un bulto de 500 × 350 × 300 mm; la mano coge el ratón. Consola limpia, en claro y oscuro.

## Flojo o sin comprobar
- El Intro del teclado es recto, no en L como en el teclado español.
- En la taza, si te acercas mucho, se nota la unión del asa. El ratón es algo sencillo.
- Sin medir la fluidez en otro equipo. Las masas son estimadas.
