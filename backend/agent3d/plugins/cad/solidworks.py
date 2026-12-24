"""Lee un ensamble con SolidWorks, oculto y en solo lectura. Es un proceso aparte: python solidworks.py ORIGEN CARPETA [CONFIGURACIÓN]

Deja en CARPETA `modelo.step` y `crudo.json` (piezas, posiciones, restricciones, materiales y masas, en mm y kg). No interpreta nada:
eso lo hace mates.py. Solo usa la biblioteca estándar y pywin32. Nunca guarda en los archivos del usuario.
"""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

SILENT, READ_ONLY = 1, 2
STEP_AP = 75  # swUserPreferenceIntegerValue_e.swStepAP: con 214 el STEP lleva los colores
KINDS = {0: "point", 1: "line", 2: "circle", 3: "plane", 4: "cylinder", 5: "sphere", 7: "cone"}
SKETCH = (9, 10, 11, 12)  # Bocetos, sus segmentos y sus puntos
LEVELS = 6


def say(text: str) -> None:
    print(text, flush=True)


def matrix(t: Any) -> list[list[float]]:
    """De la transformada de SolidWorks (metros, por filas) a 4×4 en mm, por columnas."""
    a = list(t.ArrayData)
    return [[a[0], a[3], a[6], a[9] * 1000], [a[1], a[4], a[7], a[10] * 1000], [a[2], a[5], a[8], a[11] * 1000], [0, 0, 0, 1]]


IDENTITY = [[1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]]


def tint(values: Any) -> str | None:
    v = list(values or [])
    return "#" + "".join(f"{round(max(0.0, min(1.0, float(x))) * 255):02x}" for x in v[:3]) if len(v) >= 3 and v[0] >= 0 else None


def mates(doc: Any, prefix: str, frames: dict[str, list[list[float]]]) -> list[dict[str, Any]]:
    """Restricciones de un ensamble. `frames`: dónde está cada pieza en ese mismo documento."""
    out, title = [], doc.GetTitle
    f = doc.FirstFeature
    while f is not None:
        if f.GetTypeName2 == "MateGroup":
            g = f.GetFirstSubFeature
            while g is not None:
                try:
                    m = g.GetSpecificFeature2
                    n = m.GetMateEntityCount if m is not None else 0
                except Exception:  # Carpetas y otros elementos del árbol
                    m, n = None, 0
                if n:
                    items = []
                    for i in range(n):
                        e = m.MateEntity(i)
                        if e is None:
                            continue
                        p, ref = [float(x) for x in e.EntityParams], e.ReferenceComponent
                        name = ref.Name2 if ref is not None else title
                        items.append({"component": name if name in frames else None, "kind": KINDS.get(e.ReferenceType, "other"), "sketch": e.ReferenceType2 in SKETCH,
                                      "point": [x * 1000 for x in p[:3]], "dir": p[3:6], "radius": p[6] * 1000})
                    try:
                        span = [float(m.MinimumVariation), float(m.MaximumVariation)]
                    except Exception:
                        span = [0.0, 0.0]
                    out.append({"name": g.Name, "type": int(m.Type), "suppressed": bool(g.IsSuppressed), "span": span, "inside": prefix or None, "entities": items})
                g = g.GetNextSubFeature
        f = f.GetNextFeature
    return out


def materials(paths: Any) -> dict[str, dict[str, Any]]:
    """Propiedades de cada material en las bibliotecas de SolidWorks."""
    found: dict[str, dict[str, Any]] = {}
    for raw in paths or []:
        try:
            root = ET.fromstring(Path(raw).read_bytes())
        except (OSError, ET.ParseError):
            continue
        for m in root.iter():
            name = m.get("name")
            if m.tag.rsplit("}", 1)[-1] != "material" or not name:
                continue
            values = {}
            for box in m:
                if box.tag.rsplit("}", 1)[-1] == "physicalproperties":
                    for p in box:
                        try:
                            values[p.tag.rsplit("}", 1)[-1]] = float(p.get("value") or "")
                        except ValueError:
                            continue
            found.setdefault(f"{Path(raw).stem.casefold()}/{name.casefold()}", {"name": name, **values})
    return found


