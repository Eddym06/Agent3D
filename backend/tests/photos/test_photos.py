"""Fotos de referencia: entran limpias, guardan su cámara y su escala, y ninguna IA las ve sin permiso."""

from __future__ import annotations

import io
import json
import os
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from agent3d.api.app import create_app
from agent3d.core.errors import A3DError
from agent3d.core.runtime import Runtime
from agent3d.plugins import photos
from agent3d.plugins.agent.capture import image_path
from agent3d.plugins.agent.tools import call_tool
from agent3d.plugins.photos import picture


@pytest.fixture
def run(run):
    """Los servidores de CI de Windows no tienen OpenGL: allí se saltan las que miran el dibujo. Fuera de ahí, no poder dibujar es un fallo."""
    def _run(name: str, /, actor: str = "human", **params):
        try:
            return run(name, actor, **params)
        except AssertionError as e:
            if os.environ.get("CI") and "render_failed" in str(e):
                pytest.skip("sin OpenGL en CI")
            raise
    return _run


@pytest.fixture
def painted(monkeypatch) -> None:
    """Un dibujo cualquiera en vez del de verdad, para lo que no mira la imagen."""
    monkeypatch.setattr("agent3d.plugins.agent.capture.render", lambda doc, store, cam, w, h, *_: np.full((h, w, 3), 200, np.uint8))
    monkeypatch.setattr(picture, "model", lambda doc, store, cam, w, h: (Image.new("RGB", (w, h), "#808080"), Image.new("L", (w, h), 255)))


CAMERA = {"position": [0, -400, 0], "target": [0, 0, 0], "fov": 30}
BLOCK = 'forgedown 1\npart "Bloque" {\n  material pla\n  param ancho = 80 mm in 20..120\n  cuerpo = add box [ancho, 20, 40] mm at [0, 0, -20]\n}'
SECRET = b"Calle Falsa 123"


