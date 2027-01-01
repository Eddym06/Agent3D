"""Genera caja.forge. Cada pieza se dibuja ya en su sitio a lo largo del eje; montar.py la mete en Agent3D con embragues, pasos y pruebas."""

from __future__ import annotations

import math
from pathlib import Path

from medidas import BACK, GAP, NP, A, H, M, P, R, S, T, W

pieces: list[str] = []
places: list[str] = []
joints: list[str] = []
GROUP: dict[str, str] = {}  # pieza -> pieza que la lleva


def n(v: float) -> str:
    return f"{round(v, 3) + 0.0:g}"


def rim(root: float, tip: float, teeth: int, width: float, phase: float = 0.0) -> str:
    """Contorno estriado: un círculo de radio `root` con `teeth` dientes (o ranuras) hasta `tip`. Arcos exactos."""
    def at(r: float, side: float, turn: float) -> str:
        x, y = math.sqrt(r * r - side * side), side
        return f"{n(x * math.cos(turn) - y * math.sin(turn))},{n(-(x * math.sin(turn) + y * math.cos(turn)))}"
    out, half = [], width / 2
    for k in range(teeth):
        a = math.radians(phase) + 2 * math.pi * k / teeth
        out.append(f"{'L' if out else 'M'} {at(root, -half, a)} L {at(tip, -half, a)} A {n(tip)} {n(tip)} 0 0 0 {at(tip, half, a)} L {at(root, half, a)} "
                   f"A {n(root)} {n(root)} 0 0 0 {at(root, -half, a + 2 * math.pi / teeth)}")
    return "svg \"" + " ".join(out) + " Z\""


def polar(r: float, k: int, many: int, start: float = 0.0) -> tuple[float, float]:
    a = math.radians(start) + 2 * math.pi * k / many
    return r * math.cos(a), r * math.sin(a)


def spots(r: float, many: int, z: float, start: float = 0.0) -> str:
    return "[" + ", ".join(f"[{n(x)}, {n(y)}, {n(z)}]" for x, y in (polar(r, k, many, start) for k in range(many))) + "] mm"


def cyl(name: str, r: float, z0: float, z1: float, op: str = "add", at: str = "") -> str:
    return f"{name} = {op} cylinder d {n(2 * r)} mm h {n(z1 - z0)} mm at {at or f'[0, 0, {n(z0)}] mm'}"


def turned(name: str, points: list[tuple[float, float]], op: str = "add") -> str:
    """Pieza de torno: su media sección [radio, z]."""
    return f"{name} = {op} revolve [{', '.join(f'[{n(r)}, {n(z)}]' for r, z in points)}] mm at [0, 0, 0]"


def ring(name: str, r1: float, r2: float, z0: float, z1: float, op: str = "add") -> str:
    return turned(name, [(r1, z0), (r2, z0), (r2, z1), (r1, z1)], op)


def sector(name: str, r1: float, r2: float, half: float, z0: float, z1: float, many: int, start: float = 0.0) -> list[str]:
    """Ventanas o huecos en abanico: entre dos radios, `half` grados a cada lado, repetidos alrededor del eje."""
    out = []
    for k in range(many):
        a, b = (math.radians(start + 360 * k / many + side * half) for side in (-1, 1))
        p = [f"{n(r * math.cos(t))},{n(-r * math.sin(t))}" for r, t in ((r1, a), (r2, a), (r2, b), (r1, b))]
        out += [f'{name}_d{k} = svg "M {p[0]} L {p[1]} A {n(r2)} {n(r2)} 0 0 0 {p[2]} L {p[3]} A {n(r1)} {n(r1)} 0 0 1 {p[0]} Z"',
                f"{name}_{k} = cut {name}_d{k} h {n(z1 - z0)} mm at [0, 0, {n(z0)}] mm"]
    return out


def bevelled(r1: float, r2: float, z0: float, z1: float, c: float) -> list[tuple[float, float]]:
    """Media sección de un aro con las dos esquinas de fuera achaflanadas."""
    return [(r1, z0), (r2 - c, z0), (r2, z0 + c), (r2, z1 - c), (r2 - c, z1), (r1, z1)]


