"""Cifras reales por número de parte y de dónde sale cada una.

Las de `figures.json` se leyeron en la hoja del fabricante. Las que trae después la IA se guardan en la carpeta de datos del
usuario (`cifras_piezas.json`), nunca en el repositorio, y valen para las placas siguientes. El programa no baja hojas.
"""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field

from ...core.bus import Context, Params, command
from ...core.errors import A3DError
from . import devices
from .rig import PACKAGES
from .schema import catalog, load, store

SHEET, CATALOG, KICAD, GUESSED, BY_HAND = "hoja de datos", "catálogo", "descripción de KiCad", "supuesta", "puesta a mano"
STORE = "cifras_piezas.json"
MPN = ("mpn", "part number", "manufacturer_part_number")
_VALUES = ("resistance", "capacitance", "inductance", "ohms", "rated_a")

# Tipo → cifras que más cambian el resultado, en el orden en que conviene buscarlas. También: sobre qué tipos se puede escribir.
_BJT = ("hfe", "vbe_on", "ic_max", "vceo", "pd_max", "rth_ja")
_MOS = ("vgs_th", "rds_on", "vgs_rds_on", "id_rds_on", "id_max", "vds_max", "pmax_w", "rth_ja")
_DIODE = ("vf", "if_vf", "if_max", "vrrm", "rth_ja")
_OPAMP, _COMPARATOR = ("gbw", "slew", "offset", "iq", "rth_ja"), ("tpd", "offset", "rth_ja")
IMPORTANT: dict[str, tuple[str, ...]] = {
    "regulator": ("vout", "dropout", "imax", "iq", "rth_ja"), "nmos": _MOS, "pmos": _MOS, "npn": _BJT, "pnp": _BJT,
    "schottky": _DIODE, "diode": _DIODE, "zener": ("vz", "rz", "pmax_w", "rth_ja"), "optocoupler": ("ctr", "vf", "ic_max", "vceo", "rth_ja"),
    "opamp": _OPAMP, "opamp_dual": _OPAMP, "opamp_quad": _OPAMP, "comparator": _COMPARATOR, "comparator_dual": _COMPARATOR, "comparator_quad": _COMPARATOR,
}

# Entre qué valores tiene sentido cada cifra, en su unidad. Lo que se sale casi siempre es una unidad mal puesta (10 en vez de 10e-12 F).
_RANGES: dict[str, tuple[float, float]] = {
    "hfe": (1, 1e5), "vbe_on": (0.1, 3), "ic_vbe": (1e-6, 100), "ic_hfe": (1e-6, 100), "ic_max": (1e-3, 1000), "vceo": (1, 3000), "vebo": (1, 100),
    "pd_max": (0.01, 500), "pmax_w": (0.01, 500), "ft": (1e3, 1e12), "cj": (1e-14, 1e-7), "ciss": (1e-13, 1e-6), "n": (0.5, 5), "br": (0.01, 1000),
    "vds_max": (1, 3000), "vgs_max": (1, 100), "id_max": (1e-3, 1000), "vgs_th": (0.1, 10), "rds_on": (1e-4, 1000), "vgs_rds_on": (0.5, 30),
    "id_rds_on": (1e-4, 1000), "body_vf": (0.1, 5), "body_if": (1e-4, 1000), "vf": (0.05, 10), "if_vf": (1e-6, 1000), "if_max": (1e-3, 1000),
    "vrrm": (1, 20000), "vz": (1, 20000), "iz": (1e-7, 10), "ir": (0, 0.1), "vr_ir": (0.1, 20000), "trr": (0, 1e-3), "rth_ja": (1, 2000),
    "vout": (0.5, 100), "dropout": (0, 10), "imax": (1e-3, 100), "iq": (1e-9, 0.1), "vmax_in": (1, 200), "rout": (1e-3, 1000),
    "gain": (10, 1e8), "gbw": (1e3, 1e10), "slew": (1e3, 1e11), "offset": (0, 0.1), "ibias": (0, 1e-4), "vmax": (1, 200), "ilim": (1e-4, 10),
    "tpd": (1e-10, 1e-3), "vol_margin": (0, 3), "voh_drop": (0, 5), "ctr": (0.01, 50), "vce_sat": (0.01, 3), "ton_us": (0, 1e4), "toff_us": (0, 1e4),
}
_ROLE = {"npn": "bjt", "pnp": "bjt", "nmos": "mos", "pmos": "mos", "diode": "diode", "schottky": "diode"}


@lru_cache(maxsize=1)
def table() -> list[dict[str, Any]]:
    return json.loads(Path(__file__).with_name("figures.json").read_text("utf-8"))["parts"]


def _saved(home: Path) -> dict[str, Any]:
    try:
        parts = json.loads((home / STORE).read_text("utf-8"))["parts"]
        return parts if isinstance(parts, dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}  # Sin archivo todavía, o ilegible: vale la tabla del programa


