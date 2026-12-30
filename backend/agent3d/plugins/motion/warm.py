"""Prepara las formas de choque mientras se diseña, para que encender la física no haga esperar.

Solo en el servidor, con poca prioridad y cuando el diseño lleva un momento quieto. Todo va a la misma caché que usa la física:
si se enciende antes de acabar, se espera solo a lo que falte.
"""

from __future__ import annotations

import contextlib
import logging
import os
import threading
import time
from collections.abc import AsyncIterator
from typing import Any

from ...core.errors import Cancelled
from ...core.jobs import JobContext
from ...core.models import Document, JobInfo
from .shapes import ahead, convex_parts, solid
from .smooth import smooth_parts

log = logging.getLogger("agent3d.motion")
QUIET = 2.0  # s sin cambios


class _Mute:
    """Un trabajo que no se anuncia: nadie lo pidió, así que no sale en la interfaz."""

    def announce(self, info: JobInfo) -> None: ...


def moves(doc: Document) -> bool:
    """¿Tiene sentido encenderlo? Con alguna junta que se mueva o con electrónica."""
    return any(j.type != "fixed" for j in doc.joints.values()) or bool((doc.ext.get("electronics") or {}).get("components"))


class Warmer:
    def __init__(self, app: Any) -> None:
        self.app = app
        self.bell = threading.Event()
        self.over = False
        self.job: JobContext | None = None
        self.last = 0.0
        self.off = app.hub.listen(self.heard)
        self.thread = threading.Thread(target=self._loop, name="agent3d-formas", daemon=True)
        self.thread.start()
        self.bell.set()

    def heard(self, event: Any) -> None:
        if event.type == "project.opened" and self.job:
            self.job._cancel.set()
        if event.type in ("document.patch", "project.opened"):
            self.last = time.monotonic()
            self.bell.set()

    def _loop(self) -> None:
        while not self.over:
            self.bell.wait()
            self.bell.clear()
            while not self.over and time.monotonic() - self.last < QUIET:
                time.sleep(0.3)
            if not self.over:
                self.prepare()

    def prepare(self) -> None:
        doc, store = self.app.project.document, self.app.project.geometry
        if len(doc.parts) < 2:
            return
        self.job = JobContext(_Mute(), JobInfo(id="job_formas", command="motion.warm", title="Formas de choque", status="running", actor="system", created=time.time()))  # type: ignore[arg-type]
        try:
            # Masa, inercia y formas de cada pieza, según se diseñan: al encender la física solo queda juntarlas. Lo que solo sabe partir CoACD
            # tarda segundos y ocupa el equipo, así que se deja para cuando haya algo que mover.
            gids = [p.geometry for p in doc.parts.values()]
            if moves(doc):
                convex_parts(self.app.jobs, store, gids, draft=False, job=self.job, gentle=True)
            else:
                solids = {}
                for g in dict.fromkeys(gids):
                    self.job.check()
                    solids[g] = solid(store, g, "draft")
                    time.sleep(0.001)
                ahead(self.app.jobs, store, solids, self.job, gentle=True)
            smooth_parts(self.app.jobs, store, gids, self.job, 1)
        except Cancelled:
            pass
        except Exception as exc:  # Una pieza borrada a medias, por ejemplo: al encender se verá si de verdad falla
            log.info("No se prepararon las formas de choque: %s", exc)
        finally:
            self.job = None

    def close(self) -> None:
        self.over = True
        self.off()
        if self.job:
            self.job._cancel.set()
        self.bell.set()


def install(app: Any) -> None:
    if os.environ.get("AGENT3D_BENCH"):
        return  # En un banco se enciende enseguida: prepararlas aparte sería hacerlo dos veces
    @contextlib.asynccontextmanager
    async def living() -> AsyncIterator[None]:
        warmer = Warmer(app)
        try:
            yield
        finally:
            warmer.close()

    app.lifespans.append(living)