def hexagon(name: str, across: float, z0: float, z1: float, op: str) -> list[str]:
    return [f"{name}_d = polygon sides 6 across {n(across)} mm", f"{name} = {op} {name}_d h {n(z1 - z0)} mm at [0, 0, {n(z0)}] mm"]


def piece(pid: str, title: str, lines: list, by: str | None, color: str, material: str, supply: str = "print", finish: str = "", place: str | None = None) -> None:
    flat = [x for line in lines for x in (line if isinstance(line, list) else [line])]
    head = [f"supply {supply}", f'color "{color}"', f"material {material}"] + ([f"finish {finish}"] if finish else [])
    pieces.append(f'  piece {pid} "{title}" {{\n' + "".join(f"    {x}\n" for x in head + flat) + "  }\n")
    if place != "":
        places.append(place or f"place {pid} at [0, 0, {n(H)} mm] dir x")
    if by:
        GROUP[pid] = by


def copies(pid: str, names: list[tuple[str, float]], by: str, dx: str = "x") -> None:
    """La misma pieza en varios sitios del eje: una sola geometría."""
    for name, z in names:
        places.append(f"place {pid} at [{n(z)}, 0, {n(H)}] mm dir {dx} as {name}")
        GROUP[name] = by


def stack(z: float, kinds: str) -> tuple[list[float], list[float], float]:
    """Reparte discos desde z: «s» acero, «f» forro, «B» placa de apoyo. Devuelve dónde empieza cada uno y dónde acaba el paquete."""
    steel, lined = [], []
    for k in kinds:
        (lined if k == "f" else steel).append(z)
        z += (BACK if k == "B" else T) + GAP
    return steel, lined, z - GAP


CASE, DRUM, INPUT, RING, OUT, LOW = "#aeb4bd", "#c98a2b", "#4f86c6", "#6f9e6e", "#b0534f", "#7d6bb0"
STEEL, LINED, DARK = "#8d939c", "#6b4a33", "#3c4148"
FREE = 0.25  # holgura por lado entre piezas que giran una en otra

# ================= Carcasa =================
RC, RO, RF = 66.0, 71.0, 82.0  # interior, exterior y brida
L = 110.0
TEETH_O, WIDE_O = 12, 9.0  # estrías de los frenos en la carcasa
front_end, rear_start = 19.0, 87.0
piece("carcasa", "Carcasa", [
    cyl("cuerpo", RO, 0, L), turned("brida_d", bevelled(60, RF, 0, 9, 1.5)), turned("brida_t", bevelled(60, RF, L - 9, L, 1.5)),
    f"nervio = {rim(RO - 1, RO + 4, 8, 5)}", f"nervios = add nervio h {n(L - 16)} mm at [0, 0, 8] mm",
    cyl("refuerzo_d", 6.5, 0, 10, at=spots(76.5, 8, 8, 22.5)), cyl("refuerzo_t", 6.5, 0, 10, at=spots(76.5, 8, L - 18, 22.5)),
    'pata = trace [[-70, -95, 1], [70, -95, 1], [70, -87, 2], [50, -87, 4], [42, -56, 4], [-42, -56, 4], [-50, -87, 4], [-70, -87, 2]] mm',
    "patas = add pata h 16 mm at [[0, 0, 9], [0, 0, 85]] mm",
    cyl("hueco", RC, -1, L + 1, "cut"),
    f"estria = {rim(RC - 1, RC + 1.9, TEETH_O, WIDE_O + 0.5)}",
    f"estria_d = cut estria h {n(front_end + 1)} mm at [0, 0, -1] mm",
    f"estria_t = cut estria h {n(L - rear_start + 1)} mm at [0, 0, {n(rear_start)}] mm",
    ring("tope_d", 58.0, RC + 0.5, front_end, front_end + 4), ring("tope_t", 58.0, RC + 0.5, rear_start - 4, rear_start),
    'ventana_d = svg "M -50,-20 A 8 8 0 0 1 -42,-28 L 42,-28 A 8 8 0 0 1 50,-20 L 50,20 A 8 8 0 0 1 42,28 L -42,28 A 8 8 0 0 1 -50,20 Z"',
    "ventana = cut ventana_d h 60 mm at [0, 32, 53] mm dir y",
    f"roscas_d = cut cylinder d 4.2 mm h 15 mm at {spots(76.5, 8, -1, 22.5)}",
    f"roscas_t = cut cylinder d 4.2 mm h 15 mm at {spots(76.5, 8, L - 14, 22.5)}",
    "anclajes = cut cylinder d 6.5 mm h 30 mm at [[-61, -100, 17], [61, -100, 17], [-61, -100, 93], [61, -100, 93]] mm dir y",
], None, CASE, "petg")
piece("tapa_d", "Tapa delantera con soporte del tambor", [
    turned("t", [(8.5, -10), (RF - 2, -10), (RF, -8), (RF, 0), (17, 0), (17, 20), (11.0, 20), (11.0, 0), (8.5, 0)]),
    cyl("asiento", 14.0, -10.01, -3, "cut"),
    sector("aligera", 32, 66, 17, -10.01, -6, 8),
    f"pasos = cut cylinder d 5.5 mm h 12 mm at {spots(76.5, 8, -11, 22.5)}",
    f"roscas = cut cylinder d 2.5 mm h 7 mm at {spots(19.5, 3, -10.01, 30)}",
], "carcasa", CASE, "petg")
piece("tapa_t", "Tapa trasera", [
    turned("t", [(10.4, L), (RF, L), (RF, L + 10), (RF - 2, L + 12), (10.4, L + 12)]),
    cyl("asiento", 16.0, L + 3, L + 12.01, "cut"),
    sector("aligera", 34, 66, 17, L + 7, L + 12.01, 8),
    f"pasos = cut cylinder d 5.5 mm h 14 mm at {spots(76.5, 8, L - 1, 22.5)}",
    f"roscas = cut cylinder d 2.5 mm h 7 mm at {spots(21.5, 3, L + 5.01, 30)}",
], "carcasa", CASE, "petg")


