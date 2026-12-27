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

## Simulador de impresora (`print_simulator(do="simulate")`)
- Sigue el archivo real: tiempos, choques, trozos en el aire y voladizos sin apoyo (`sagging`). Da por buenos los puentes rectos de hasta 40 mm sujetos por las dos puntas y lo que sale menos de 4 mm.
- No mira temperatura, adherencia, vibraciones ni si un puente quedará bonito.

## Resistencia
- Pieza maciza, material igual en todas direcciones y carga lenta. Una impresa es más débil entre capas; el resultado lo valora aparte y sigue siendo una estimación.
- **Esquina viva o borde de una fijación:** el pico crece al afinar la malla y no es una cifra. Usa `max_away`. La esquina concentra tensión de verdad: un radio la baja.
- **Uniones de varias piezas:** siempre borrador. El roce es supuesto y no cuenta la rigidez del tornillo ni que se afloje.
- **Muelles y clips:** sigue la forma al doblarse, pero no la rotura ni el cansancio.
- **Fatiga:** un orden de magnitud con curvas de probetas impresas de otros, no una vida útil.
- **Vibraciones:** dice a qué frecuencia, no cuánto se moverá. **Pandeo:** una pieza real pandea antes.
- **Deformación al imprimir:** `estimated` sirve para comparar; solo `measured` da milímetros de esa impresora.

## Movimiento
- Cuerpos rígidos: nada se dobla ni se rompe. Las fuerzas de un choque dependen del paso; la de sujetar algo quieto es fiable.
- Los motores hacen lo que se les pide hasta su límite de fuerza: no hay calor, desgaste ni electrónica salvo que montes el circuito.
- En vivo, si el equipo no llega, el tiempo va más despacio, no peor.

## Electrónica
- El programa es el real, en un emulador. Tensiones y corrientes salen de cifras de hoja o supuestas (`assumed`); la corriente de un servo, del par en la física.
- Los grados son con aire quieto, sin disipador y con cifras típicas del encapsulado.
- El Wi-Fi y el Bluetooth son simulados: prueban la lógica y la página, no el alcance ni la seguridad.
- `board_check` no mira antenas, interferencias ni señales rápidas.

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
