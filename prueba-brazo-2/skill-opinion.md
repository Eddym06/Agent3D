# Opinión sobre la skill componentes-electronicos (probada con el MG996R)

**Basta para llegar al nivel**, pero el parecido lo dio una foto y un dibujo acotado que encontré dentro de un PDF, y eso la skill no lo pide.

## Qué sirvió
- El orden de trabajo y la tabla de "qué archivo hace qué".
- La tabla de materiales y la de biseles: los primeros renders ya salieron legibles.
- `source` / `assumed`, y `ver-componente.mjs` + `componente.py` como árbitros.
- Copiar el `mg90s` (más útil que las plantillas).

## Qué estaba mal o faltaba
- No dice que busques fotos y un plano de la pieza real. Debería ser el paso 1.
- No explica qué se hace si las hojas no coinciden (manda la prudente: lo decía mi encargo, no la skill).
- `size`: dice "sin orejas ni cables", pero `componente.py` mide el nodo `body`, así que las orejas y el cable van en nodos aparte. El `mg90s` de ejemplo pasa por casualidad (ordena las tres medidas).
- `test_components.py` exige pines a menos de 5 mm de la primera pieza de `forma.forge`. No está escrito y me obligó a rehacer el cable dos veces.
- `componente.py` dio CUMPLE con `material aluminium`, que no existe; `forge.create` falló. No lista los materiales válidos ni construye como la aplicación.
- `montaje.md` no dice que un `mount axis d` necesita una cara cilíndrica de ese diámetro exacto.
- No menciona añadir el tipo a `SHAPED`, `BOUGHT` ni a `docs/LICENSES.md`.
- "Sin nombres comerciales" no aclara si el modelo (MG996R) puede ir en el rótulo. No lo puse.
- No dice que una textura `.rgba` está ignorada por git y hay que regenerarla.
- Nada sobre cantos cilíndricos a facetas: el canto de una `ExtrudeGeometry` no se suaviza; usar `revolucionZ`.
- El kit no tiene engranaje estriado, disco de servo, cable plano ni conector de servo; `addOrejaServo` hace una ranura, no dos.

## Qué tuve que adivinar
Sitio del eje, diámetro del estriado, altura del disco, salida del cable, peso del disco.

## Dónde perdí tiempo
Buscando cotas (403, 429 y PDF ilegibles como texto); el cable y sus pines; `size` contra nodos.