def bearing(pid: str, title: str, bore: float, outer: float, width: float, z: float, by: str) -> None:
    """Rodamiento de bolas como una sola pieza: aros, ranura a cada lado y bolas a la vista."""
    mid, third = (bore + outer) / 2, (outer - bore) / 3.2
    piece(pid, title, [ring("aros", bore, outer, z, z + width),
        ring("cara_a", mid - third / 2, mid + third / 2, z - 0.01, z + 1.0, "cut"), ring("cara_b", mid - third / 2, mid + third / 2, z + width - 1.0, z + width + 0.01, "cut"),
    ], by, STEEL, "steel", "buy")


bearing("rod_d", "Rodamiento 6902 15x28x7", 7.5, 14.0, 7, -10, "carcasa")
bearing("rod_t", "Rodamiento 6002 15x32x9", 7.5, 16.0, 9, L + 3, "carcasa")
piece("reten_d", "Aro de retención delantero", [ring("a", 9.5, 24, -13, -10), f"pasos = cut cylinder d 3.3 mm h 5 mm at {spots(19.5, 3, -14, 30)}"], "carcasa", DARK, "petg")
piece("reten_t", "Aro de retención trasero", [ring("a", 9.5, 26, L + 12, L + 15), f"pasos = cut cylinder d 3.3 mm h 5 mm at {spots(21.5, 3, L + 11, 30)}"], "carcasa", DARK, "petg")

# ================= Discos =================
HUB, HUB_TIP, NH, WH = 30.0, 31.5, 12, 6.0  # cubo de entrada, común a los dos embragues
DR, DG, ND, WD = 52.0, 53.6, 12, 10.0  # tambor del sol por dentro: radio, fondo de ranura, ranuras y su ancho
RR, RG, NR, WR = 47.5, 49.1, 12, 9.0  # tambor de la corona delantera por dentro
BT, BL, NB, WB = 55.0, 56.8, 18, 7.0  # tambores por fuera, para los frenos


def steel_disc(pid: str, title: str, inner: float, outer: float, tip: float, teeth: int, width: float, thick: float) -> None:
    piece(pid, title, [f"borde = {rim(outer, tip, teeth, width)}", f"d = add borde h {n(thick)} mm at [0, 0, 0]", cyl("centro", inner, -1, thick + 1, "cut")], None, STEEL, "steel", "cut", place="")


