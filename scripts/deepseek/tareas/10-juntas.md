# Más uniones y movimientos ligados

Hoy hay `fixed`, `revolute` y `slider`. El proyecto ya admite también `ball`, `cylindrical`, `planar` y `pin_slot` (`core/models.py`).

- Añade `ball` y `cylindrical`, con sus topes.
- **Uniones que se mueven juntas:** dos ruedas dentadas (la relación sale de sus dientes), piñón y cremallera, tornillo y tuerca (paso), y correa o relación escrita a mano. Con su sentido de giro correcto.
- **Colocar engranajes ya engranados:** distancia entre ejes y giro inicial calculados, también con corona interior y desplazamiento de perfil.
- **Accionamiento:** declarar que una unión lleva motor, con su par o fuerza máxima y su velocidad, como datos.

Comprueba en el lenguaje que las relaciones no se contradicen en un lazo: un tren de tres ruedas sí, tres ruedas engranadas entre sí en triángulo no.

El modelo del proyecto todavía no guarda relaciones entre juntas; la física en vivo sí tiene una (`Coupling` en `motion/mjc.py`). No toques esos archivos: describe en el informe qué dato nuevo haría falta.

Hecho cuando una reductora de dos etapas y un planetario salen engranados sin cortarse en 25 posiciones de una vuelta, con la relación calculada a mano, y una pinza de piñón y dos cremalleras abre y cierra a la vez por los dos lados.
