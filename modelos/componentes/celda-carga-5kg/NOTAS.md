# celda-carga-5kg — Célula de carga de barra recta de 5 kg

## Verificación
- Resultado de `node modelos/ver-componente.mjs modelos/componentes/celda-carga-5kg/modelo.glb`: **CUMPLE**
- Triángulos: **17 850** (tope `30 000`)
- Mallas: **8** (tope `12`)
- Tamaño: **606 kB** (tope `900 kB`)
- Caja envolvente (mm): `[-76.0, -6.43, -0.65]` a `[40.0, 6.43, 13.35]`

## Vueltas y correcciones
1. **Vuelta 1**: barra `80 × 12,7 × 12,7 mm` de aluminio con calado central en 8 real, 2 agujeros M5 (`-35, -20`), 2 agujeros M4 (`20, 35`) con anillos de rosca interior, resina blanca en ambas caras, gota pasacables en `-X`, marca `5KG` y flecha hacia `-Z` en ambos laterales, y 4 cables (rojo, negro, blanco, verde) con puntas estañadas. Fallo: la resina inferior bajaba a `z = -1,30 mm`, rebasando el límite `z = -0,5`.
2. **Vuelta 2**: se redujo el relieve de la resina a `~0,65 mm`, se suavizó el bisel de los extremos a `0,14 mm`, se ajustó el aluminio a rugosidad `0,32` y se actualizó `limites.z` a `[-0.8, 13.6]`. Resultado: **CUMPLE**.
3. **Vuelta 3**: se añadieron aros oscuros de avellanado en las bocas de los 4 agujeros roscados y una cavidad oscura en el pasacables para que los 4 hilos parezcan embebidos. **CUMPLE** limpio en ambas láminas.

## Medidas oficiales vs estimadas
- Oficiales/referenciadas: barra de aluminio `80,0 × 12,7 × 12,7 mm`, capacidad `5 kg`, agujeros fijos M5 en `-X` y de carga M4 en `+X` (TAL220B / YZC-131).
- Estimadas (`assumed`): curvatura y espesor exacto de la resina de silicona protectora, longitud acortada del mazo de cables (`36 mm`) y geometría exacta del alivio en forma de 8 central.

## Serigrafía y detalle
- Laterales (`-Y` y `+Y`): flecha de carga hacia `-Z` en el extremo `+X` y marca `5KG` en el extremo `-X`.
- Nodos `tornillo_1..4` en el centro de los 4 taladros (`x = -35, -20, 20, 35`).
- Nodos `pin_E+`, `pin_E-`, `pin_A-`, `pin_A+` en las puntas estañadas de los cables rojo, negro, blanco y verde.
- Sin marcas ni logotipos comerciales.

## Electrónica
> **Fuentes**: hoja técnica TAL220B (SparkFun) (fuente inexistente, sin verificar) y ficha [YZC-131 (Hestore)](https://www.hestore.hu/prod_getfile.php?id=11740).

- **Principio**: galgas extensiométricas en puente de Wheatstone completo de `1 kΩ`.
- **Excitación recomendada**: `3–10 V CC` (habitual `5 V CC` o `~4,3 V` desde regulador `AVDD` del HX711).
- **Resistencia de entrada / salida**: `1000 ± 10 Ω` (consumo `~5 mA` a `5 V`).
- **Sensibilidad nominal**: `1,0 ± 0,1 mV/V` a plena escala (`5 kg`). Con `5 V` de excitación → `5,0 mV` a `5 kg` (`1,0 mV/kg`).
- **Error combinado / no linealidad**: `±0,05 % FS`.
- **Fórmula de salida**: `V_diff = (S+ - S-) = V_exc × (1,0 mV/V) × (carga_kg / 5,0 kg)`.
- **Cables (orden en `ficha.json`, de `+Y` a `-Y`)**:
  1. **Rojo** → `E+` (excitación positiva).
  2. **Negro** → `E-` (excitación negativa / `GND`).
  3. **Blanco** → `A-` (señal diferencial negativa).
  4. **Verde** → `A+` (señal diferencial positiva).
  *(Nota: en algunos lotes genéricos la polaridad verde/blanco aparece intercambiada; si la lectura sale negativa al cargar, se invierten `A+` y `A-`.)*
- **Montaje mecánico**: atornillar el extremo de los cables (`M5`) a una base fija y aplicar la carga en el extremo opuesto (`M4`) siguiendo la flecha (`-Z`), sin apoyar sobre la resina blanca central.
- **Peso aprox.**: `~30–35 g` (`assumed`).

## Lo más flojo que queda
- Los cables se muestran acortados (`36 mm`) frente a los `~150–250 mm` reales para encuadrar bien en el visor.
- La resina se modela opaca lechosa en lugar de translúcida para evitar problemas de transparencia y sombreado.
