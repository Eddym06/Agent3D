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
        elif isinstance(self.default, str) and self.min is None and self.max is None:
            return self  # Texto libre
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


class EncoderSpec(Model):
    """Encoder en cuadratura en el eje del motor: dos salidas, A y B, desfasadas un cuarto de ciclo."""

    ppr: Good = Field(description="Pulsos de cada canal por vuelta del motor, antes de la reductora")
    gear: Good = Field(1, description="Vueltas del motor por cada vuelta del eje de salida")
    idle_mA: Good


class MotorSpec(Model):
    volts: Good = Field(description="Tensión a la que valen las demás cifras")
    rpm: Good
    idle_mA: Good
    stall_mA: Good
    min_V: Zero = 0
    max_V: Good
    inertia_gcm2: Good = 1
    stall_mNm: Good | None = Field(None, description="Par bloqueado de la hoja. Con reductora es bastante menos de lo que sale de la corriente: los engranajes se comen el resto")
    encoder: EncoderSpec | None = None
    one_way: bool = Field(False, description="Lleva electrónica o sentido fijo: con los cables cruzados no funciona")

    @model_validator(mode="after")
    def _order(self) -> MotorSpec:
        if self.stall_mA <= 2 * self.idle_mA:
            raise ValueError("`stall_mA` tiene que ser bastante mayor que `idle_mA`: si no, el motor no tendría par")
        return self


class StepperSpec(Model):
    steps: Good = Field(description="Pasos enteros por vuelta del eje de salida")
    ohms: Good = Field(description="Resistencia de una bobina")
    torque_Nm: Good = Field(description="Par de retención en el eje de salida")
    max_hz: Good = Field(description="Pasos enteros por segundo que puede seguir")
    phases: Literal["unipolar", "bipolar"]
    order: list[str] | None = Field(None, min_length=4, max_length=4, description="unipolar: sus bobinas en el orden en que hacen girar en antihorario")
    common: list[str] | None = Field(None, description="unipolar: el hilo común")


class StepDriverSpec(Model):
    mode: Literal["array", "step"]
    supply: str
    min_V: Good
    idle_mA: Good
    outputs: dict[str, str] | None = Field(None, description="array: salida → entrada que la manda")
    ms: list[str] = Field(["MS1", "MS2", "MS3"], min_length=3, max_length=3, description="step: los tres pines que eligen el micropaso")
    divisors: dict[str, int] = Field({"000": 1, "100": 2, "010": 4, "110": 8, "111": 16}, description="step: niveles de `ms` → micropasos por paso")
    coils: dict[str, tuple[int, int]] = Field({"1A": (0, 1), "1B": (0, -1), "2A": (1, 1), "2B": (1, -1)}, description="step: salida → [bobina 0 o 1, polaridad]")
    sleep_floats: int = Field(1, ge=0, le=1, description="step: qué lee SLP suelto")


class BrushlessSpec(Model):
    volts: Good = Field(description="Tensión de referencia")
    kv: Good = Field(description="Vueltas por minuto por voltio, sin carga")
    ohms: Good
    idle_mA: Good
    inertia_gcm2: Good


class SolenoidSpec(Model):
    volts: Good = Field(description="Tensión nominal")
    ohms: Good
    pull_V: Good = Field(description="Tensión desde la que tira del émbolo")
    stroke_mm: Good
    force_N: Good


class EscSpec(Model):
    min_V: Good
    max_A: Good
    idle_mA: Good


class RelaySpec(Model):
    min_V: Good
    coil_mA: Good
    idle_mA: Good
    active_low: bool = True


class BuzzerSpec(Model):
    min_V: Good


class RegulatorSpec(Model):
    min_V: Good
    dropout_V: Good
    efficiency: Good
    idle_mA: Good


class ChargerSpec(Model):
    min_V: Good
    full_V: Good
    charge_A: Good
    idle_mA: Good


class KeypadSpec(Model):
    keys: list[str] = Field(min_length=16, max_length=16, description="Por filas, de R1 a R4")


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
    standby: str | None = Field(None, description="Como el TB6612: en bajo o suelto, las salidas quedan sueltas; las dos entradas iguales o el PWM en bajo frenan o sueltan")


class Eye(Model):
    """Por dónde mira, en los ejes del componente."""

    at: Place = (0, 0, 0)
    way: Place = Field((0, 0, 1), description="Hacia dónde mira. En un LiDAR, su cero")


