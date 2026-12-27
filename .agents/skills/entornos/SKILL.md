---
name: entornos
description: Cómo crear un entorno de la Demo de Agent3D (jardín, cocina, calle…), con personajes y animales y con objetos que se añaden, qué calidad debe tener y cómo entregarlo. Úsala al crear, mejorar o revisar cualquier entorno, personaje o modelo de la Demo.
---

# Entornos de la Demo

La Demo pone el diseño del usuario a su escala en un lugar reconocible, con física de verdad: se cogen los objetos y se accionan las juntas. El listón es 3D Builds, de Claude: quien lo abra debe reconocer el lugar en un segundo y querer tocarlo. **El protagonista es siempre el diseño, no el decorado.**

Lee antes: `CLAUDE.md`, `docs/entornos.md` (catálogo, capas, orden y fuentes), `docs/architecture.md`, `docs/design.md` y `docs/LICENSES.md`.

## Forma de trabajar

1. **Un entorno por rama:** `entorno/<id>`, desde `main` al día (`entorno/jardin`). Abre un pull request en borrador con el primer push.
2. **Sube después de cada fase, aunque no esté terminada.** Los créditos pueden acabarse en cualquier momento: lo que solo está en tu equipo se pierde. Nunca acumules más de una hora de trabajo ni termines un turno sin `git push`.
3. **Deja siempre el relevo** en `docs/reports/entornos/<id>.md`: hecho, a medias, siguiente paso, cómo verlo y qué no has probado. Actualízalo en cada push, para que otra persona o IA siga desde ahí.
4. **Párate al terminar un entorno.** No empieces el siguiente hasta que la persona vea las capturas y lo apruebe.
5. No hagas push a `main`, no fusiones y no uses `--force`. Si no tienes permiso de escritura, trabaja en un fork y abre el pull request desde él.
6. Mensajes de commit en español, sin líneas de atribución.

### Fases, cada una con su push

| Fase | Qué queda en la rama |
|---|---|
| 1. Hoja | Su hoja con superficie, pared, luz y cámara, partiendo de la más parecida |
| 2. Bloques | Suelo, límites, luz y volúmenes simples a escala. Captura para juzgar la composición antes de gastar en detalle |
| 3. Materiales y objetos | Texturas, modelos, vegetación y objetos que se cogen |
| 4. Personajes | Personas y animales con su movimiento |
| 5. Añadir | Catálogo y edición, para la IA y para la persona (solo en el primer entorno; después se amplía el catálogo) |
| 6. Pulido | Claro y oscuro, fluidez, defectos corregidos, pruebas y capturas finales |

## Cómo está hecho hoy

**Un lugar es un archivo de datos y sus objetos salen de una biblioteca.** Un lugar nuevo no lleva código propio: si hace falta, lo que falta es un objeto o un constructor.

| Qué | Dónde |
|---|---|
| Hojas de lugar | `backend/agent3d/plugins/scenes/places/ID.json`; cada campo se explica en `places.py`, que también las comprueba |
| Ficha de objeto o personaje | `backend/agent3d/plugins/scenes/library/models/ID.json` (`library.py`): nombre, medidas, masa, apoyo, formas de choque y licencia |
| Materiales y cielos | `library/materials.json` y `skies.json` |
| Formas, texturas y cielos | `frontend/src/plugins/scenes/library/`: `models/ID.glb`, `materials/`, `skies/`; `made.ts`, objetos con código; `actors/`, personajes |
| Montador | `frontend/src/plugins/scenes/places/stage.ts`. No nombra ningún lugar ni objeto |
| Constructores (césped, losas, valla, plantas, listones) | `places/builders/`; uno nuevo se apunta también en `BUILDERS` de `places.py` |
| Demo: física, mano, puntero, interfaz | `frontend/src/plugins/scenes/demo/` y `backend/…/scenes/demo.py` |

### Añadir un objeto
1. Escribe su receta en `scripts/biblioteca.json` o, si lo haces tú, en `modelos/objetos/ID/receta.json`: de dónde sale, giro, escala, textura, caras y la ficha (`card`). Vale un `.gltf` descargado o un `.glb` de `modelos/`.
2. `backend/.venv/Scripts/python scripts/biblioteca.py CARPETA_DE_ORIGINALES ID`. Reduce, mide y escribe el `.glb` y la ficha.
3. Mira el objeto en la Demo con `scenes.demo_edit` (`add`) y anota su fila en `docs/LICENSES.md`.

### Añadir un lugar
Copia la hoja más parecida o parte de ella con `like`. Prueba antes con `scenes.place_save`, sin tocar archivos; cuando esté aprobada, guárdala en `places/ID.json`.

### Hechos que te ahorran tiempo
- **mm, Z arriba, desde el centro del diseño.** En `decor`, la Y se mide desde el borde del fondo (`edge`). `loose` se aparta solo de un diseño grande.
- `decor` no choca con nada; `loose` sí, y se coge. Lo que se añade esquiva los dos.
- La luz con sombras cubre solo `shade`: cuanto más justa, más nítida.
- `staging()` pone bordes invisibles con las medidas de la superficie, y `show.ts` limita con ellas hasta dónde se arrastra.
- Los recursos se descargan solo al abrir la Demo y solo los que usa ese lugar.
- Los textos visibles van con `t()` en `messages.ts`, en español y en inglés; el nombre y el título de un lugar, en su hoja. **Las demos ya guardadas deben seguir abriéndose.**

