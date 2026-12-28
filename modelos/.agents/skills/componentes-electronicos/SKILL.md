---
name: componentes-electronicos
description: Añade o rehace un componente electrónico completo en Agent3D — modelo 3D procedural (GLB), ficha electrónica con fuentes, lógica por clase (`kind`) y `forma.forge` para atornillarlo en ForgeDown — compartiendo origen, ejes y nombres de pin. Úsala cuando te pidan crear, mejorar o integrar cualquier componente electrónico (placa, servo, motor, batería, driver, pantalla, sensor, módulo).
---

# Componentes electrónicos en Agent3D

Un componente de calidad se reconoce a un palmo y se conecta sin sorpresas. Todo el sistema comparte **el mismo origen, los mismos ejes y los mismos nombres de pin** en cuatro archivos:

| Qué | Dónde | Para qué |
|---|---|---|
| Modelo 3D | `modelos/componentes/ID/` (`ficha.json`, `modelo.mjs`, `NOTAS.md`, `modelo.glb`) → comprimido con `empaquetar.mjs` a `frontend/src/plugins/electronics/library/TIPO/modelo.glb` | Cómo se ve en el visor y al simular |
| Electrónica | `backend/agent3d/plugins/electronics/library/TIPO/ficha.json` | Pines, tensiones, consumos, ajustes (`props`) y de dónde sale cada cifra |
| Lógica | Campo `kind` en esa ficha (`servo`, `motor`, `battery`, `driver`, `lcd`, `board`, `sensor`, `device`), implementado en `backend/agent3d/plugins/electronics/`: `parts.py`, `power.py`, `senses.py` (sensores) y `devices.py` (piezas sueltas) | Comportamiento físico y eléctrico común |
| Forma de montaje | `backend/agent3d/plugins/electronics/library/TIPO/forma.forge` | Peso, agujeros, puntos de montaje y eje articulado para ForgeDown |

Nota de nombres: en `modelos/componentes/` suele usarse guion (`arduino-uno`, `motor-130`, `mg90s`, `l298n`); en `library/` se usa guion bajo con categoría (`arduino_uno`, `motor_dc_130`, `servo_mg90s`, `driver_l298n`).

## Reglas que no se negocian
1. **Nunca inventes una cifra ni una dirección web.** Si un dato sale de una hoja de datos real, usa `source` con su URL exacta. Si es típico o estimado, márcalo con `"assumed": true`.
2. **No se escribe código libre en la ficha ni se crea un motor aparte.** Elige uno de los `kind` existentes: `servo`, `motor`, `battery`, `driver`, `lcd`, `board`, `sensor` (qué siente lo dice `sensor.device`) o `device` (una pieza suelta: resistencia, diodo, transistor…; `base` dice a cuál se parece). Si ninguno sirve para el componente pedido, **dilo y para**.
3. **Unidades en milímetros, `+Z` arriba**, sin nada descargado, sin marcas, sin logotipos ni nombres comerciales, tampoco el modelo exacto en el rótulo de un servo o una placa (en un chip sí: `L298N`, `ATMEGA328P`) (sí va la serigrafía funcional: pines, polaridades, `~`, `TX`/`RX`, `ON`, `L`, `ICSP`).
4. **Origen, ejes y nombres de pin idénticos** entre `modelos/componentes/ID/ficha.json`, `modelo.mjs`, `library/TIPO/ficha.json` y `library/TIPO/forma.forge`.
5. **Reutiliza `scripts/kit-electronica.mjs`.** No copies `exportarGLB` ni `crearColector` (vienen de `modelos-impresoras/scripts/kit-impresora.mjs`).
6. **Cero evidencia = no hecho.** Mira `vistas.jpg` y `detalle.jpg` en cada vuelta (mínimo 3 vueltas; 4 en piezas protagonistas como una placa principal).
7. **Todo componente es macizo** (`"solid": true` en `library/TIPO/ficha.json`): ya viene armado. Su volumen es el de `forma.forge`, así que los agujeros por donde pasa un tornillo o un eje tienen que estar ahí; `electronics.apply` rechaza lo que se meta dentro.

## Investigar en internet: obligatorio, también en piezas genéricas
Nada se escribe de memoria. Antes de la ficha, busca y deja en `modelos/componentes/datos-oficiales/TIPO.json` (formato en [references/investigacion.md](references/investigacion.md)):