Curve = Annotated[list[tuple[Zero, Zero]], Field(min_length=2, max_length=40)]


class Out(Model):
    """Una salida de un módulo sencillo y el ajuste del que depende."""

    pin: str
    prop: str
    volts: tuple[Zero, Zero] | None = Field(None, description="Analógica: tensión con el ajuste en su mínimo y en su máximo")
    of_supply: bool = Field(False, description="`volts` va en partes de la alimentación, de 0 a 1")
    above: str | None = Field(None, description="Digital: el ajuste que marca el umbral. Vacío = la mitad del recorrido")
    level: Literal[0, 1] = Field(1, description="Digital: lo que sale al pasar del umbral")
    switch: bool = Field(False, description="Un pulsador a masa sin resistencia: suelto no manda nadie")


class SensorSpec(Model):
    """`device` elige qué siente y cómo contesta; las cifras que usa cada uno están en `DEVICES`."""

    device: Literal["ultrasonic", "distance_analog", "distance_switch", "reflect", "motion_ir", "climate", "light", "imu", "contact", "lidar", "knob", "module", "bmp280", "sht31", "tcs34725", "ds3231", "vl53l0x", "ina219", "ds18b20", "hx711", "ssd1306", "tm1637", "ws2812", "loadcell", "gps", "bluetooth", "rc522", "ir_remote", "pca9685", "pn532", "nrf24"]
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
    outs: list[Out] | None = Field(None, min_length=1, max_length=8, description="module: sus salidas")
    whole: bool = Field(False, description="climate: cifras enteras, como el DHT11")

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
    "bmp280": (("address",), {"SDA": "bus", "SCL": "bus"}, ("temp", "hpa")),
    "sht31": (("address",), {"SDA": "bus", "SCL": "bus"}, ("temp", "humidity")),
    "tcs34725": (("address",), {"SDA": "bus", "SCL": "bus"}, ("light", "red", "green", "blue")),
    "ds3231": (("address",), {"SDA": "bus", "SCL": "bus"}, ("temp",)),
    "vl53l0x": (("address",), {"SDA": "bus", "SCL": "bus"}, ()),
    "ina219": (("address",), {"SDA": "bus", "SCL": "bus"}, ()),
    "ds18b20": ((), {"DQ": "data"}, ("temp",)),
    "hx711": ((), {"DT": "data", "SCK": "signal"}, ()),
    "ssd1306": (("address",), {"SDA": "bus", "SCL": "bus"}, ()),
    "tm1637": ((), {"CLK": "data", "DIO": "data"}, ()),
    "ws2812": ((), {"DIN": "signal"}, ()),
    "loadcell": ((), {}, ("mass",)),
    "gps": (("baud",), {"TX": "data"}, ("lat", "lon", "alt", "sats")),
    "bluetooth": (("baud",), {"TXD": "data", "RXD": "signal"}, ("send",)),
    "rc522": ((), {"SDA": "data", "SCK": "signal", "MOSI": "signal", "MISO": "data"}, ("card", "uid")),
    "contact": (("travel_mm",), {"COM": "data", "NO": "data"}, ()),
    "knob": ((), {"CLK": "data", "DT": "data", "SW": "data"}, ("position", "pressed")),
    "module": (("outs",), {}, ()),
    "ir_remote": ((), {"S": "data"}, ("key", "address")),
    "pca9685": (("address",), {"SDA": "bus", "SCL": "bus"}, ()),
    "pn532": (("address",), {"SDA": "bus", "SCL": "bus"}, ("card", "uid")),
    "nrf24": ((), {"CSN": "data", "CE": "signal", "SCK": "signal", "MOSI": "signal", "MISO": "data"}, ("send", "peer")),
    "lidar": (("reach_mm", "near_mm", "dark_reach_mm", "points_s", "turns_s", "noise_mm", "baud"), {"TX": "data"}, ("noise",)),
}