def lined_disc(pid: str, title: str, inner: float, notch: float, outer: float, teeth: int, width: float) -> None:
    piece(pid, title, [f"estria = {rim(inner, notch, teeth, width)}", cyl("d", outer, 0, T), f"paso = cut estria h {n(T + 2)} mm at [0, 0, -1] mm"], None, LINED, "petg", "cut", place="")


CUT = 0.4  # lo que son más estrechas las uñas que sus ranuras
steel_disc("acero_dir", "Disco de acero, embrague directo", 32.2, DR - 0.3, DG - 0.3, ND, WD - CUT, T)
steel_disc("apoyo_dir", "Placa de apoyo, embrague directo", 32.2, DR - 0.3, DG - 0.3, ND, WD - CUT, BACK)
steel_disc("acero_av", "Disco de acero, embrague de avance", 32.2, RR - 0.3, RG - 0.3, NR, WR - CUT, T)
steel_disc("apoyo_av", "Placa de apoyo, embrague de avance", 32.2, RR - 0.3, RG - 0.3, NR, WR - CUT, BACK)
steel_disc("acero_fr", "Disco de acero, frenos", 57.5, RC - 0.3, RC + 1.6, TEETH_O, WIDE_O, T)
lined_disc("forro_in", "Disco de fricción, embragues", HUB + 0.25, HUB_TIP + 0.3, 46.0, NH, WH + CUT)
lined_disc("forro_fr", "Disco de fricción, frenos", BT + 0.25, BL + 0.3, 64.5, NB, WB + CUT)


def piston(pid: str, title: str, r1: float, r2: float, z0: float, z1: float, by: str, face: tuple[float, float], up: bool) -> None:
    """Pistón anular: aprieta solo en el ancho del forro y lleva dos gargantas para sus juntas."""
    a, b = (z0, z1 - 1.2) if up else (z0 + 1.2, z1)
    mid = (a + b) / 2
    piece(pid, title, [ring("c", r1, r2, a, b), ring("nariz", face[0], face[1], z1 - 1.2 - 0.01, z1) if up else ring("nariz", face[0], face[1], z0, z0 + 1.21),
        ring("junta_f", r2 - 1.0, r2 + 1, mid - 0.7, mid + 0.7, "cut"), ring("junta_d", r1 - 1, r1 + 1.0, mid - 0.7, mid + 0.7, "cut")], by, DARK, "aluminum", "make")


def clip(pid: str, title: str, r1: float, r2: float, wide: float) -> None:
    piece(pid, title, [ring("aro", r1, r2, 0, wide), f"corte = cut box [14, 15, {n(wide + 2)}] mm at [{n(r2 - 2)}, 0, -1] mm"], None, STEEL, "steel_hard", "buy", place="")


CLIP = 1.2
# ================= Entrada =================
HEX_IN = 12.9
piece("eje_in", "Eje de entrada", [
    turned("e", [(0, -46), (7.5, -46), (7.5, -2.95), (8.3, -2.95), (8.3, 0), (7.5, 0), (7.5, 30), (6.4, 30), (6.4, 52.6), (4.0, 52.6), (4.0, 66), (0, 66)]),
    f"plano_d = polygon sides 6 across {n(HEX_IN)} mm", "aro_d = circle d 20 mm", "fuera = minus aro_d plano_d",
    "hex_cubo = cut fuera h 10 mm at [0, 0, 20] mm", "hex_volante = cut fuera h 16 mm at [0, 0, -46.01] mm",
    "rosca = cut cylinder d 4.2 mm h 14 mm at [0, 0, -46.01] mm",
], None, STEEL, "steel", "make")
piece("volante", "Volante de entrada, en el sitio del convertidor", [
    turned("v", [(0, -44), (14, -44), (14, -40), (49, -40), (50, -39), (50, -32), (49, -31), (14, -31), (14, -28), (9.2, -28), (9.2, -10.05), (0, -10.05)]), hexagon("hex", HEX_IN + 0.2, -45, -30.05, "cut"), cyl("paso", 7.6, -30.1, -9, "cut"),
    f"aligera = cut cylinder d 24 mm h 12 mm at {spots(32, 6, -41)}",
], "eje_in", INPUT, "steel", "make")
piece("cubo_in", "Cubo de entrada", [
    f"estria = {rim(HUB, HUB_TIP, NH, WH)}", "c = add estria h 33 mm at [0, 0, 11] mm", cyl("hueco", 26.8, 10, 45, "cut"),
    turned("disco", [(0, 20.5), (13, 20.5), (13, 24), (27.5, 24), (27.5, 28), (13, 28), (13, 31), (9.5, 31), (9.5, 47.1), (0, 47.1)]), hexagon("hex", HEX_IN + 0.2, 19, 30.05, "cut"), cyl("paso", 6.55, 30, 48, "cut"),
], "eje_in", INPUT, "petg")

