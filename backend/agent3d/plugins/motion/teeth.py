"""Lo que aguantan los dientes de una pareja, en una cuenta rápida: flexión (Lewis), presión entre flancos (Hertz) y calentamiento.

Es un borrador para elegir módulo y ancho: supone un solo diente con toda la carga y bien alineado, dientes normales de altura entera, y no mira fatiga,
desgaste ni choques de entrada. Un diente que salga justo aquí no está comprobado.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...core.models import Coupling, Document, Material, Teeth

# Factor de forma de Lewis para dientes normales de 20°, por número de dientes.
COUNT = (10, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 24, 26, 28, 30, 34, 38, 43, 50, 60, 75, 100, 150, 300, 1e6)
FORM = (0.201, 0.245, 0.261, 0.277, 0.290, 0.296, 0.303, 0.309, 0.314, 0.322, 0.328, 0.331, 0.337, 0.346, 0.353, 0.359, 0.371, 0.384, 0.397, 0.409, 0.422, 0.435, 0.447, 0.460, 0.472, 0.485)
YIELD = 1.67  # presión de Hertz con la que empieza a ceder el material por dentro, en veces su límite elástico (contacto en línea)
AIR = 15.0  # W/m²K: aire quieto
RUB = 0.15  # rozamiento entre flancos si no se dice cuánto se pierde: plástico en seco o acero mal engrasado


def _form(teeth: int, helix: float, pressure: float) -> float:
    n = 1e6 if teeth == 0 else teeth / math.cos(math.radians(helix)) ** 3
    return float(np.interp(math.log(n), np.log(COUNT), FORM)) * (1 + 0.04 * (pressure - 20))


def pair(t: Teeth, pressure: float, force: float, speed: float, a: Material | None, b: Material | None) -> dict[str, Any]:
    """`force`: N en la línea de paso; `speed`: m/s ahí mismo. `a` y `b`, los materiales de cada rueda."""
    slant, lean = math.cos(math.radians(t.helix)), math.radians(pressure)
    dynamic = (6.1 + speed) / 6.1  # Barth: a más velocidad, más golpea cada diente al entrar
    out: dict[str, Any] = {"bending_MPa": [], "bending_factor": None, "contact_MPa": None, "contact_factor": None}
    limits = [m and (m.yield_strength or (0.7 * m.ultimate_strength if m.ultimate_strength else None)) for m in (a, b)]
    crown = max(t.first, t.second) if t.ring else -1
    for teeth in (t.first, t.second):
        # El diente de una corona es más ancho en su base que el de cualquier rueda.
        form = _form(0 if teeth == crown else teeth, t.helix, pressure)
        out["bending_MPa"].append(force * dynamic * slant / (t.width * t.module * form))
    known = [y / s for y, s in zip(limits, out["bending_MPa"], strict=True) if y and s]
    if known:
        out["bending_factor"] = round(min(known), 2)
    out["bending_MPa"] = [float(f"{s:.3g}") for s in out["bending_MPa"]]
    if a and b and a.young and b.young and force:
        plane = sum((1 - (m.poisson or 0.35) ** 2) / m.young for m in (a, b))
        radii = [t.module * z / (2 * slant) * math.sin(lean) for z in (t.first, t.second)]
        curve = sum((-1 if z == crown else 1) / r for z, r in zip((t.first, t.second), radii, strict=True) if z)
        line = force * dynamic / (math.cos(lean) * t.width)
        peak = math.sqrt(line * abs(curve) / (math.pi * plane))
        out["contact_MPa"] = round(peak, 1)
        if any(limits):
            out["contact_factor"] = round(YIELD * min(y for y in limits if y) / peak, 2)
    return out


def _lost(c: Coupling, t: Teeth) -> float:
    """Parte de la potencia que se queda en calor."""
    if c.loss:
        return c.loss
    turns = sum(1 / z for z in (t.first, t.second) if z) - (2 / max(t.first, t.second) if t.ring else 0)
    return math.pi * RUB * abs(turns)


def review(doc: Document, rec: Any) -> list[dict[str, Any]]:
    """Lo peor que vieron los dientes de cada acople en una simulación."""
    out = []
    column = {(c["joint"], c["key"]): i for i, c in enumerate(rec.channels)}
    for c in doc.couplings.values():
        t, effort = c.teeth, rec.efforts.get(c.id)
        if t is None or not effort or (c.first, "velocity") not in column:
            continue
        made = [doc.parts.get(doc.joints[j].child) for j in (c.first, c.second)]
        a, b = (doc.materials.get(p.material or "") if p else None for p in made)
        radius = t.module * t.first / 2 / math.cos(math.radians(t.helix)) / 1000  # m
        torque = np.abs(np.array(effort, float))
        spin = np.abs(np.radians(rec.series[:, column[c.first, "velocity"]]))
        force = float(torque.max()) / radius
        found = pair(t, c.pressure or 20.0, force, float(spin.max()) * radius, a, b)
        lost, power = _lost(c, t), float((torque * spin).mean())
        area = sum(math.pi * d * (d / 2 + t.width) for z in (t.first, t.second) if (d := t.module * z)) * 1e-6 or 1e-6
        item = {"coupling": c.id, "name": c.name, "peak_force_N": round(force, 3), **found, "loss": round(lost, 4), "warming_C": round(power * lost / (AIR * area), 1)}
        for key, what in (("bending_factor", "doblarse"), ("contact_factor", "aplastarse por el flanco")):
            if found[key] is not None and found[key] < 1.5:
                item["warning"] = f"Los dientes de «{c.name}» van justos para {what}: factor {found[key]:g}. Más módulo o más ancho, o repártelo entre más ruedas."
        out.append(item)
    return out