SPECS: dict[str, type[Model]] = {"servo": ServoSpec, "motor": MotorSpec, "battery": BatterySpec, "driver": DriverSpec, "sensor": SensorSpec, "stepper": StepperSpec, "stepdriver": StepDriverSpec, "brushless": BrushlessSpec, "solenoid": SolenoidSpec, "esc": EscSpec, "relay": RelaySpec, "buzzer": BuzzerSpec, "regulator": RegulatorSpec, "charger": ChargerSpec, "keypad": KeypadSpec}
NEEDS: dict[str, dict[str, str]] = {
    "servo": {"GND": "ground", "VCC": "power", "SIG": "signal"},
    "motor": {"M1": "motor", "M2": "motor"},
    "battery": {"POS": "source", "NEG": "ground"},
    "driver": {"GND": "ground"},
    "sensor": {},
    "stepper": {},
    "stepdriver": {"GND": "ground"},
    "brushless": {"U": "motor", "V": "motor", "W": "motor"},
    "solenoid": {"M1": "motor", "M2": "motor"},
    "relay": {"VCC": "power", "GND": "ground", "IN": "signal", "COM": "none", "NO": "none", "NC": "none"},
    "buzzer": {"S": "signal", "GND": "ground"},
    "regulator": {"IN+": "power", "IN-": "ground", "OUT+": "source", "OUT-": "ground"},
    "charger": {"IN+": "power", "IN-": "ground", "B+": "output", "B-": "ground", "OUT+": "output", "OUT-": "ground"},
    "keypad": {f"{x}{n}": "none" for x in "RC" for n in range(1, 5)},
    "esc": {"VBAT": "power", "GBAT": "ground", "GND": "ground", "5V": "source", "SIG": "signal", "U": "output", "V": "output", "W": "output"},
}
ADJUSTS = {"servo": ("pulse_min", "pulse_max"), "regulator": ("volts",), "keypad": ("key",), "battery": ("cell", "charge", "reversed"), "driver": ("regulator",)}


class TypeSpec(Model):
    """La ficha de un tipo. `kind` elige su lógica entre las que ya hay."""

    name: str = Field(min_length=1, max_length=80)
    kind: Literal["servo", "motor", "battery", "driver", "sensor", "stepper", "stepdriver", "brushless", "solenoid", "esc", "relay", "buzzer", "regulator", "charger", "keypad"]
    about: str = Field(min_length=10, max_length=600, description="Qué es, dónde está el origen y hacia dónde miran los ejes")
    size: tuple[Good, Good, Good]
    mass_g: Good
    solid: bool = True  # Ya viene armado: nada puede atravesarlo ni meterse dentro (solidity.py lo impone)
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
    stepper: StepperSpec | None = None
    stepdriver: StepDriverSpec | None = None
    brushless: BrushlessSpec | None = None
    solenoid: SolenoidSpec | None = None
    esc: EscSpec | None = None
    relay: RelaySpec | None = None
    buzzer: BuzzerSpec | None = None
    regulator: RegulatorSpec | None = None
    charger: ChargerSpec | None = None
    keypad: KeypadSpec | None = None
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
            need |= {d.supply: "power", d.logic: "power"} | ({d.standby: "signal"} if d.standby else {})
            for enable, *sides in d.bridges:
                need[enable] = "signal"
                for entry, out in sides:
                    need |= {entry: "signal", out: "output"}
        adjusts = ADJUSTS.get(self.kind, ())
        if self.stepper:
            names = ("A+", "A-", "B+", "B-") if self.stepper.phases == "bipolar" else (*(self.stepper.order or ()), *(self.stepper.common or ()))
            need |= {x: "motor" for x in names}
        if self.stepdriver:
            d = self.stepdriver
            need |= {d.supply: "power"} | {x: "signal" for x in (d.outputs or {}).values()} | {x: "output" for x in (d.outputs or {})}
            if d.mode == "step":
                need |= {x: "signal" for x in ("STEP", "DIR", "EN", "RST", "SLP", *d.ms)} | {x: "output" for x in d.coils}
        if self.motor and self.motor.encoder:
            need |= {"A": "data", "B": "data", "VCC": "power", "GND": "ground"}
        if self.sensor:
            s = self.sensor
            need |= DEVICES[s.device][1] | {pin: "data" for pin in (s.analog, s.digital) if pin}
            if s.device not in ("contact", "loadcell"):
                fed = next((x for x in ("VCC", "VIN", "5V", "3V3") if x in self.pins), "VCC")  # Las placas con regulador lo llaman VIN
                need |= {fed: "power", "GND": "ground"}
            adjusts = DEVICES[s.device][2]
            if s.device == "module":
                need |= {o.pin: "data" for o in s.outs}
                adjusts = tuple(x for o in s.outs for x in (o.prop, o.above) if x)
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