## Calidad exigida

### Composición
- El diseño, grande y delante, ocupando entre un tercio y la mitad del alto. Pocas cosas al lado y algo detrás que diga dónde estamos.
- Cámara de salida baja, entre 5° y 12° sobre la horizontal. Nada tapa el diseño ni los botones.
- Tres planos siempre: cerca, medio y fondo. Ni pared desnuda, ni horizonte vacío, ni borde del suelo a la vista desde ningún ángulo permitido.
- **Escala real.** Una silla mide 450 mm de asiento, un gato unos 460 mm de cuerpo y una persona 1700 mm. Un diseño pequeño va sobre una mesa del lugar; uno grande, en el suelo. Decide por su tamaño y pruébalo con uno de cada.

### Materiales y luz
- Materiales físicos con color, normal y rugosidad. Texturas a escala real, sin repetición visible: varía tono y giro, y rompe el dibujo con manchas, hojas o desgaste.
- Cantos matados y grosor real: nada de planos sin espesor ni aristas perfectas. Todo apoya y deja sombra de contacto; nada flota ni se hunde.
- Una luz principal clara, con su dirección, igual a la del cielo que se ve. Las sombras y los reflejos salen de la misma luz.
- Color contenido y natural: madera que no sea naranja, césped que no sea verde fluorescente. El diseño destaca por contraste, no por saturar lo demás.
- La interfaz tiene tema claro y oscuro: haz una luz de día y otra de tarde o noche, las dos trabajadas. En la oscura se sigue leyendo el diseño.

### Vegetación
- Césped de briznas instanciadas cerca, con densidad, altura e inclinación variadas, que se funde con la textura a lo lejos. Un plano verde no vale.
- Plantas con hojas de verdad, con grosor aparente, luz que las atraviesa y al menos tres variantes por especie. Una brisa leve en el sombreador, sin mover nada en la CPU.

### Defectos ya vistos en un intento anterior: no los repitas
Sombras de hojas como rectángulos grises, plantas con hojas rotas o transparentes, esfera de reloj cuadrada, negro bajo la mesa por no haber suelo, madera naranja, piezas que asoman por donde no toca y un título que sigue nombrando otro lugar.

## Personajes y animales

Perro, gato, persona, pájaro… Deben parecer vivos sin robar el foco.

- **Forma:** proporciones y silueta correctas de una raza concreta. Se reconoce de espaldas y a contraluz. Ojos con brillo, orejas con grosor y pelaje con dirección en el color, la normal o en capas. Nada de primitivas unidas, caras vacías ni aspecto de juguete.
- **Estilo único:** realista o estilizado con cuidado, pero el mismo en todos los personajes y coherente con el lugar. No mezcles un gato de pocos polígonos con un jardín realista.
- **Esqueleto y animación:** malla con piel (`SkinnedMesh`) y `AnimationMixer`. Mínimo por animal: quieto respirando, mirar, sentarse, andar y una acción propia (el gato se lame o se estira; el perro mueve la cola o se tumba). Transiciones mezcladas, sin saltos ni patas que patinen: la velocidad sale de la zancada.
- **Comportamiento:** una zona por la que se mueve, pausas largas, curiosidad por lo que la persona coge y giro suave de la cabeza. Esquiva el diseño, los muebles y los objetos sueltos, y nunca pasa entre la cámara y el diseño. Mismo proyecto, misma secuencia (semilla fija).
- **Movimiento reducido:** con `reducedMotion()` se queda en una postura natural, sin andar.
- **Honestidad:** su movimiento está dibujado, no simulado. Dilo en «Sobre esta demo» (`demo.illustrated`). Si alguno choca con los objetos, usa una forma sencilla y dilo también.
- Personas genéricas: nunca parecidas a alguien real. Ni armas ni personajes armados.

### De dónde sacarlos
- Personas: [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox), con licencia MIT, esqueleto y animaciones. Comprueba el archivo de licencia y consérvalo.
- Animales: en la búsqueda del 24-12-2026 no apareció ningún perro ni gato **realista** libre. Los de Quaternius son CC0, pero de pocos polígonos. Busca otra vez; si no hay uno a la altura, modélalo tú (por ejemplo, con Blender por línea de comandos) y guarda el guion que lo genera.
- **Licencias admitidas:** CC0, MIT, BSD, Apache-2.0, y CC-BY si se cita. Nada «gratis para uso personal», «no comercial», «editorial» ni sin licencia escrita. No copies modelos, texturas ni código de 3D Builds.
- Si ninguno alcanza el nivel, dilo y enseña las opciones. **Mejor un gato excelente que cinco animales mediocres.**

## Añadir cosas al entorno

Ya está hecho, para la IA y para la persona: `scenes.demo_edit` y el catálogo de la Demo. Lo que sigue es lo que tiene que seguir cumpliendo.

