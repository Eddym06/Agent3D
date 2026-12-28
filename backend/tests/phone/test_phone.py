"""El móvil ve el montaje y nada más: enlace secreto, sin órdenes, y archivos bien formados en metros."""

from __future__ import annotations

import http.client
import io
import json
import socket
import ssl
import struct
import zipfile

import numpy as np
import pytest
import trimesh

from agent3d.plugins import phone


@pytest.fixture
def opened(prensa, run, monkeypatch, tmp_path):
    web = tmp_path / "repo" / "frontend" / "dist"
    (web / "assets").mkdir(parents=True)
    (web / "movil.html").write_text("<title>movil</title>", "utf-8")
    (web / "assets" / "movil-1.js").write_text("1", "utf-8")
    (web / "assets" / "secreto.txt").write_text("no", "utf-8")
    monkeypatch.setattr(phone, "REPO", tmp_path / "repo")
    url = run("phone.open", address="127.0.0.1")["url"]
    port, token = int(url.split(":")[2].split("/")[0]), url.split("/")[3]

    def get(path, tls=False, method="GET"):
        c = (http.client.HTTPSConnection("127.0.0.1", port, timeout=20, context=ssl._create_unverified_context()) if tls
             else http.client.HTTPConnection("127.0.0.1", port, timeout=20))
        c.request(method, path)
        r = c.getresponse()
        out = r.status, r.read(), r.headers.get("Content-Type", "")
        c.close()
        return out

    return get, token, port


def test_only_the_secret_link_opens_and_only_to_look(opened, prensa):
    get, token, port = opened
    for tls in (False, True):
        assert get(f"/{token}/", tls)[:2] == (200, b"<title>movil</title>")
    assert get("/assets/movil-1.js")[0] == 200
    for path in ("/", "/otro/", "/otro/model.glb", "/api/state", "/api/commands", f"/{token}/../../secreto", f"/{token}/api", "/assets/secreto.txt", "/assets/..%2fmovil.html", "/assets/../movil.html"):
        assert get(path)[0] == 404, path
    before = prensa.project.revision
    assert get(f"/{token}/now", method="POST")[0] == 501 and prensa.project.revision == before
    assert prensa.bus.execute("phone.close", {}).result == {"closed": True}
    with pytest.raises(OSError), socket.create_connection(("127.0.0.1", port), timeout=2):
        pass


def test_asking_again_keeps_the_link(opened, run):
    get, token, port = opened
    get(f"/{token}/now")
    assert run("phone.open", address="127.0.0.1")["url"] == f"http://127.0.0.1:{port}/{token}/"
    run("phone.close")
    assert token not in run("phone.open", address="127.0.0.1")["url"]


def test_the_model_is_the_assembly_in_metres_and_standing(opened, prensa):
    get, token, _ = opened
    status, body, kind = get(f"/{token}/model.glb")
    assert status == 200 and kind == "model/gltf-binary"
    scene = trimesh.load(io.BytesIO(body), file_type="glb")
    points = []
    for p in prensa.project.document.parts.values():
        if p.visible:
            m = prensa.project.geometry.mesh(p.geometry)
            t = trimesh.transformations.quaternion_matrix([p.pose.quat[3], *p.pose.quat[:3]])
            t[:3, 3] = p.pose.position
            points.append(trimesh.transform_points(m.positions, t))
    low, high = np.vstack(points).min(0) / 1000, np.vstack(points).max(0) / 1000
    assert scene.bounds == pytest.approx(np.array([[low[0], low[2], -high[1]], [high[0], high[2], -low[1]]]), abs=1e-5)


def test_now_follows_the_parts(opened, run, prensa):
    get, token, _ = opened
    first = json.loads(get(f"/{token}/now")[1])
    pid = next(iter(first["poses"]))
    run("parts.set_color", parts=[pid], color="#ff0000")
    second = json.loads(get(f"/{token}/now")[1])
    assert second["model"] != first["model"] and not second["live"]
    assert second["poses"][pid][:3] == pytest.approx(prensa.project.document.parts[pid].pose.position)


def test_plan_and_process_tell_the_whole_story(opened, run, prensa):
    get, token, _ = opened
    plan = json.loads(get(f"/{token}/plan")[1])
    doc = prensa.project.document
    assert [s["title"] for s in plan["steps"]] == [s.title for s in doc.steps] and len(plan["parts"]) == sum(p.visible for p in doc.parts.values())
    one = plan["parts"]["p_base"]
    assert one["mass_g"] == pytest.approx(run("parts.inspect", parts=["p_base"])["parts"][0]["mass"] * 1000, abs=0.1) and one["material"]
    old = json.loads(get(f"/{token}/now")[1])
    run("parts.set_color", actor="agent", parts=["p_base"], color="#112233")
    run("parts.set_color", actor="agent", parts=["p_base"], color="#112244")
    prensa.jobs.wait(run("parts.check_collisions").id, 60)
    now = json.loads(get(f"/{token}/now")[1])
    log = now["process"]["log"]
    assert [(r["title"], r["actor"], r.get("times", 1)) for r in log[:2]] == [("Buscar choques", "human", 1), ("Cambiar color", "agent", 2)]
    assert now["process"]["running"] == [] and now["process"]["live_s"] is None and now["plan"] == old["plan"]
    run("parts.rename", part="p_base", name="Otra")
    assert json.loads(get(f"/{token}/now")[1])["plan"] != old["plan"]


def test_usdz_is_stored_and_aligned(opened):
    get, token, _ = opened
    status, body, kind = get(f"/{token}/model.usdz")
    assert status == 200 and kind == "model/vnd.usdz+zip"
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        info = z.infolist()[0]
        assert info.compress_type == zipfile.ZIP_STORED and z.testzip() is None
        text = z.read(info).decode()
    name, extra = struct.unpack("<HH", body[info.header_offset + 26 : info.header_offset + 30])
    assert (info.header_offset + 30 + name + extra) % 64 == 0
    assert text.startswith("#usda 1.0") and text.count("{") == text.count("}") and "nan" not in text


def test_without_web_it_says_what_to_do(prensa, monkeypatch, tmp_path):
    monkeypatch.setattr(phone, "REPO", tmp_path)
    got = prensa.bus.execute("phone.open", {"address": "127.0.0.1"})
    assert got.error["code"] == "web_missing"


def test_the_phone_gets_cables_and_library_components(opened, run, prensa):
    get, token, _ = opened
    run("forge.create", source='forgedown 1\nassembly "M" {\n  use s = biblioteca.servo_sg90\n  place s at [0, 0, 0]\n}')
    doc = prensa.project.document
    ids = list(doc.parts)[:2]
    run("cables.create", name="Señal", diameter=2, points=[{"part": i, "point": [30 * k, 0, 300]} for k, i in enumerate(ids)])
    plan = json.loads(get(f"/{token}/plan")[1])
    assert len(plan["cables"]) == 1 and plan["cables"][0]["points"][0]["anchor"]["part"] == ids[0]
    assert "servo_sg90" in plan["catalog"]
    sources = {d["source"] for d in plan["ext"]["forge"]["parts"].values()}
    assert sources and all(line.lstrip().startswith("use") for s in sources for line in s.splitlines()), "el diseño no sale del ordenador, solo qué componentes usa"
    live, still = get(f"/{token}/model.glb")[1], get(f"/{token}/whole.glb")[1]
    assert b'"cable ' not in live and b'"cable ' in still
