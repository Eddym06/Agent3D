# Protoboard de 830 puntos (`protoboard-830`)

## Verificación
- Comando: `node modelos/ver-componente.mjs modelos/componentes/protoboard-830/modelo.glb` → **CUMPLE**
- Triángulos: **4 894** (límite 30 000)
- Mallas: **8** (límite 12)
- Tamaño: **386 kB** (límite 900 kB)
- Nodos de pin: **830** exactos (`pin_a1`..`pin_e63`, `pin_f1`..`pin_j63`, `pin_TP1`..`pin_TP50`, `pin_TN1`..`pin_TN50`, `pin_BP1`..`pin_BP50`, `pin_BN1`..`pin_BN50`)
- Caja (`mm`): `x [-82.55, 83.82]`, `y [-27.3, 28.58]`, `z [-0.22, 8.55]`
- Vueltas realizadas: **2**

### Evolución por vuelta
1. **Vuelta 1** (4 882 tris, 6 mallas, 383 kB): `CUMPLE` con 830 pines generados en sincronía con `ficha.json`. Defectos visuales: fondo del canal DIP y ranuras divisorias demasiado oscuros (`cavityDark`), números de columna ligeramente pegados a la ranura, y dorso plano sin papel protector adhesivo.
2. **Vuelta 2** (4 894 tris, 8 mallas, 386 kB): `CUMPLE`. Se añadió material `grooveShade` (`0xcbc7bc`) para el canal central y ranuras divisorias, se añadieron `0.22 mm` de papel protector trasero `foamBack` (`0xd9c98f`), y se ajustaron los números de columna (`1, 5, 10..60`).

## Medidas oficiales vs estimadas
- **Referencia de fabricante (BusBoard Prototype Systems BB830, resumen web; servidor devolvió HTTP 406 a urllib)**:
  - Dimensiones: `165,1 × 54,6 × 8,5 mm`.
  - Puntos totales: `830` (`630` área de circuitos + `200` en cuatro carriles de `50`).
  - Paso de agujeros: `2,54 mm` (`0,1"`). Separación del canal DIP central entre filas `e` y `f`: `7,62 mm` (`0,3"`).
  - Capacidad nominal prudente: **`36 V`, `2 A`**, calibre **`21 – 26 AWG`** (`0,4 – 0,7 mm`), contactos de bronce fosforoso niquelado.
- **Estimadas (`assumed`)**:
  - Tamaño de pestañas laterales de encastre, ancho exacto de ranuras divisorias y lámina adhesiva inferior (`0,22 mm`).
  - Variante visual modelada con líneas roja/azul **interrumpidas en el centro** (MB-102 dividida).

## Serigrafía y marcas
- **Cara superior (`+Z`)**: letras de fila `A..E` y `F..J` en ambos extremos, números de columna `1, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60` arriba y abajo, líneas roja (`+`) y azul (`-`) divididas en el centro, símbolos `+` y `-` en ambos extremos.
- Sin marcas comerciales ni logotipos.

## Electrónica — Mapa exacto de agujeros unidos internamente
1. **Área central de componentes (`630` puntos, `63` columnas × `10` filas)**:
   - Para cada columna `c ∈ {1..63}`:
     - **Banco superior**: `a{c} — b{c} — c{c} — d{c} — e{c}` están **unidos entre sí** (`5` agujeros por nodo, `63` nodos independientes).
     - **Banco inferior**: `f{c} — g{c} — h{c} — i{c} — j{c}` están **unidos entre sí** (`5` agujeros por nodo, `63` nodos independientes).
   - **Aislamiento**: el canal DIP central separa por completo `a..e` de `f..j`. Tampoco hay continuidad entre columnas distintas (`c` y `c+1`).
2. **Carriles de alimentación (`200` puntos, `4` carriles × `50` puntos)**:
   - `TN1..TN50`: carril superior azul (`-`, `y = +23.62`).
   - `TP1..TP50`: carril superior rojo (`+`, `y = +21.08`).
   - `BP1..BP50`: carril inferior rojo (`+`, `y = -21.08`).
   - `BN1..BN50`: carril inferior azul (`-`, `y = -23.62`).
   - **IMPORTANTE — Dos variantes reales**:
     - **Variante dividida (modelada, típica en MB-102 genéricas)**: cada carril tiene **dos mitades aisladas** (`1..25` por un lado y `26..50` por el otro). Para unirlas hace falta un puente físico.
     - **Variante continua (algunos lotes BusBoard BB830)**: los `50` puntos `1..50` de cada carril forman un solo nodo continuo.
   - Los 4 carriles están siempre aislados entre sí (`TN`, `TP`, `BP`, `BN`).

## Lógica
- **Comportamiento eléctrico**: red pasiva pura (matriz *union-find* / nodos equipotenciales). Resistencia de contacto típica muy baja (modelo ideal: cortocircuito dentro de cada grupo; abierto entre grupos distintos).
- **Límites**: corriente máxima `2 A` por pista/pinza (prudente BB830), tensión máxima `36 V`. Superarlos debería lanzar aviso térmico/sobrecorriente.
- **No requiere librería externa** (no es un chip con protocolo).
- **Casos a probar (incluyendo mal conectado)**:
  1. Dos pines en la misma columna del mismo banco (ej. `a12` y `e12`) tienen continuidad (`R ≈ 0 Ω`).
  2. Dos pines en la misma columna pero bancos opuestos (ej. `e12` y `f12`, a través del canal DIP) **NO** tienen continuidad (circuito abierto).
  3. Dos pines en columnas adyacentes (`a12` y `a13`) **NO** tienen continuidad.
  4. En variante dividida MB-102: `TP1` y `TP25` están unidos; `TP26` y `TP50` están unidos; `TP25` y `TP26` **NO** están unidos salvo que se coloque un cable puente.
  5. **Cortocircuito accidental** entre `TP1` (`+5 V`) y `TN1` (`GND`) o entre dos pines opuestos de un módulo insertado en la misma columna: debe detectarse como corto en la fuente.
  6. **Corriente > `2 A` o tensión > `36 V`**: advertencia de fuera de especificación.

## Lo más flojo que queda
- El servidor de `busboard.com` devolvió HTTP 406 a `urllib`, por lo que `datos-oficiales/protoboard-830.json` no pudo verificarse automáticamente con `verificar.py`.
- Los agujeros son cavidades planas con una lámina metálica interior (en lugar de paredes extruidas 3D por cada agujero) para mantener los triángulos bajos (`4 894` tris frente al límite `30 000`). A distancia normal y en primer plano se ven muy nítidos; solo en un macro rasante se nota que no tienen profundidad real.
