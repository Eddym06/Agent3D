# Encargo: SG90 y pantalla LCD 1602 por I2C

Sigue la skill `modelos/.agents/skills/componentes-electronicos`, con todos sus pasos. Busca fotos y el plano de cada pieza y compáralos con tu lámina en cada vuelta, tres vueltas como mínimo. No preguntes ni hagas commit.

**1. `modelos/componentes/sg90/`** → TIPO `servo_sg90`
- Parte de `mg90s`: misma idea y mismos nodos (`body`, `eje`, `brazo`, `pin_GND`, `pin_VCC`, `pin_SIG`). El SG90 es **azul translúcido**, con engranajes de plástico blanco y sin rodamiento. Origen, medidas y pines, los de `library/servo_sg90/ficha.json`; no los muevas.
- Pasa su bloque `servo` al formato del MG90S, con dos tensiones. La hoja solo da datos a 4,8 V: para 6 V repite las mismas cifras y márcalo en `figures` como supuesto prudente. No inventes otras.
- Añade su `forma.forge`, como la del MG90S con sus medidas.

**2. `modelos/componentes/lcd1602-i2c/`** → TIPO `lcd1602_i2c`
- Placa verde de 80 × 36, marco metálico negro con sus pestañas, 16 agujeros arriba, cuatro taladros en las esquinas, y detrás el adaptador I2C negro con su chip, el potenciómetro azul, el puente de la luz y los 4 pines acodados. Origen, ventana y pines, los de `library/lcd1602_i2c/ficha.json`.
- El cristal es un nodo aparte llamado `pantalla`: un plano de `lcd.view` (64,5 × 16,4 mm), con UV de 0 a 1 y el texto al derecho. Ahí dibuja la aplicación.
- Añade su `forma.forge` con los cuatro taladros.
- En `frontend/src/plugins/electronics/library.ts`, para `kind === "lcd"`, pinta esa `pantalla` en vivo con `drawLcd`, igual que hace hoy la función `lcd()` de `models.ts`. Libera la textura al quitar el componente.

**3. Al final**
- Si `models.ts` ya no necesita `servo()` ni `lcd()`, quítalas.
- Empaqueta los dos en `frontend/src/plugins/electronics/library/TIPO/modelo.glb`. `ver-componente.mjs` y `scripts/componente.py` en `CUMPLE` (Python: `../../backend/.venv/Scripts/python`, con `PYTHONPATH=backend`).
- En `frontend/`: `pnpm typecheck` y `pnpm test`. En `backend/`: `pytest -q tests/electronics/test_components.py`.
- Filas en `docs/LICENSES.md` y `NOTAS.md` de cada uno. Informe en `modelos/componentes/INFORME-sg90-lcd.md`, con las direcciones de las fotos y planos.
- Sin marcas, sin nada descargado, sin rutas de este equipo. No toques nada más.
