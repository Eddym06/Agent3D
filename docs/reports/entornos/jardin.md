# Jardín · Demo

Rama `entorno/jardin` desde `5165ee8`. Con el servidor en 8140 y la web en 5184, abrir examples/prensa/prensa.a3d y pulsar Demo.

## Registro

Carga diferida por lugar. El taller sigue siendo el valor por defecto para datos antiguos. Chrome DevTools MCP, Chrome en modo sin ventana a 1600 × 1000. [Taller](jardin/taller.webp). La prensa está centrada. La mano de la herramienta superior queda cortada, la pista ocupa el primer plano y el fondo es muy cercano. Conservo el encuadre del taller por compatibilidad. En el jardín probaré una cámara más baja y un fondo más profundo.

Pasaron pnpm typecheck y las 10 pruebas de test_demo.py. El entorno de pruebas y las herramientas de captura están fuera del contenido distribuido.

## Escala, luz y cámara

Con la prensa seleccionar Jardín o ejecutar `scenes.demo {"place":"garden"}`. Para volver usar Taller. [Bloques de día](jardin/escala.webp). Por encima de 600 mm de planta se propone la terraza. En el primer pase la cerca se cortaba por el plano lejano, el modelo quedaba oscuro por el contraluz y la pista casi tocaba el calzo. Amplié el recorte sólo al dibujar, cambié la dirección de la luz y abrí el encuadre. Quedan el ritmo repetido de la valla, el tronco recto y la falta de flores. La apertura y la luz cambian con el tema.

## Materiales y objetos

[Terraza y mesa](jardin/terraza.webp). Los primeros arbustos eran transparentes, los tallos repetían la misma curva y el guante tenía la palma plana. Aumenté la cobertura, varié las enredaderas y rehíce el cuero. La geometría nace de semillas fijas. Los modelos se generan al montar. Madera CC0 reutilizada, fuentes en docs/LICENSES.md. En Chrome se elevó la pelota 110 mm con motion.live_pull, se soltó y se reinició. El resto inicial no mostró desplazamientos en 0,3 s. Los choques de las herramientas son aproximados. Pasan 11 pruebas de demo y el chequeo de tipos.

Fase 3. Queda afinar el encuadre de los útiles laterales y probar agarre manual. Sigue modelado y movimiento de personajes. Faltan pruebas de conjunto, memoria y fluidez.
