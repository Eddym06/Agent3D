# Encargo: el Arduino Uno bien hecho, y la skill para que nadie vuelva a hacer uno malo

Tus siete componentes (MG90S, pila, portapilas, motor y L298N) quedaron excelentes. El Arduino de la app, en cambio, es una placa verde con cajas: lo dibujó otra IA. Primero hazlo bien. Después escribe lo que sabes, para que cualquier IA llegue a ese nivel sin haberte visto trabajar.

No instales ni descargues nada. No hagas commit. No uses subagentes. No preguntes nada. Cierra solo lo que abras. No cambies ninguna `ficha.json` ni nada fuera de las carpetas que se nombran.

## Parte 1: `modelos/componentes/arduino-uno/`
Medidas, origen, pines, nodos y luces: su `ficha.json`. Se verá a un palmo y es la pieza protagonista de casi todos los montajes: 4 vueltas como mínimo.
- Placa azul verdosa profunda con el **contorno real**, canto de fibra visible, pistas y vías insinuadas bajo la máscara, agujeros metalizados y huecos de verdad.
- USB tipo B de chapa con su boca, pestañas y lengüeta blanca; jack de alimentación negro con su hueco y su pin; regulador, dos condensadores electrolíticos de aluminio con su marca, cristal, fusible, diodo, chip del USB, resistencias y condensadores SMD con sus soldaduras.
- ATmega328P en **DIP de 28 patas sobre zócalo**, con muesca, punto y texto `ATMEGA328P`.
- Tiras hembra con la **boca cuadrada hueca y el contacto metálico dentro**, y las patas soldadas por debajo. Dos conectores ICSP de 2 × 3.
- `boton_reset` en su nodo, y cuatro LED con su material: `led_on`, `led_l`, `led_tx`, `led_rx`.
- Serigrafía nítida y legible de **todos** los pines (`~` en 3, 5, 6, 9, 10 y 11), `DIGITAL (PWM ~)`, `ANALOG IN`, `POWER`, `RESET`, `ON`, `L`, `TX`, `RX`. Sin la palabra Arduino, ni logotipos, ni nombres comerciales de la placa. Si los trazos del kit no quedan nítidos, usa letras de verdad con `textura.py`, como en `modelos/objetos/faucet` y `monitor`.
Entrega: `modelo.mjs`, `modelo.glb` que diga **CUMPLE** y `NOTAS.md`.

## Parte 2: la skill, en `modelos/.agents/skills/componentes-electronicos/`
Ya existe y se quedó corta. Rehazla para que sirva de principio a fin: de «necesito este componente» a tenerlo montado, conectado y funcionando en Agent3D. La leerá otra IA (Claude u otra) que **no ha visto nada de esto**.

Antes de escribir, lee: `docs/componentes.md`; en `backend/agent3d/plugins/electronics/`, `library/*/ficha.json`, `library/*/forma.forge`, `parts.py` y `power.py`; `frontend/src/plugins/electronics/library.ts`; `skill/guides/electronica.md`; y tus propios `modelo.mjs`.

Un componente son cuatro cosas, y la skill enseña las cuatro con sus archivos:
| Qué | Dónde |
|---|---|
| Modelo que se ve | `modelos/componentes/ID/` (`ficha.json`, `modelo.mjs`, `NOTAS.md`); comprimido con `empaquetar.mjs` en `frontend/src/plugins/electronics/library/TIPO/modelo.glb` |
| Electrónica: pines, tensiones, consumos, ajustes y de dónde sale cada cifra | `backend/agent3d/plugins/electronics/library/TIPO/ficha.json` |
| Lógica | la clase de componente (`kind`) que se elige en esa ficha y sus números: `servo`, `motor`, `battery`, `driver`, `lcd`, `board`. No se escribe código libre: si ninguna clase sirve, se dice y se para |
| Forma para atornillarlo | `library/TIPO/forma.forge`, con peso, agujeros, puntos de montaje y su eje articulado |

Las cuatro comparten **el mismo origen, los mismos ejes y los mismos nombres de pin**. Se comprueba todo con `backend/.venv/Scripts/python scripts/componente.py TIPO`, que se está haciendo a la vez: cita la orden, dice CUMPLE o qué falla.

Qué debe tener:
- `SKILL.md`, de 150 líneas como mucho: orden de trabajo, tabla de archivos, reglas que no se negocian y lista final. Se lee entera antes de empezar.
- `references/estetica.md`: **lo que hace que tus piezas parezcan de verdad**, con criterios concretos y números, no adjetivos: biseles por tamaño, rugosidad y metal de cada material, qué detalles hacen reconocible una pieza, grosor real, juntas, tornillos, texto, dónde gastar triángulos y dónde no. Explica por qué el Arduino antiguo (`frontend/src/plugins/electronics/models.ts`, función `uno`) se ve mediocre y qué cambiaste.
- `references/electronica.md`: cómo leer una hoja de datos y pasarla a la ficha, qué números pide cada `kind`, `props` con `options`, y cuándo poner `source` o `assumed`. Nunca inventar una cifra ni una dirección web.
- `references/montaje.md`: cómo escribir la `forma.forge`, con el MG90S como ejemplo comentado.
- `references/errores-y-critica.md`: amplíalo con los errores reales de esta tanda y una lista de 12 preguntas para criticar tus imágenes.
- `plantillas/`: una `ficha.json` de modelo, una `ficha.json` de electrónica por `kind` y una `forma.forge`, listas para copiar y rellenar.
- `scripts/kit-electronica.mjs`: pasa aquí lo reutilizable que hiciste en estos componentes y en el Uno (borna de tornillo, tira hembra con contactos, electrolítico, DIP con zócalo, servo con orejas, tornillo Phillips, muelle, disipador, etiqueta con textura). Los modelos que ya usan el kit tienen que seguir saliendo **igual**: compruébalo.

Escribe claro y corto. Todo lo que diga la skill tiene que ser cierto en el código: comprueba cada ruta y cada campo.

Al acabar, di en pocas líneas qué hiciste, cuánto pesa el Uno, lo peor que le queda, y qué parte de la skill te parece más floja.
