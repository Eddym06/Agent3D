# Teclado mecánico compacto TKL (español) — Notas

- **Hora de inicio / fin**: 17:47:28 – 17:49:31
- **Medidas**: 359,8 × 134,4 × 32,3 mm (`[-179.9, -67.2, 0]` a `[179.9, 67.2, 32.29]` mm), 87 teclas sin bloque numérico, paso 19,05 mm, sin cable, masa 0.85 kg.
- **Resultado**: `ver-componente.mjs` -> **CUMPLE** (9200 triángulos, 4 mallas, 581 kB). `biblioteca.py` -> **311 kB** (9200 → 9200 caras).

## Vueltas
1. **Vuelta 1**: atlas tipográfico `teclas.rgba` (1024×512) generado con `textura.py` usando Pillow + Segoe UI al doble de resolución (`2048×1024` → Lanczos), 87 teclas esculpidas cóncavas con `Ñ`, `Ç`, acento terracota en `Esc` y chasis claro inclinado. Fallos: la cara superior de la cuña del chasis quedaba más alta que la placa oscura (tapándola entre teclas), z-fighting en la base de las patas traseras de goma y modificadores algo claros frente a las alfanuméricas.
2. **Vuelta 2**: rebajada la cara superior de la cuña bajo la placa oscura para mostrar los huecos reales, patas traseras ajustadas para que solo la puntera de goma toque `z = 0` y modificadores oscurecidos a gris pizarra (`144, 150, 158`) para mejor contraste dos tonos.

## Qué quedó flojo
- La tecla Intro es horizontal (2,25u, distribución ANSI-ES) para clavar exactamente 87 teclas en lugar de L invertida ISO (88 teclas).
- El contorno inferior del chasis es un perfil biselado simple sin tornillos ni placa metálica trasera de contrapeso.
