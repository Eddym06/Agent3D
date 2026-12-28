"""Descomposición convexa en un proceso aparte: así se puede cancelar y un fallo nativo no tumba el servidor.

Si el sistema no deja lanzar procesos, `shapes.py` llama a `decompose` aquí mismo, de uno en uno.
Uso interno: python _coacd.py entrada.npz salida.npz '{"thresholds": [0.15, 0.05], ...}'
"""

import json
import sys

import numpy as np

ENOUGH = 0.04


def decompose(source: str, target: str, options: str) -> None:
    """Descompone la malla de `source` y guarda las envolventes en `target`."""
    import coacd
    from scipy.spatial import ConvexHull

    data = np.load(source)
    coacd.set_log_level("error")
    opts = json.loads(options)
    wanted, volume = opts.pop("thresholds"), float(data["volume"])
    # Primero una pasada con menos detalle: tarda segundos y ya vale. En piezas con radios sale incluso más fiel que la fina.
    tries = [(wanted[0], {**opts, "resolution": quick})] if (quick := opts.pop("quick", None)) else []
    tries += [(x, opts) for x in wanted]
    best: tuple[float, list[np.ndarray]] | None = None
    for threshold, how in tries:
        parts = [np.asarray(v, np.float64) for v, _ in
                 coacd.run_coacd(coacd.Mesh(data["v"], data["f"]), threshold=threshold, **how)]
        excess = sum(ConvexHull(p).volume for p in parts) / volume - 1
        if best is None or excess < best[0]:
            best = excess, parts
            np.savez(target, excess=excess, **{f"h{i}": p for i, p in enumerate(parts)})
        # Un exceso grande significa agujeros o huecos tapados: esas formas chocarían donde la pieza no llega.
        if excess < ENOUGH:
            break


def main() -> None:
    decompose(*sys.argv[1:4])


if __name__ == "__main__":
    main()
