"""Lo que siente cada sensor en la escena, calculado cada 5 ms con la física en vivo.

Los rayos chocan con las formas de la física: las piezas huecas o muy curvas van partidas en trozos convexos, así que un detalle
fino puede faltar. Lo que contesta en microsegundos (pulsos, I2C, serie) lo hace `firmware/host/devices.mjs` con estos datos.
Lo que no sale de una hoja de datos es supuesto, y cada ficha lo dice.
"""

from __future__ import annotations

import base64
import math
from typing import TYPE_CHECKING, Any

import mujoco
import numpy as np

from ..motion.kinematics import pose_matrix
from .parts import along
from .solidity import OBSTACLE

if TYPE_CHECKING:
    from ..motion.live import Live

MM = 1e-3
G = 9.80665
HIDDEN = 5  # grupo de las formas que los rayos no ven
FLOOR_TONE = 0.55  # Cuánta luz devuelve el suelo, que no tiene color propio
SOFT = {"foam": 0.05, "espuma": 0.05, "cork": 0.3, "corcho": 0.3, "tpu": 0.6, "rubber": 0.6, "goma": 0.6}  # Lo que devuelven al sonido


class Scene:
    """Lo que hace falta para mirar: rayos, de quién es lo que se ve y de qué color es. Una por sesión de física."""

    def __init__(self, live: Live, own: set[str]) -> None:
        self.live, b = live, live.b
        self.m, self.d = b.model, b.data
        self.seen = np.array([1, 1, 1, 1, 1, 0], np.uint8)
        for g in range(self.m.ngeom):
            name, part = self.m.geom(g).name, int(b.geom_part[g])
            # El casco que solo apoya en el suelo taparía los huecos; el propio sensor se taparía a sí mismo.
            # Los cuerpos de los componentes (solidity.py) están para chocar, no para que el sensor se vea a sí mismo.
            self.m.geom_group[g] = HIDDEN if name.endswith("/floor") or part >= 0 and (b.parts[part] in own or b.parts[part].startswith(OBSTACLE)) else 0
        doc = live.known
        self.tone, self.soft = np.full(len(b.parts) + 1, 0.6), np.ones(len(b.parts) + 1)
        self.tone[-1] = FLOOR_TONE
        for i, pid in enumerate(b.parts):
            part = doc.parts.get(pid)
            if part is None:
                continue
            material = doc.materials.get(part.material or "")
            self.tone[i] = lightness(part.color or (material.color if material else "#9aa3ab"))
            words = f"{material.id} {material.name}".lower() if material else ""
            self.soft[i] = next((v for k, v in SOFT.items() if k in words), 1.0)

    def frame(self, part: str | None, pose: Any) -> np.ndarray | None:
        """Dónde está ahora un componente, matriz 4 × 4 en mm. None si su pieza no está en la física."""
        own = pose_matrix(pose) if pose is not None else np.eye(4)
        if part is None:
            return own
        i = self.live.index.get(part)
        if i is None:
            return None
        b = self.live.b
        body = b.part_body[i]
        r = self.d.xmat[body].reshape(3, 3)
        out = np.eye(4)
        out[:3, :3], out[:3, 3] = r @ _matrix(b.part_quat[i]), self.d.xpos[body] / MM + r @ b.part_offset[i]
        return out @ own

    def rays(self, at: np.ndarray, ways: np.ndarray, reach: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Distancia (mm, infinito si nada), pieza (índice; -1 es el suelo) y normal de lo primero que toca cada rayo."""
        n = len(ways)
        geom, dist, normal = np.full(n, -1, np.int32), np.zeros(n), np.zeros(3 * n)
        mujoco.mj_multiRay(self.m, self.d, at * MM, np.ascontiguousarray(ways, float).ravel(), self.seen, True, -1, geom, dist, normal, n, reach * MM)
        hit = (geom >= 0) & (dist >= 0) & (dist <= reach * MM)
        who = np.where(hit, self.live.b.geom_part[geom], -1)
        return np.where(hit, dist / MM, np.inf), who, normal.reshape(-1, 3)

    def velocity(self, part: str, point: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Giro (rad/s) y velocidad (m/s) de un punto de una pieza, en los ejes del mundo."""
        body, out = int(self.live.b.part_body[self.live.index[part]]), np.zeros(6)
        mujoco.mj_objectVelocity(self.m, self.d, mujoco.mjtObj.mjOBJ_XBODY, body, out, 0)
        return out[:3], out[3:] + np.cross(out[:3], point * MM - self.d.xpos[body])


def lightness(color: str) -> float:
    """Qué parte de la luz devuelve un color, de 0 a 1. En infrarrojo puede ser otra: es una aproximación."""
    rgb = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
    return float(np.clip(0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2], 0.02, 1.0))