1. **Fuentes por este orden:** hoja del fabricante del chip o la pieza; página o guía del fabricante de la placa; solo si es un módulo genérico, una tienda, y se marca `"origen": "tienda"`.
2. **Abre cada dirección y copia la frase o fila exacta** (`cita`), con la página en un PDF. Si no la abriste o no la leíste, no existe: «no encontrado» es un resultado válido.
3. **Una sola variante.** Revoluciones, par, consumo, reductora, encoder y peso tienen que ser del mismo modelo (las 178 rpm de una reductora 56:1 no valen para una 30:1).
4. **Cada cifra con su significado:** en reposo, midiendo, sin carga o bloqueado; típico o máximo. No los mezcles.
5. **Comprueba tus citas** y corrige o borra lo que no aparezca:
   ```powershell
   backend/.venv/Scripts/python modelos/.agents/skills/componentes-electronicos/scripts/verificar.py modelos/componentes/datos-oficiales informe.json TIPO
   ```
   A la ficha solo pasa lo que sale con `"hallada": 1.0`.

## Verificar la lógica: obligatorio
Que cargue y diga `CUMPLE` no prueba que funcione.

1. **Escribe primero qué tiene que hacer**, sacado de la hoja: orden de pines, alimentación mínima y máxima, dirección, registros u órdenes, tiempos y cuentas por vuelta (en un encoder: pulsos del disco × reductora × flancos, qué canal va delante en cada sentido y si la salida necesita resistencia de subida).
2. **Si tiene un protocolo (I2C, SPI, un hilo, serie o propio), pruébalo con la librería que usa la gente**, nunca solo con un programa tuyo: así salieron los fallos del TM1637 y la HX711. La librería va fijada en `backend/agent3d/plugins/firmware/arduino.lock.json` (con licencia en `docs/LICENSES.md`; si es nueva, pide permiso antes de descargarla). El programa va en `backend/tests/electronics/` como `test_librerias.py`, compilado con `scripts/compilar.py NOMBRE`.
3. **Prueba leer y escribir** si el chip admite las dos cosas, y que conserve lo escrito.
4. **Prueba lo que sale mal:** sin alimentación o con tensión insuficiente, pines cruzados y fuera de alcance.
5. **La prueba compara con la cifra de la hoja**, no con lo que devuelva tu propia lógica.
6. **Di qué no probaste** (hoy ESP32 y STM32 no tienen SPI ni los chips de protocolo propio).

## Orden de trabajo (de cero a montado)
Las órdenes se ejecutan desde la raíz del repositorio.
1. **Mira la pieza de verdad antes que nada: varias fotos y un plano acotado** (a menudo están dentro del PDF de la hoja). El parecido sale de ahí, no de la imaginación. Luego investiga y comprueba las citas como dice «Investigar en internet» (dimensiones, peso, tensiones, par/RPM/capacidad, orden de pines). Si dos hojas no coinciden, usa la cifra prudente (menos par y velocidad, más consumo, menos recorrido) y escribe la otra en `figures`. Anota qué viene de fuente y qué es supuesto.
2. **Elige `kind` y fija el contrato geométrico**: decide origen, ejes, dirección `exit` de cables, lista exacta de pines y agujeros de montaje.
3. **Crea `library/TIPO/ficha.json`** usando la plantilla de `plantillas/ficha-<kind>.json`. Lee [references/electronica.md](references/electronica.md).
4. **Crea `library/TIPO/forma.forge`** (si el componente se atornilla o se aloja en un soporte) partiendo de `plantillas/forma.forge`. Lee [references/montaje.md](references/montaje.md).
5. **Empieza por copiar el componente que más se parezca** (`mg90s` y `mg996r` para servos, `motor-130`, `l298n` y `arduino-uno` para placas): enseña más que la plantilla. **Crea `modelos/componentes/ID/ficha.json`** desde `plantillas/ficha-modelo.json` y construye `modelo.mjs` usando `scripts/kit-electronica.mjs`. Sigue los criterios numéricos de [references/estetica.md](references/estetica.md).
6. **Genera y verifica el GLB** (mínimo 3 vueltas):
   ```powershell
   node modelos/componentes/ID/modelo.mjs
   node modelos/ver-componente.mjs modelos/componentes/ID/modelo.glb
   ```
   Abre `vistas.jpg` y `detalle.jpg` en cada vuelta y pasa las 12 preguntas de [references/errores-y-critica.md](references/errores-y-critica.md).
