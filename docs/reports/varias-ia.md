# Varias IA a la vez: qué se midió

26-12-2026, Windows 11. **Las IA son guiones, no modelos.** Esto prueba que el sistema aguanta; no dice nada de la calidad ni del gasto de modelos reales. Lo que «piensa» cada una es una pausa inventada.

## El mismo robot con una IA y con tres
Base con taladros y patas, brazo de dos juntas y caja de electrónica con tapa. Entran por HTTP, por el mismo camino que una IA. Cometen errores a propósito: un taladro que falta, un eje de 22 mm en vez de 20, una caja que no cabe y mover una pieza ajena. Mientras, una «persona» cambia el color de la base.

| | Una, sin pausas | Tres, sin pausas | Una, piensa 2 s | Tres, piensan 2 s |
|---|---|---|---|---|
| Tiempo | **1,3 s** | 3,3 s | 47,6 s | **26,8 s** |
| Llamadas | 51 | 82 | 51 | 77 |
| Espera media por llamada | 19 ms | 12 ms | 8 ms | 8 ms |
| Espera máxima | 152 ms | 104 ms | 32 ms | 58 ms |
| Rechazos por pieza ajena | 0 | 1 | 0 | 1 |
| Motivos de entrega devuelta | 4 | 4 | 4 | 6 |
| Cambios perdidos | **0** | **0** | **0** | **0** |

El resultado es el mismo las cuatro veces: 6 piezas, 318 286,5 mm³, 5 juntas, ningún choque quieto ni al mover, tres módulos aceptados.

- Tres ganan solo porque piensan a la vez: 1,8 veces más rápido, no 3. Coordinarse cuesta la mitad más de llamadas.
- Si pensar no costara tiempo, una sola sería más rápida.
- Una espera no incluye `team.wait`, la entrega ni la revisión. Con el navegador abierto sube a 126 ms de media, porque el cursor llega antes que la acción.
- Es una sola pasada de cada caso.

## Cambiar algo mientras otra calcula
Una IA calcula `biblioteca.reductora_planetaria` y otro va cambiando el nombre de una pieza.

| | Cálculo | Cambios de nombre | Espera media | Espera máxima |
|---|---|---|---|---|
| Antes | 13 s | | 13 s | 13 s |
| Dos IA con nombre | 13,5 s | 69 | 6 ms | 326 ms |
| Una IA sin nombre y la persona | 12,8 s | 68 | 1 ms | 1 ms |

No se pierde ninguno.

## Pruebas
`backend/tests/team/`: 36. Los fallos medidos antes, uno por uno; estrés con hilos y semilla fija; dueños, encajes, entregas, buzón, pausas y física en vivo; el robot con una y con tres por HTTP; dos clientes por MCP real a la vez.

La demostración encontró un fallo que las pruebas no vieron: una pregunta ya leída y sin contestar dejaba de salir, pero seguía impidiendo entregar. Está corregido y tiene prueba.

## Color
Medido con distancia en OKLab, simulando los tres tipos de daltonismo. La pareja más parecida, contando el azul y el naranja (0 es idéntico; se ve la diferencia desde 0,02):

| | Visión normal | Protanopia | Deuteranopia | Tritanopia |
|---|---|---|---|---|
| Claro | 0,136 | 0,071 | 0,087 | 0,048 |
| Oscuro | 0,147 | 0,130 | 0,094 | 0,070 |

En claro hay parejas que se acercan: por eso el nombre va siempre al lado. El contraste sobre el panel es de 4,5 o más.

## Capturas
IA simuladas, con el cursor de cada una y el destello de lo que acaba de cambiar.

| | Claro | Oscuro |
|---|---|---|
| Cerrada | ![](varias-ia/cerrada-claro.webp) | ![](varias-ia/cerrada-oscuro.webp) |
| Abierta | ![](varias-ia/abierta-claro.webp) | ![](varias-ia/abierta-oscuro.webp) |

Mirado también a 1010×700 y 390×760, con «reducir movimiento» y la consola limpia.

## Repetirlo
```
backend/.venv/Scripts/python -m agent3d.cli serve --port 8150
backend/.venv/Scripts/python scripts/varias_ia.py demo --url http://127.0.0.1:8150 --pausa 3
backend/.venv/Scripts/python scripts/varias_ia.py medir --pausa 2
```
`demo` abre un proyecto nuevo en ese servidor; si hay algo sin guardar, se niega. `medir` usa servidores propios.

## Sin probar
- Modelos reales: reparto, calidad y gasto.
- Más de tres IA construyendo a la vez, sesiones de horas y proyectos de cientos de piezas con equipo.
- Lector de pantalla y pantalla táctil. El teclado, solo en parte.