def _matrix(q: np.ndarray) -> np.ndarray:
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def cone(half: float, count: int) -> np.ndarray:
    """Direcciones repartidas por igual en un cono alrededor de +Z. `half` en grados."""
    z = 1 - (1 - math.cos(math.radians(half))) * (np.arange(count) + 0.5) / count
    turn, r = np.arange(count) * 2.399963, np.sqrt(1 - z**2)
    return np.stack([r * np.cos(turn), r * np.sin(turn), z], 1)


def toward(way: list[float]) -> np.ndarray:
    """Giro que lleva +Z a esa dirección."""
    z = np.array(way, float) / np.linalg.norm(way)
    x = np.cross([0, 1, 0] if abs(z[1]) < 0.9 else [1, 0, 0], z)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z], 1)


class Sensor:
    """Base de todos: dónde mira, cada cuánto y qué cuenta. `sense` devuelve lo que se manda al emulador."""

    every = 0.02  # s entre dos miradas
    host = "levels"

    def __init__(self, spec: dict[str, Any], how: dict[str, Any]) -> None:
        self.spec, self.how = spec, how
        self.eye, self.turn = np.array(spec["eye"]["at"], float), toward(spec["eye"]["way"])
        self.powered, self.volts, self.due = False, None, -1.0
        self.sent: dict[str, Any] = {}
        self.lost: dict[str, Any] = {}  # Lo que se dice cuando no hay corriente
        self.said: dict[str, Any] = {}
        self.marks: list[tuple[float, dict[str, Any]]] = []

    @property
    def wants(self) -> float:
        return self.spec["idle_mA"] if self.powered else 0.0

    def tick(self, scene: Scene, frame: np.ndarray, now: float, seconds: float, part: str | None) -> dict[str, Any] | None:
        """Lo nuevo que hay que mandar, o None si nada cambió."""
        if not self.powered:
            self.said, self.due = {}, -1.0
            out = self.lost
        elif now >= self.due:
            self.due = now + self.every - 1e-9
            out = self.sense(scene, frame, now, part)
        else:
            return None
        if out == self.sent:
            return None
        self.sent = dict(out)
        return out

    def look(self, scene: Scene, frame: np.ndarray, ways: np.ndarray, reach: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        at = frame[:3, :3] @ self.eye + frame[:3, 3]
        world = ways @ (frame[:3, :3] @ self.turn).T
        return at, world, *scene.rays(at, world, reach)[:2]

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        raise NotImplementedError

    def report(self, data: dict[str, Any]) -> None:
        self.told = data

    def state(self) -> dict[str, Any]:
        return {"powered": self.powered, **self.said}

    def since(self) -> dict[str, Any]:
        return {}


class Ranged(Sensor):
    """Con historia: por qué distancias anduvo desde la última pregunta."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.track: list[float] = []
        self.missed = False

    def note(self, mm: float | None) -> None:
        if mm is None:
            self.missed = True
        else:
            self.track = [min(mm, *self.track), max(mm, *self.track)] if self.track else [mm, mm]

    def since(self) -> dict[str, Any]:
        out = {"seen_mm": [round(v, 1) for v in self.track] or None, "nothing_seen": self.missed}
        self.track, self.missed = [], False
        return out


class Ultrasonic(Ranged):
    """Un haz ancho de sonido. Vale el primer eco que se oye: una superficie girada manda el suyo a otra parte y no se ve."""

    host = "ultrasonic"

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.ways = cone(self.spec["half_deg"] * 1.5, 220)
        angle = np.degrees(np.arccos(np.clip(self.ways[:, 2], -1, 1)))
        self.beam = np.exp(-2 * math.log(2) * (angle / self.spec["half_deg"]) ** 2)  # Ida y vuelta: a `half_deg` queda la mitad en cada una
        self.ear = np.array(self.spec["ear"], float)
        self.lost = {"echo_us": None}
        top = self.spec["reach_mm"]
        # El umbral: una pared lisa de frente se oye justo hasta el alcance de la ficha.
        path = top / self.ways[:, 2]
        self.floor = self._bursts(2 * path, self._heard(path, angle, np.ones(len(angle)), self.beam))[1].max() * 0.99

    @staticmethod
    def _bursts(path: np.ndarray, power: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Orden de llegada, fuerza y comienzo: lo que llega en la misma ráfaga (8 ciclos, 68 mm de sonido) se suma."""
        order = np.argsort(path)
        total = np.cumsum(power[order])
        begin = np.searchsorted(path[order], path[order] - 68.0)
        return order, total - np.where(begin > 0, total[begin - 1], 0.0), begin

    def _heard(self, r: np.ndarray, tilt: np.ndarray, soft: np.ndarray, beam: np.ndarray) -> np.ndarray:
        """Fuerza del eco de cada rayo. Una pared lisa refleja como un espejo; la rugosidad devuelve muy poco, y casi nada de lado."""
        mirror = np.exp(-((tilt / 7.0) ** 2)) + 1e-4 * np.cos(np.radians(tilt)) ** 4
        return beam * mirror * soft / np.maximum(r, 20.0) ** 2 * 10 ** (-0.13 * 2 * r * MM)

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        at = frame[:3, :3] @ self.eye + frame[:3, 3]
        world = self.ways @ (frame[:3, :3] @ self.turn).T
        dist, who, normal = scene.rays(at, world, self.spec["reach_mm"] * 1.15)
        hit = np.isfinite(dist)
        best, spot = None, None
        if hit.any():
            r, w = dist[hit], world[hit]
            tilt = np.degrees(np.arccos(np.clip(np.abs((normal[hit] * w).sum(1)), 0, 1)))
            power = self._heard(r, tilt, scene.soft[who[hit]], self.beam[hit])
            ear = frame[:3, :3] @ self.ear + frame[:3, 3]
            path = r + np.linalg.norm(at + w * r[:, None] - ear, axis=1)
            order, loud, begin = self._bursts(path, power)
            if (first := np.flatnonzero(loud >= self.floor)).size:
                j = order[begin[first[0]] : first[0] + 1]
                k = j[np.argmax(power[j])]
                near = path[j][power[j] >= 0.1 * power[k]].min()  # Un eco flojo que llega antes no levanta la señal
                best, spot = float(near), (at + w[k] * r[k]).tolist()
        speed = 331.3 + 0.606 * self.how["temp"]
        mm = None if best is None else max(best / 2, 20.0)
        self.note(mm)
        self.said = {"distance_mm": None if mm is None else round(mm, 1), "hit": None if spot is None else [round(v, 1) for v in spot]}
        return {"echo_us": None if mm is None else round(2 * mm / speed * 1000, 1)}


class DistanceAnalog(Ranged):
    """Infrarrojo por triangulación: la tensión sube al acercarse, y muy cerca engaña y vuelve a bajar."""

    every = 0.038

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.lost = {self.spec["analog"]: 0}

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        at, world, dist, _ = self.look(scene, frame, np.array([[0, 0, 1.0]]), self.spec["reach_mm"] * 2)
        mm = float(dist[0])
        volts = along(self.spec["curve"], min(mm, self.spec["curve"][-1][0]))
        seen = mm if math.isfinite(mm) else None
        self.note(seen)
        self.said = {"distance_mm": None if seen is None else round(seen, 1), "out_V": round(volts, 3), "hit": None if seen is None else _spot(at, world[0], mm)}
        return {self.spec["analog"]: round(volts * 1000)}


class DistanceSwitch(Ranged):
    """Dice si hay algo delante, a menos de lo que marca su tornillo. A lo oscuro lo ve más tarde."""

    every = 0.005

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.lost = {self.spec["digital"]: 0}
        self.ways = cone(self.spec["half_deg"], 7)

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        at, world, dist, who = self.look(scene, frame, self.ways, self.how["range"] * 1.1)
        reach = self.how["range"] * np.sqrt(np.minimum(scene.tone[who] / 0.8, 1.0))
        ok = np.flatnonzero(dist <= reach)
        near = ok[np.argmin(dist[ok])] if ok.size else None
        self.note(None if near is None else float(dist[near]))
        self.said = {"detected": near is not None, "hit": None if near is None else _spot(at, world[near], dist[near])}
        return {self.spec["digital"]: int((near is not None) == bool(self.spec["active_high"]))}


class Reflect(Sensor):
    """Mira la superficie que tiene pegada: distingue una línea negra de un suelo claro."""

    every = 0.005

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.lost = {self.spec["analog"]: 0, self.spec["digital"]: 0}
        self.ways = cone(self.spec["half_deg"], 12)

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        at, world, dist, who = self.look(scene, frame, self.ways, self.spec["curve"][-1][0])
        got = [along(self.spec["curve"], d) * scene.tone[w] if math.isfinite(d) else 0.0 for d, w in zip(dist, who, strict=True)]
        back = min(float(np.mean(got)) / 0.7, 1.0)  # 1: un papel blanco a la mejor distancia
        volts = 5.0 * (1 - back) + 0.1 * back
        dark = volts > self.how["threshold"]
        near = float(dist.min())
        self.said = {"dark": bool(dark), "out_V": round(volts, 3), "hit": _spot(at, world[int(dist.argmin())], near) if math.isfinite(near) else None}
        return {self.spec["analog"]: round(volts * 1000), self.spec["digital"]: int(dark)}


class MotionIr(Sensor):
    """Un PIR nota calor que se mueve de lado a lado. Aquí cualquier pieza que se mueva cuenta como caliente."""

    every = 0.05

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.lost, self.until, self.count = {self.spec["digital"]: 0}, -1.0, 0

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        at, axis = frame[:3, :3] @ self.eye + frame[:3, 3], frame[:3, :3] @ self.turn[:, 2]
        wide, b, seen = math.cos(math.radians(self.spec["half_deg"])), scene.live.b, None
        mine = b.part_body[scene.live.index[part]] if part in scene.live.index else 0
        for body in set(b.part_body.tolist()) - {0, mine}:
            to = scene.d.xipos[body] / MM - at
            far = float(np.linalg.norm(to))
            if not 1 < far <= self.spec["reach_mm"] or to @ axis < far * wide:
                continue
            v = np.zeros(6)
            mujoco.mj_objectVelocity(scene.m, scene.d, mujoco.mjtObj.mjOBJ_BODY, body, v, 0)
            across = v[3:] - (v[3:] @ to) * to / far**2
            if np.linalg.norm(across) / (far * MM) < 0.03:  # rad/s con que cruza su vista: menos no cambia de franja
                continue
            hit, who, _ = scene.rays(at, (to / far)[None], far * 1.02)
            if not np.isfinite(hit[0]) or b.part_body[who[0]] == body:
                seen = body
                break
        if seen is not None:
            self.count += now >= self.until
            self.until = now + self.how["hold"]
        on = now < self.until
        self.said = {"detected": on, "times": self.count}
        return {self.spec["digital"]: int(on)}


class Climate(Sensor):
    """Temperatura y humedad del sitio, que se ponen en sus ajustes."""

    every = 0.5
    host = "onewire"

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        step = 1 if self.spec.get("whole") else 0.1
        t, h = round(round(self.how["temp"] / step) * step * 10), round(round(self.how["humidity"] / step) * step * 10)
        self.said = {"temp_C": t / 10, "humidity_pct": h / 10}
        if self.spec.get("whole"):  # DHT11: parte entera y décimas en bytes separados
            return {"raw": [h // 10, 0, t // 10, 0]}
        sign = 0x80 if t < 0 else 0
        return {"raw": [h >> 8, h & 255, sign | abs(t) >> 8, abs(t) & 255]}

    def report(self, data: dict[str, Any]) -> None:
        self.reads = data["reads"]

    def state(self) -> dict[str, Any]:
        return super().state() | {"reads": getattr(self, "reads", 0)}


class Light(Sensor):
    """Una resistencia que baja con la luz. La luz del sitio se pone en `lux`; lo que tenga encima se la quita."""

    every = 0.05

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.lost = {self.spec["analog"]: 0, self.spec["digital"]: 0}
        self.ways = cone(80, 48)

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        *_, dist, _ = self.look(scene, frame, self.ways, 1500)
        weight = self.ways[:, 2]  # Lo que entra de lado cuenta menos
        lux = max(self.how["lux"] * float((weight * ~np.isfinite(dist)).sum() / weight.sum()), 0.05)
        ohms = min(self.spec["ohms_10lux"] * (lux / 10) ** -self.spec["gamma"], self.spec["dark_ohms"])
        volts = 5.0 * ohms / (ohms + self.spec["series_ohms"])
        self.said = {"lux": round(lux, 1), "out_V": round(volts, 3), "dark": volts > self.how["threshold"]}
        return {self.spec["analog"]: round(volts * 1000), self.spec["digital"]: int(volts > self.how["threshold"])}


class Imu(Sensor):
    """Aceleración y giro de la pieza a la que va pegado. Quieto y plano mide 1 g hacia arriba, como los de verdad."""

    every = 0.005
    host = "imu"

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.before: tuple[float, np.ndarray] | None = None
        self.lost = {"accel": [0, 0, 0], "gyro": [0, 0, 0], "temp": self.how["temp"]}
        self.peak = [0.0, 0.0]

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        r = frame[:3, :3] @ self.turn
        spin, speed = scene.velocity(part, frame[:3, :3] @ self.eye + frame[:3, 3]) if part in scene.live.index else (np.zeros(3), np.zeros(3))
        push = np.zeros(3)
        if self.before and now > self.before[0]:
            push = (speed - self.before[1]) / (now - self.before[0])
        self.before = now, speed
        accel, gyro = r.T @ (push + [0, 0, G]) / G, np.degrees(r.T @ spin)
        self.peak = [max(self.peak[0], float(np.linalg.norm(accel))), max(self.peak[1], float(np.linalg.norm(gyro)))]
        self.said = {"accel_g": [round(float(v), 3) for v in accel], "gyro_dps": [round(float(v), 2) for v in gyro]}
        return {"accel": [round(float(v), 5) for v in accel], "gyro": [round(float(v), 4) for v in gyro], "temp": self.how["temp"]}

    def since(self) -> dict[str, Any]:
        out, self.peak = {"accel_max_g": round(self.peak[0], 3), "gyro_max_dps": round(self.peak[1], 1)}, [0.0, 0.0]
        return out


class Contact(Sensor):
    """Un microinterruptor: lo aprieta lo que empuje su palanca."""

    every = 0.005
    host = "contact"

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.count = 0
        self.pressed = False

    @property
    def wants(self) -> float:
        return 0.0

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        at, _, dist, _ = self.look(scene, frame, np.array([[0, 0, 1.0]]), self.spec["travel_mm"])
        down = bool(np.isfinite(dist[0]))
        self.count += down and not self.pressed
        self.pressed = down
        self.said = {"pressed": down, "times": self.count}
        return {"NO": down, "NC": not down}


class Knob(Sensor):
    """Un mando giratorio con muescas y pulsador. Se gira y se aprieta desde sus ajustes."""

    every = 0.005
    host = "quadrature"

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.lost = {"off": True}

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        clicks, pressed = round(self.how["position"]), bool(round(self.how["pressed"]))
        self.said = {"position": clicks, "pressed": pressed}
        return {"at": 4 * clicks, "sw": pressed}  # Cada muesca es un ciclo entero de A y B


class Module(Sensor):
    """Un módulo sencillo: cada salida da una tensión o un sí o no según un ajuste, que es lo que pasa fuera (la humedad, el
    gas, el ruido, un imán, la palanca)."""

    every = 0.02

    def __init__(self, spec: dict[str, Any], how: dict[str, Any], ranges: dict[str, Any] | None = None) -> None:
        super().__init__(spec, how)
        self.ranges = ranges or {}
        self.lost = {o["pin"]: 0 for o in spec["outs"]}

    def _part(self, name: str) -> float:
        """Por dónde va un ajuste, de 0 a 1."""
        low, high = self.ranges[name]
        return (self.how[name] - low) / (high - low)

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        supply = 5.0 if self.volts is None else self.volts
        out: dict[str, Any] = {}
        said: dict[str, Any] = {}
        for o in self.spec["outs"]:
            x = self._part(o["prop"])
            if o.get("volts"):
                a, b = o["volts"]
                volts = (a + (b - a) * x) * (supply if o.get("of_supply") else 1.0)
                volts = min(max(volts, 0.0), supply)
                out[o["pin"]] = round(volts * 1000)
                said[o["pin"]] = round(volts, 2)
                continue
            over = x > (self._part(o["above"]) if o.get("above") else 0.5)
            if o.get("switch"):
                out[o["pin"]] = 0 if over else None
                said[o["pin"]] = 0 if over else 1
            else:
                out[o["pin"]] = said[o["pin"]] = o["level"] if over else 1 - o["level"]
        self.said = {"outputs": said}
        return out


class Lidar(Ranged):
    """Un láser que da vueltas y cuenta lo que tarda la luz en volver. Manda sus tramas sin que nadie se las pida."""

    every = 0.005
    host = "stream"

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.lost = {"bytes": ""}
        self.taken, self.angle, self.queue = 0, 0.0, []
        self.rng = np.random.default_rng(1)  # Siempre el mismo ruido: así una prueba se puede repetir
        self.turns = 0
        self.count = round(self.spec["points_s"] / self.spec["turns_s"])
        self.scan = np.zeros(self.count)
        self.last = -1.0

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        n = round(self.spec["points_s"] * self.every)
        if now - self.last > 2 * self.every:
            self.taken, self.queue = 0, []
        self.last = now
        step = 2 * math.pi / self.count
        turn = np.arange(self.taken, self.taken + n) * step
        # El cero mira hacia `way` y el ángulo crece a la derecha, visto desde arriba.
        ways = np.stack([np.zeros(n), -np.sin(turn), np.cos(turn)], 1)
        _, _, dist, who = self.look(scene, frame, ways, self.spec["reach_mm"])
        tone = scene.tone[who]
        far = np.interp(tone, [0.04, 0.8], [self.spec["dark_reach_mm"], self.spec["reach_mm"]])
        ok = np.isfinite(dist) & (dist <= far) & (dist >= self.spec["near_mm"])
        noisy = np.where(ok, dist + self.rng.normal(0, self.spec["noise_mm"], n) * self.how["noise"], 0)
        light = np.where(ok, np.clip(255 * tone * np.minimum(1.0, (2500 / np.maximum(dist, 1)) ** 0.7), 15, 255), 0)
        self.scan[np.arange(self.taken, self.taken + n) % self.count] = noisy
        self.queue += [(int((i * 36000) // self.count) % 36000, max(int(round(d)), 0), int(q)) for i, d, q in zip(range(self.taken, self.taken + n), noisy, light, strict=True)]
        before, self.taken = self.taken // self.count, self.taken + n
        self.turns += self.taken // self.count - before
        for d in noisy[ok]:
            self.note(float(d))
        out = bytearray()
        while len(self.queue) >= 12:
            points, self.queue = self.queue[:12], self.queue[12:]
            out += packet(points, round(360 * self.spec["turns_s"]), int(now * 1000) % 30000)
        near = np.where(self.scan > 0, self.scan, np.inf)
        k = int(near.argmin())
        self.said = {"turns": self.turns, "nearest_mm": round(float(near[k])) if math.isfinite(near[k]) else None, "nearest_deg": round(k * 360 / self.count, 1),
                     "scan": np.round(self.scan).astype(int).tolist()}
        return {"bytes": base64.b64encode(bytes(out)).decode()}

    def tick(self, *args: Any) -> dict[str, Any] | None:
        self.sent = {}  # Dos tramas iguales también hay que mandarlas
        out = super().tick(*args)
        return out if out and out["bytes"] else None

    def report(self, data: dict[str, Any]) -> None:
        self.heard = data

    def state(self) -> dict[str, Any]:
        sent, lost = (getattr(self, "heard", {}).get(k, 0) for k in ("sent", "lost"))
        return super().state() | {"reaches_program": sent > 0 and lost < sent}


def _crc_table() -> list[int]:
    out = []
    for i in range(256):
        for _ in range(8):
            i = (i << 1 ^ 0x4D if i & 0x80 else i << 1) & 255
        out.append(i)
    return out


_CRC = _crc_table()


def crc8(data: bytes) -> int:
    crc = 0
    for b in data:
        crc = _CRC[crc ^ b]
    return crc


def packet(points: list[tuple[int, int, int]], speed: int, stamp: int) -> bytes:
    """Trama de los LiDAR de LDROBOT: 0x54 0x2C, velocidad (°/s), ángulo inicial, 12 puntos, ángulo final (0,01°), tiempo (ms) y suma."""
    word = lambda v: int(v).to_bytes(2, "little")  # noqa: E731
    body = b"\x54\x2c" + word(speed) + word(points[0][0]) + b"".join(word(d) + bytes([q]) for _, d, q in points) + word(points[-1][0]) + word(stamp)
    return body + bytes([crc8(body)])


def _spot(at: np.ndarray, way: np.ndarray, mm: float) -> list[float]:
    return [round(float(v), 1) for v in at + way * mm]


class Chip(Sensor):
    """Un chip I2C de registros. Lo que pasa fuera se pone en sus ajustes; el emulador lo convierte en sus cifras."""

    every = 0.05
    TOLD = {"bmp280": ("temp", "hpa"), "sht31": ("temp", "humidity"), "tcs34725": ("light", "red", "green", "blue"), "ds3231": ("temp",), "ds18b20": ("temp",)}

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.host = self.spec["device"]

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        self.said = {k: float(self.how[k]) for k in self.TOLD[self.host]}
        return dict(self.said)


class Range(Chip):
    """Distancia por láser: lo que tiene delante, hasta 2 m."""

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        _, _, dist, _ = self.look(scene, frame, np.array([[0, 0, 1.0]]), 2000)
        mm = round(float(dist[0])) if np.isfinite(dist[0]) else None
        self.said = {"distance_mm": mm}
        return {"mm": 8190 if mm is None else mm}


class Current(Chip):
    """Mide lo que pasa por él: `amps` y `bus` se los pone el circuito."""

    every = 0.005
    amps, bus = 0.0, 0.0

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        self.said = {"amps": round(self.amps, 4), "volts": round(self.bus, 3)}
        return dict(self.said)


class Shown(Chip):
    """Lo que no mide nada: enseña lo que le manda el programa, y el emulador cuenta qué es."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.host = {"bluetooth": "uart"}.get(self.spec["device"], self.spec["device"])
        self.seen: dict[str, Any] = {}

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        return {}

    def report(self, data: dict[str, Any]) -> None:
        self.seen = data

    def state(self) -> dict[str, Any]:
        return {"powered": self.powered, **(self.seen if self.powered else {})}


class Pixels(Shown):
    """Luces WS2812: gastan unos 20 mA por color a tope."""

    @property
    def wants(self) -> float:
        lit = sum(int(c[i : i + 2], 16) for c in self.seen.get("colors", []) for i in (1, 3, 5)) / 255
        return self.spec["idle_mA"] + 20 * lit if self.powered else 0.0


class Hx(Chip):
    """El amplificador de la célula de carga. `load`: gramos que carga la célula unida a él, con su signo según cómo esté cableada."""

    load: float | None = None

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        # Célula de 1 mV/V a 5 kg y ganancia 128: proporcional a la excitación, así que no depende de la tensión
        counts = 8000 + round(self.load / 5000 * 0.001 * 256 * 2**23) if self.load is not None else 0
        self.said = {"counts": counts}
        return {"counts": counts}


class Cell(Sensor):
    """Célula de carga: no habla con la placa; lo que carga lo lee el amplificador al que va unida."""

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        self.said = {"mass_g": float(self.how["mass"])}
        return {}


def nmea(body: str) -> str:
    check = 0
    for letter in body:
        check ^= ord(letter)
    return f"${body}*{check:02X}\r\n"


def _degrees(value: float, width: int) -> str:
    whole = int(abs(value))
    minutes = round((abs(value) - whole) * 60, 4)
    if minutes >= 60:
        whole, minutes = whole + 1, 0.0
    return f"{whole:0{width}d}{minutes:07.4f}"


class Gps(Chip):
    """Manda cada segundo sus frases NMEA (GGA y RMC). Sin satélites suficientes dice que no sabe dónde está."""

    every = 1.0

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.host = "uart"

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        lat, lon, alt, sats = (float(self.how[k]) for k in ("lat", "lon", "alt", "sats"))
        clock = int(now)
        when = f"{12 + clock // 3600 % 12:02d}{clock // 60 % 60:02d}{clock % 60:02d}.00"
        where = f"{_degrees(lat, 2)},{'N' if lat >= 0 else 'S'},{_degrees(lon, 3)},{'E' if lon >= 0 else 'W'}"
        fix = sats >= 4
        gga = f"GPGGA,{when},{where if fix else ',,,'},{int(fix)},{int(sats):02d},{'0.9' if fix else '99.9'},{f'{alt:.1f}' if fix else ''},M,0.0,M,,"
        rmc = f"GPRMC,{when},{'A' if fix else 'V'},{where if fix else ',,,'},{'0.00' if fix else ''},{'0.00' if fix else ''},010126,,,{'A' if fix else 'N'}"
        self.said = {"fix": fix, "lat": lat, "lon": lon}
        return {"bytes": base64.b64encode((nmea(gga) + nmea(rmc)).encode()).decode(), "at": clock}


class Bluetooth(Shown):
    """Puente serie con el teléfono. Lo que escribe el programa sale en `received`; lo que se ponga en `send` le llega a la placa."""

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        text = str(self.how.get("send", ""))
        return {"bytes": base64.b64encode(text.encode()).decode(), "text": text}


class Rfid(Chip):
    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        uid = [int(x, 16) for x in str(self.how["uid"]).split()]
        card = float(self.how["card"]) > 0.5
        self.said = {"card": card, "uid": str(self.how["uid"])}
        return {"card": card, "uid": uid}

    def report(self, data: dict[str, Any]) -> None:
        self.written = data.get("written", {})  # Lo que el programa dejó escrito en la tarjeta, bloque a bloque

    def state(self) -> dict[str, Any]:
        return super().state() | {"written": getattr(self, "written", {})}


class Remote(Chip):
    """El mando infrarrojo que apunta al receptor. Cada vez que `key` cambia a un número, manda esa tecla una vez."""

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        self.said = {"key": int(float(self.how["key"])), "address": int(float(self.how["address"]))}
        return dict(self.said)


class Pwm(Shown):
    """PCA9685: dice el ancho de pulso, en µs, de cada uno de sus canales encendidos."""

    def channel(self, number: str) -> float | None:
        return self.seen.get("pwm", {}).get(number) if self.powered else None


class Radio(Shown):
    """nRF24L01 con otra radio al otro lado: lo que manda el programa sale en `sent`; lo que se ponga en `send` le llega."""

    def sense(self, scene: Scene, frame: np.ndarray, now: float, part: str | None) -> dict[str, Any]:
        self.said = {"text": str(self.how["send"]), "peer": float(self.how["peer"]) > 0.5}
        return dict(self.said)


SENSORS: dict[str, type[Sensor]] = {"ir_remote": Remote, "pca9685": Pwm, "pn532": Rfid, "nrf24": Radio, "gps": Gps, "bluetooth": Bluetooth, "rc522": Rfid,
                                    "ds18b20": Chip, "hx711": Hx, "ssd1306": Shown, "tm1637": Shown, "ws2812": Pixels, "loadcell": Cell,
                                    "bmp280": Chip, "sht31": Chip, "tcs34725": Chip, "ds3231": Chip, "vl53l0x": Range, "ina219": Current,
                                    "ultrasonic": Ultrasonic, "distance_analog": DistanceAnalog, "distance_switch": DistanceSwitch, "reflect": Reflect, "motion_ir": MotionIr,
                                    "climate": Climate, "light": Light, "imu": Imu, "contact": Contact, "lidar": Lidar, "knob": Knob, "module": Module}
