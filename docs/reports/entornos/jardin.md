# Jardín · Demo

Rama `entorno/jardin` desde `5165ee8`. Con el servidor en 8140 y la web en 5184, abrir examples/prensa/prensa.a3d y pulsar Demo.

## Registro

Carga diferida por lugar. El taller sigue siendo el valor por defecto para datos antiguos. Chrome DevTools MCP, Chrome en modo sin ventana a 1600 × 1000. [Taller](jardin/taller.webp). La prensa está centrada. La mano de la herramienta superior queda cortada, la pista ocupa el primer plano y el fondo es muy cercano. Conservo el encuadre del taller por compatibilidad. En el jardín probaré una cámara más baja y un fondo más profundo.

Pasaron pnpm typecheck y las 10 pruebas de test_demo.py. El entorno de pruebas y las herramientas de captura están fuera del contenido distribuido.

## Escala, luz y cámara

Con la prensa seleccionar Jardín o ejecutar `scenes.demo {"place":"garden"}`. Para volver usar Taller. [Bloques de día](jardin/escala.webp). Por encima de 600 mm de planta se propone la terraza. En el primer pase la cerca se cortaba por el plano lejano, el modelo quedaba oscuro por el contraluz y la pista casi tocaba el calzo. Amplié el recorte sólo al dibujar, cambié la dirección de la luz y abrí el encuadre. Quedan el ritmo repetido de la valla, el tronco recto y la falta de flores. La apertura y la luz cambian con el tema.

## Materiales y objetos

[Terraza y mesa](jardin/terraza.webp). Los primeros arbustos eran transparentes, los tallos repetían la misma curva y el guante tenía la palma plana. Aumenté la cobertura, varié las enredaderas y rehíce el cuero. La geometría nace de semillas fijas. Los modelos se generan al montar. Madera CC0 reutilizada, fuentes en docs/LICENSES.md. En Chrome se elevó la pelota 110 mm con motion.live_pull, se soltó y se reinició. El resto inicial no mostró desplazamientos en 0,3 s. Los choques de las herramientas son aproximados. Pasan 11 pruebas de demo y el chequeo de tipos.

## Personajes

En la barra, Ver jardín y Ver diseño. [Conjunto](jardin/jardin.webp) · [Atigrado](jardin/gato.webp) · [Marcha](jardin/camina.webp) · [Sentado](jardin/paso.webp) · [Collie](jardin/perro.webp) · [Descanso](jardin/collie.webp) · [Jardinera](jardin/jardinera.webp) · [Saludo](jardin/saluda.webp).

La búsqueda de animales riggeados dio bípedos y modelos de baja poligonización. Usé tres figuras propias. Al revisar en Chrome el primer perro tenía el hocico cortado, el gato presentaba una cola segmentada y el sombrero dejaba salir el pelo. Aumenté el campo de muestreo, uní la cola con anillos y amplié la copa. En la primera vista general la jardinera miraba al fondo, el árbol le tapaba la cabeza y la mesa cortaba al gato. Separé las rutas, cambié el árbol y añadí el giro de vuelta. Las tomas de detalle usan la cámara del visor y la pausa de movimiento reducido, y las de acción el reloj de la Demo.

La marcha y las miradas son animaciones. Los animales tienen piel ligada a huesos. La persona tiene articulaciones por grupos. Los tres evitan el frente del diseño y las posiciones de partida de las cosas. El apoyo de patas, el giro y el gesto de aseo son aproximados. Los personajes no participan en el cálculo de fuerzas. El tamaño de los tres modelos externos es cero bytes, se generan con código.

## Catálogo

[Añadir](jardin/catalogo.webp). La búsqueda funciona con tildes o sin ellas. La primera versión cortaba la última fila, los personajes quedaban ocultos al fondo y las imágenes del banco y la silla enseñaban el respaldo. Pasé los personajes arriba, corregí la cámara de miniaturas y fijé la altura desplazable. Los modelos y las masas salen de `scenes.demo_get {"catalog":true}`. Prueba con `scenes.demo_edit {"add":{"model":"cat","near":"pot","id":"miso"}}`, `{"move":{"id":"miso","behavior":"sit"}}` y `{"remove":"miso"}`. Reabre con `scenes.demo` para iniciar la física según el documento. `project.undo` revierte una edición. La colocación automática usa envolventes y busca hueco sobre la mesa o el patio. Si se especifica una posición ocupada, devuelve un error con indicación para recolocar.

Probado en Chrome: añadí un segundo gato, lo enfoqué, lo moví con la flecha derecha de X=7 a X=37, lo quité y deshice. La consulta devolvió el gato en X=37. Al principio no cabía el banco entre las rutas de los animales y la mesa. Amplié las losas. Pasan ambas pruebas del jardín, incluido añadir cada modelo, y TypeScript.

Fase 5. Quedan pruebas generales, memoria, vistas extremas y pulido en el navegador. Sin probar todavía agent.look, guardado en disco o GPU física.
