"""Script de Autodesk Fusion: guarda las juntas del diseño abierto en un JSON que entiende Agent3D.

Uso: Utilidades > Complementos > Scripts, añade esta carpeta, elige «Agent3DJuntas» y Ejecutar.
Exporta el mismo diseño a STEP, ábrelo en Agent3D y usa «Importar juntas» con el JSON.

Escrito según la documentación de la API de Fusion. NO se ha probado dentro de Fusion todavía.
La API trabaja en cm y radianes; el archivo sale en mm y grados. El cero de cada junta es la posición actual del diseño.
"""

import json
import math
import traceback

import adsk.core
import adsk.fusion

TYPES = {0: "fixed", 1: "revolute", 2: "slider", 3: "cylindrical", 4: "pin_slot", 5: "planar", 6: "ball"}


def limits(source, now, factor):
    """Límites respecto a la posición actual, o None si falta alguno de los dos."""
    if not source or not (source.isMinimumValueEnabled and source.isMaximumValueEnabled):
        return None
    return {"lower": (source.minimumValue - now) * factor, "upper": (source.maximumValue - now) * factor}


def vector(v, matrix):
    v = v.copy()
    if matrix:
        v.transformBy(matrix)
    return [v.x, v.y, v.z]


def read(joint, matrix):
    motion = joint.jointMotion
    kind = TYPES[motion.jointType]
    anchor = getattr(joint, "geometryOrOriginOne", None) or getattr(joint, "geometry", None)
    point = getattr(anchor, "origin", None) or anchor.geometry.origin
    point = point.copy()
    if matrix:
        point.transformBy(matrix)
    # En Fusion se mueve la primera pieza respecto a la segunda; sin pieza, es el propio diseño: el suelo.
    one, two = joint.occurrenceOne, joint.occurrenceTwo
    out = {"name": joint.name, "type": kind, "parent": two.name if two else None, "child": one.name if one else None,
           "origin": [point.x * 10, point.y * 10, point.z * 10]}
    deg = math.degrees(1)
    if kind == "revolute":
        out["axis"] = vector(motion.rotationAxisVector, matrix)
        out["limits"] = limits(motion.rotationLimits, motion.rotationValue, deg)
    elif kind == "slider":
        out["axis"] = vector(motion.slideDirectionVector, matrix)
        out["limits"] = limits(motion.slideLimits, motion.slideValue, 10)
    elif kind in ("cylindrical", "pin_slot"):
        out["axis"] = vector(motion.rotationAxisVector, matrix)
        out["limits"] = limits(motion.rotationLimits, motion.rotationValue, deg)
        out["limits2"] = limits(motion.slideLimits, motion.slideValue, 10)
        if kind == "pin_slot":
            out["axis2"] = vector(motion.slideDirectionVector, matrix)
    elif kind == "planar":
        out["axis"] = vector(motion.normalDirectionVector, matrix)
        out["axis2"] = vector(motion.primarySlideDirectionVector, matrix)
    return {k: v for k, v in out.items() if v is not None or k == "parent"}


def run(context):
    app = adsk.core.Application.get()
    ui = app.userInterface
    try:
        design = adsk.fusion.Design.cast(app.activeProduct)
        if not design:
            ui.messageBox("Abre un diseño antes de ejecutar el script.")
            return
        root = design.rootComponent
        joints, skipped = [], []
        for joint in list(root.allJoints) + list(root.allAsBuiltJoints):
            if joint.isSuppressed:
                continue
            # Las juntas de un subconjunto vienen en sus coordenadas: se pasan al diseño con su primera aparición.
            owner = joint.parentComponent
            uses = None if owner == root else root.allOccurrencesByComponent(owner)
            matrix = uses.item(0).transform2 if uses and uses.count else None
            try:
                item = read(joint, matrix)
                if "child" not in item:  # Junta al revés: la pieza que se mueve es la segunda.
                    item["child"], item["parent"] = item["parent"], None
                    item["axis"] = [-c for c in item.get("axis", [0, 0, 1])]
                joints.append(item)
            except Exception as exc:
                skipped.append("{}: {}".format(joint.name, exc))
        dialog = ui.createFileDialog()
        dialog.title = "Guardar juntas para Agent3D"
        dialog.filter = "JSON (*.json)"
        dialog.initialFilename = "{} juntas.json".format(root.name)
        if dialog.showSave() != adsk.core.DialogResults.DialogOK:
            return
        with open(dialog.filename, "w", encoding="utf-8") as f:
            json.dump({"format": "agent3d.joints", "version": 1, "joints": joints}, f, ensure_ascii=False, indent=1)
        text = "{} juntas guardadas.".format(len(joints))
        if skipped:
            text += "\n\nNo se pudieron leer:\n" + "\n".join(skipped)
        ui.messageBox(text)
    except Exception:
        ui.messageBox("No se pudo exportar:\n" + traceback.format_exc())