# ================= Tambor del sol =================
piece("arandela", "Arandela de empuje de bronce", [ring("a", 17.3, 23, 0.1, 1.9)], "carcasa", "#b5813a", "brass", "buy")
piece("tambor", "Tambor del sol", [
    f"fuera = {rim(BT - 1, BL, NB, WB)}", "zona_freno = add fuera h 17 mm at [0, 0, 2] mm", cyl("c", BT, 2, 79),
    f"dentro = {rim(DR, DG, ND, WD)}", "ranuras = cut dentro h 74 mm at [0, 0, 6] mm",
    sector("ventana", 50, 58, 22, 30, 71, 6, 15),
    ring("nucleo", 17 + FREE, 21.0, 2, 18.5), cyl("paso", 17 + FREE, 1, 7, "cut"),
    ring("aro_1", DR - 0.5, DG + 0.1, 24.5, 24.5 + CLIP + 0.1, "cut"), ring("aro_2", DR - 0.5, DG + 0.1, 72.2, 73.5, "cut"), ring("aro_3", DR - 0.5, DG + 0.1, 76.5, 77.8, "cut"),
], "sol", DRUM, "petg")
piston("piston_dir", "Pistón del embrague directo", 21.2, DR - 0.2, 6.2, 10.1, "sol", (32.5, 46.0), True)
steel_z, lined_z, end = stack(10.3, "sfsfsfB")
copies("acero_dir", [(f"ad{i}", z) for i, z in enumerate(steel_z[:-1])], "sol")
copies("apoyo_dir", [("ad_apoyo", steel_z[-1])], "sol")
copies("forro_in", [(f"fd{i}", z) for i, z in enumerate(lined_z)], "eje_in")
assert end <= 24.5, end
clip("clip_t", "Anillo elástico del tambor", DR - 1.3, DG - 0.1, CLIP)
copies("clip_t", [("clip_t1", 24.55), ("clip_t2", 72.25), ("clip_t3", 76.55)], "sol")
piece("campana", "Campana del sol", [
    f"borde = {rim(DR - 0.2, DG - 0.3, ND, WD - CUT)}", "d = add borde h 2.9 mm at [0, 0, 73.6] mm", ring("cubo", 10, 24, 72.4, 76.5),
    f"estria = cut gear module {n(M)} mm teeth {S} h 10 mm at [0, 0, 70] mm",
    f"ventanas = cut cylinder d 11 mm h 10 mm at {spots(38, 9, 70)}",
], "sol", DRUM, "petg")
WR1 = 7.0  # la corona delantera es más estrecha que sus satélites: así se ven engranar por la ventana
Z1, Z2 = 56.5, 84.5  # dónde empieza cada juego de ruedas
GEAR = f"gear module {n(M)} mm teeth"
piece("sol", "Sol común", [f"r = add {GEAR} {S} h {n(Z2 + W - Z1)} mm gap 0.1 mm bore 24 mm at [0, 0, {n(Z1)}] mm"], None, DRUM, "nylon")
piece("casquillo", "Casquillo de bronce 20x24x12", [ring("c", 9.95, 12.0, 0, 12)], None, "#b5813a", "brass", "buy", place="")
copies("casquillo", [("casquillo_1", Z1), ("casquillo_2", Z2 + W - 12)], "sol")

