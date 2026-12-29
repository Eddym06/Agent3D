"""Descargas: la velocidad y el avance que ve la isla, seguir donde se cortó y no dejar pasar lo que no casa."""

from __future__ import annotations

import hashlib
import http.server
import io
import threading
import time
import zipfile

import pytest

from agent3d.core import downloads
from agent3d.core.downloads import Downloads, extract
from agent3d.core.errors import A3DError, Cancelled
from agent3d.core.jobs import JobContext
from agent3d.core.models import JobInfo

BODY = bytes(range(256)) * 8000
SUM = hashlib.sha256(BODY).hexdigest()


@pytest.fixture
def web():
    """Un servidor que corta la primera respuesta a la mitad si se le pide."""
    class Handler(http.server.BaseHTTPRequestHandler):
        cut, asked, slow = False, [], 0.0

        def do_GET(self):
            start = int((self.headers.get("Range") or "bytes=0-")[6:].split("-")[0])
            Handler.asked.append(start)
            if self.path == "/nada":
                self.send_error(404)
                return
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(BODY) - start))
            self.end_headers()
            body = BODY[start:]
            if Handler.cut:
                Handler.cut, body = False, body[: len(body) // 2]
            for i in range(0, len(body), 1 << 17):
                self.wfile.write(body[i:i + (1 << 17)])
                time.sleep(Handler.slow)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Handler.url = f"http://127.0.0.1:{server.server_port}"
    yield Handler
    server.shutdown()


@pytest.fixture
def job():
    class Seen(list):
        def announce(self, info):
            self.append(info.model_copy(deep=True))

    seen = Seen()
    ctx = JobContext(seen, JobInfo(id="j", command="prueba", title="Prueba", status="running", created=0))
    ctx.seen = seen
    return ctx


def test_progress_and_speed(web, job, tmp_path):
    web.slow = 0.06
    with Downloads(job, [("Uno", len(BODY)), ("Dos", len(BODY))], {"a": 1}) as d:
        d.fetch("Uno", web.url + "/x", len(BODY), SUM, tmp_path / "uno.bin")
        d.installing("Uno")
        assert [i.state for i in d.state.items] == ["installing", "waiting"] and d.state.speed is None
        assert job.info.progress == pytest.approx(0.5)
        d.done("Uno")
    speeds = [s.download.speed for s in job.seen if s.download.speed]
    assert speeds and 5e5 < speeds[-1] < 4e6 and job.info.download.params == {"a": 1}
    assert (tmp_path / "uno.bin").read_bytes() == BODY and not list(tmp_path.glob("*.part"))


def test_goes_on_where_it_was_cut(web, job, tmp_path, monkeypatch):
    monkeypatch.setattr(job._cancel, "wait", lambda _: False)
    web.cut, web.asked = True, []
    with Downloads(job, [("Uno", len(BODY))]) as d:
        d.fetch("Uno", web.url + "/x", len(BODY), SUM, tmp_path / "uno.bin")
    assert len(web.asked) == 2 and web.asked[1] > 0 and (tmp_path / "uno.bin").read_bytes() == BODY


@pytest.mark.parametrize(("path", "sha", "code"), [("/nada", SUM, "download_failed"), ("/x", "0" * 64, "checksum")])
def test_what_fails_is_said_and_not_kept(web, job, tmp_path, path, sha, code):
    with pytest.raises(A3DError) as e, Downloads(job, [("Uno", len(BODY))]) as d:
        d.fetch("Uno", web.url + path, len(BODY), sha, tmp_path / "uno.bin")
    assert e.value.code == code and job.info.download.items[0].state == "failed" and not list(tmp_path.iterdir())


def test_cancel_leaves_nothing(web, job, tmp_path):
    web.slow = 0.05
    threading.Timer(0.2, job._cancel.set).start()
    with pytest.raises(Cancelled), Downloads(job, [("Uno", len(BODY))]) as d:
        d.fetch("Uno", web.url + "/x", len(BODY), SUM, tmp_path / "uno.bin")
    assert not list(tmp_path.iterdir()) and not downloads._active


def test_the_same_download_does_not_run_twice(job):
    with Downloads(job, [("Uno", 1)]), pytest.raises(A3DError) as e, Downloads(job, [("Uno", 1)]):
        pass
    assert e.value.code == "already_installing" and not downloads._active


def test_extract_keeps_only_what_is_asked(job, tmp_path):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("raiz/bin/a.exe", "a")
        z.writestr("raiz/doc/b.txt", "b")
    (tmp_path / "p.zip").write_bytes(raw.getvalue())
    assert extract(tmp_path / "p.zip", tmp_path / "out", job, keep=lambda n: n.startswith("bin/")) == 1
    assert [p.name for p in (tmp_path / "out").rglob("*") if p.is_file()] == ["a.exe"]
    with zipfile.ZipFile(tmp_path / "malo.zip", "w") as z:
        z.writestr("raiz/../../fuera.txt", "x")
    with pytest.raises(A3DError) as e:
        extract(tmp_path / "malo.zip", tmp_path / "out", job)
    assert e.value.code == "unsafe_archive" and not (tmp_path / "fuera.txt").exists()


@pytest.mark.parametrize("cut", [False, True])
def test_only_the_beginning_of_a_file(web, job, tmp_path, cut):
    """El servidor de la prueba no hace caso del final que se le pide: se deja de escuchar al llegar."""
    size, web.cut = 300_000, cut
    if cut:
        (tmp_path / "a.zip.part").write_bytes(BODY[:1000])
    with Downloads(job, [("A", size)]) as d:
        out = d.fetch("A", web.url + "/a", size, hashlib.sha256(BODY[:size]).hexdigest(), tmp_path / "a.zip", head=True)
    assert out.read_bytes() == BODY[:size] and web.asked[0] == (1000 if cut else 0)