def _save(home: Path, parts: dict[str, Any]) -> None:
    home.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=home)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "parts": parts}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, home / STORE)


def entries(home: Path | None = None) -> list[dict[str, Any]]:
    """La tabla del programa con lo guardado encima. Cada cifra queda como `[valor, url, página]`."""
    out: dict[str, dict[str, Any]] = {}
    for e in table():
        src = [e["url"], e["page"]]
        out[e["part"]] = {"part": e["part"], "match": e["match"], "type": e["type"],
                          "figures": {k: [v, *src] for k, v in e["figures"].items()},
                          "rth_ja": {k: [v, *src] for k, v in e.get("rth_ja", {}).items()}}
    for name, raw in (_saved(home) if home else {}).items():
        try:
            # Una variante con sufijo (2N3904G) parte de las cifras de la tabla y pone encima las suyas
            old = out.get(name) or next((e for e in out.values() if e["type"] == raw["type"] and re.fullmatch(e["match"], name, re.I)), None)
            same = old and old["type"] == raw["type"]
            e = {"part": name, "match": old["match"] if same and name == old["part"] else re.escape(name), "type": str(raw["type"]),
                 "figures": dict(old["figures"]) if same else {}, "rth_ja": dict(old["rth_ja"]) if same else {}}
            e["figures"].update({k: [float(v[0]), str(v[1]), str(v[2])] for k, v in raw.get("figures", {}).items()})
            e["rth_ja"].update({k: [float(v[0]), str(v[1]), str(v[2])] for k, v in raw.get("rth_ja", {}).items()})
            out[name] = e
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    return list(out.values())


def part_numbers(piece: dict[str, Any]) -> list[str]:
    """Los textos de la pieza que dicen su número de parte. El símbolo solo cuenta si el valor no dice ninguno: se suele
    reutilizar el de una pieza parecida cambiando el valor. La descripción no cuenta."""
    props, sym = piece.get("properties") or {}, piece.get("schematic") or {}
    texts = [str(v) for k, v in props.items() if k.lower() in MPN and v]
    if not texts:
        texts = [str(t) for t in (piece.get("value"), sym.get("value")) if t and re.search(r"\d", str(t))]
    if not texts:
        texts = [str(sym.get("lib_id") or "").rpartition(":")[2]]
    return [t for text in texts for t in re.split(r"[\s_/:,;()]+", text.upper()) if t]


def find(piece: dict[str, Any], known: list[dict[str, Any]]) -> dict[str, Any] | None:
    for token in part_numbers(piece):
        # El nombre exacto manda sobre los patrones
        if hit := next((e for e in known if token == e["part"].upper()), None) or next((e for e in known if re.fullmatch(e["match"], token, re.I)), None):
            return hit
    return None


def _norm(text: str) -> str:
    return text.upper().replace("-", "").replace("_", " ")


def _in_package(rth: dict[str, list[Any]], footprint: str) -> list[Any] | None:
    foot = _norm(footprint.rpartition(":")[2])
    named = next((v for k, v in rth.items() if k and re.search(rf"(?<![A-Z]){re.escape(_norm(k))}(?![A-Z])", foot)), None)
    return named or rth.get("")


def _guess_origins(match: dict[str, Any], piece: dict[str, Any]) -> dict[str, list[Any]]:
    """De dónde salen las cifras que `recognize` sacó sin la tabla."""
    tid, reason = match["type"], match.get("reason", "")
    out = {}
    for name, value in (match.get("props") or {}).items():
        if reason.startswith("ferrita") or tid == "led" and name == "vf" or reason == "símbolo y patas" and name not in ("vds_max", "id_max", "rds_on"):
            origin = GUESSED
        elif tid == "zener":
            origin = CATALOG if re.search(r"1N47\d\d", str(piece.get("value") or "").upper()) else KICAD
        elif tid == "led" or name in _VALUES or reason == "símbolo y patas":
            origin = KICAD
        else:
            origin = CATALOG
        out[name] = [value, origin]
    return out


def apply(match: dict[str, Any], piece: dict[str, Any], known: list[dict[str, Any]]) -> dict[str, Any]:
    """Pone encima las cifras de hoja de esa parte, si es de la misma clase, y anota el origen de cada una."""
    origins = _guess_origins(match, piece)
    props = dict(match.get("props") or {})
    entry = find(piece, known)
    if entry and entry["type"] == match["type"]:
        found = dict(entry["figures"])
        if rth := _in_package(entry["rth_ja"], str(piece.get("footprint") or "")):
            found["rth_ja"] = rth
        allowed = catalog()[match["type"]]["props"]
        for name, (value, url, page) in found.items():
            if name in allowed:
                props[name] = value
                origins[name] = [value, SHEET, url, page]
    return {**match, "props": props, "origins": origins}