# ================= Corona delantera, con el tambor de avance =================
piece("corona_d", "Corona delantera con tambor de avance", [
    cyl("c", RR + 3, 27.3, Z1 + WR1), f"dentro = {rim(RR, RG, NR, WR)}", "ranuras = cut dentro h 21 mm at [0, 0, 26.3] mm",
    cyl("vacio", RR, 51.3, Z1 + W + 1, "cut"), sector("ventana", 46, 52, 5.5, 31.5, 46, 12, 15), f"r = add {GEAR} {R} h {n(WR1)} mm gap 0.1 mm internal outer {n(2 * RR + 2)} mm turn 2.5 deg at [0, 0, {n(Z1)}] mm",
    ring("cubo", 6.0, 14, 47.3, 51.8), cyl("paso", 6.4 + FREE, 46, 53, "cut"), ring("aro", RR - 0.5, RG + 0.1, 28.2, 29.5, "cut"),
], None, RING, "petg")
clip("clip_a", "Anillo elástico del embrague de avance", RR - 1.3, RG - 0.1, CLIP)
copies("clip_a", [("clip_a1", 28.25)], "corona_d")
steel_z, lined_z, end = stack(29.6, "Bfsfsfs")
copies("apoyo_av", [("aa_apoyo", steel_z[0])], "corona_d")
copies("acero_av", [(f"aa{i}", z) for i, z in enumerate(steel_z[1:])], "corona_d")
copies("forro_in", [(f"fa{i}", z) for i, z in enumerate(lined_z)], "eje_in")
assert end <= 43.5, end
piston("piston_av", "Pistón del embrague de avance", 14.4, RR - 0.2, end + 0.2, 47.2, "corona_d", (32.5, 46.0), False)

# ================= Salida: portasatélites delantero, corona trasera y eje =================
HEX_A, HEX_B, HEX_C = 17.0, 17.0, 12.9
piece("eje_out", "Eje de salida", [
    turned("e", [(0, 52.9), (9.9, 52.9), (9.9, 105.4), (7.5, 105.4), (7.5, 150), (0, 150)]),
    cyl("piloto", 4.0 + FREE, 52, 67, "cut"), "aro_d = circle d 24 mm",
    *[x for k, across, z, h in (("a", HEX_A, 52.8, 3.4), ("b", HEX_B, 101.2, 4.3), ("c", HEX_C, 136, 14.1)) for x in (
        f"plano_{k} = polygon sides 6 across {n(across)} mm", f"fuera_{k} = minus aro_d plano_{k}", f"hex_{k} = cut fuera_{k} h {n(h)} mm at [0, 0, {n(z)}] mm")],
    "rosca = cut cylinder d 4.2 mm h 14 mm at [0, 0, 136.01] mm",
], None, STEEL, "steel", "make")
RP = 42.0


def carrier(front: str, rear: str, title: str, z: float, by: str, color: str, first: list[str], second: list[str]) -> None:
    """Jaula de tres satélites: placa con pilares, placa de cierre, bulones y tornillos."""
    piece(front, f"{title}, placa con pilares", [cyl("p", RP, z - 4.5, z - 0.5), cyl("pilar", 5.5, 0, W + 1.0, at=spots(33, NP, z - 0.5 - 0.01, 60)), *first,
        cyl("bulones", 4.0, 0, 3.3, "cut", spots(A, NP, z - 3.6)), cyl("roscas", 1.65, 0, 10, "cut", spots(33, NP, z + W + 0.5 - 9.99, 60))], by, color, "petg")
    piece(rear, f"{title}, placa de cierre", [cyl("p", RP, z + W + 0.5, z + W + 3.5), *second, cyl("bulones", 4.0, 0, 3.2, "cut", spots(A, NP, z + W - 0.5)),
        *[f"avellanado_{k} = cut revolve [[0, {n(z + W)}], [2.2, {n(z + W)}], [2.2, {n(z + W + 1.0)}], [4.6, {n(z + W + 3.51)}], [0, {n(z + W + 3.51)}]] mm at [{n(polar(33, k, NP, 60)[0])}, {n(polar(33, k, NP, 60)[1])}, 0] mm" for k in range(NP)]], by or front, color, "petg")


