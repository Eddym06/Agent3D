"""Turno para el navegador compartido del MCP de Chrome DevTools.

    python scripts/browser_lock.py acquire A     espera hasta 10 min a que quede libre
    python scripts/browser_lock.py release A
    python scripts/browser_lock.py status

El candado caduca a los 10 minutos por si un agente se interrumpe. Repite acquire para renovarlo.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

STALE = 600


def main() -> int:
    action, who = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
    common = subprocess.check_output(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], text=True).strip()
    lock = Path(common) / "agent3d-browser.lock"

    def holder() -> dict | None:
        try:
            data = json.loads(lock.read_text())
            return data if time.time() - data["at"] < STALE else None
        except (OSError, ValueError, KeyError):
            return None

    if action == "status":
        print(holder() or "libre")
        return 0
    if action == "release":
        h = holder()
        if h and h["who"] != who:
            print(f"Lo tiene {h['who']}")
            return 1
        lock.unlink(missing_ok=True)
        return 0
    end = time.time() + 600
    while time.time() < end:
        h = holder()
        if h and h["who"] == who:
            lock.write_text(json.dumps({"who": who, "at": time.time()}))
            return 0
        if h is None:
            lock.unlink(missing_ok=True)
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                with os.fdopen(fd, "w") as f:
                    json.dump({"who": who, "at": time.time()}, f)
                return 0
            except FileExistsError:
                pass
        time.sleep(2)
    print("El navegador sigue ocupado")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