7. **Empaqueta el modelo** (lo deja en la mitad de peso) y mételo en la aplicación:
   ```powershell
   node modelos/empaquetar.mjs modelos/componentes/ID/modelo.glb frontend/src/plugins/electronics/library/TIPO/modelo.glb
   ```
   `library.ts` encuentra solo cada `library/*/modelo.glb` y anima `servo` (`eje`, `brazo`), `motor` (`eje`), `battery` (`celda_N`, `contactos_CONFIG`), `driver` (`puente_5v`, `puente_ena`, `puente_enb`, `led_encendido`) y `board` (materiales `led_on`, `led_l`). Una malla con parte móvil va en su nodo; no gires ni escales nodos con malla.
8. **Comprueba el componente entero.** Mira la ficha, hace funcionar la lógica con tus cifras, y compara modelo, pines, peso y `forma.forge`:
   ```powershell
   backend/.venv/Scripts/python scripts/componente.py TIPO
   ```
   Dice `CUMPLE` o qué falla. Las cifras que imprime (par, rpm, voltios) tienen que parecerse a las de la hoja.
9. **Documenta en `modelos/componentes/ID/NOTAS.md`**: resultado de verificación, triángulos/mallas/kB, medidas oficiales vs estimadas, serigrafía incluida y qué quedó más flojo.

## Referencias de la skill
- [references/estetica.md](references/estetica.md) — biseles por tamaño, materiales PBR, grosores, juntas, texto nítido y por qué el Arduino antiguo se veía mediocre.
- [references/electronica.md](references/electronica.md) — cómo leer una hoja de datos, campos de cada `kind`, `props` con `options`, `source` vs `assumed`.
- [references/investigacion.md](references/investigacion.md) — formato de `datos-oficiales/TIPO.json` y qué comprobar.
- [references/montaje.md](references/montaje.md) — cómo escribir `forma.forge`, con el MG90S comentado.
- [references/errores-y-critica.md](references/errores-y-critica.md) — fallos reales de las últimas tandas y lista de 12 preguntas para criticar tus renders.
- `plantillas/` — `ficha-modelo.json`, una ficha electrónica por `kind` y `forma.forge`.
- `scripts/kit-electronica.mjs` — piezas reutilizables (PCB, pistas, vías, serigrafía, tiras rectas/acodadas/hembra, SOIC, QFN, SOT-223, SMD, HC-49, borna de tornillo, electrolítico SMD, DIP con zócalo, oreja de servo, tornillo Phillips, muelle, disipador, etiqueta con textura).

## Lista final antes de entregar
- [ ] He puesto mi lámina al lado de la foto y del plano **del fabricante de esa placa exacta**, y cada elemento está en su sitio. CUMPLE solo dice que modelo y ficha casan entre sí, no que se parezcan al de verdad.
- [ ] El orden de los pines sale de la tabla del fabricante, contado desde el conector USB, y no de una placa parecida. Si no la encuentro, lo digo y no la doy por hecha.
- [ ] `size` incluye las orejas y salientes; el cuerpo lleva su propia medida.
- [ ] `node modelos/ver-componente.mjs modelos/componentes/ID/modelo.glb` dice `CUMPLE`.
- [ ] `backend/.venv/Scripts/python scripts/componente.py TIPO` dice `CUMPLE`.
- [ ] Miraste `vistas.jpg` y `detalle.jpg` en la última vuelta (fondo claro, oscuro, cenital y dorso).
- [ ] Sin solapes, piezas flotando, caras invertidas ni Z-fighting.
- [ ] `datos-oficiales/TIPO.json` existe, `verificar.py` no deja direcciones sin abrir y a la ficha solo pasó lo hallado entero.
- [ ] Hay una prueba de la lógica contra la hoja; si tiene protocolo, con su librería real. Lo no probado está dicho en `NOTAS.md`.
- [ ] Cero marcas, logotipos ni URLs o cifras inventadas. Ninguna cifra copiada de la plantilla sin comprobar.
- [ ] Ningún rótulo tapado por otra pieza: míralo en la vista desde arriba.
- [ ] Añadido a `docs/LICENSES.md`, y pasan `tests/electronics/test_components.py`, `test_own_types.py` y `tests/forge/test_library.py` (encuentran el componente solas).
- [ ] Si usas `textura.py`, el `.rgba` no se sube: `NOTAS.md` dice que hay que ejecutarlo antes de `modelo.mjs`.
- [ ] `NOTAS.md` honesto y corto.
