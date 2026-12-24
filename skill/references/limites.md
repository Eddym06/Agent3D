# Qué significa cada resultado, y qué no

Nada de lo que calcula Agent3D es una certificación. Sirve para comparar variantes, descubrir errores pronto y decidir qué probar de verdad.

## Medidas y masa
La geometría es la del STEP. La masa sale del volumen y de la densidad del material asignado: si el material no viene en el archivo, es una suposición y debes decirlo. En una pieza impresa con relleno parcial, la masa real es menor; usa los gramos del laminado.

## Capturas
`agent_look` muestra la escena, no la mide. No deduzcas holguras, contactos ni tamaños de una imagen: consúltalos. Una pieza puede estar oculta, cortada o separada por la vista de explosión.

## Revisión de impresión (`print_make(do="check")`)
Son reglas geométricas sobre la malla, no una simulación.
- **Voladizos:** área con más inclinación que el límite (`needs_supports`). Los puentes cortos pueden salir bien sin soporte.
- **Pared mínima:** muestreada en puntos de la superficie. Encuentra lo habitual, pero puede escapársele un detalle muy pequeño.
- **Warping:** estimación por material y tamaño. No conoce la cama, la temperatura ni el adhesivo.
- No dice nada sobre la resistencia de la pieza impresa, que es menor entre capas.

## Laminado (`print_make(do="slice")`)
- Tiempo y gramos son la **estimación de OrcaSlicer** para ese perfil. El tiempo real varía.
- Suma todas las placas; `plates` da el detalle de cada una.
- Agent3D no envía nada a la impresora. Que lamine no garantiza que salga bien: recomienda revisar la primera capa.
- El perfil debe ser el de la impresora del usuario. Si no sabes cuál tiene, pregúntalo.

## Cómo decirlo

| En vez de | Di |
|---|---|
| «Es imprimible» | «La revisión no encontró paredes de menos de 0,8 mm ni voladizos por encima de 45° en esta orientación» |
| «Tardará 4 h 55 min» | «OrcaSlicer estima 4 h 55 min con el perfil 0.20mm Standard» |
| «Pesa 171 g» | «Gastará unos 171 g de filamento, soportes incluidos» |
