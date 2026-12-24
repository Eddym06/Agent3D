"""Tornillería que gira suelta. En el CAD un tornillo suele tener solo «concéntrico» y «apoyado», así que llega con una junta que no hace nada.

Aquí se convierte en unión fija cuando su giro no lleva movimiento a ninguna otra pieza. Una rueda también es redonda y cuelga de un solo eje: por
eso no se decide por la forma, sino por el nombre, y lo dudoso se dice en vez de tocarlo.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Hashable, Iterable
from dataclasses import dataclass

import numpy as np

HARDWARE = re.compile(
    r"torn[ií]ll|\bperno|esp[aá]rrago|\btuerca|prisionero|arandela|remache|pasador|rodamiento|cojinete|casquillo|circlip|anillo de retenci"
    r"|screw|\bbolt|\bstud\b|\bnuts?\b|washer|\brivet|\bdowel|\bpins?\b|\bbearing|\bbushing|(retaining|snap)[ _-]*ring|(cross|socket|hex|pan|button|flat|countersunk)[ _-]*(flange[ _-]*)?head"
    r"|schraube|mutter\b|\bscheibe|\bvis\b|[ée]crou|rondelle|\bM\d+([.,]\d+)?\s*[x×]\s*\d+|\bDIN[ _-]*\d+|\bISO[ _-]*\d{4}", re.IGNORECASE)
# Estas mueven algo al girar, aunque se llamen tornillo.
DRIVES = re.compile(r"(lead|ball|power|drive|feed|jack|adjust\w*|thumb)[ _-]*screw|screw[ _-]*(jack|drive|shaft)|husillo|worm|sinf[ií]n|pillow|housing|holder|block|soporte|carcasa|(torn\w+|screw).{0,12}(potencia|bolas|ajuste|avance|regulaci|banco)", re.IGNORECASE)


@dataclass
class Link:
    key: Hashable
    type: str
    a: str | None
    b: str | None
    origin: Iterable[float]
    axis: Iterable[float]
    keep: bool = False  # Tiene motor, límites o algo la usa: no se toca


def is_hardware(name: str) -> bool:
    plain = name.replace("_", " ")
    return HARDWARE.search(plain) is not None and DRIVES.search(plain) is None


def _coaxial(x: Link, y: Link) -> bool:
    a, b = np.array([*x.axis], float), np.array([*y.axis], float)
    return abs(float(a @ b)) > 0.9999 and float(np.linalg.norm(np.cross(np.array([*y.origin], float) - np.array([*x.origin], float), a))) < 0.05


def settle(links: list[Link], hardware: set[str]) -> dict[Hashable, str | None]:
    """Juntas que pueden pasar a fijas, y a qué pieza queda sujeta la tornillería en cada una (None = el suelo)."""
    group: dict[str | None, str | None] = {}

    def top(x: str | None) -> str | None:
        while group.setdefault(x, x) != x:
            x = group[x]
        return x

    members: dict[str | None, set[str | None]] = defaultdict(set)
    for x in {None, *(e for k in links for e in (k.a, k.b))}:
        members[top(x)].add(x)

    def unite(a: str | None, b: str | None) -> None:
        a, b = top(a), top(b)
        if a != b:
            group[b] = a
            members[a] |= members.pop(b)

    for k in links:
        if k.type == "fixed":
            unite(k.a, k.b)
    out: dict[Hashable, str | None] = {}
    changed = True
    while changed:
        changed = False
        at: dict[str | None, list[Link]] = defaultdict(list)
        for k in links:
            if k.type != "fixed" and k.key not in out and top(k.a) != top(k.b):
                at[top(k.a)].append(k)
                at[top(k.b)].append(k)
        for body, mine in at.items():
            if not members[body] <= hardware or any(k.keep for k in mine):
                continue
            far = lambda k, body=body: k.b if top(k.a) == body else k.a  # noqa: E731
            if len(mine) == 1:
                if mine[0].type == "slider":  # Un cerrojo o un pasador que corre
                    continue
                pick = mine[0]
            else:
                # El pasador de una bisagra: gira en las dos piezas, y con girar en una basta.
                turning = [k for k in mine if k.type == "revolute"]
                ends = [top(far(k)) for k in mine]
                if not turning or any(k.type not in ("revolute", "cylindrical") or not _coaxial(mine[0], k) for k in mine) or len(set(ends)) < len(ends):
                    continue
                if any({top(k.a), top(k.b)} <= set(ends) for k in links if k.type != "fixed" and k.key not in out and k not in mine):
                    continue  # Ya hay otra junta entre esas piezas: quedaría repetida.
                pick = min(turning, key=lambda k: far(k) in hardware)
            out[pick.key] = far(pick)
            unite(far(pick), body)
            changed = True
            break
    return out


def idle_leaves(links: list[Link], fixed: Iterable[Hashable]) -> list[str]:
    """Piezas sueltas que cuelgan de una sola junta que gira sin límites: quizá sean tornillería con otro nombre."""
    done = set(fixed)
    count: dict[str | None, int] = defaultdict(int)
    for k in links:
        count[k.a] += 1
        count[k.b] += 1
    return [x for k in links if k.type in ("revolute", "cylindrical") and k.key not in done and not k.keep for x in (k.b, k.a) if x is not None and count[x] == 1]
