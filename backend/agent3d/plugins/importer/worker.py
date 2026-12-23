"""Lee un STEP en un proceso aparte: python worker.py entrada.step carpeta_de_salida

Va separado por tres motivos: OpenCascade retiene el intérprete mientras lee (congelaría el servidor),
no se puede interrumpir desde Python, y un archivo dañado puede tumbar el proceso.
Solo importa nanocct para arrancar deprisa. No importa nada de agent3d.

Deja en la carpeta:
    arbol.json   {file, shapes, tree: [nodo]}
    formas.bin   compuesto con las formas únicas, en el orden de sus índices
Un nodo es {name, instance, color, matrix (3x4 por filas, mm), shape: índice | null, children, notes}.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from nanocct.BinTools import BinTools
from nanocct.BRep import BRep_Builder
from nanocct.BRepBuilderAPI import BRepBuilderAPI_Transform
from nanocct.DESTEP import DESTEP_Parameters
from nanocct.gp import gp_Trsf
from nanocct.IFSelect import IFSelect_ReturnStatus
from nanocct.NCollection import NCollection_Sequence
from nanocct.Quantity import Quantity_ColorRGBA, Quantity_TypeOfColor
from nanocct.Resource import Resource_FormatType
from nanocct.STEPCAFControl import STEPCAFControl_Reader
from nanocct.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from nanocct.TDataStd import TDataStd_Name
from nanocct.TDF import TDF_Label
from nanocct.TDocStd import TDocStd_Document
from nanocct.TopAbs import TopAbs_ShapeEnum
from nanocct.TopExp import TopExp_Explorer
from nanocct.TopLoc import TopLoc_Location
from nanocct.TopoDS import TopoDS_Compound
from nanocct.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool

SOLID, SHELL, FACE = TopAbs_ShapeEnum.TopAbs_SOLID, TopAbs_ShapeEnum.TopAbs_SHELL, TopAbs_ShapeEnum.TopAbs_FACE
COLOR_TYPES = (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen, XCAFDoc_ColorType.XCAFDoc_ColorCurv)
MAX_NODES = 50_000


class Fail(Exception):
    """El código viaja al proceso principal, que pone el texto."""


def explore(shape: Any, kind: Any, avoid: Any = TopAbs_ShapeEnum.TopAbs_SHAPE) -> list[Any]:
    out, it = [], TopExp_Explorer(shape, kind, avoid)
    while it.More():
        out.append(it.Current())
        it.Next()
    return out


def label_name(label: Any) -> str:
    found, attr = label.FindAttribute(TDataStd_Name.GetID_s()) if label.IsAttribute(TDataStd_Name.GetID_s()) else (False, None)
    return TCollection_AsciiString(attr.Get()).ToCString() if found else ""


class Reader:
    def __init__(self, path: Path) -> None:
        reader = STEPCAFControl_Reader()
        reader.SetNameMode(True)
        reader.SetColorMode(True)
        params = DESTEP_Parameters()
        params.ReadSubshapeNames = True
        if not is_utf8(path):
            # Sin \X2\ y sin UTF-8: casi siempre es un CAD de Windows que escribió los acentos tal cual.
            params.ReadCodePage = Resource_FormatType.Resource_FormatType_CP1252
        if reader.ReadFile(str(path), params) != IFSelect_ReturnStatus.IFSelect_RetDone:
            raise Fail("damaged")
        say("transfer")
        self.doc = TDocStd_Document(TCollection_ExtendedString("XCAF"))
        # OpenCascade convierte a mm la unidad que declare el archivo (pulgadas, metros...).
        if not reader.Transfer(self.doc):
            raise Fail("no_geometry")
        self.shapes_tool = XCAFDoc_DocumentTool.ShapeTool_s(self.doc.Main())
        self.colors_tool = XCAFDoc_DocumentTool.ColorTool_s(self.doc.Main())
        self.shapes: list[Any] = []
        self.index: dict[Any, int] = {}
        self.nodes = 0

    # --- Color ------------------------------------------------------------------------------

    def _hex(self, get: Any) -> str | None:
        for kind in COLOR_TYPES:
            c = Quantity_ColorRGBA()
            if get(kind, c):
                rgb = c.GetRGB().Values(Quantity_TypeOfColor.Quantity_TOC_sRGB)
                return "#" + "".join(f"{round(min(max(v, 0), 1) * 255):02x}" for v in rgb)
        return None

    def label_color(self, label: Any) -> str | None:
        return self._hex(lambda kind, c: self.colors_tool.GetColor_s(label, kind, c))

    def shape_color(self, shape: Any) -> str | None:
        """Color de la forma o, si solo lo tienen sus caras, el que se repite en más caras."""
        own = self._hex(lambda kind, c: self.colors_tool.GetColor(shape, kind, c))
        if own:
            return own
        votes: dict[str, int] = {}
        for face in explore(shape, FACE)[:400]:
            col = self._hex(lambda kind, c, f=face: self.colors_tool.GetColor(f, kind, c))
            if col:
                votes[col] = votes.get(col, 0) + 1
        return max(votes, key=votes.__getitem__) if votes else None

    # --- Árbol ------------------------------------------------------------------------------

    def tree(self) -> list[dict[str, Any]]:
        free = NCollection_Sequence[TDF_Label]()
        self.shapes_tool.GetFreeShapes(free)
        return [n for label in free if (n := self.node(label, gp_Trsf(), None))]

    def node(self, label: Any, base: Any, color: str | None) -> dict[str, Any] | None:
        self.nodes += 1
        if self.nodes > MAX_NODES:
            raise Fail("too_many")
        tool = self.shapes_tool
        ref, instance = label, ""
        if tool.IsReference_s(label):
            ref = TDF_Label()
            tool.GetReferredShape_s(label, ref)
            instance = label_name(label)
        trsf = base.Multiplied(tool.GetLocation_s(label).Transformation())
        color = self.label_color(label) or self.label_color(ref) or color
        out: dict[str, Any] = {"name": label_name(ref), "instance": instance, "color": color,
                               "shape": None, "children": [], "notes": []}
        if tool.IsAssembly_s(ref):
            parts = NCollection_Sequence[TDF_Label]()
            tool.GetComponents_s(ref, parts)
            out["children"] = [n for part in parts if (n := self.node(part, trsf, color))]
            return out
        shape = tool.GetShape_s(ref)
        if shape is None or shape.IsNull() or not explore(shape, FACE):
            out["notes"].append("no_faces")
            return out
        solids = explore(shape, SOLID)
        loose = len(explore(shape, FACE, SHELL)) + len(explore(shape, SHELL, SOLID))
        if len(solids) > 1:
            if loose:
                out["notes"].append("loose_surfaces")
            out["notes"].append("split")
            for solid in solids:
                sub = TDF_Label()
                named = label_name(sub) if tool.FindSubShape(ref, solid, sub) else ""
                child = {"name": named, "instance": "", "color": self.shape_color(solid) or color,
                         "children": [], "notes": []}
                self.leaf(child, solid, trsf)
                out["children"].append(child)
            return out
        if not solids:
            out["notes"].append("surface")
        out["color"] = color or self.shape_color(shape)
        self.leaf(out, solids[0] if solids and not loose else shape, trsf)
        return out

    def leaf(self, node: dict[str, Any], shape: Any, trsf: Any) -> None:
        """La geometría se guarda una vez en sus coordenadas locales; cada copia solo aporta su pose."""
        full = trsf.Multiplied(shape.Location().Transformation())
        local = shape.Located(TopLoc_Location())
        if full.IsNegative() or abs(full.ScaleFactor() - 1) > 1e-7:
            # Una pose no puede reflejar ni escalar: se aplica a la geometría.
            local, full = BRepBuilderAPI_Transform(local, full, True).Shape(), gp_Trsf()
            key: Any = len(self.shapes)
        else:
            key = local
        if key not in self.index:
            self.index[key] = len(self.shapes)
            self.shapes.append(local)
        node["shape"] = self.index[key]
        node["matrix"] = [[full.Value(r, c) for c in range(1, 5)] for r in range(1, 4)]


def is_utf8(path: Path) -> bool:
    import codecs

    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        with path.open("rb") as f:
            while chunk := f.read(1 << 22):
                decoder.decode(chunk)
        return True
    except UnicodeDecodeError:
        return False


def say(stage: str) -> None:
    print(f"@@{stage}", flush=True)


def main() -> int:
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    try:
        say("read")
        reader = Reader(source)
        say("tree")
        tree = reader.tree()
        if not reader.shapes:
            raise Fail("no_geometry")
        builder, box = BRep_Builder(), TopoDS_Compound()
        builder.MakeCompound(box)
        for shape in reader.shapes:
            builder.Add(box, shape)
        say("write")
        if not BinTools.Write_s(box, str(out / "formas.bin")):
            raise Fail("write")
        (out / "arbol.json").write_text(json.dumps({"shapes": len(reader.shapes), "tree": tree}, ensure_ascii=False), encoding="utf-8")
    except Fail as exc:
        print(f"@!{exc}", flush=True)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
