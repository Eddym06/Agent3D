# Hacer o comprobar un programa de fresadora

**Cuándo:** el usuario tiene un archivo G-code (`.nc`, `.cnc`, `.ngc`, `.tap`, `.gcode`) de un programa CAM y quiere saber si hace la pieza, cuánto tarda o si choca. También cuando no hay archivo y quiere fresar una pieza del proyecto. Agent3D lo sigue en una fresadora simulada de tres ejes y **nunca lo envía a una máquina**. Para saber qué proceso conviene y en qué orden, [fabricacion](fabricacion.md).

## Si no hay archivo
1. `cnc(do="mill_program")` con `part` escribe el G-code desde un lado: planear, vaciar por niveles, rincones con una fresa menor y agujeros, con sus cambios de herramienta y refrigerante en metal.
2. Pasa el `simulate` que devuelve a `cnc(do="simulate")`. Siempre: es la única comprobación. `holder_hit` en piezas altas pide una fresa más larga; `plunge`, una que corte al centro o un taladro previo.
3. La cara de abajo, la suela del bloque y los agujeros de los cantos piden otro programa con `side`. Las caras curvas quedan en escalones.
4. `cnc(do="engrave")` graba después un nombre con láser en una cara lisa. Está en [laser](laser.md).

## Si hay archivo
1. Pide el archivo y averigua lo que no trae escrito: medidas del bloque, dónde puso el cero del programa, cuánto muerde la mordaza y qué herramientas lleva cada T.
2. `cnc(do="simulate")` con `file`, `part` y lo que sepas. `side` es la cara que queda arriba, como `from` en `making(do="get")`; `turn` la gira en la mesa.
   Una pieza con caras en cuña se puede poner recta de dos maneras: `axes: "part"` usa los ejes de su STEP (lo normal en un CAM) y `"block"` la gira para gastar menos bloque, como `making(do="get")`. Sin `axes` se prueban las dos y vale la que casa con el programa; sale en `assumed`.
3. Mira `assumed` y `tools[].assumed`. Son datos supuestos. Con el cero, el bloque o un diámetro mal, todo lo demás está mal: confírmalos con el usuario y repite antes de sacar conclusiones.
4. Lee `warnings`, primero los `high`. Cada uno trae línea, segundo, punto (desde el cero del programa) y arreglo.

   | `code` | Qué significa |
   |---|---|
   | `rapid_hit` | Un G0 atraviesa material |
   | `gouge` | Quita material de la pieza |
   | `holder_hit`, `vise_hit` | Choca el portaherramientas o toca la mordaza |
   | `spindle_off`, `no_feed` | Corta parado o sin avance |
   | `too_deep`, `plunge` | Más hondo que su filo; entra recta sin ser broca |
   | `chip_load`, `surface_speed`, `power` | Avance, giro o potencia fuera de lo habitual: orientativo |
   | `travel`, `rpm`, `below_stock` | Fuera del recorrido, de vueltas o por debajo del bloque |
   | `length_offset`, `bad_arc` | Corrector de otra herramienta; arco que no cierra |
   | `g41`, `macro`, `subprogram`, `offsets`… | El programa usa algo que aquí no se simula: el resultado está incompleto |
   | `nothing` | No corta nada: casi siempre el cero está mal |

5. `match` compara con la pieza. `gouge` es lo cortado de más; `left`, lo que sobra. Que sobre es normal si falta otro programa, otra herramienta u otra cara: pregunta antes de darlo por fallo.
6. `cnc(do="machine")` con `line` o `at_s` lleva la máquina a ese momento para enseñárselo, y `agent_look` te lo deja ver a ti (en el banco `produce`).
7. Di al usuario qué línea falla y por qué. El arreglo se hace en su CAM (o con otros datos en `mill_program`), no a mano en el archivo; después, repite la simulación.

## Errores comunes
- **Decir que el programa es seguro.** Sin avisos solo significa que no se encontró nada con estos datos. No mira vibraciones, flexión, calor, desgaste, bridas ni la máquina concreta.
- **Dar por buenos los datos supuestos.** Sin `machine`, el metal va en un centro vertical tipo Haas VF-2 y lo demás en una fresadora de pórtico pequeña; el informe dice cuál. Si conoces la real, pásala en `machine`.
- **Usarlo para la segunda cara como si siguiera de la primera.** Cada simulación parte de un bloque entero.
- **Usarlo para el torno o cuatro y cinco ejes** (para el láser, [laser](laser.md)). Solo tres ejes, desde un lado: no ve ranuras en T ni rebajes por debajo.
- **Pedir más finura de la que hay:** `resolution_mm` es el tamaño de celda; un detalle menor no se ve.
- **Arrancar o mover una máquina real**, aunque otra herramienta lo permita, sin que la persona lo confirme en ese momento.

## Comprobar
Ningún `high` sin explicar y nada importante en `assumed` sin confirmar. Recomienda siempre la primera pasada en vacío, por encima del bloque y con la mano en la parada.
