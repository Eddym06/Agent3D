# bomba-agua

Minibomba de agua sumergible horizontal de corriente continua (3–6 V DC) con boquillas huecas de entrada y salida, junta de estanqueidad y cables rojo/negro estañados.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/bomba-agua/modelo.glb`
- Resultado: **CUMPLE**
- Triángulos: `3554` (límite `30000`)
- Mallas: `7` (límite `12`)
- Tamaño: `110 kB` (límite `900 kB`)
- Caja: `[[-32.5, -12, -0.06], [28, 12, 33]]` mm

## Vueltas de revisión
1. **Vuelta 1**: `CUMPLE` (`3192` tris, `7` mallas, `97 kB`), pero la base inferior se veía lisa y las cavidades internas de las boquillas quedaban demasiado cerca de la boca.
2. **Vuelta 2**: se añadieron almohadillas/nervio oscuros en la cara inferior, el nervio de unión entre la boquilla vertical y la voluta, y se profundizaron las cavidades oscuras de ambas boquillas; la etiqueta auxiliar `DC` quedó parcialmente hundida en la curvatura del cilindro.
3. **Vuelta 3**: se unificó la serigrafía superior en `3-6V DC` sobre el lomo, nítida y sin cortes (`CUMPLE`).

## Medidas y fuentes
- Largo `43–45 mm`, diámetro `Ø23,5–24 mm`, alto `30–33 mm`, boquilla exterior `Ø7,5 mm` / interior `Ø4,7 mm`, peso `20–31 g`: [Seeed / Mouser 101020030](https://www.mouser.lt/datasheet/2/744/Seeed_101020030-1217492.pdf).
- Alimentación `3–6 V DC`, consumo `100–220 mA`, caudal `80–120 L/h`: [Cytron](https://www.cytron.io/p-mini-submersible-water-pump-3v-6v).
- Estimado: resalte de las boquillas, forma exacta de la base inferior y longitud corta de los dos cables.

## Serigrafía
- Lomo superior (`+Z`): `3-6V DC` (sin marcas comerciales).

## Electrónica
- **Alimentación**: `2,5–6 V DC` (habitual `3 V` o `5 V`; no debe girar en seco de forma prolongada).
- **Corriente**: `100–220 mA` según tensión y carga hidráulica.
- **Caudal**: `80–120 L/h` (`~1,2–1,6 L/min`).
- **Tubo compatible**: manguera flexible de silicona/PVC de `5–6 mm` de diámetro interior.
- **Orden de pines**: `VCC` (rojo, `+`), `GND` (negro, `-`). Invertir polaridad invierte el sentido del impulsor.
- **Peso**: `~20–31 g`.

## Lo más flojo que queda
- La curva de la voluta es una revolución simplificada sin caracol asimétrico marcado.
- No incluye las ventosas de goma accesorias ni manguera.