def meta(piece: dict[str, Any], match: dict[str, Any]) -> dict[str, Any]:
    """Lo que la placa recuerda de cada pieza para saber de dónde salió cada cifra."""
    sheet = str((piece.get("properties") or {}).get("Datasheet") or "")
    number = part_numbers(piece)
    return {"part": number[0] if number else "", "numbers": number, "datasheet": sheet if sheet.lower().startswith("http") else "",
            "origins": match.get("origins") or {}}


# --- El comando -------------------------------------------------------------------------------------


class FiguresParams(Params):
    """Para guardar van juntos `part`, `figures`, `url` y `page`."""

    part: str | None = None
    figures: dict[str, float] | None = Field(None, description="Cifra → valor sin prefijos (V, A, F)")
    url: str | None = None
    page: str | None = None
    package: str = ""  # Encapsulado al que vale rth_ja (TO-92, SOT-23…). Vacío = cualquiera


def _bad(message: str, hint: str, **details: Any) -> A3DError:
    return A3DError("figures_invalid", message, status=422, hint=hint, details=details or None)


def _of_board(data: Any) -> dict[str, dict[str, Any]]:
    """Componente → lo que la placa recuerda de él, solo de las clases que tienen hoja que leer."""
    pieces = {m["id"]: m for m in (data.board.get("components") or {}).values()}
    return {cid: pieces.get(cid) or {} for cid, c in data.components.items() if c.type in IMPORTANT and cid in pieces}


def _number(m: dict[str, Any]) -> str:
    if part := m.get("part"):
        return str(part)
    found = part_numbers({"value": m.get("value")})  # Placas importadas antes de guardar el número
    return found[0] if found else ""


def from_import(m: dict[str, Any] | None, name: str, value: Any) -> bool:
    """¿Esa cifra la puso la importación (y no una persona o la IA por su cuenta)? Al reimportar se vuelve a calcular."""
    noted = ((m or {}).get("origins") or {}).get(name)
    return noted is not None and noted[0] == value


def origin(data: Any, cid: str, m: dict[str, Any], name: str) -> str:
    """De dónde sale la cifra que la pieza tiene ahora."""
    props = data.components[cid].props
    if name not in props:
        return GUESSED
    return m["origins"][name][1] if from_import(m, name, props[name]) else BY_HAND


def _assumed(data: Any, cid: str, m: dict[str, Any]) -> dict[str, Any]:
    comp = data.components[cid]
    spec = data.known[comp.type]["props"]
    out = {}
    for name in IMPORTANT[comp.type]:
        if name not in spec:
            continue
        if origin(data, cid, m, name) != GUESSED:
            continue
        value = comp.props.get(name, spec[name]["default"])
        if name == "rth_ja":  # La que se usa hoy es la del encapsulado
            foot = str(m.get("footprint") or "").split(":")[-1]
            value = next((rth for how, rth, _ in PACKAGES if how.search(foot)), value)
        out[name] = value
    return out


def _listing(data: Any) -> dict[str, Any]:
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for cid, m in _of_board(data).items():
        assumed = _assumed(data, cid, m)
        if not assumed:
            continue
        number, tid = _number(m), data.components[cid].type
        group = groups.setdefault((number, tid), {"part": number, "type": tid, "pieces": [], "assumed": assumed})
        group["pieces"].append(str(m.get("reference") or cid))
        if m.get("datasheet"):
            group.setdefault("datasheet", m["datasheet"])
    order = list(IMPORTANT)
    # Primero lo que se puede buscar (tiene número), luego por clase y por cuántas hay
    ranked = sorted(groups.values(), key=lambda g: (not g["part"], order.index(g["type"]), -len(g["pieces"]), g["part"]))
    shown = ranked[:12]
    for g in shown:
        g["count"], g["pieces"] = len(g["pieces"]), g["pieces"][:10]
    return {"parts": shown, "more": len(ranked) - len(shown)}


def _check(data: Any, cid: str, figs: dict[str, float]) -> None:
    """Las mismas cuentas que hará el motor, para rechazar ahora lo que no podría simular."""
    comp = data.components[cid]
    spec = data.known[comp.type]
    merged = {k: v["default"] for k, v in spec["props"].items()} | comp.props | figs
    for kind in {u["device"] for u in spec["units"]} if "units" in spec else {spec["device"]}:
        raw = devices.spec(kind)["figures"]
        devices.parameters(kind, {k: v for k, v in merged.items() if k in raw})


