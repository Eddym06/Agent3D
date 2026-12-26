# Remate de los 13 componentes

Buen trabajo: ya se parecen. Falta esto. No preguntes ni hagas commit.

1. **NOTAS.md de los 14 que cambiaste**: ponlas al día. Hoy dicen cosas que ya no son verdad: Leonardo «a 45°» y con cristal HC-49, FC-51, TCRT5000 y LDR con agujero en el centro, DevKit V1 «sin agujeros», MG90S azul, un solo condensador en el PIR, antena dorada en la R4, 4 taladros en la Mega, y triángulos y kB. En la DevKit V1, di que unas versiones traen agujeros y otras no, y que su sitio es estimado.
2. **`backend/agent3d/plugins/electronics/library/TIPO/forma.forge`** (solo estos cinco, y nada más fuera de `modelos/componentes/`): `ir_obstacle_fc51`, `line_tcrt5000` y `light_ldr` con el agujero y `m1` en su sitio nuevo; `arduino_mega` con los dos agujeros interiores y sus `mount` `tornillo_e` y `tornillo_f`; `esp32_devkit_v1` con sus cuatro agujeros y sus `mount`. Cambia también los comentarios `@tornillos`, `@nota` y «agujero central». Cada comentario `@`, en una sola línea.
3. **Rótulos**: en la R4, `POWER` y `ANALOG IN` pisan la matriz. En el L298N, `OUT1` a `OUT4` quedan tapados. En la C3, el cristal tapa el `10`. En el TCRT5000, `DO` del dorso cae sobre el agujero. En el PIR, comprueba que `BISS0001` no salga en espejo.
4. Regenera y comprueba esos cinco: `CUMPLE` y mira las láminas.
5. Empaqueta los 14 con `modelos/empaquetar.mjs` en `frontend/src/plugins/electronics/library/TIPO/modelo.glb`. Sí puedes escribir ahí.
6. Pasa `scripts/componente.py TIPO` a los 14, desde la raíz, con el Python `../../backend/.venv/Scripts/python` y `PYTHONPATH=backend`. Todos en `CUMPLE`.
7. Añade al final de `INFORME-parecido.md` el resultado de los puntos 3 a 6.

Sin rutas de este equipo en ningún archivo.
