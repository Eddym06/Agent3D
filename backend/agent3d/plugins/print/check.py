"""Revisión de imprimibilidad a partir de la malla. Son reglas geométricas, no una simulación de la impresión."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np
from scipy.spatial import ConvexHull, QhullError

from ...core.geometry import MeshData
from ...core.materials import CATALOG

# Tendencia a despegarse por contracción, relativa a ABS.
# Los de debajo salen de lo que dilata cada uno y desde qué temperatura (fea/plastics.py), al aire; los dos últimos, supuestos.
WARP = {"pla": 0.2, "petg": 0.35, "abs": 1.0, "nylon": 1.1, "tpu": 0.05,
        "asa": 1.0, "pc": 1.05, "pc_abs": 0.85, "pctg": 0.35, "pei": 0.95, "pla_cf": 0.1, "petg_cf": 0.15, "abs_cf": 0.35, "pa6_cf": 0.8, "pa6_gf": 0.8,
        "pa12_cf": 0.65, "paht_cf": 0.6, "pet_cf": 0.35, "ppa_cf": 0.75, "pps_cf": 0.8, "pp": 1.1}


def rotation(q: tuple[float, ...] | list[float]) -> np.ndarray:
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def quat_down(normal: np.ndarray) -> list[float]:
    """Cuaternión xyzw que lleva `normal` a apuntar hacia la cama (-z)."""
    n = normal / np.linalg.norm(normal)
    d = -float(n[2])
    if d < -0.999999:
        return [1.0, 0.0, 0.0, 0.0]
    axis = np.cross(n, [0, 0, -1])
    q = np.array([*axis, 1 + d])
    return (q / np.linalg.norm(q)).tolist()


def _n(v: float, digits: int) -> str:
    return f"{v:.{digits}f}".replace(".", ",")


class Solid:
    def __init__(self, mesh: MeshData) -> None:
        self.faces = mesh.faces
        self.tri = mesh.positions[mesh.triangles].astype(float)
        cross = np.cross(self.tri[:, 1] - self.tri[:, 0], self.tri[:, 2] - self.tri[:, 0])
        length = np.linalg.norm(cross, axis=1)
        self.area = length / 2
        self.normal = cross / np.maximum(length, 1e-12)[:, None]
        self.face_of = np.zeros(len(self.tri), int)
        for i, (_, start, count) in enumerate(mesh.faces):
            self.face_of[start // 3 : (start + count) // 3] = i
        # Tetraedros con el origen: volumen y centro de masa.
        v = np.einsum("ij,ij->i", self.tri[:, 0], np.cross(self.tri[:, 1], self.tri[:, 2])) / 6
        self.volume = float(v.sum())
        self.com = (self.tri.sum(axis=1) / 4 * v[:, None]).sum(axis=0) / (self.volume or 1)

    def by_face(self, mask: np.ndarray) -> list[tuple[str, float]]:
        sums = np.bincount(self.face_of[mask], self.area[mask], minlength=len(self.faces))
        order = np.argsort(-sums)
        return [(self.faces[i][0], float(sums[i])) for i in order if sums[i] > 0.5]


def pose_metrics(s: Solid, r: np.ndarray, limit: float, layer: float) -> dict[str, Any]:
    z = s.tri @ r[2]
    low, high = z.min(), z.max()
    nz = s.normal @ r[2]
    on_bed = (z.max(axis=1) < low + max(layer, 0.05)) & (nz < -0.98)
    hanging = (-nz > np.sin(np.radians(limit)) + 1e-6) & ~on_bed
    return {"height": float(high - low), "contact": float(s.area[on_bed].sum()),
            "overhang": float((s.area * -nz)[hanging].sum()), "on_bed": on_bed, "hanging": hanging, "low": float(low)}


def small_roofs(s: Solid, r: np.ndarray, hanging: np.ndarray, widest: float = 6.0) -> float:
    """mm² en voladizo que son el techo de un agujero pequeño tumbado: apoyan a los dos lados y salen sin soporte. `widest` es lo que se puede cruzar, en mm:
    en un agujero redondo es el techo por encima de 45°, así que valen hasta unos 8 mm de diámetro."""
    total = 0.0
    index = np.flatnonzero(hanging)
    index = index[np.argsort(s.face_of[index], kind="stable")]
    for mine in np.split(index, np.flatnonzero(np.diff(s.face_of[index])) + 1):
        if not len(mine):
            continue
        weight, flat = s.area[mine], s.normal[mine] @ r[:2].T
        lean = flat - np.average(flat, axis=0, weights=weight)
        _, spread, ways = np.linalg.svd(lean * np.sqrt(weight)[:, None], full_matrices=False)
        if spread[0] < 0.1 * math.sqrt(float(weight.sum())):
            continue  # Un techo plano: no es un agujero redondo
        across = s.tri[mine] @ r[:2].T @ ways[0]
        middle = across.mean(axis=1)
        inward = float(np.sum(weight * (middle - np.average(middle, weights=weight)) * (lean @ ways[0]))) < 0  # Las paredes miran hacia el centro del agujero
        if inward and np.ptp(across) <= widest:
            total += float((weight * -(s.normal[mine] @ r[2])).sum())
    return total


def best_orientations(s: Solid, limit: float, layer: float, count: int = 3) -> list[dict[str, Any]]:
    """Prueba cada cara plana importante y los seis ejes, y ordena por soporte, apoyo y altura."""
    flat: dict[tuple[float, ...], float] = {}
    for n, a in zip(np.round(s.normal, 2), s.area, strict=True):
        key = tuple((n + 0.0).tolist())
        flat[key] = flat.get(key, 0) + a
    top = [np.array(k) for k, _ in sorted(flat.items(), key=lambda x: -x[1])[:16] if np.any(k)]
    axes = [np.array(v, float) for v in ((0, 0, -1), (0, 0, 1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))]
    size = s.volume ** (1 / 3) if s.volume > 0 else 1
    out: list[dict[str, Any]] = []
    for n in axes + top:
        q = quat_down(n)
        m = pose_metrics(s, rotation(q), limit, layer)
        # Todo en áreas relativas al tamaño de la pieza, para que el criterio sirva a cualquier escala.
        score = m["overhang"] / size**2 - 0.35 * min(m["contact"] / size**2, 1.5) + 0.25 * m["height"] / size
        if m["contact"] < 1:
            score += 2
        item = {"quat": q, "score": round(score, 4), **{k: round(m[k], 2) for k in ("height", "contact", "overhang")}}
        if all(abs(item["score"] - o["score"]) > 1e-3 or item["height"] != o["height"] for o in out):
            out.append(item)
    return sorted(out, key=lambda o: o["score"])[:count]


def thickness(s: Solid, samples: int = 1500, seed: int = 1) -> tuple[np.ndarray, np.ndarray]:
    """Espesor de pared en puntos repartidos por la superficie: (cara, espesor mm)."""
    t = len(s.tri)
    n = int(min(samples, max(200, 5e7 / t)))
    rng = np.random.default_rng(seed)
    # Al menos una muestra en cada cara, para no saltarse una pared pequeña.
    each = np.array([start // 3 + rng.integers(count // 3) for _, start, count in s.faces if count >= 3][:n], int)
    pick = np.concatenate([each, rng.choice(t, n, p=s.area / s.area.sum())])
    a, b = np.sqrt(rng.random(len(pick))), rng.random(len(pick))
    p = s.tri[pick]
    origin = (1 - a)[:, None] * p[:, 0] + (a * (1 - b))[:, None] * p[:, 1] + (a * b)[:, None] * p[:, 2]
    direction = -s.normal[pick]
    e1, e2 = s.tri[:, 1] - s.tri[:, 0], s.tri[:, 2] - s.tri[:, 0]
    # Cada rayo contra cada triángulo, todo en productos de matrices: lo que depende de cada uno se separa y no hay que juntarlos de tres en tres.
    middle = s.tri[:, 0].mean(axis=0)
    origin, a = origin - middle, s.tri[:, 0] - middle
    n, spin = np.cross(e1, e2), np.cross(origin, direction)
    far, left, right = np.einsum("ij,ij->i", a, n), np.cross(e2, a).T, np.cross(a, e1).T
    result = np.full(len(pick), np.inf)
    chunk = max(1, int(2e6 // t))
    for i in range(0, len(pick), chunk):
        o, d, m = origin[i : i + chunk], direction[i : i + chunk], spin[i : i + chunk]
        # Solo cuenta la pared opuesta: una arista viva no es una pared delgada.
        ray, tri = np.nonzero(d @ s.normal.T > 0.7)
        det = -np.einsum("ij,ij->i", d[ray], n[tri])
        u = np.einsum("ij,ij->i", m[ray], e2[tri]) - np.einsum("ij,ji->i", d[ray], left[:, tri])
        good = (np.abs(det) > 1e-12) & (u * det >= 0) & (np.abs(u) <= np.abs(det))
        ray, tri, det, u = ray[good], tri[good], det[good], u[good]
        v = -np.einsum("ij,ij->i", m[ray], e1[tri]) - np.einsum("ij,ji->i", d[ray], right[:, tri])
        good = (v * det >= 0) & (np.abs(u + v) <= np.abs(det))
        ray, tri, det = ray[good], tri[good], det[good]
        dist = (np.einsum("ij,ij->i", o[ray], n[tri]) - far[tri]) / det
        good = dist > 1e-3
        np.minimum.at(result, i + ray[good], dist[good])
    return s.face_of[pick], result


def check(s: Solid, quat: list[float], *, material: str, nozzle: float, layer: float, limit: float,
          bed: tuple[float, float, float]) -> dict[str, Any]:
    r = rotation(quat)
    m = pose_metrics(s, r, limit, layer)
    roofs = small_roofs(s, r, m["hanging"]) if m["overhang"] > 4 else 0.0
    left = m["overhang"] - roofs  # Lo que de verdad pide soporte
    pts = (s.tri @ r.T).reshape(-1, 3)
    size = pts.max(axis=0) - pts.min(axis=0)
    warnings: list[dict[str, Any]] = []

    def warn(code: str, level: str, message: str, faces: list[str] | None = None, fix: str | None = None) -> None:
        warnings.append({"code": code, "level": level, "message": message, "faces": faces or [], "fix": fix})

    x, y, z = size
    if z > bed[2] or not ((x <= bed[0] and y <= bed[1]) or (y <= bed[0] and x <= bed[1])):
        warn("too_big", "high", f"Mide {x:.0f} × {y:.0f} × {z:.0f} mm y no cabe en {bed[0]:.0f} × {bed[1]:.0f} × {bed[2]:.0f} mm.",
             fix="Divide la pieza, gírala o usa una impresora mayor.")

    over = s.by_face(m["hanging"])
    if left > 4:
        big = left > 0.15 * x * y
        warn("overhang", "high" if big else "medium",
             f"{_n(left / 100, 1)} cm² quedan en voladizo por encima de {limit:.0f}°.", [f for f, _ in over[:20]],
             "Cambia la orientación, añade un chaflán de 45° o activa soportes.")

    if m["contact"] < 25 or m["contact"] < 0.04 * x * y:
        warn("contact", "medium", f"Apoya solo {m['contact']:.0f} mm² en la cama.", fix="Apóyala en una cara plana o añade un borde (brim).")
    else:
        foot = s.tri[m["on_bed"]].reshape(-1, 3) @ r.T
        try:
            hull = ConvexHull(foot[:, :2])
            center = (r @ s.com)[:2]
            if (hull.equations[:, :2] @ center + hull.equations[:, 2]).max() > 0:
                warn("unstable", "high", "El centro de masa cae fuera del apoyo: puede volcar durante la impresión.",
                     fix="Cambia la orientación o activa soportes.")
        except QhullError:
            pass
        slender = z / max(float(np.ptp(foot[:, :2], axis=0).min()), 0.1)
        if slender > 8:
            warn("slender", "medium", f"Es {slender:.0f} veces más alta que su apoyo: puede oscilar.", fix="Usa borde o imprímela tumbada.")

    face, thick = thickness(s)
    finite = np.isfinite(thick)
    thinnest = float(thick[finite].min()) if finite.any() else None
    for low, high, level, text, fix in (
        (0, nozzle * 0.95, "high", "más finas que la boquilla: no se imprimirán bien", f"Engrósalas a {_n(2 * nozzle, 1)} mm o más."),
        (nozzle * 0.95, nozzle * 1.95, "medium", "de una sola línea: serán frágiles", f"Engrósalas a {_n(2 * nozzle, 1)} mm o más."),
    ):
        hit = finite & (thick >= low) & (thick < high)
        if hit.any():
            ids = [s.faces[i][0] for i in np.unique(face[hit])]
            warn("thin_wall", level, f"Hay paredes de {_n(thick[hit].min(), 2)} mm, {text}.", ids[:20], fix)

    warp = WARP.get(material, 0.3) * float(np.hypot(x, y)) / 100
    risk = "high" if warp > 1 else "medium" if warp > 0.45 else "low"
    if risk != "low":
        warn("warping", risk, f"Con {CATALOG[material].name if material in CATALOG else material.upper()} y {np.hypot(x, y):.0f} mm de diagonal las esquinas pueden levantarse.",
             fix="Usa borde, cama caliente y cámara cerrada, o redondea las esquinas de la base.")

    return {
        "size": [round(float(v), 2) for v in size], "volume_cm3": round(s.volume / 1000, 2),
        "contact_mm2": round(m["contact"], 1), "overhang_mm2": round(left, 1), "needs_supports": left > 4, **({"small_holes_mm2": round(roofs, 1)} if roofs > 0 else {}),
        "min_thickness_mm": round(thinnest, 2) if thinnest is not None else None, "warping_risk": risk, "warnings": warnings,
    }


def sure(s: Solid, finer: Callable[[], Solid], quat: list[float], **how: Any) -> dict[str, Any]:
    """`check`, sin paredes finas inventadas: en una curva, la malla gruesa corta por dentro de la pared y la enseña más fina de lo que es. Lo que sale
    demasiado fino se vuelve a medir con la malla fina antes de decirlo."""
    out = check(s, quat, **how)
    return check(finer(), quat, **how) if any(w["code"] == "thin_wall" and w["level"] == "high" for w in out["warnings"]) else out
