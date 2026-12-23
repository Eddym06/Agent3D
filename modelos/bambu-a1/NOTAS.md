# Notas técnicas — Modelo 3D tipo Bambu Lab A1

## Medidas reales (de `ficha.json` y especificaciones públicas)
- **Estructura y volumen útil**: `i3`, cama `256 × 256 × 256 mm` (leído directamente de `bambu-a1/ficha.json`).
- **Envolvente principal**: `386 × 416 × 432,5 mm` en la estructura principal (referencia oficial en `ficha.json`: `385 × 410 × 430 mm`; con la pantalla lateral derecha y el racor superior alcanza `X [-195,8, +219,3]`, `Z 438,3 mm`).
- **Saliente libre de la boquilla**: `4,76 mm` (punta exacta en `z = 0`, calcetín de silicona desde `z = 5,05 mm` con bisel incluido, conductos de aire desde `z = 6,8 mm`).
- **Altura mínima de la barra (`beam`)**: `>= 25 mm` (`min.z = 26,6 mm` en el modelo).
- **Pantalla táctil derecha**: formato `3,5"` (`80 × 50 mm` exterior, `71 × 41,5 mm` vidrio apagado) montada en el frente derecho de la base sobre bisagra articulada.
- **Guía lineal X**: perfil `MGN12` (`12 mm` de altura) con acanaladuras de rodadura y tornillos `M3` cada `25 mm`.

## Medidas estimadas y decisiones de diseño
- **Altura de la cama sobre el suelo (`F = 78,0 mm`)**: estimada dentro del rango real (`~75–82 mm`) para dar holgura completa a `beam` en `Z = 256 mm` (`405,0 mm` bajo el travesaño en `407,5 mm`) y librar las guías Y (`51,4 mm` frente a `F - 26,0 = 52,0 mm`).
- **Cama y placa PEI**: chapa de `262 × 262 mm` con lengüeta frontal de `15 mm` y pestaña trasera de limpieza de `10 mm`, cama de aluminio de `3,6 mm` y bastidor en H bajo la cama.
- **Cabezal (`head`)**: `59,7 × 52,2 × 84,9 mm`. Tapa frontal superelipsoidal con doble curvatura suave real (`tapaAbombada`) y ventilador central de `7` aspas inclinadas tras rejilla horizontal de `3` lamas.
- **Acabado y materiales**: cuerpo en dos tonos diferenciados de gris claro cálido (`#c3c1bc` y `#a6a49f`) más acentos gris titanio (`#82807c`), poleas en metal mecanizado oscuro satinado (`#4b5058`) para evitar reflejos quemados, columnas Z con pie escalonado, semicaras bitono, junta lateral y rebaje frontal moldeado, y travesaño superior en 3 piezas con esquineras y rebaje frontal.
- **Módulo compartido y peso**: `modelo.mjs` importa las utilidades reutilizables desde `.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs`. Resultado validado con `ver.mjs`: **CUMPLE**, `70.578` triángulos, `39` mallas, `15` materiales, `3.351 kB`.

## Qué quedó flojo o mejorable
- **Tubo PTFE móvil hacia el cabezal**: al moverse los cuatro nodos rígidamente sin deformación en el simulador, el tubo PTFE principal recorre la parte trasera derecha de `base` en catenaria fuera del paso de `beam`, mientras el cabezal muestra los cuatro racores del hub y el lazo USB-C.
- **Interior de columnas Z y cara oculta inferior de la cama**: las columnas muestran el husillo y labios guardapolvo pero no el carro interno completo ni los motores Z ocultos; bajo la cama el bastidor y rodamientos están resueltos pero sin sensores internos ni cableado térmico detallado.
- **Soporte superior de bobina**: omitido el brazo porta-bobinas largo sobre el travesaño superior para preservar la altura compacta de `~430 mm` de la ficha; se modeló solo la guía compacta de filamento.
