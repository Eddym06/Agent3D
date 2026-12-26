"""Comprueba un componente entero: ficha, lógica, modelo y forma de montaje, y que las cuatro casen entre sí.

    backend/.venv/Scripts/python scripts/componente.py TIPO [--modelo otro.glb]

Dice CUMPLE o la lista de lo que falla. No juzga si es bonito: para eso están las imágenes de ver-componente.mjs.
Las comprobaciones están en `agent3d.plugins.electronics.checking`, que también usa la sincronización."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from agent3d.plugins.electronics.checking import MODEL_DIR, SPEC_DIR, review  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description="Comprueba un componente entero")
    ask.add_argument("tipo")
    ask.add_argument("--modelo", type=Path, help="Otro .glb en vez del que usa la aplicación")
    args = ask.parse_args()
    name = args.tipo
    ficha = SPEC_DIR / name / "ficha.json"
    r = review(name, ficha, args.modelo or MODEL_DIR / name / "modelo.glb", SPEC_DIR / name / "forma.forge")
    if ficha.is_file():
        print("CUMPLE" if not r.bad else f"NO CUMPLE: {len(r.bad)} por arreglar")
    return 1 if r.bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
