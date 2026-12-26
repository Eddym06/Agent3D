# Notas del modelo — Cortadora láser de pórtico

Generado con `node laser/modelo.mjs` reutilizando `fresadora/piezas.mjs`, `torno/piezas.mjs` y `.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs` (misma paleta cálida, fundición oscura texturizada, aluminio cepillado, latón y acento azul petróleo), con piezas nuevas en `laser/piezas.mjs`. Validado con `node ver-maquina.mjs laser/modelo.glb`: **CUMPLE** (`50.820` triángulos, `35` mallas, `19` materiales, `1.853 kB`).

## Medidas del contrato (`laser/ficha.json`)
- Unidades: mm, `+Z` arriba, frente en `-Y`, altura de apoyo de la plancha en `z = 100`.
- `base` en `(0, 0, 0)`: `x ∈ [-336.3, 336.8]`, `y ∈ [-344.7, 370.7]`, `z ∈ [0, 107.7]`.
- `gantry` en `(0, 0, 100)`: `x ∈ [-316.0, 327.0]`, `y ∈ [-64.0, 99.0]`, `z ∈ [-11.5, 127.2]`.
- `head` en `(0, 0, 100)`: `x ∈ [-26.0, 26.0]`, `y ∈ [-18.0, 33.5]`, `z ∈ [4.0, 111.5]`.

## Medidas estimadas (no especificadas en `ficha.json`)
- Huella de taller de la bancada: `664 × 612 mm` (exterior total con consola delantera y boca de extracción trasera: `673 × 715 mm`).
- Cama abierta de lamas: `17` lamas de sección triangular truncada (`x ∈ [-203.5, 203.5]`, paso `24 mm`, altura `24 mm`, base `4.6 mm`, filo superior satinado `1.3 mm` en `z = 100.0`). Fondo de la cuba de recortes en `z = 36` con cuatro bandas transversales de refuerzo.
- Guías lineales Y: dos raíles HGR en `x = ±292` (`y ∈ [-270, 270]`, base en `z = 84`, cima en `z = 102`), correas dentadas GT2 en `x = ±252`, tensores delanteros con tornillo de ajuste en `y = -280` y motores paso a paso NEMA 17 traseros en `y = 276`.
- Puente del pórtico (`gantry`): luz libre entre carros `536 mm` (`x = ±268`), perfil de aluminio ranurado en T de `38 × 46 mm` (`yLocal = 38..76`, `zLocal = 40..86`, libre desde `zLocal = 40 > 35`), guía lineal X frontal (`x ∈ [-256, 256]`), motor NEMA 17 X a la izquierda, polea tensora con tapa cepillada a la derecha, correa GT2 y final de carrera X.
- Cabezal óptico (`head`): carro X con patín HGR, dos varillas rectificadas laterales para la corredera Z (`0..20 mm`) y pomo superior de ajuste fino, disipador de aluminio anodizado con `7` aletas, ventana frontal de lente ZnSe ámbar, ventilador axial superior de `36 × 36 mm` con `7` aspas, racor lateral de latón + manguera curva de aire asistido con abrazadera guía y tobera cónica de latón con punta exacta en `(0, 0, 4.0)` y taladro interior oscuro (`r = 1.45 mm`).
- Extracción de humos y panel: plénum trasero biselado con collar cilíndrico de extracción y aro cepillado (`Ø73 mm` exterior / `Ø66.4 mm` boca interior), toma neumática de latón con pasamuros de goma, interruptor rojo trasero, cajón delantero extraíble de recortes con tirador cepillado y consola delantera derecha compacta inclinada con pantalla abstracta (sin texto ni logotipos), botones de marcha/pausa y seta roja de emergencia con collar ámbar.

## Qué quedó flojo (crítica sincera)
1. **Cadenas portacables estáticas en un GLB rígido**: la cadena X está bien apoyada con escuadras y pilar sobre la espalda del puente y la cadena Y descansa en su canaleta derecha, pero ninguna de las dos se deforma dinámicamente al mover `head` o `gantry` hasta los extremos de carrera.
2. **Correa dentada GT2 lisa en la vista macro**: los tramos rectos de goma representan el ancho y paso general de la correa junto a las poleas bridadas, pero no modelan diente a diente el interior de la correa para mantener el conteo en `50.820` triángulos.
3. **Sin conducto ni cable umbilical conectado del cabezal a la cadena X**: el extremo superior de la cadena X queda fijado a un pilar trasero del puente para no flotar en el aire, y la manguera de aire asistido muere en el racor rápido del propio carro `head`.
4. **Sin textos, diales ni iconos**: se ha evitado cualquier marca, escala numérica o logotipo según el encargo.