def main(source: str, folder: str, config: str) -> int:
    import pythoncom
    import win32com.client as com
    from win32com.client import VARIANT

    number = lambda: VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)  # noqa: E731
    empty = VARIANT(pythoncom.VT_DISPATCH, None)
    say("@@start")
    try:
        sw = com.DispatchEx("SldWorks.Application")
    except pythoncom.com_error as exc:
        say(f"@!no_start {exc}")
        return 2
    say(f"@pid {sw.GetProcessID}")
    kept = None
    try:
        sw.Visible = sw.UserControl = False
        say("@@open")
        part = source.lower().endswith(".sldprt")
        err, warn = number(), number()
        doc = sw.OpenDoc6(source, 1 if part else 2, SILENT | READ_ONLY, config, err, warn)
        if doc is None:
            say(f"@!no_open {err.value}")
            return 3
        say("@@read")
        out: dict[str, Any] = {"name": Path(source).stem, "title": doc.GetTitle, "version": str(sw.RevisionNumber), "config": doc.ConfigurationManager.ActiveConfiguration.Name,
                               "open_warning": warn.value, "components": [], "mates": []}
        # La pieza guarda el nombre en el idioma en que se hizo: hacen falta las bibliotecas de todos.
        languages = sorted(Path(sw.GetExecutablePath).glob("lang/*/sldmaterials/*.sldmat"))
        library = materials([*(sw.GetMaterialDatabases or []), *(str(x) for x in languages)])
        used: dict[str, dict[str, Any]] = {}
        seen: dict[tuple[str, str], dict[str, Any]] = {}

        def about(d: Any, cfg: str) -> dict[str, Any]:
            key = (d.GetPathName, cfg)
            if key not in seen:
                base = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "")
                name = d.GetMaterialPropertyName2(cfg, base) or ""
                mass = d.Extension.CreateMassProperty2 if cfg == d.ConfigurationManager.ActiveConfiguration.Name else None
                info: dict[str, Any] = {"material": None, "color": tint(d.MaterialPropertyValues), "density": mass.Density if mass else None, "mass": mass.Mass if mass else None}
                if name:
                    ref = f"{(base.value or '').casefold()}/{name.casefold()}"
                    used[ref] = library.get(ref) or next((v for k, v in library.items() if k.endswith("/" + name.casefold())), {"name": name})
                    info["material"] = ref
                seen[key] = info
            return seen[key]

        if part:
            out["components"].append({"name": out["name"], "matrix": IDENTITY, "fixed": True, "flexible": False, "assembly": False, "config": out["config"], **about(doc, out["config"])})
        else:
            frames = {}
            flexible = []
            for c in doc.GetComponents(False) or []:
                if c.IsSuppressed or c.IsEnvelope:
                    continue
                d, name = c.GetModelDoc2, c.Name2
                frames[name] = matrix(c.Transform2)
                item = {"name": name, "matrix": frames[name], "fixed": bool(c.IsFixed), "flexible": c.Solving == 1, "assembly": bool(d is not None and d.GetType == 2),
                        "config": c.ReferencedConfiguration, "hidden": c.Visible == 0}
                if d is None:
                    item["missing"] = True
                elif item["assembly"]:
                    if item["flexible"] and name.count("/") < LEVELS:
                        flexible.append((name, d))
                else:
                    item |= about(d, c.ReferencedConfiguration)
                    if own := tint(c.MaterialPropertyValues):
                        item["color"] = own
                out["components"].append(item)
            out["mates"] = mates(doc, "", frames)
            for name, d in flexible:
                inner = {c.Name2: matrix(c.Transform2) for c in d.GetComponents(False) or [] if not c.IsSuppressed}
                found = mates(d, name, inner)
                for m in found:
                    m["frames"] = {e["component"]: inner[e["component"]] for e in m["entities"] if e["component"]}
                out["mates"] += found
            total = doc.Extension.CreateMassProperty2
            out["mass"] = total.Mass if total else None
        out["materials"] = used
        say("@@export")
        kept = sw.GetUserPreferenceIntegerValue(STEP_AP)
        sw.SetUserPreferenceIntegerValue(STEP_AP, 214)
        err, warn = number(), number()
        target = Path(folder) / "modelo.step"
        ok = doc.Extension.SaveAs3(str(target), 0, SILENT, empty, empty, err, warn)
        if not ok or not target.is_file():
            say(f"@!no_step {err.value}")
            return 4
        (Path(folder) / "crudo.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        say("@@done")
        return 0
    finally:
        try:
            if kept is not None:
                sw.SetUserPreferenceIntegerValue(STEP_AP, kept)
            sw.CloseAllDocuments(True)
        finally:
            sw.ExitApp()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else ""))
