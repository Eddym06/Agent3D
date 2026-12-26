# Montaje en ForgeDown: `library/TIPO/forma.forge`

`forma.forge` describe la envolvente física del componente para que el usuario o la IA puedan **diseñar soportes a su medida, atornillarlo y articular su eje** dentro de ForgeDown. Vive en `backend/agent3d/plugins/electronics/library/TIPO/forma.forge`.

- Usa **exactamente el mismo origen y los mismos ejes** que `ficha.json` y `modelo.glb`.
- Cada pieza comprada lleva `supply buy`, su `material` y su peso real `weighs ... g`.
- Declara agujeros con `cut`, puntos de atornillado/apoyo con `mount` y partes móviles con `joint`.
- Los comentarios de cabecera (`@título`, `@tornillos`, `@montaje`, `@caras`, `@nota`) aparecen en `forge(do="learn", topic="TIPO")`. **Cada uno en una sola línea**: si lo partes, se pierde el resto.

## Ejemplo comentado: `servo_mg90s/forma.forge`
```forge
forgedown 1
// @título: Servo MG90S (comprado), con su eje articulado
// @tornillos: Dos M2 por las ranuras de las orejas, a 27,8 mm: puntos cuerpo.oreja_a y cuerpo.oreja_b.
// @montaje: Origen en el eje de salida, a la altura de la tapa; el eje mira a +Z y el cuerpo sigue hacia +X. La cara inferior de las orejas queda en z = -6,5 mm: apoya ahí el soporte. El cable sale por -X en z = -19 mm: deja 8 mm libres.
// @caras: cuerpo.orejas.bottom (orejas por debajo), cuerpo.salida (eje), brazo.encima (cara del brazo).
// @nota: La junta giro va de -90° a 90°. En electronics.apply une `drives` a esa junta con offset -90.

assembly "Servo MG90S" {
  // 1. Parte fija del componente (cuerpo + orejas + torreta)
  piece cuerpo "Servo MG90S" {
    supply buy
    material abs
    weighs 12.6 g                                                    // masa del cuerpo (13,4 g total - 0,8 g brazo)
    caja    = add box [22.8, 12.2, 22.5] mm at [5.4, 0, -22.5] mm    // cuerpo centrado entre agujeros (-8.5 y 19.3)
    orejas  = add box [32.5, 12.2, 2.5] mm at [5.4, 0, -6.5] mm      // apoyo de orejas en z = -6.5
    torreta = add cylinder d 11.8 mm h 4 mm at [0, 0, 0] mm          // saliente del eje principal
    vecino  = add cylinder d 5.8 mm h 3 mm at [5.9, 0, 0] mm         // resalte del engranaje secundario
    pasos   = cut cylinder d 2 mm h 6 mm at [[-8.5, 0, -8], [19.3, 0, -8]] mm
    salida  = mount axis d 11.8 mm at [0, 0, 0] mm dir z             // punto para centrar huecos
    oreja_a = mount axis d 2 mm at [-8.5, 0, -5] mm dir z            // tornillo M2 izquierdo
    oreja_b = mount axis d 2 mm at [19.3, 0, -5] mm dir z            // tornillo M2 derecho
  }

  // 2. Parte móvil (brazo blanco articulado)
  piece brazo "Brazo del servo" {
    supply buy
    material nylon
    weighs 0.8 g
    cubo     = add cylinder d 7 mm h 4 mm at [0, 0, 4.2] mm
    pala     = add slot length 21 mm width 4 mm h 1.6 mm at [8.5, 0, 6.6] mm
    agujeros = cut cylinder d 1 mm h 4 mm at [[8, 0, 5], [10, 0, 5], [12, 0, 5], [14, 0, 5], [16, 0, 5]] mm
    encima   = mount face dir z at [0, 0, 8.2] mm                    // donde se atornilla la pieza conducida
  }

  place cuerpo at [0, 0, 0]
  place brazo at [0, 0, 0]

  // 3. Junta articulada: permite simular el giro real con la física
  joint giro = revolute cuerpo brazo at [0, 0, 0] axis z limits -90 deg to 90 deg
}
```

## Reglas prácticas
- **Pines cerca**: cada pin de `ficha.json` queda a menos de 5 mm de la caja de la primera `piece`. Si el conector cuelga de un cable largo, dibuja solo un latiguillo corto.
- **`mount axis d N`** necesita una cara cilíndrica de ese mismo diámetro: la del agujero o la del eje.
- **Materiales**: los de la aplicación (`abs`, `nylon`, `petg`, `pla`, `aluminum`, `steel`…). `componente.py` rechaza los que no existen.
- **Coherencia con `ficha.json`**: la suma de `weighs` de todas las `piece` debe igualar `mass_g` de `ficha.json` (`12.6 + 0.8 = 13.4 g`).
- **Holgura del soporte**: anota en `@nota` el tamaño del hueco recomendado (p. ej. `0,4 mm` extra: cuerpo de `22,8 × 12,2` → hueco de `23,2 × 12,6`).
- **Cables y accesos**: si hay cable o USB/jack saliendo por un lado, indícalo en `@montaje` con el margen libre necesario.
- **Sin movimiento**: en componentes fijos (portapilas, L298N) basta una sola `piece`, sus `cut` para tornillos y sus `mount`, sin `joint`.
