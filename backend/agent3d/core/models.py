"""Contrato de datos de Agent3D. ES LA FUENTE DE VERDAD.

De aquí salen los JSON Schema de contracts/, los tipos TypeScript y las herramientas de la IA.
Unidades fijas: mm, grados, kg, kg/m³, N, N·m, MPa, s. Z apunta hacia arriba.
Cuaterniones en orden [x, y, z, w]. Las poses de las piezas son absolutas (mundo).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

# Número del formato .a3d. Se sube cada vez que cambia lo que se guarda, aunque solo sea un campo nuevo: un Agent3D anterior no lo entendería,
# y con el número puede decir que hay que actualizar. `agent3d contracts` se niega a seguir si falta subirlo (docs/architecture.md, «El formato»).
SCHEMA_VERSION = 2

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
    source: Literal["brep", "mesh"] = Field("brep", description="mesh = viene de STL o 3MF: sin superficies exactas; sus caras son zonas detectadas")
    closed: bool = Field(True, description="Falso si la superficie tiene huecos o está dañada: volumen y masa no son fiables")
    issues: list[str] = Field([], description="Problemas encontrados al importar, para mostrarlos")


class Group(Model):
    id: str
    name: str
    parent: str | None = None


class Purchase(Model):
    """Cómo conseguir una pieza comercial. Son datos escritos por alguien, no una oferta comprobada."""

    spec: str = Field("", max_length=300, description="Especificación que basta para comprarla, por ejemplo «Tornillo ISO 4762 M6×40, 8.8»")
    supplier: str = Field("", max_length=120)
    reference: str = Field("", max_length=120)
    url: str | None = Field(None, max_length=500)

    @field_validator("url")
    @classmethod
    def _web(cls, u: str | None) -> str | None:
        if u and not u.startswith(("https://", "http://")):
            raise ValueError("solo se admiten enlaces http o https")
        return u or None


Finish = Literal["matte", "satin", "gloss", "mirror", "rubber", "translucent"]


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
    finish: Finish | None = Field(None, description="Acabado: mate, satinado, brillante, espejo, goma o translúcido. Solo cambia el aspecto; null = el del material")
    visible: bool = True
    locked: bool = False
    supply: Literal["buy", "print", "cut", "make"] | None = Field(None, description="Comprar, imprimir, cortar u otro proceso; null = sin decidir")
    purchase: Purchase | None = None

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


# Un muelle en la junta: empuja hacia `rest` con tanta más fuerza cuanto más lejos está. Va aquí y no dentro: dentro, la IA lo recibiría dos veces.
class Spring(Model):
    stiffness: float = Field(gt=0, description="N·m por grado en giros, N/mm en avances")
    rest: float = Field(0.0, description="Posición de la junta donde no empuja, grados o mm. Si queda fuera de los topes, el muelle va precargado: a 5 mm del tope con 2 N/mm, ya empuja con 10 N")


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
    spring: Spring | None = Field(None, description="Muelle que la devuelve a su sitio. En cylindrical, pin_slot y planar, del primer grado de libertad")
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


class Teeth(Model):
    """Una pareja que engrana, para calcular lo que aguantan sus dientes."""

    module: float = Field(gt=0, description="mm")
    first: int = Field(ge=0, description="Dientes de la rueda de `first`")
    second: int = Field(ge=0, description="Dientes de la otra; 0 = cremallera")
    width: float = Field(gt=0, description="mm de diente que engranan")
    helix: float = Field(0.0, description="grados")
    ring: bool = Field(False, description="Una de las dos es corona interior")
    play: float = Field(0.0, ge=0, description="mm de juego en la línea de paso, por la holgura de los dientes y la distancia entre ejes")


class Coupling(Model):
    """Dos juntas que se mueven juntas: ruedas dentadas, piñón y cremallera, tornillo, correa.
    Con el grado principal de cada una, desde la posición de montaje: segunda = ratio · primera."""

    id: str
    name: str = ""
    kind: Literal["gear", "rack", "screw", "belt", "ratio"] = "ratio"
    first: str = Field(description="Junta")
    second: str = Field(description="Junta que la sigue. Mover cualquiera de las dos mueve la otra")
    ratio: float = Field(description="Cuánto avanza la segunda por cada grado o mm de la primera; negativo = al revés")
    radius: float | None = Field(None, gt=0, description="mm: radio primitivo de la polea de `first`, en una correa")
    pressure: float | None = Field(None, gt=0, lt=45, description="grados: ángulo de presión de los dientes; null = 20")
    backlash: float | None = Field(None, gt=0, description="Juego total entre dientes, en lo que mide la segunda: grados o mm. null = ninguno")
    loss: float | None = Field(None, gt=0, lt=0.9, description="Parte del esfuerzo que se pierde por rozamiento, de 0 a 1. null = ninguna")
    teeth: Teeth | None = Field(None, description="Medidas de sus dientes, si se saben")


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
    cables: list[str] = Field([], description="Cables o mangueras que se tienden en este paso")


class Anchor(Model):
    part: str | None = None
    face: str | None = None
    point: Vec3 | None = Field(None, description="Local a la pieza si hay `part`; si no, mundo")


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


class SavedView(Model):
    """Desde dónde se miraba. Permite volver a la misma vista y que la IA entienda un dibujo."""

    camera: Camera = Field(default_factory=Camera)
    aspect: float = Field(1.6, gt=0.1, lt=10, description="Ancho entre alto del visor al guardar")
    section: SectionPlane = Field(default_factory=SectionPlane)
    explode: float = Field(0.0, ge=0, le=1)
    hidden: list[str] = Field([], description="Piezas ocultas en ese momento")
    capture: str | None = Field(None, description="Imagen guardada, clave dentro de resultados/")


class Stroke(Model):
    """Trazo a mano sobre una vista guardada."""

    points: list[tuple[float, float]] = Field(min_length=1, max_length=2000, description="Fracción del ancho y alto de la vista, [0,0] arriba a la izquierda")
    color: str = Field("#2f78d4", pattern=r"^#[0-9a-fA-F]{6}$")
    width: float = Field(3.0, gt=0, le=40, description="px sobre una vista de 1000 px de ancho")


class EntityRef(Model):
    """Algo que se puede medir o señalar: una cara, una arista o un punto de una pieza."""

    part: str
    face: str | None = None
    edge: str | None = None
    point: Vec3 | None = Field(None, description="mm, local a la pieza")
    use: Literal["surface", "axis", "center"] = Field("surface", description="Qué tomar de la entidad")


class CablePoint(Model):
    anchor: Anchor
    clamp: bool = Field(False, description="Hay una sujeción en este punto")
    name: str = ""


class Cable(Model):
    """Recorrido físico de un cable o manguera. No describe conexiones ni circuitos."""

    id: str
    name: str
    kind: Literal["cable", "hose", "tube"] = "cable"
    diameter: float = Field(gt=0, le=500, description="Diámetro exterior, mm")
    min_bend_radius: float = Field(gt=0, description="Radio mínimo de curvatura al eje, mm")
    points: list[CablePoint] = Field(min_length=2, max_length=200, description="Del origen al destino")
    slack: float = Field(0.0, ge=0, le=1, description="Holgura añadida a la longitud, 0.05 = 5 %")
    color: str = Field("#2b2f33", pattern=r"^#[0-9a-fA-F]{6}$")
    spec: str = Field("", max_length=300, description="Tipo o referencia, para la lista de materiales")


class Annotation(Model):
    id: str
    text: str
    anchor: Anchor = Field(default_factory=Anchor)
    author: Literal["human", "agent"] = "human"
    resolved: bool = False
    created: str
    view: SavedView | None = None
    strokes: list[Stroke] = Field([], max_length=200, description="Dibujo sobre `view`")
    request: bool = Field(False, description="La persona pide un cambio a la IA; pendiente mientras no esté resuelta")
    reply: str = Field("", max_length=2000, description="Lo que contestó quien lo atendió")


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
    couplings: dict[str, Coupling] = {}
    steps: list[Step] = []
    annotations: dict[str, Annotation] = {}
    cables: dict[str, Cable] = {}
    ext: dict[str, dict[str, Any]] = Field(
        {}, description="Datos persistentes de cada plugin, bajo su propio id"
    )

    def drop_loose_couplings(self) -> None:
        """Quita los acoples de juntas que ya no están o que han dejado de moverse. Se llama al borrar o cambiar juntas."""
        moving = {k for k, j in self.joints.items() if j.type not in ("fixed", "ball")}
        self.couplings = {k: c for k, c in self.couplings.items() if c.first in moving and c.second in moving}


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


class Session(Model):
    selection: Selection = Field(default_factory=Selection)
    camera: Camera = Field(default_factory=Camera)
    mode: Annotated[str, BeforeValidator(lambda v: "produce" if v == "print" else v)] = Field("assemble", description="Banco de trabajo activo")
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
    spring: Spring | None = None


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
    up: Literal["x", "y", "z"] = Field("z", description="Eje que apunta hacia arriba en el STEP. SolidWorks suele usar y. Las juntas y pasos van en los ejes del STEP")
    materials: list[Material] = []
    parts: list[InputPart] = []
    joints: list[InputJoint] = []
    steps: list[InputStep] = []


# --- Mensajes -------------------------------------------------------------------------------

Actor = Literal["human", "agent", "system"]


class DownloadItem(Model):
    name: str
    size: int | None = Field(None, description="Bytes. null = no se sabe")
    done: int = 0
    state: Literal["waiting", "downloading", "installing", "done", "failed"] = "waiting"


class Download(Model):
    items: list[DownloadItem]
    speed: float | None = Field(None, description="Bytes por segundo del paquete en curso")
    params: dict[str, Any] = Field({}, description="Con qué repetir el trabajo si falla")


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
    by: str | None = Field(None, description="Nombre de la IA que lo lanzó, si trabaja en equipo")
    created: float
    finished: float | None = None
    result: Any = None
    error: dict[str, Any] | None = None
    download: Download | None = Field(None, description="Solo si el trabajo descarga algo")


class Event(Model):
    seq: int
    type: str
    time: float
    actor: Actor = "system"
    by: str | None = Field(None, description="Nombre de la IA, si trabaja en equipo")
    data: dict[str, Any] = {}


class CommandRequest(Model):
    params: dict[str, Any] = {}
    actor: Actor = "human"
    by: str | None = Field(None, description="Nombre de la IA que llama, si entró con team.join")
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
