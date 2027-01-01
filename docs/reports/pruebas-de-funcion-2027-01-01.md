# Pruebas de función (1-1-2027)

Elegida por el dueño entre las mejoras propuestas el 1-1-2027. Un mecanismo puede no chocar, aguantar y no hacer su trabajo: una pinza que no sujeta pasaba la prueba final.

## Hecho
- **Requisito `function`.** Repite el movimiento de una simulación ya hecha y mira condiciones: posición, velocidad, fuerza, par y motor de una junta; apriete entre dos piezas, cuánto resbala, gira o sube una. En todo un tramo, en algún momento o al acabar.
- **Varias vueltas seguidas** sin recolocar nada, para ver si vuelve a funcionar.
- **Cuenta en la prueba final**, con los demás requisitos. Si nadie ha escrito una, lo dice en Movimiento.
- **Si falla**, da la cifra, cuándo y en qué vuelta, y guarda la simulación para verla. Ocupa el sitio de la anterior del mismo requisito.

## Por qué así (para `decisions.md`)
- El movimiento se copia de una simulación, no se escribe en el requisito: la IA lo ha visto antes y su lista de herramientas casi no crece.
- Parte siempre del montaje: la respuesta depende del diseño y no de dónde se dejó una pieza.
- Inestable, en borrador o sin datos es «no se sabe». Si dos piezas se atraviesan, es que no.
- El formato pasa al 3: un Agent3D anterior perdería el requisito sin decirlo.
- `motion.simulate` se partió en calcular (`perform`) y guardar (`keep`). Hace lo mismo que antes.

## Límites
- Los dientes se mueven por su acople, no por contacto: un fallo de engrane no sale.
- Entre piezas unidas por una junta no se calcula el apriete, y se dice.
- Se mira en cada fotograma, 60 por segundo. Contra un máximo se vigila además el mayor pico de cada junta y de cada contacto.
- Son piezas rígidas, con el rozamiento del catálogo.

## Sin comprobar
La pantalla en un navegador: solo se añadió el nombre y el texto de estos requisitos. Falta la ventana para crearlos; hoy los escribe la IA.
