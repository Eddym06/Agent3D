# motor-jgb37-520

Motorreductor JGB37-520 de 12 V con encoder magnético de efecto Hall y mazo de 6 hilos con conector XH2.54.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/motor-jgb37-520/modelo.glb`
- Resultado: **CUMPLE**
- Triángulos: `9480` (límite `30000`)
- Mallas: `12` (límite `12`)
- Tamaño: `448 kB` (límite `900 kB`)
- Caja: `[[-18.7, -26.5, -58], [18.7, 18.7, 16]]` mm

## Vueltas de revisión
1. **Vuelta 1**: superó el límite de mallas (`13 > 12`); el bloque `connMount` tapaba los 6 cables de colores; la PCB verde quedaba oculta dentro de la tapa trasera maciza; los tornillos Phillips traseros hacían Z-fighting.
2. **Vuelta 2**: se reutilizó `capWhite` para el hilo blanco (bajando a `12` mallas, `CUMPLE`), se convirtió la tapa trasera en aro hueco dejando a la vista la PCB verde y se corrigieron los 3 tornillos del escalón trasero de la reductora; en las láminas se detectó que `tuboCurvo()` recibía `Vector3` en vez de `[x, y, z]`, por lo que los 6 hilos no se dibujaban.
3. **Vuelta 3**: se pasaron arrays `[x, y, z]` a `tuboCurvo()`, dejando visibles los 6 cables de colores (`rojo, negro, amarillo, verde, azul, blanco`) hacia el conector XH2.54 hueco, y se añadieron detalles SMD y cubo central en la PCB trasera del encoder.

## Medidas y fuentes
- Reductora `Ø37 mm`, motor `Ø33 mm`, resalte `Ø12 mm`, eje en D `Ø6 mm` (`5,5 mm` entre plano y arco) excéntrico `7 mm`, `6 × M3` en `PCD Ø31 mm`: The Engineering Projects (fuente inexistente, sin verificar).
- Orden y colores del mazo de 6 hilos y encoder `11 PPR` motor: [Direnc](https://www.direnc.net/jgb37-520-12v-dc-motor-with-encoder-30-1).
- Estimado: longitud de la reductora (`24 mm`, varía según relación), profundidad exacta del aro del encoder y trazado corto de los 6 cables.

## Serigrafía
- No lleva marcas ni logotipos comerciales. La identificación de hilos va por color estándar en el mazo.

## Electrónica
- **Alimentación motor (`M1`, `M2`)**: 12 V DC nominal (también existen variantes de 6 V).
- **Alimentación encoder (`VCC`, `GND`)**: 3,3–5 V DC.
- **Orden y colores del cable de 6 hilos (conector XH2.54)**:
  - `M1` (Rojo): motor `+`
  - `GND` (Negro): masa encoder
  - `A` (Amarillo): canal A encoder
  - `B` (Verde): canal B encoder
  - `VCC` (Azul): alimentación encoder (3,3–5 V)
  - `M2` (Blanco): motor `-`
- **Corriente**: sin carga `≤ 120 mA`; bloqueo típico `~1,2 A` en versión 12 V.
- **Velocidad y par (ejemplos 12 V)**:
  - `6,3:1`: `1590 rpm` sin carga, `0,7 kg·cm` nominal / `~2,3 kg·cm` bloqueo.
  - `30:1`: `333 rpm` sin carga, `3,5 kg·cm` nominal / `~5,0 kg·cm` bloqueo.
  - `56:1`: `178 rpm` sin carga, `6,5 kg·cm` nominal / `~9,0 kg·cm` bloqueo.
  - `168:1`: `60 rpm` sin carga, `19,0 kg·cm` nominal / `~31,0 kg·cm` bloqueo.
- **Resolución encoder**: `11 PPR` en el eje del motor (`PPR_salida = 11 × relación`; p. ej. `330 PPR` en `30:1`, `× 4` en decodificación en cuadratura por ambos flancos).
- **Revisión (Claude, 28-12-2026)**: colores, funciones de los 6 hilos, 11 PPR y 3,3 a 5 V coinciden con la [página del fabricante ASLONG](https://www.aslongdcmotor.com/sale-14416958-aslong-jgb37-520b-encoder-geared-motor-industrial-dc-geared-motors-960rpm.html) (variante 520B). No publica cuál de amarillo o verde es A, el tipo de salida ni qué canal adelanta: es supuesto.
- **Peso**: `~145–160 g` (`~150 g` típico).

## Lo más flojo que queda
- Los dos tornillos traseros de la placa del encoder quedan al ras por dentro de la cara posterior sin ranura en cruz bien marcada en la vista lejana.
- El mazo de cables se representa corto y rígido hasta el conector XH2.54.
