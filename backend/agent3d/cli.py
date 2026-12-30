"""agent3d serve | mcp | contracts | skill"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
from pathlib import Path


def web_warning(frontend: Path) -> str | None:
    """Tras actualizar el repositorio, el servidor seguiría enseñando la interfaz compilada antes, sin que se note."""
    build = "cd frontend; pnpm install; pnpm build"
    page, sources = frontend / "dist" / "index.html", frontend / "src"
    if not page.is_file():
        return f"La interfaz no está compilada. Ejecuta: {build}"
    if sources.is_dir() and max(f.stat().st_mtime for f in sources.rglob("*") if f.is_file()) > page.stat().st_mtime:
        return f"La interfaz compilada es más antigua que su código. Ejecuta: {build}"
    return None


def host_warning(host: str) -> str | None:
    """Agent3D no tiene contraseña: abierto a la red, manda en él cualquiera que llegue a este equipo."""
    if host in ("127.0.0.1", "localhost", "::1"):
        return None
    return (f"Agent3D escucha en {host}: cualquiera que esté en tu red puede abrir, cambiar y borrar tus proyectos, porque no pide contraseña. "
            "Úsalo solo en una red de confianza o arráncalo sin --host.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="agent3d")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="Arranca el servidor")
    serve.add_argument("--port", type=int, default=int(os.environ.get("AGENT3D_PORT", 8100)))
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--open", metavar="ARCHIVO", help="Proyecto .a3d que se abre al arrancar")
    serve.add_argument("--bench", action="store_true", help=argparse.SUPPRESS)  # Banco de pruebas de una ayudante
    contracts = sub.add_parser("contracts", help="Regenera contracts/ desde los modelos")
    contracts.add_argument("--check", action="store_true", help="Falla si contracts/ no está al día")
    mcp = sub.add_parser("mcp", help="Servidor MCP por stdio, conectado al Agent3D que ya esté abierto")
    mcp.add_argument("--url", default=os.environ.get("AGENT3D_URL", "http://127.0.0.1:8100"))
    skill = sub.add_parser("skill", help="Regenera la referencia de herramientas de skill/")
    skill.add_argument("--check", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # Si no, el registro se llena de direcciones de descarga larguísimas

    if args.cmd == "contracts":
        from .contracts import write_contracts

        raise SystemExit(write_contracts(check=args.check))

    if args.cmd == "skill":
        from .skill_docs import write

        sys.exit(write(args.check))
    if args.cmd == "mcp":
        from .plugins.agent.mcp_server import run_stdio

        run_stdio(args.url)
        return

    import uvicorn

    from .api.app import create_app
    from .core.runtime import REPO, Runtime
    from .plugins import basics
    from .plugins.electronics.sync import at_start

    if news := None if args.bench else at_start(REPO):  # Antes de leer la biblioteca, para que lo recién traído ya esté
        logging.getLogger("agent3d").info(news)
    if warning := web_warning(REPO / "frontend"):
        logging.getLogger("agent3d").warning(warning)

    if warning := host_warning(args.host):
        logging.getLogger("agent3d").warning(warning)

    runtime = Runtime()
    if args.bench:
        runtime.rescue.start = lambda: None  # type: ignore[method-assign]  # Es una copia: ni guarda la suya
        runtime.rescue.list = lambda: []  # type: ignore[method-assign]  # ni ofrece (o borra) lo que otro dejó sin guardar
        threading.Thread(target=lambda: (sys.stdin.read(), os._exit(0)), daemon=True).start()  # Se cierra con quien lo abrió
    if args.open:
        response = runtime.bus.execute("project.open", {"path": os.path.abspath(args.open) if os.path.isfile(args.open) else args.open}, actor="system")
        if not response.ok:
            why = response.error or {}
            raise SystemExit(" ".join(filter(None, (why.get("message", "No se pudo abrir"), why.get("hint")))))
    if not args.bench and not os.environ.get("AGENT3D_NO_DOWNLOADS"):
        basics.start(runtime)
    uvicorn.run(create_app(runtime), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