carrier("porta_d", "porta_d2", "Portasatélites delantero", Z1, "eje_out", OUT, hexagon("hex", HEX_A + 0.2, 50, 58, "cut"), [cyl("paso", 20.6, 66, 74, "cut")])
carrier("porta_t", "porta_t2", "Portasatélites trasero", Z2, "", LOW,
    [ring("plato", 30, BT, Z2 - 4.5, Z2 - 0.5), ring("tambor", DR, BT, Z2 - 4.5, 106), f"lleno = {rim(BT - 1, BL, NB, WB)}", f"centro = circle d {n(2 * DR + 2)} mm", "fuera = minus lleno centro", "zona = add fuera h 18.5 mm at [0, 0, 87.5] mm", cyl("paso", 20.6, 78, 86, "cut")],
    [cyl("paso", 9.9 + FREE, 95, 102, "cut")])
piece("corona_t", "Corona trasera con plato de salida", [
    cyl("c", RR + 3, Z2, 105.3), cyl("vacio", RR, Z2 - 1, 101.3, "cut"), f"r = add {GEAR} {R} h {n(W)} mm gap 0.1 mm internal outer {n(2 * RR + 2)} mm turn 2.5 deg at [0, 0, {n(Z2)}] mm",
    hexagon("hex", HEX_B + 0.2, 100, 107, "cut"), f"ventanas = cut cylinder d 16 mm h 8 mm at {spots(30, 6, 99)}",
], "eje_out", OUT, "petg")
piece("separador", "Separador del rodamiento trasero", [ring("s", 7.6, 10.0, 105.45, L + 2.95)], "eje_out", STEEL, "steel", "make")
piece("brida", "Brida de salida", [
    turned("b", [(0, L + 12.05), (9.2, L + 12.05), (9.2, 135.5), (13, 135.5), (13, 140), (27, 140), (28, 141), (28, 145), (27, 146), (0, 146)]), hexagon("hex", HEX_C + 0.2, 135.9, 147, "cut"), cyl("paso", 7.6, L + 11, 136, "cut"), f"agujeros = cut cylinder d 5.5 mm h 8 mm at {spots(21, 4, 139, 45)}",
], "eje_out", OUT, "steel", "make")

# ================= Satélites =================
piece("satelite", "Satélite", [f"r = add {GEAR} {P} h {n(W)} mm gap 0.1 mm bore 8.3 mm at [0, 0, 0]"], None, "#d8c24a", "nylon", place="")
piece("bulon", "Bulón de satélite 8x18", [cyl("b", 4.0, 0, 18.1)], None, STEEL, "steel", "make", place="")
piece("tornillo_p", "Tornillo avellanado M4x12", ["t = add screw M4 length 12 mm head flat tapped at [0, 0, 0]"], None, DARK, "steel", "buy", place="")
for side, z, back, front in (("d", Z1, "eje_out", "porta_d"), ("t", Z2, "porta_t", "porta_t")):
    for k in range(NP):
        y, x = polar(A, k, NP)
        places.append(f"place satelite at [{n(z)}, {n(y)}, {n(H + x)}] mm dir x turn {n(360 * k / NP)} deg as s{side}{k}")
        places.append(f"place bulon at [{n(z - 3.5)}, {n(y)}, {n(H + x)}] mm dir x as b{side}{k}")
        GROUP[f"b{side}{k}"] = back
        y, x = polar(33, k, NP, 60)
        places.append(f"place tornillo_p at [{n(z + W + 3.5)}, {n(y)}, {n(H + x)}] mm dir x as tp{side}{k}")
        GROUP[f"tp{side}{k}"] = back

# ================= Frenos =================
piston("piston_i", "Pistón del freno intermedio", 57.3, RC - 0.2, 0.2, 9.5, "carcasa", (57.5, 64.5), True)
steel_z, lined_z, end = stack(9.7, "sfsfs")
copies("acero_fr", [(f"ai{i}", z) for i, z in enumerate(steel_z)], "carcasa")
copies("forro_fr", [(f"fi{i}", z) for i, z in enumerate(lined_z)], "sol")
assert end <= front_end, end
steel_z, lined_z, end = stack(rear_start + 0.1, "sfsfsfsfs")
copies("acero_fr", [(f"ab{i}", z) for i, z in enumerate(steel_z)], "carcasa")
copies("forro_fr", [(f"fb{i}", z) for i, z in enumerate(lined_z)], "porta_t")
piston("piston_b", "Pistón del freno bajo y de atrás", 57.3, RC - 0.2, end + 0.2, L - 0.2, "carcasa", (57.5, 64.5), False)