def shot(size=(800, 600), exif: bool = True, **more) -> bytes:
    """Una foto como la de un móvil: con lugar, fecha, marca y miniatura."""
    im = Image.new("RGB", size, "#c8d2dc")
    im.paste("#803020", (size[0] // 4, size[1] // 4, size[0] // 2, size[1] // 2))
    out, data = io.BytesIO(), Image.Exif()
    if exif:
        data[0x010F], data[0x0110], data[0x9003] = "Marca", "Modelo 9", "2026:12:30 10:00:00"
        data[0x010E] = SECRET.decode()
        data.get_ifd(0x8825).update({1: "N", 2: (18.0, 28.0, 12.0), 3: "W", 4: (69.0, 53.0, 21.0)})
        if more.get("turned"):
            data[0x0112] = 6
    im.save(out, "JPEG", exif=data, comment=SECRET)
    return out.getvalue()


@pytest.fixture
def phone(rt):
    """Deja una foto en la carpeta de subidas y devuelve su ruta."""
    def _put(name="gafas.jpg", raw=None):
        path = rt.home / "subidas" / name
        path.write_bytes(raw or shot())
        return str(path)
    return _put


@pytest.fixture
def block(rt, run, phone):
    part = run("forge.create", source=BLOCK)["part"]
    return part, run("photos.add", path=phone(), name="De frente")["id"]


def picture_of(rt, out) -> np.ndarray:
    return np.asarray(Image.open(image_path(rt, out["image"]["id"])).convert("RGB")).astype(int)


# --- Metadatos ------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_a_photo_comes_in_without_anything_but_its_dots(kind: str) -> None:
    im = Image.open(io.BytesIO(shot()))
    raw = io.BytesIO()
    more = {"pnginfo": None} if kind == "PNG" else {}
    im.save(raw, kind, exif=im.getexif(), **more)
    assert SECRET in raw.getvalue(), "la foto de prueba tiene que traer datos"
    clean, width, height = picture.clean(raw.getvalue())
    got = Image.open(io.BytesIO(clean))
    assert (width, height) == got.size == (800, 600)
    assert not got.getexif() and "exif" not in got.info and "comment" not in got.info and "icc_profile" not in got.info
    assert SECRET not in clean and b"Exif" not in clean and b"Modelo 9" not in clean
    assert np.abs(np.asarray(got).astype(int) - np.asarray(im).astype(int)).mean() < 3, "la imagen sí es la misma"


def test_a_phone_photo_lying_on_its_side_is_turned_before_losing_the_note_that_says_so() -> None:
    _, width, height = picture.clean(shot(turned=True))
    assert (width, height) == (600, 800)


def test_a_huge_photo_is_kept_smaller() -> None:
    _, width, height = picture.clean(shot((5000, 3000), exif=False))
    assert (width, height) == (picture.MAX_SIDE, 1440)


def test_what_is_not_a_photo_is_said(rt, run, phone) -> None:
    for name, raw, code, says in (("a.jpg", b"no soy una foto", "photo_format", "no es una foto"), ("b.jpg", b"\0\0\0\x18ftypheic" + b"\0" * 40, "photo_format", "HEIC"),
                                  ("c.png", shot((40, 40), exif=False), "photo_small", "demasiado pequeña")):
        got = rt.bus.execute("photos.add", {"path": phone(name, raw)})
        assert not got.ok and got.error["code"] == code and says in got.error["message"], got.error
    assert rt.bus.execute("photos.add", {"path": "/etc/passwd"}).error["code"] == "path_forbidden"
    assert not rt.project.document.ext.get("photos")


def test_from_the_screen_the_original_never_touches_the_disk(tmp_path) -> None:
    rt = Runtime(tmp_path / "home")
    with TestClient(create_app(rt), base_url="http://localhost") as web:
        sent = web.post("/api/x/photos/files", content=shot())
        assert sent.status_code == 200, sent.text
        made = web.post("/api/commands/photos.add", json={"params": {"path": sent.json()["path"], "name": "De frente"}}).json()
        assert made["ok"], made
        pid = made["result"]["id"]
        for file in (f for f in (tmp_path / "home").rglob("*") if f.is_file()):
            assert SECRET not in file.read_bytes(), f"{file} guarda datos de la foto"
        got = web.get(f"/api/x/photos/{pid}.jpg")
        assert got.status_code == 200 and got.headers["content-type"] == "image/jpeg" and SECRET not in got.content
        assert web.get("/api/x/photos/state").json()["photos"][0]["allowed_for_ai"] is False
        assert web.get("/api/x/photos/ph_00000000.jpg").status_code == 404
        assert web.get(f"/api/x/photos/{pid}.jpg", headers={"origin": "https://otra.example"}).status_code == 403


# --- Permiso --------------------------------------------------------------------------------------


def test_no_ai_sees_a_photo_until_the_person_says_so(rt, run, block) -> None:
    _, pid = block
    events = []
    rt.hub.listen(lambda e: events.append(e.type))
    asked = call_tool(rt, "photos", {"do": "look", "photo": pid, "mode": "photo"})
    assert not asked["ok"] and asked["error"]["code"] == "photo_private" and not asked["images"]
    assert "photos.asked" in events, "la pantalla se entera de que la IA la pide"
    assert run("photos.list", actor="agent")["photos"][0]["allowed_for_ai"] is False
    # La IA no puede darse el permiso
    assert not call_tool(rt, "photos_allow", {"photo": pid, "allow": True})["ok"]
    assert not rt.bus.execute("photos.allow", {"photo": pid, "allow": True}, actor="agent", confirmed=True).ok
    run("photos.allow", photo=pid, allow=True)
    seen = call_tool(rt, "photos", {"do": "look", "photo": pid, "mode": "photo"})
    assert seen["ok"] and len(seen["images"]) == 1
    run("photos.allow", photo=pid, allow=False)
    run("project.undo", actor="agent")  # Deshacer no devuelve un permiso retirado
    run("project.redo", actor="agent")
    assert call_tool(rt, "photos", {"do": "look", "photo": pid})["error"]["code"] == "photo_private"


def test_the_permission_stays_on_this_computer(rt, run, block, tmp_path) -> None:
    _, pid = block
    run("photos.allow", photo=pid, allow=True)
    file = rt.home / "proyectos" / "gafas.a3d"
    run("project.save", path=str(file))
    with zipfile.ZipFile(file) as z:
        assert "allow" not in z.read("manifest.json").decode() and not any("permi" in n for n in z.namelist())
    other = Runtime(tmp_path / "otro")
    try:
        copy = other.home / "proyectos" / "gafas.a3d"
        copy.write_bytes(file.read_bytes())
        assert other.bus.execute("project.open", {"path": str(copy)}).ok
        assert other.bus.execute("photos.look", {"photo": pid}, actor="agent").error["code"] == "photo_private"
    finally:
        other.close()


# --- Guardar y abrir ------------------------------------------------------------------------------


def test_photo_camera_scale_and_review_survive_saving_and_opening(rt, run, block, painted) -> None:
    _, pid = block
    run("photos.set", photo=pid, camera=CAMERA, points=[[0.25, 0.5], [0.75, 0.5]], mm=100)
    run("photos.allow", photo=pid, allow=True)
    run("photos.look", photo=pid, actor="agent")
    run("photos.review", photo=pid, matches=["El ancho"], differs=["La parte de atrás no se ve"], actor="agent")
    before, raw = run("photos.list")["photos"], rt.project.results[f"photos/{pid}.jpg"]
    file = rt.home / "proyectos" / "gafas.a3d"
    run("project.save", path=str(file))
    run("project.new", name="Otro")
    assert run("photos.list")["photos"] == []
    run("project.open", path=str(file))
    assert run("photos.list")["photos"] == before and rt.project.results[f"photos/{pid}.jpg"] == raw
    assert before[0]["camera"]["position"] == [0, -400, 0] and before[0]["review"]["stale"] is False


def test_a_removed_photo_does_not_travel_in_the_file(rt, run, block) -> None:
    _, pid = block
    file = rt.home / "proyectos" / "gafas.a3d"
    run("photos.remove", photo=pid)
    run("project.save", path=str(file))
    with zipfile.ZipFile(file) as z:
        assert not [n for n in z.namelist() if "photos" in n]
    run("project.undo")
    assert run("photos.look", photo=pid, mode="photo")["image"]["width"] == 900, "deshacer sí la devuelve"
    run("project.save", path=str(file))
    with zipfile.ZipFile(file) as z:
        assert [n for n in z.namelist() if "photos" in n] == [f"resultados/photos/{pid}.jpg"]


def test_a_damaged_photo_in_a_file_does_not_stop_the_rest(rt, run, block, phone) -> None:
    _, pid = block
    good = run("photos.add", path=phone("lado.jpg"), name="De lado")["id"]
    file = rt.home / "proyectos" / "gafas.a3d"
    run("project.save", path=str(file))
    with zipfile.ZipFile(file) as z:
        inside = {n: z.read(n) for n in z.namelist()}
    manifest = json.loads(inside["manifest.json"])
    manifest["document"]["ext"]["photos"]["items"][pid] = {"id": pid, "width": "mucho"}
    inside["manifest.json"] = json.dumps(manifest).encode()
    with zipfile.ZipFile(file, "w") as z:
        for n, data in inside.items():
            z.writestr(n, data)
    run("project.open", path=str(file))
    assert [x["id"] for x in run("photos.list")["photos"]] == [good]


# --- Escala ---------------------------------------------------------------------------------------


def test_two_points_and_a_distance_give_the_size_of_the_photo(rt, run, block) -> None:
    _, pid = block
    got = run("photos.set", photo=pid, points=[[0.25, 0.5], [0.75, 0.5]], mm=100)["scale"]
    assert got["photo_mm"] == [200, 150] and got["draft"] is True
    # En diagonal, la foto no es cuadrada: 0,3 de ancho son 240 puntos y 0,3 de alto, 180
    got = run("photos.set", photo=pid, points=[[0.1, 0.1], [0.4, 0.4]], mm=150)["scale"]
    assert got["photo_mm"] == [400, 300]


def test_the_scale_says_if_a_model_that_fits_over_the_photo_is_too_big(rt, run, block) -> None:
    _, pid = block
    tall = 2 * 400 * np.tan(np.radians(15))  # Lo que abarca la cámara, en mm
    run("photos.set", photo=pid, camera=CAMERA, points=[[0.5, 0], [0.5, 1]], mm=float(tall))
    assert run("photos.list")["photos"][0]["scale"]["model_size_percent"] == pytest.approx(100, abs=0.1)
    run("photos.set", photo=pid, points=[[0.5, 0], [0.5, 1]], mm=float(tall) / 1.1)
    assert run("photos.list")["photos"][0]["scale"]["model_size_percent"] == pytest.approx(110, abs=0.1)


@pytest.mark.parametrize(("params", "code"), [
    ({"points": [[0.5, 0.5], [0.5, 0.501]], "mm": 10}, "points_together"), ({"points": [[0, 0], [1, 1]]}, "params_invalid"), ({"points": [[0, 0], [1.2, 1]], "mm": 5}, "params_invalid"),
    ({"camera": {"position": [1, 1, 1], "target": [1, 1, 1]}}, "camera_invalid"), ({"points": [[0, 0], [1, 1]], "mm": -3}, "params_invalid")])
def test_what_makes_no_sense_is_refused(rt, block, params, code) -> None:
    got = rt.bus.execute("photos.set", {"photo": block[1], **params})
    assert not got.ok and got.error["code"] == code, got.error


# --- Foto y modelo --------------------------------------------------------------------------------


def test_side_by_side_puts_the_photo_left_and_the_model_right(rt, run, block) -> None:
    _, pid = block
    out = run("photos.look", photo=pid, camera=CAMERA, width=400)
    im = picture_of(rt, out)
    assert im.shape[:2] == (300, 2 * 400 + picture.GAP) and out["camera_from"] == "trial"
    assert np.abs(im[5, 5] - (200, 210, 220)).max() < 8, "la foto"
    assert np.abs(im[5, -5] - (237, 240, 242)).max() < 8, "el fondo del modelo"


def test_the_overlay_lands_where_the_camera_says_and_the_photo_stays_around(rt, run, block) -> None:
    _, pid = block
    run("photos.set", photo=pid, camera=CAMERA)
    out = run("photos.look", photo=pid, mode="overlay", opacity=1, width=800)
    assert out["camera_from"] == "saved"
    im = picture_of(rt, out)
    line = (np.abs(im - picture.LINE).max(axis=2) < 60)
    ys, xs = np.nonzero(line)
    # La cara de delante, de 80 × 40 mm, está a 390 mm de la cámara
    px = 600 / (2 * 390 * np.tan(np.radians(15)))
    assert xs.max() - xs.min() == pytest.approx(80 * px, abs=8) and ys.max() - ys.min() == pytest.approx(40 * px, abs=8)
    assert (xs.max() + xs.min()) / 2 == pytest.approx(400, abs=3) and (ys.max() + ys.min()) / 2 == pytest.approx(300, abs=3)
    assert np.abs(im[5, 5] - (200, 210, 220)).max() < 8
    # Con opacidad 0 dentro del contorno se ve la foto
    see = picture_of(rt, run("photos.look", photo=pid, mode="overlay", opacity=0, width=800))
    photo = picture_of(rt, run("photos.look", photo=pid, mode="photo", width=800))
    assert np.abs(see[300, 400] - photo[300, 400]).max() < 4 and np.abs(im[300, 400] - photo[300, 400]).max() > 20


def test_a_piece_the_colour_of_the_background_still_has_its_outline(rt, run, block) -> None:
    part, pid = block
    run("parts.set_color", parts=[part], color="#edf0f2")
    im = picture_of(rt, run("photos.look", photo=pid, camera=CAMERA, mode="overlay", opacity=0, width=400))
    assert (np.abs(im - picture.LINE).max(axis=2) < 60).sum() > 200


def test_without_graphics_the_photo_is_still_seen_and_the_way_out_is_said(rt, run, block, monkeypatch) -> None:
    def broken(*_):
        raise A3DError("render_failed", "No se pudo dibujar la imagen sin navegador.", status=500)
    monkeypatch.setattr(picture, "model", broken)
    got = rt.bus.execute("photos.look", {"photo": block[1]})
    assert got.error["code"] == "render_failed" and "agent.look" in got.error["hint"]
    assert run("photos.look", photo=block[1], mode="photo")["image"]


def test_looking_away_or_at_nothing_is_said(rt, run, block) -> None:
    part, pid = block
    assert "no se ve ninguna pieza" in run("photos.look", photo=pid, camera={"position": [0, -400, 0], "target": [0, -900, 0]})["note"]
    assert "aún no tiene cámara" in run("photos.look", photo=pid)["note"]
    run("parts.set_visible", parts=[part], visible=False)
    assert rt.bus.execute("photos.look", {"photo": pid}).error["code"] == "nothing_visible"
    assert run("photos.look", photo=pid, mode="photo")["image"]


# --- Comparación final ----------------------------------------------------------------------------


def test_the_ai_is_reminded_until_it_compares_the_model_as_it_is_now(rt, run, block, painted) -> None:
    part, pid = block
    assert "photos_to_compare" not in run("agent.look", actor="agent"), "sin permiso para verla no se le pide nada"
    run("photos.allow", photo=pid, allow=True)
    assert run("agent.look", actor="agent")["photos_to_compare"]["photos"] == ["De frente"]
    said = {"photo": pid, "matches": ["El ancho"], "similar": ["El alto, algo menor"], "differs": ["No se ve la parte de atrás"]}
    early = rt.bus.execute("photos.review", said, actor="agent")
    assert early.error["code"] == "look_first", "no vale decirlo sin haber mirado"
    run("photos.look", photo=pid, camera=CAMERA, actor="agent")
    out = run("photos.review", **said, actor="agent")
    assert out["review"] == {k: said[k] for k in ("matches", "similar", "differs")} and "still_to_compare" not in out
    assert "photos_to_compare" not in run("agent.look", actor="agent")
    # Un cambio después deja la comparación vieja
    changed = run("forge.edit", part=part, params={"ancho": 100}, actor="agent")
    assert changed["photos_to_compare"]["photos"] == ["De frente"]
    assert run("photos.list")["photos"][0]["review"]["stale"] is True
    assert rt.bus.execute("photos.review", said, actor="agent").error["code"] == "look_first"


def test_an_empty_comparison_is_refused(rt, block) -> None:
    assert rt.bus.execute("photos.review", {"photo": block[1], "matches": ["  "]}).error["code"] == "review_empty"


def test_there_is_a_limit_and_everything_can_be_undone(rt, run, phone) -> None:
    path = phone()
    for _ in range(photos.MAX_PHOTOS):
        run("photos.add", path=path)
    assert rt.bus.execute("photos.add", {"path": path}).error["code"] == "too_many_photos"
    run("project.undo")
    assert len(run("photos.list")["photos"]) == photos.MAX_PHOTOS - 1 and run("photos.list")["photos"][0]["name"] == "gafas"
