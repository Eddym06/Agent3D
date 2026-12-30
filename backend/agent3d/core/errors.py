"""Errores tipados. Todo error que llega al usuario o a la IA dice qué pasó y cómo salir."""

from __future__ import annotations

from typing import Any


class A3DError(Exception):
    """Error esperado. `code` es estable para programas; `message` y `hint` son para leer."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        hint: str | None = None,
        status: int = 400,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.status = status
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "hint": self.hint,
            "details": self.details,
        }


class NotFound(A3DError):
    def __init__(self, kind: str, ident: str, known: list[str] | None = None) -> None:
        labels = {
            "part": "la pieza",
            "face": "la cara",
            "joint": "la junta",
            "step": "el paso",
            "group": "el grupo",
            "geometry": "la geometría",
            "material": "el material",
            "job": "el trabajo",
            "version": "la versión",
            "annotation": "la nota",
            "cable": "el cable",
            "scene": "la escena",
            "panel": "el panel",
            "measure": "la medida",
            "study": "el estudio",
            "recovery": "la copia",
            "command": "el comando",
            "button": "el botón",
            "capture": "la captura",
            "demo": "la demo",
            "edge": "la arista",
            "element": "el elemento",
            "engraving": "el grabado",
            "gesture": "el gesto",
            "kind": "el tipo",
            "model": "el modelo",
            "motion": "el movimiento",
            "object": "el objeto",
            "option": "la opción",
            "place": "el lugar",
            "simulation": "la simulación",
            "take": "la toma",
        }
        known = [str(k) for k in known or []]
        few = known if known and len(known) <= 12 and sum(map(len, known)) < 300 else None
        super().__init__(
            f"{kind}_not_found",
            f"No existe {labels.get(kind, kind)} «{ident}».",
            hint=f"Vale uno de estos: {', '.join(few)}." if few else "Consulta los identificadores vigentes con project.get_state.",
            status=404,
            details={"known": known[:50]} if known else None,
        )


class Cancelled(A3DError):
    def __init__(self) -> None:
        super().__init__("cancelled", "Trabajo cancelado.", status=409)