Primero para la IA y después para la persona, por el mismo comando:

- **Datos:** `DemoData` gana `actors` (personaje, posición, giro, comportamiento y zona), y `props` admite más modelos. Un catálogo único en el servidor (id, nombre, categoría, tamaño, masa, si se coge) del que salen la validación, la ayuda y la interfaz. No lo escribas dos veces.
- **Comandos:** amplía `scenes.demo` y `scenes.demo_edit` con `place` y `actors`, y permite añadir o quitar uno sin reenviar la lista entera. Como mucho, un comando nuevo de lectura para consultar el catálogo: el conjunto de herramientas debe seguir pequeño (hay una prueba que mide su texto). Todo se guarda y se deshace.
- **Colocar bien solo:** quien pide «un gato junto a la maceta» no calcula coordenadas. Admite un lugar relativo (`near`, un id) y busca un hueco libre apoyado en el suelo. Si no cabe, error con salida (`hint`).
- **Persona:** un botón «Añadir» en la barra de la Demo, con categorías, búsqueda y miniaturas reales. Al elegir, aparece delante, sin tapar el diseño, y se puede arrastrar y quitar. Pocas superficies: nada de paneles de propiedades. Funciona con teclado.
- Categorías: mascotas, personas, plantas, muebles, jardín, juguetes, deporte, comida, herramientas y calle.

## Recursos, peso y fluidez

- Originales fuera del repositorio. `scripts/biblioteca.py` los reduce (modelos cuantizados, texturas `webp`) y cualquiera debe poder rehacerlos: anota la dirección exacta de cada uno.
- Tope en el repositorio: **6 MB por entorno** y 2 MB por personaje, compartido entre entornos. Los tamaños se comprueban antes de cada commit. Si necesitas más, pregunta.
- Cada archivo nuevo tiene su fila en `docs/LICENSES.md` (dirección, licencia, uso y fecha en que la comprobaste).
- Sin dependencias nuevas. Si crees que hace falta una, pregunta antes.
- Objetivo: 60 fps a 1440×900 en una gráfica integrada, carga en menos de 3 s en local, menos de 200 llamadas de dibujo y 1,5 millones de triángulos. Instancia lo repetido, agrupa lo quieto y usa niveles de detalle. Anota lo que mides y en qué equipo; si no llegas, dilo.
- Al salir y volver a entrar diez veces, la memoria de la gráfica no crece (`renderer.info.memory`).

## Poner en marcha

Windows, desde la raíz. Necesitas Git, uv, Node.js 22 o superior y pnpm. Usa estos puertos para no chocar con otros:

```powershell
cd backend; uv sync --group dev --python 3.13; cd ..
cd frontend; pnpm install; cd ..
$env:AGENT3D_HOME = "$PWD\.home"; backend\.venv\Scripts\python -m agent3d.cli serve --port 8140 --open examples/prensa/prensa.a3d
```

En otra terminal:

```powershell
cd frontend; $env:AGENT3D_PORT = "8140"; $env:AGENT3D_WEB_PORT = "5184"; pnpm dev
```

Abre `http://localhost:5184` y entra en la Demo. Prueba también con un ejemplo grande de `examples/`.

## Verificar

1. Navegador real con el MCP de Chrome DevTools, nunca Playwright. Si no lo tienes, dilo: no des por visto lo que no viste.
2. **Mira tus propias capturas con ojos críticos** y escribe tres defectos de cada una. Corrígelos y repite hasta que los que queden sean de gusto. Compárala con la referencia que te dé la persona.
3. Capturas mínimas, en `docs/reports/entornos/<id>/` (webp, 1600 px, menos de 250 KB cada una): salida en claro y oscuro, giro máximo a cada lado, cámara más baja y más alta, primer plano del suelo, cada personaje de cerca y a media acción, diseño pequeño y grande, y el catálogo abierto. Ponlas también en el pull request.
4. Prueba como persona: coger y soltar un objeto, pulsar los botones, añadir y quitar un gato, deshacer, reiniciar, salir y volver. Consola limpia. También a 1100×700, con teclado y con movimiento reducido.
5. Prueba como IA, solo con los comandos: elegir el entorno, añadir un perro y moverlo, y mirar el resultado con `agent.look`.
6. Pruebas automáticas: demos antiguas que se siguen abriendo, entorno o personaje inexistente, catálogo coherente con los modelos del archivo, y colocación sin solapes.

```powershell
cd backend; .venv\Scripts\ruff check agent3d tests; .venv\Scripts\python -m agent3d.cli skill; .venv\Scripts\python -m agent3d.cli contracts --check; .venv\Scripts\python -m pytest; cd ..
cd frontend; pnpm typecheck; pnpm test; pnpm build; cd ..
```

## Terminado

- Alguien ajeno reconoce el lugar en la captura de salida sin que se lo digan.
- El diseño es lo primero que se mira.
- Los personajes aguantan un primer plano.
- Nada de la lista de defectos, consola limpia, pruebas en verde, licencias anotadas y pesos bajo el tope.
- Pull request con capturas, medidas, lo que no pudiste probar y tus tres mejoras siguientes.