def _write(ctx: Context, data: Any, p: FiguresParams) -> dict[str, Any]:
    if max(len(p.part or ""), len(p.package)) > 60 or max(len(p.url or ""), len(p.page or "")) > 500:
        raise _bad("Un texto es demasiado largo.", "Di el número de parte, la dirección y la página, sin más.")
    if not (p.part and p.figures and p.url and p.page and p.page.strip()):
        raise _bad("Para guardar hacen falta `part`, `figures`, `url` y `page`.", "Di dónde leíste cada cifra. Sin parámetros, el comando lista lo que falta.")
    if not re.match(r"https?://\S+$", p.url):
        raise _bad("`url` tiene que ser la dirección de la hoja (https://…).", "Copia la dirección de la hoja que leíste.")
    number = p.part.strip().upper()
    known = entries(ctx.app.home)
    entry = next((e for e in known if e["part"].upper() == number), None)
    same = [cid for cid, m in _of_board(data).items()
            if number in (m.get("numbers") or [_number(m)]) or entry and any(re.fullmatch(entry["match"], n, re.I) for n in m.get("numbers") or [])]
    if not same:
        raise _bad(f"En la placa no hay ninguna pieza «{number}» a la que se le puedan poner cifras.", "Usa un `part` de los que lista electronics.figures.",
                   known=sorted({_number(m) for m in _of_board(data).values()} - {""})[:40])
    types = sorted({data.components[cid].type for cid in same})
    if len(types) > 1:
        raise _bad(f"«{number}» está en la placa como {' y '.join(types)}: no se sabe para cuál son las cifras.", "Revisa el valor de esas piezas en KiCad.")
    tid = types[0]
    spec = catalog()[tid]["props"]
    for name, value in p.figures.items():
        if name not in spec or name not in _RANGES:
            raise _bad(f"Un «{tid}» no tiene la cifra «{name}».", "Usa esos nombres.", known=sorted(k for k in spec if k in _RANGES))
        low, high = _RANGES[name]
        if tid in ("npn", "pnp", "nmos", "pmos") and name in ("pd_max", "pmax_w"):
            high = 10  # Con la caja a 25 °C las hojas dan cientos de vatios, y sin disipador no los aguanta
        if not (math.isfinite(value) and low <= value <= high):
            unit = "K/W" if name == "rth_ja" else spec[name].get("unit", "")
            raise _bad(f"{name} = {value:g} no vale: de {low:g} a {high:g} {unit}".rstrip() + ".",
                       "Comprueba la unidad (A, F y s sin prefijos). En transistores, la potencia es sin disipador, a 25 °C de ambiente.")
    for cid in same:
        _check(data, cid, p.figures)

    pieces = {m["id"]: m for m in data.board["components"].values()}
    for cid in same:
        comp, m = data.components[cid], pieces[cid]
        origins = m.setdefault("origins", {})
        fits = not p.package or _in_package({p.package: [1]}, str(m.get("footprint") or ""))
        for name, value in p.figures.items():
            if name == "rth_ja" and not fits:
                continue
            comp.props[name] = value
            origins[name] = [value, SHEET, p.url, p.page]
    store(ctx.doc, data)

    mine = _saved(ctx.app.home)
    kept = mine.get(number) if (mine.get(number) or {}).get("type") == tid else None
    kept = kept or {"type": tid, "figures": {}, "rth_ja": {}}
    for name, value in p.figures.items():
        if name == "rth_ja":
            kept.setdefault("rth_ja", {})[p.package] = [value, p.url, p.page]
        else:
            kept.setdefault("figures", {})[name] = [value, p.url, p.page]
    _save(ctx.app.home, {**mine, number: kept})
    ctx.label = f"Cifras de hoja para {number}"
    ctx.emit("electronics.changed", {})
    out = {"part": number, "type": tid, "applied_to": [str(pieces[c].get("reference") or c) for c in same][:40], "count": len(same),
           "still_assumed": _assumed(data, same[0], pieces[same[0]])}
    if "rth_ja" in p.figures:
        out["note"] = "rth_ja queda guardada, pero la temperatura en vivo de una placa importada usa aún la típica del encapsulado."
    return out


@command("electronics.figures", "Cifras de las piezas", kind="edit",
         examples=[{}, {"part": "BC547C", "figures": {"hfe": 520}, "url": "https://www.onsemi.com/pdf/datasheet/bc546-d.pdf", "page": "p. 2"}])
def figures_(ctx: Context, p: FiguresParams) -> dict[str, Any]:
    """Lista las cifras supuestas o guarda las leídas en la hoja. Sin parámetros, qué falta y dónde. Con `part`, `figures`, `url` y
    `page`: solo lo leído, nunca de memoria; va a todas las iguales, se deshace y se recuerda para otras placas. rth_ja aún no cambia los grados en vivo de una placa importada."""
    data = load(ctx.doc)
    if p.part is None and p.figures is None and p.url is None and p.page is None:
        return _listing(data)
    return _write(ctx, data, p)
