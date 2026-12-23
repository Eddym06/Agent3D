"""Descomposición convexa en un proceso aparte: así se puede cancelar y un fallo nativo no tumba el servidor.

Uso interno: python _coacd.py entrada.npz salida.npz '{"threshold": 0.05, ...}'
"""

import json
import sys

import coacd
import numpy as np


def main() -> None:
    source, target, options = sys.argv[1:4]
    data = np.load(source)
    coacd.set_log_level("error")
    parts = coacd.run_coacd(coacd.Mesh(data["v"], data["f"]), **json.loads(options))
    np.savez(target, **{f"h{i}": np.asarray(v, np.float64) for i, (v, _) in enumerate(parts)})


if __name__ == "__main__":
    main()
