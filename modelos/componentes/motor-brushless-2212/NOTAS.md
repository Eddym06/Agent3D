# motor-brushless-2212

Motor brushless A2212 de rotor exterior con bobinas de cobre visibles, cruceta de montaje en X y tres cables de silicona con conectores bala de `3,5 mm`.

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/motor-brushless-2212/modelo.glb`
- Resultado: **CUMPLE**
- Triángulos: `15896` (límite `30000`)
- Mallas: `12` (límite `12`)
- Tamaño: `723 kB` (límite `900 kB`)
- Caja: `[[-14.3, -35.08, -0.02], [14.3, 14.3, 41.5]]` mm

## Vueltas de revisión
1. **Vuelta 1**: `CUMPLE` desde la primera pasada (`15392` tris, `12` mallas, `703 kB`), con bobinas visibles por las ventanas superiores, tres cables de silicona y conectores bala huecos.
2. **Vuelta 2**: se abrió la ventana inferior de la campana dorada (`BELL_Z0 + 4.3`) y se ampliaron las 12 bobinas de cobre para que brillen claramente de perfil; se añadió el rebaje central y 4 tornillos en la cara inferior de la cruceta, además del collarín en la base del eje.
3. **Vuelta 3**: se ajustaron al ras (`z = -0.02`) los detalles inferiores de la cruceta para que apoye plana, cambiando los 4 tornillos inferiores a acero brillante.

## Medidas y fuentes
- Diámetro de campana `Ø27,8 mm`, alto de cuerpo `~27 mm`, eje endurecido `Ø3,17 mm`, alto total `~42 mm`: RhydoLabz (fuente inexistente, sin verificar).
- Alimentación `2S–3S LiPo`, corriente máxima `12–13 A`, peso `47–53 g`: [iFutureTech](https://www.ifuturetech.org/product/a2212-1000kv-brushless-motor/).
- Estimado: envergadura exacta de la cruceta X (taladros `M3` a radio `15 mm`) y longitud corta de los tres cables de fase hasta los conectores bala.

## Serigrafía
- Sin marcas ni logotipos comerciales. Los cables de fase van codificados por color (`rojo, amarillo, negro`).

## Electrónica
- **Tipo**: motor síncrono brushless de rotor exterior (3 fases, 12 polos de estator / 14 polos magnéticos).
- **KV típico (variante referencia)**: `1000 rpm/V` (`ω_sin_carga ≈ KV × V_bus`).
- **Tensión de trabajo**: `2S–3S LiPo` (`7,4–12,6 V` nominal/máx).
- **Corriente**: sin carga `~0,5 A @ 10 V`; máxima eficiencia `4–10 A`; máximo `12–13 A` (60 s).
- **Potencia máxima**: `~150–180 W`.
- **Resistencia interna**: `~90 mΩ`.
- **ESC recomendado**: `18–30 A`.
- **Orden de pines**: tres fases (`U`, `V`, `W`) intercambiables; invertir dos fases cualesquiera invierte el sentido de giro.
- **Peso**: `~47–53 g` sin accesorios (`~55–65 g` con cruceta, adaptador y conectores).

## Lo más flojo que queda
- En el centro exacto de la cara inferior de la cruceta (`detalle.jpg` abajo-izquierda), el círculo central plateado y su rebaje oscuro comparten cota `z = -0.02` con un leve moteado en vista muy cercana.
- Los bobinados son bloques redondeados lisos, sin textura individual de espiras de cobre.
