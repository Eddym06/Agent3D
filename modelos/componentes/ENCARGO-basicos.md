# Encargo: ocho piezas básicas

Sigue la skill `modelos/.agents/skills/componentes-electronicos` en todo lo que toca al **modelo 3D**. Busca varias fotos y un plano acotado de cada pieza (casi siempre está en el PDF de su hoja de datos) y compáralos con tu lámina en cada vuelta: **tres vueltas como mínimo por pieza**. No preguntes nada, no uses subagentes y no hagas commit.

**Solo el modelo.** La lógica de estas piezas ya está hecha en otra rama y no usa ninguno de los `kind` de la skill. No crees fichas en `backend/`, ni `forma.forge` (se sueldan, no se atornillan), ni toques nada fuera de tus ocho carpetas. No ejecutes `scripts/componente.py`: aquí no se aplica.

Una carpeta por pieza en `modelos/componentes/ID/`, con `ficha.json` (la del modelo), `modelo.mjs`, `modelo.glb`, `NOTAS.md` y las láminas `vistas.jpg` y `detalle.jpg`:

| ID | Pines (`pin_NOMBRE`) | Qué tiene que ser |
|---|---|---|
| `resistencia` | `1`, `2` | Axial de 1/4 W: cuerpo beis con forma de hueso y patas de alambre estañado dobladas para soldar. Las bandas, en mallas o materiales aparte llamados `banda_1`, `banda_2`, `banda_3` y `banda_4`, para poder pintarlas según el valor. De serie, 220 Ω 5 % |
| `condensador` | `1`, `2` | Electrolítico radial de 100 µF 25 V: funda oscura con su franja clara y sus signos «−», tapa de aluminio con la marca de alivio, y junta de goma abajo. `1` es el positivo, con la pata más larga |
| `led` | `A`, `K` | LED de 5 mm rojo difuso: lente translúcida con su pestaña y el lado plano en el cátodo; se intuyen dentro el yunque y el poste. Material de la lente llamado `led_on`. Pata del ánodo más larga |
| `diodo` | `A`, `K` | Rectificador axial DO-41: cuerpo negro con la banda plateada en el cátodo |
| `transistor` | `E`, `B`, `C` | NPN en TO-92: cara plana con su rótulo, dorso curvo y tres patas. El orden de las patas, el de la hoja de un P2N2222A, **comprobado en su plano**; di en NOTAS qué orden pusiste |
| `mosfet` | `G`, `D`, `S` | Canal N en TO-220: lengüeta metálica con su agujero, cuerpo negro con sus muescas y patas que se estrechan. Orden de un IRLZ44N, comprobado |
| `boton` | `1`, `2`, `3`, `4` | Pulsador táctil de 6 × 6 mm: base negra, tapa metálica con cuatro remaches, botón negro redondo en su nodo `tecla`, que baja 0,25 mm, y cuatro patas en gancho. `1` y `2` están unidos por dentro, y `3` y `4` también: compruébalo en la hoja y explícalo en NOTAS |
| `potenciometro` | `1`, `2`, `3` | Rotativo de panel de 16 mm, 10 kΩ: caja metálica con sus pestañas, rosca con tuerca y arandela, eje en su nodo `eje`, que gira 300° sobre +Z, y tres patas. `2` es el cursor |

- Origen: centro de la base del cuerpo, donde toca la placa, con `+Z` arriba. En el potenciómetro, el centro del eje a la altura del plano de montaje. Las patas bajan hacia `-Z`, y cada `pin_NOMBRE` está en la punta de la suya. Separación de patas real (2,54 mm, 5 mm…), con su fuente.
- Puede haber cientos a la vez en una placa: **hasta 4 000 triángulos, 6 mallas y 80 kB** por pieza (el potenciómetro y la resistencia, hasta 6 000 y 8 mallas).
- Sin marcas ni logotipos. En un chip sí va su referencia. Sin descargar ni guardar nada de internet; puedes leer páginas.
- Cada cifra con su `source` real, o marcada como estimada. Nunca inventes una dirección.
- `node modelos/ver-componente.mjs modelos/componentes/ID/modelo.glb` en `CUMPLE`. Mira las dos láminas en cada vuelta.
- Termina una pieza antes de empezar la siguiente. Cierra solo lo que abras.
- Al final, `modelos/componentes/INFORME-basicos.md`: por pieza, direcciones de fotos y planos, qué cambió en cada vuelta, triángulos, mallas y kB, y lo más flojo que le queda.
