"""Qué tiene que traer la ficha de cada clase de componente. Sirve para los de la biblioteca y para los que crea la IA en un
proyecto: una ficha son datos, nunca código, y aquí se rechaza lo que no podría simularse."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationError, model_validator

from ...core.errors import A3DError
from ...core.models import Model

Real = Annotated[float, Field(ge=-1e6, le=1e6, allow_inf_nan=False)]
Good = Annotated[float, Field(gt=0, le=1e6, allow_inf_nan=False)]
Zero = Annotated[float, Field(ge=0, le=1e6, allow_inf_nan=False)]
Place = tuple[Real, Real, Real]
PIN = r"^[A-Za-z0-9][\w.~+-]{0,15}$"


class Pin(Model):
    role: Literal["source", "ground", "gpio", "power", "signal", "bus", "motor", "output", "data", "none"]
    at: Place = Field(description="Punta del pin, mm, en los ejes del componente")
    out: Place | None = Field(None, description="Hacia dónde sale su cable; vacío = `exit`")
    volts: Zero | None = None
    min: Zero | None = None
    max: Good | None = None
    bus: Literal["sda", "scl"] | None = None
    text: str = Field("", max_length=120)

    @model_validator(mode="after")
    def _limits(self) -> Pin:
        if self.role == "power" and (self.min is None or self.max is None or self.min > self.max):
            raise ValueError("un pin de alimentación (power) lleva `min` y `max` en volts, de menor a mayor")
        return self


class Figure(Model):
    what: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=300)
    source: str | None = Field(None, max_length=400)
    assumed: bool = False

    @model_validator(mode="after")
    def _origin(self) -> Figure:
        if self.assumed == bool(self.source) or self.source and not self.source.startswith("https://"):
            raise ValueError(f"«{self.what}»: di de dónde sale con `source` (https://…), o pon `assumed`: true. Una de las dos")
        return self


class Prop(Model):
    default: Real | str
    text: str = Field(min_length=1, max_length=200)
    min: Real | None = None
    max: Real | None = None
    unit: str = Field("", max_length=12)
    options: list[str] | None = Field(None, min_length=1, max_length=12)

    @model_validator(mode="after")
    def _fits(self) -> Prop:
        if self.options:
            if self.default not in self.options:
                raise ValueError("`default` tiene que ser una de las `options`")
        elif isinstance(self.default, str) or self.min is None or self.max is None or not self.min <= self.default <= self.max:
            raise ValueError("un ajuste con número lleva `min`, `max` y un `default` entre los dos")
        return self


class ServoSpec(Model):
    travel_deg: Good
    volts: tuple[Good, Good] | None = Field(None, description="Las dos tensiones de las que da cifras la hoja")
    torque_Nm: Good | tuple[Good, Good] = Field(description="Par máximo, N·m. Con dos valores, uno por cada `volts`")
    deg_per_s: Good | tuple[Good, Good]
    dead_us: Zero
    idle_mA: Good
    stall_mA: Good
    silence_ms: Good = 100
    loose: Annotated[float, Field(ge=0, le=1)] = 0.2

    @model_validator(mode="after")
    def _pairs(self) -> ServoSpec:
        if any(isinstance(x, tuple) for x in (self.torque_Nm, self.deg_per_s)) and (self.volts is None or self.volts[0] >= self.volts[1]):
            raise ValueError("con dos valores de par o de velocidad hace falta `volts`: [menor, mayor]")
        if self.stall_mA <= self.idle_mA:
            raise ValueError("`stall_mA` tiene que ser mayor que `idle_mA`")
        return self


class MotorSpec(Model):
    volts: Good = Field(description="Tensión a la que valen las demás cifras")
    rpm: Good
    idle_mA: Good
    stall_mA: Good
    min_V: Zero = 0
    max_V: Good
    inertia_gcm2: Good = 1
    stall_mNm: Good | None = Field(None, description="Par bloqueado de la hoja. Con reductora es bastante menos de lo que sale de la corriente: los engranajes se comen el resto")

    @model_validator(mode="after")
    def _order(self) -> MotorSpec:
        if self.stall_mA <= 2 * self.idle_mA:
            raise ValueError("`stall_mA` tiene que ser bastante mayor que `idle_mA`: si no, el motor no tendría par")
        return self


class CellSpec(Model):
    volts: Good
    curve: list[tuple[Annotated[float, Field(ge=0, le=1)], Good]] = Field(min_length=2, max_length=20, description="[carga de 0 a 1, volts], de vacía a llena")
    ohms: tuple[Good, Good] = Field(description="Resistencia interna [vacía, llena]")
    mAh: Good

    @model_validator(mode="after")
    def _rising(self) -> CellSpec:
        if any(a[0] >= b[0] or a[1] > b[1] for a, b in zip(self.curve, self.curve[1:], strict=False)):
            raise ValueError("la curva va de vacía a llena, con la carga y los volts subiendo")
        return self


class BatterySpec(Model):
    count: int = Field(ge=1, le=100)
    configs: dict[str, tuple[int, int]] = Field(min_length=1, max_length=8, description="Nombre → [en serie, en paralelo]")
    cells: dict[str, CellSpec] = Field(min_length=1, max_length=6)

    @model_validator(mode="after")
    def _all_used(self) -> BatterySpec:
        if bad := [k for k, (s, p) in self.configs.items() if s < 1 or p < 1 or s * p != self.count]:
            raise ValueError(f"en «{bad[0]}», series × paralelo no da las {self.count} pilas")
        return self


class DriverSpec(Model):
    supply: str
    logic: str
    bridges: list[tuple[str, tuple[str, str], tuple[str, str]]] = Field(min_length=1, max_length=4, description="[ENA, [IN1, OUT1], [IN2, OUT2]] por cada motor")
    drop_V: Zero
    high_ohms: Good
    low_ohms: Good
    flyback_V: Zero = 0.8
    flyback_ohms: Good = 0.1
    max_mA: Good
    idle_mA: Good
    dropout_V: Zero = 2
    works_V: Good


class Eye(Model):
    """Por dónde mira, en los ejes del componente."""

    at: Place = (0, 0, 0)
    way: Place = Field((0, 0, 1), description="Hacia dónde mira. En un LiDAR, su cero")


Curve = Annotated[list[tuple[Zero, Zero]], Field(min_length=2, max_length=40)]


class SensorSpec(Model):
    """`device` elige qué siente y cómo contesta; las cifras que usa cada uno están en `DEVICES`."""

    device: Literal["ultrasonic", "distance_analog", "distance_switch", "reflect", "motion_ir", "climate", "light", "imu", "contact", "lidar"]
    eye: Eye = Eye()
    ear: Place | None = Field(None, description="ultrasonic: la cápsula que escucha")
    idle_mA: Zero = 0
    analog: str | None = Field(None, description="Pin de salida analógica")
    digital: str | None = Field(None, description="Pin de salida de sí o no")
    active_high: bool = Field(False, description="distance_switch: la salida sube al detectar, en vez de bajar")
    reach_mm: Good | None = None
    near_mm: Zero | None = None
    dark_reach_mm: Good | None = None
    half_deg: Annotated[float, Field(gt=0, le=90)] | None = None
    curve: Curve | None = Field(None, description="distance_analog: [mm, volts]. reflect: [mm, señal de 0 a 1]")
    trigger_us: Good | None = None
    wait_us: Good | None = None
    timeout_us: Good | None = None
    start_us: Good | None = None
    every_ms: Good | None = None
    address: Annotated[int, Field(ge=8, le=119)] | None = None
    travel_mm: Good | None = None
    ohms_10lux: Good | None = None
    dark_ohms: Good | None = None
    series_ohms: Good | None = None
    gamma: Good | None = None
    points_s: Annotated[int, Field(ge=1000, le=20000, multiple_of=200)] | None = None
    turns_s: Annotated[int, Field(ge=1, le=20)] | None = None
    noise_mm: Zero | None = None
    baud: Annotated[int, Field(ge=1200, le=1_000_000)] | None = None

    @model_validator(mode="after")
    def _complete(self) -> SensorSpec:
        if missing := [k for k in DEVICES[self.device][0] if getattr(self, k) is None]:
            raise ValueError(f"un sensor «{self.device}» necesita `{missing[0]}`")
        if self.curve and any(a[0] >= b[0] for a, b in zip(self.curve, self.curve[1:], strict=False)):
            raise ValueError("los puntos de `curve` van de cerca a lejos")
        return self


# device → cifras que hacen falta, pines con su función, y ajustes que tiene que traer en `props`
DEVICES: dict[str, tuple[tuple[str, ...], dict[str, str], tuple[str, ...]]] = {
    "ultrasonic": (("ear", "reach_mm", "half_deg", "trigger_us", "wait_us", "timeout_us"), {"TRIG": "signal", "ECHO": "data"}, ("temp",)),
    "distance_analog": (("analog", "curve", "reach_mm"), {}, ()),
    "distance_switch": (("digital", "half_deg"), {}, ("range",)),
    "reflect": (("analog", "digital", "curve", "half_deg"), {}, ("threshold",)),
    "motion_ir": (("digital", "reach_mm", "half_deg"), {}, ("hold",)),
    "climate": (("start_us", "every_ms"), {"DATA": "data"}, ("temp", "humidity")),
    "light": (("analog", "digital", "ohms_10lux", "dark_ohms", "series_ohms", "gamma"), {}, ("lux", "threshold")),
    "imu": (("address",), {"SDA": "bus", "SCL": "bus"}, ("temp",)),
    "contact": (("travel_mm",), {"COM": "data", "NO": "data"}, ()),
    "lidar": (("reach_mm", "near_mm", "dark_reach_mm", "points_s", "turns_s", "noise_mm", "baud"), {"TX": "data"}, ("noise",)),
}

SPECS: dict[str, type[Model]] = {"servo": ServoSpec, "motor": MotorSpec, "battery": BatterySpec, "driver": DriverSpec, "sensor": SensorSpec}
NEEDS: dict[str, dict[str, str]] = {
    "servo": {"GND": "ground", "VCC": "power", "SIG": "signal"},
    "motor": {"M1": "motor", "M2": "motor"},
    "battery": {"POS": "source", "NEG": "ground"},
    "driver": {"GND": "ground"},
    "sensor": {},
}
ADJUSTS = {"servo": ("pulse_min", "pulse_max"), "battery": ("cell", "charge", "reversed"), "driver": ("regulator",)}


class TypeSpec(Model):
    """La ficha de un tipo. `kind` elige su lógica entre las que ya hay."""

    name: str = Field(min_length=1, max_length=80)
    kind: Literal["servo", "motor", "battery", "driver", "sensor"]
    about: str = Field(min_length=10, max_length=600, description="Qué es, dónde está el origen y hacia dónde miran los ejes")
    size: tuple[Good, Good, Good]
    mass_g: Good
    rest: Real = 0
    exit: Place = (-1, 0, 0)
    props: dict[str, Prop] = {}
    joined: list[list[str]] = []
    pins: dict[str, Pin] = Field(min_length=2, max_length=80)
    servo: ServoSpec | None = None
    motor: MotorSpec | None = None
    battery: BatterySpec | None = None
    driver: DriverSpec | None = None
    sensor: SensorSpec | None = None
    figures: list[Figure] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def _whole(self) -> TypeSpec:
        if bad := [p for p in self.pins if not re.match(PIN, p)]:
            raise ValueError(f"«{bad[0]}» no vale como nombre de pin")
        extra = [k for k in SPECS if k != self.kind and getattr(self, k) is not None]
        if getattr(self, self.kind) is None or extra:
            raise ValueError(f"un {self.kind} lleva sus cifras en `{self.kind}`" + (f" y no en `{extra[0]}`" if extra else ""))
        need = dict(NEEDS[self.kind])
        if self.driver:
            d = self.driver
            need |= {d.supply: "power", d.logic: "power"}
            for enable, *sides in d.bridges:
                need[enable] = "signal"
                for entry, out in sides:
                    need |= {entry: "signal", out: "output"}
        adjusts = ADJUSTS.get(self.kind, ())
        if self.sensor:
            s = self.sensor
            need |= DEVICES[s.device][1] | {pin: "data" for pin in (s.analog, s.digital) if pin}
            if s.device != "contact":
                need |= {"VCC": "power", "GND": "ground"}
            adjusts = DEVICES[s.device][2]
        for pin, role in need.items():
            if pin not in self.pins or self.pins[pin].role != role:
                raise ValueError(f"un {self.kind} necesita el pin {pin} con role «{role}»")
        if missing := [k for k in adjusts if k not in self.props]:
            raise ValueError(f"un {self.kind} necesita el ajuste «{missing[0]}» en `props`")
        if self.battery:
            if set(self.props["cell"].options or []) != set(self.battery.cells):
                raise ValueError("las `options` de cell son las clases de `cells`")
            how = self.props.get("config")
            if len(self.battery.configs) > 1 and (how is None or set(how.options or []) != set(self.battery.configs)):
                raise ValueError("con varias `configs` hace falta el ajuste config, con las mismas `options`")
        if bad_group := next((x for g in self.joined for x in g if x not in self.pins), None):
            raise ValueError(f"`joined` nombra el pin {bad_group}, que no existe")
        far = 4 * max(self.size)
        if lost := next((k for k, p in self.pins.items() if any(abs(v) > far for v in p.at)), None):
            raise ValueError(f"el pin {lost} queda muy lejos del componente: `at` va en mm, en sus ejes")
        return self


def checked(name: str, raw: dict[str, Any]) -> dict[str, Any]:
    """La ficha revisada, o un error que dice qué campo está mal."""
    try:
        return TypeSpec.model_validate(raw).model_dump(mode="json", exclude_none=True)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(x) for x in first["loc"])
        raise A3DError("component_spec", f"La ficha de «{name}» no vale{f': {where}' if where else ''}. {first['msg'].removeprefix('Value error, ')}.", status=422,
                       hint="Copia la ficha de un tipo parecido con electronics.catalog y cambia sus cifras.",
                       details=[{"field": ".".join(str(x) for x in e["loc"]), "problem": e["msg"].removeprefix("Value error, ")} for e in exc.errors()[:12]]) from exc
