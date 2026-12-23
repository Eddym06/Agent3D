"""Contrato de datos de Agent3D. ES LA FUENTE DE VERDAD.

De aquí salen los JSON Schema de contracts/, los tipos TypeScript y las herramientas de la IA.
Unidades fijas: mm, grados, kg, kg/m³, N, N·m, MPa, s. Z apunta hacia arriba.
Cuaterniones en orden [x, y, z, w]. Las poses de las piezas son absolutas (mundo).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = 1

Vec3 = tuple[float, float, float]
Quat = tuple[float, float, float, float]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, allow_inf_nan=False,
                              json_schema_serialization_defaults_required=True)


class Units(Model):
    length: Literal["mm"] = "mm"
    angle: Literal["deg"] = "deg"
    mass: Literal["kg"] = "kg"
    density: Literal["kg/m^3"] = "kg/m^3"
    force: Literal["N"] = "N"
    torque: Literal["N*m"] = "N*m"
    stress: Literal["MPa"] = "MPa"
    time: Literal["s"] = "s"


class Pose(Model):
    position: Vec3 = (0.0, 0.0, 0.0)
    quat: Quat = Field((0.0, 0.0, 0.0, 1.0), description="Cuaternión unitario [x, y, z, w]")

    @field_validator("quat")
    @classmethod
    def _unit(cls, q: Quat) -> Quat:
        n = sum(c * c for c in q) ** 0.5
        if n < 1e-9:
            raise ValueError("el cuaternión no puede ser cero")
        return tuple(c / n for c in q)  # type: ignore[return-value]


class Material(Model):
    id: str
    name: str
    density: float = Field(gt=0, description="kg/m³")
    color: str = "#9aa3ab"
    roughness: float = Field(0.5, ge=0, le=1)
    metalness: float = Field(0.0, ge=0, le=1)
    friction: float = Field(0.5, ge=0, description="Coeficiente de fricción de Coulomb aproximado")
    young: float | None = Field(None, gt=0, description="Módulo de Young, MPa")
    poisson: float | None = Field(None, gt=-1, lt=0.5)
    yield_strength: float | None = Field(None, gt=0, description="Límite elástico, MPa")
    ultimate_strength: float | None = Field(None, gt=0, description="Resistencia última, MPa")
    source: str | None = Field(None, description="Origen de los valores")


FaceKind = Literal["plane", "cylinder", "cone", "sphere", "torus", "bspline", "other"]


class Face(Model):
    id: str
    kind: FaceKind
    area: float = Field(description="mm²")
    center: Vec3 = Field(description="Punto representativo, en coordenadas locales de la pieza (mm)")
    normal: Vec3 | None = Field(None, description="Normal exterior en `center`, coordenadas locales")
    axis: Vec3 | None = Field(None, description="Eje de cilindros, conos y toros")
    axis_origin: Vec3 | None = None
    radius: float | None = None


class Geometry(Model):
    """Forma inmutable compartida por una o más piezas. La B-Rep vive en geometria.step."""

    id: str
    name: str = ""
    bbox_min: Vec3
    bbox_max: Vec3
    volume: float = Field(description="mm³; 0 si no es un sólido cerrado")
    area: float
    center_of_mass: Vec3
    solids: int
    triangles: int = 0
    faces: list[Face] = []


class Group(Model):
    id: str
    name: str
    parent: str | None = None


class Part(Model):
    id: str
    name: str
    geometry: str
    parent: str | None = Field(None, description="Grupo que la contiene")
    pose: Pose = Field(default_factory=Pose, description="Pose actual, absoluta")
    home: Pose = Field(default_factory=Pose, description="Pose ensamblada de referencia")
    material: str | None = None
    density: float | None = Field(None, gt=0, description="Sustituye a la del material")
    color: str | None = Field(None, description="Sustituye al color del material, #rrggbb")
    visible: bool = True
    locked: bool = False

    @field_validator("color")
    @classmethod
    def _hex(cls, c: str | None) -> str | None:
        if c is not None and (len(c) != 7 or c[0] != "#" or any(x not in "0123456789abcdefABCDEF" for x in c[1:])):
            raise ValueError("usa el formato #rrggbb")
        return c.lower() if c else c


JointType = Literal["fixed", "revolute", "slider", "cylindrical", "ball", "planar", "pin_slot"]


class Limits(Model):
    lower: float
    upper: float

    @model_validator(mode="after")
    def _order(self) -> Limits:
        if self.lower > self.upper:
            raise ValueError("el límite inferior es mayor que el superior")
        return self


class Motor(Model):
    kind: Literal["position", "velocity", "torque"] = "position"
    target: float = Field(0.0, description="grados o mm; grados/s o mm/s; N·m o N, según `kind`")
    max_force: float | None = Field(None, gt=0, description="N·m en giros, N en deslizamientos")
    stiffness: float | None = Field(None, ge=0, description="Ganancia proporcional")
    damping: float | None = Field(None, ge=0, description="Ganancia derivativa")
    enabled: bool = True


class Joint(Model):
    id: str
    name: str
    type: JointType
    parent: str | None = Field(None, description="Pieza base; null = suelo")
    child: str
    origin: Vec3 = Field(description="Punto de la junta en el mundo con las piezas en `home` (mm)")
    axis: Vec3 = Field((0.0, 0.0, 1.0), description="Eje de giro o avance, en el mundo con piezas en `home`")
    axis2: Vec3 | None = Field(None, description="Dirección de la ranura en pin_slot")
    limits: Limits | None = Field(None, description="grados en giros, mm en deslizamientos")
    limits2: Limits | None = Field(None, description="Segundo grado de libertad: mm en cylindrical y pin_slot")
    damping: float = Field(0.0, ge=0, description="N·m·s/rad en giros, N·s/m en deslizamientos")
    friction: float = Field(0.0, ge=0, description="N·m en giros, N en deslizamientos")
    motor: Motor | None = None
    value: float = Field(0.0, description="Posición actual (grados o mm)")

    @field_validator("axis", "axis2")
    @classmethod
    def _axis(cls, a: Vec3 | None) -> Vec3 | None:
        if a is None:
            return a
        n = sum(c * c for c in a) ** 0.5
        if n < 1e-9:
            raise ValueError("el eje no puede ser cero")
        return tuple(c / n for c in a)  # type: ignore[return-value]


Gesture = Literal["none", "pinch", "grip", "twist", "uncap", "press"]


class Step(Model):
    id: str
    title: str
    description: str = ""
    parts: list[str] = Field(description="Piezas que se colocan en este paso")
    action: Literal["place", "insert", "screw", "snap", "press", "glue", "other"] = "place"
    path: list[Pose] = Field(
        [],
        description="Desplazamiento de entrada relativo a `home`, del punto de partida al final. "
        "El último punto se asume identidad aunque no aparezca.",
    )
    turns: float = Field(0.0, description="Vueltas alrededor de `axis` durante la inserción")
    axis: Vec3 | None = None
    tool: str | None = None
    gesture: Gesture = "none"
    duration: float = Field(1.2, gt=0, le=60, description="s")
    warnings: list[str] = []


class Anchor(Model):
    part: str | None = None
    face: str | None = None
    point: Vec3 | None = Field(None, description="Local a la pieza si hay `part`; si no, mundo")


class Annotation(Model):
    id: str
    text: str
    anchor: Anchor = Field(default_factory=Anchor)
    author: Literal["human", "agent"] = "human"
    resolved: bool = False
    created: str


class Document(Model):
    """Lo que se guarda y se puede deshacer."""

    id: str
    name: str
    units: Units = Field(default_factory=Units)
    geometries: dict[str, Geometry] = {}
    groups: dict[str, Group] = {}
    parts: dict[str, Part] = {}
    materials: dict[str, Material] = {}
    joints: dict[str, Joint] = {}
    steps: list[Step] = []
    annotations: dict[str, Annotation] = {}
    ext: dict[str, dict[str, Any]] = Field(
        {}, description="Datos persistentes de cada plugin, bajo su propio id"
    )


class Manifest(Model):
    """manifest.json dentro de un .a3d"""

    format: Literal["agent3d"] = "agent3d"
    version: int = SCHEMA_VERSION
    generator: str = ""
    saved: str = ""
    document: Document
    view: dict[str, Any] = Field({}, description="Última sesión de vista; opcional")


# --- Sesión: estado de vista compartido entre humano e IA. No se deshace. -------------------


class FaceRef(Model):
    part: str
    face: str


class Selection(Model):
    parts: list[str] = []
    faces: list[FaceRef] = []


class Camera(Model):
    position: Vec3 = (260.0, -320.0, 220.0)
    target: Vec3 = (0.0, 0.0, 0.0)
    up: Vec3 = (0.0, 0.0, 1.0)
    fov: float = Field(35.0, gt=1, lt=120)
    projection: Literal["perspective", "orthographic"] = "perspective"


class SectionPlane(Model):
    enabled: bool = False
    normal: Vec3 = (1.0, 0.0, 0.0)
    offset: float = Field(0.0, description="Distancia del plano al origen a lo largo de la normal, mm")
    cap: bool = True


class Session(Model):
    selection: Selection = Field(default_factory=Selection)
    camera: Camera = Field(default_factory=Camera)
    mode: str = Field("assemble", description="Banco de trabajo activo")
    environment: str = "studio"
    finish: Literal["solid", "color"] = "color"
    edges: bool = True
    shadows: bool = True
    grid: bool = True
    explode: float = Field(0.0, ge=0, le=1)
    section: SectionPlane = Field(default_factory=SectionPlane)
    ext: dict[str, dict[str, Any]] = {}


# --- Entrada desde la herramienta de CAD: STEP + este JSON ----------------------------------


class InputPart(Model):
    match: str = Field(description="Nombre de la pieza en el STEP, o ruta «Conjunto/Sub/Pieza»; admite * y ?")
    name: str | None = None
    material: str | None = Field(None, description="Id de material de catálogo o de `materials`")
    density: float | None = Field(None, gt=0)
    color: str | None = None


class InputJoint(Model):
    name: str
    type: JointType
    parent: str | None = Field(None, description="Nombre o ruta en el STEP; null = suelo")
    child: str
    origin: Vec3
    axis: Vec3 = (0.0, 0.0, 1.0)
    axis2: Vec3 | None = None
    limits: Limits | None = None
    limits2: Limits | None = None
    damping: float = 0.0
    friction: float = 0.0
    motor: Motor | None = None


class InputStep(Model):
    title: str
    description: str = ""
    parts: list[str]
    action: Literal["place", "insert", "screw", "snap", "press", "glue", "other"] = "place"
    path: list[Pose] = []
    turns: float = 0.0
    axis: Vec3 | None = None
    tool: str | None = None
    gesture: Gesture = "none"
    duration: float = 1.2


class InputManifest(Model):
    """JSON que acompaña al STEP que entrega la herramienta de CAD."""

    format: Literal["agent3d.input"] = "agent3d.input"
    version: Literal[1] = 1
    name: str | None = None
    units: Units = Field(default_factory=Units)
    materials: list[Material] = []
    parts: list[InputPart] = []
    joints: list[InputJoint] = []
    steps: list[InputStep] = []


# --- Mensajes -------------------------------------------------------------------------------

Actor = Literal["human", "agent", "system"]


class JobInfo(Model):
    id: str
    command: str
    title: str
    status: Literal["queued", "running", "done", "failed", "cancelled"]
    progress: float | None = Field(None, ge=0, le=1, description="null = indeterminado")
    message: str = ""
    draft: bool = Field(False, description="Resultado aproximado")
    cached: bool = False
    actor: Actor = "human"
    created: float
    finished: float | None = None
    result: Any = None
    error: dict[str, Any] | None = None


class Event(Model):
    seq: int
    type: str
    time: float
    actor: Actor = "system"
    data: dict[str, Any] = {}


class CommandRequest(Model):
    params: dict[str, Any] = {}
    actor: Actor = "human"
    client: str | None = Field(None, description="Id del cliente que originó el comando")
    confirmed: bool = Field(False, description="El usuario ya aprobó un comando que exige confirmación")


class HistoryInfo(Model):
    can_undo: bool = False
    can_redo: bool = False
    undo_label: str | None = None
    redo_label: str | None = None


class CommandResponse(Model):
    ok: bool
    command: str
    revision: int
    result: Any = None
    job: JobInfo | None = None
    error: dict[str, Any] | None = None


class AppState(Model):
    """Todo lo que un cliente necesita para dibujar la aplicación."""

    revision: int
    document: Document
    session: Session
    history: HistoryInfo
    path: str | None = None
    dirty: bool = False
    jobs: list[JobInfo] = []
