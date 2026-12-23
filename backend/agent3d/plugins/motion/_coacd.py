"""Descomposición convexa en un proceso aparte: así se puede cancelar y un fallo nativo no tumba el servidor.

Uso interno: python _coacd.py entrada.npz salida.npz '{"thresholds": [0.15, 0.05], ...}'
"""

import json
import sys

import coacd
import numpy as np
from scipy.spatial import ConvexHull

ENOUGH = 0.04


def main() -> None:
    source, target, options = sys.argv[1:4]
    data = np.load(source)
    coacd.set_log_level("error")
    opts = json.loads(options)
    wanted, volume = opts.pop("thresholds"), float(data["volume"])
    best: tuple[float, list[np.ndarray]] | None = None
    for threshold in wanted:
        parts = [np.asarray(v, np.float64) for v, _ in
                 coacd.run_coacd(coacd.Mesh(data["v"], data["f"]), threshold=threshold, **opts)]
        excess = sum(ConvexHull(p).volume for p in parts) / volume - 1
        if best is None or excess < best[0]:
            best = excess, parts
            np.savez(target, excess=excess, **{f"h{i}": p for i, p in enumerate(parts)})
        # Un exceso grande significa agujeros o huecos tapados: esas formas chocarían donde la pieza no llega.
        if excess < ENOUGH:
            break


if __name__ == "__main__":
    main()