# ================= Tornillos =================
piece("tornillo_c", "Tornillo M5x20", ["t = add screw M5 length 20 mm tapped at [0, 0, 0]"], None, DARK, "steel", "buy", place="")
piece("tornillo_r", "Tornillo M3x8", ["t = add screw M3 length 8 mm head button tapped at [0, 0, 0]"], None, DARK, "steel", "buy", place="")
piece("tornillo_e", "Tornillo M4x12 con arandela", ["t = add screw M4 length 12 mm head button tapped at [0, 0, 0]", "a = add cylinder d 16 mm h 1.2 mm at [0, 0, -1.2] mm"], None, DARK, "steel", "buy", place="")
for side, z, way, r3, z3 in (("d", -10, "-x", 19.5, -13), ("t", L + 12, "x", 21.5, L + 15)):
    for k in range(8):
        y, x = polar(76.5, k, 8, 22.5)
        places.append(f"place tornillo_c at [{n(z)}, {n(y)}, {n(H + x)}] mm dir {way} as tc{side}{k}")
        GROUP[f"tc{side}{k}"] = "carcasa"
    for k in range(3):
        y, x = polar(r3, k, 3, 30)
        places.append(f"place tornillo_r at [{n(z3)}, {n(y)}, {n(H + x)}] mm dir {way} as tr{side}{k}")
        GROUP[f"tr{side}{k}"] = "carcasa"
places.append(f"place tornillo_e at [{n(-46 - 1.2)}, 0, {n(H)}] mm dir -x as te_d")
GROUP["te_d"] = "eje_in"
places.append(f"place tornillo_e at [{n(150 + 1.2)}, 0, {n(H)}] mm dir x as te_t")
GROUP["te_t"] = "eje_out"

# ================= Uniones y engranes =================
spin = lambda name, a, b, y=0.0, z=0.0: joints.append(f"joint {name} = revolute {a} {b} axis x at [0, {n(y)}, {n(H + z)}] mm")
spin("g_entrada", "carcasa", "eje_in")
spin("g_salida", "carcasa", "eje_out")
spin("g_sol", "eje_out", "sol")
spin("g_corona", "eje_out", "corona_d")
spin("g_porta", "eje_out", "porta_t")
for k in range(NP):
    y, x = polar(A, k, NP)
    spin(f"g_sd{k}", "eje_out", f"sd{k}", y, x)
    spin(f"g_st{k}", "porta_t", f"st{k}", y, x)
    joints.append(f"couple m_sol{k} = gear g_sol sol.r g_sd{k} sd{k}.r")
    joints.append(f"couple m_corona{k} = gear g_sd{k} sd{k}.r g_corona corona_d.r")
    joints.append(f"couple m_tras{k} = ratio g_porta g_st{k} {-R} / {P}")
joints.append(f"couple tras = ratio g_sol g_porta {S} / {R + S}")
fixed = [f"joint u_{x} = fixed {by} {x}" for x, by in GROUP.items() if by and x != by]

text = f"""forgedown 1
// Caja automática de 3 marchas y marcha atrás con tren Simpson. Lo escribe generar.py: cambia allí las medidas.
assembly "Caja automática de 3 marchas" {{
  let corona = {R}
  let sol = {S}
  let satelite = {P}
  must corona == sol + 2 * satelite "los dos trenes cierran"
  must (corona + sol) / {NP} == {(R + S) // NP} "los satélites entran repartidos"
"""
body = text + "\n".join(pieces) + "\n" + "".join(f"  {x}\n" for x in places + fixed + joints) + "}\n"
body = "\n".join(x for x in body.split("\n") if x.strip() or x == "") 
Path(__file__).with_name("caja.forge").write_text(body, "utf-8")
if __name__ == "__main__":
    print(len(pieces), "piezas distintas,", sum(x.startswith("place") for x in places), "colocadas")
