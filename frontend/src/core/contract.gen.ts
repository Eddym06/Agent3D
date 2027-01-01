/* Generado por `pnpm contract`. No lo edites: cambia backend/agent3d/core/models.py */

export interface Wire {
  Anchor?: Anchor;
  Annotation?: Annotation;
  AppState?: AppState;
  Cable?: Cable;
  CablePoint?: CablePoint;
  Camera?: Camera;
  CommandRequest?: CommandRequest;
  CommandResponse?: CommandResponse;
  Coupling?: Coupling;
  Document?: Document;
  Download?: Download;
  DownloadItem?: DownloadItem;
  EntityRef?: EntityRef;
  Event?: Event;
  Face?: Face;
  FaceRef?: FaceRef;
  Geometry?: Geometry;
  Group?: Group;
  HistoryInfo?: HistoryInfo;
  InputJoint?: InputJoint;
  InputManifest?: InputManifest;
  InputPart?: InputPart;
  InputStep?: InputStep;
  JobInfo?: JobInfo;
  Joint?: Joint;
  Limits?: Limits;
  Manifest?: Manifest;
  Material?: Material;
  Motor?: Motor;
  Part?: Part;
  Pose?: Pose2;
  Purchase?: Purchase;
  SavedView?: SavedView;
  SectionPlane?: SectionPlane;
  Selection?: Selection;
  Session?: Session;
  Spring?: Spring;
  Step?: Step;
  Stroke?: Stroke;
  Teeth?: Teeth;
  Units?: Units;
}
export interface Anchor {
  face: string | null;
  part: string | null;
  /**
   * Local a la pieza si hay `part`; si no, mundo
   */
  point: [number, number, number] | null;
}
export interface Annotation {
  anchor: Anchor;
  author: "human" | "agent";
  created: string;
  id: string;
  /**
   * Lo que contestó quien lo atendió
   */
  reply: string;
  /**
   * La persona pide un cambio a la IA; pendiente mientras no esté resuelta
   */
  request: boolean;
  resolved: boolean;
  /**
   * Dibujo sobre `view`
   *
   * @maxItems 200
   */
  strokes: Stroke[];
  text: string;
  view: SavedView | null;
}
/**
 * Trazo a mano sobre una vista guardada.
 */
export interface Stroke {
  color: string;
  /**
   * Fracción del ancho y alto de la vista, [0,0] arriba a la izquierda
   *
   * @minItems 1
   * @maxItems 2000
   */
  points: [[number, number], ...[number, number][]];
  /**
   * px sobre una vista de 1000 px de ancho
   */
  width: number;
}
/**
 * Desde dónde se miraba. Permite volver a la misma vista y que la IA entienda un dibujo.
 */
export interface SavedView {
  /**
   * Ancho entre alto del visor al guardar
   */
  aspect: number;
  camera: Camera;
  /**
   * Imagen guardada, clave dentro de resultados/
   */
  capture: string | null;
  explode: number;
  /**
   * Piezas ocultas en ese momento
   */
  hidden: string[];
  section: SectionPlane;
}
export interface Camera {
  fov: number;
  /**
   * @minItems 3
   * @maxItems 3
   */
  position: [number, number, number];
  projection: "perspective" | "orthographic";
  /**
   * @minItems 3
   * @maxItems 3
   */
  target: [number, number, number];
  /**
   * @minItems 3
   * @maxItems 3
   */
  up: [number, number, number];
}
export interface SectionPlane {
  cap: boolean;
  enabled: boolean;
  /**
   * @minItems 3
   * @maxItems 3
   */
  normal: [number, number, number];
  /**
   * Distancia del plano al origen a lo largo de la normal, mm
   */
  offset: number;
}
/**
 * Todo lo que un cliente necesita para dibujar la aplicación.
 */
export interface AppState {
  dirty: boolean;
  document: Document;
  history: HistoryInfo;
  jobs: JobInfo[];
  path: string | null;
  revision: number;
  session: Session;
}
/**
 * Lo que se guarda y se puede deshacer.
 */
export interface Document {
  annotations: {
    [k: string]: Annotation;
  };
  cables: {
    [k: string]: Cable;
  };
  couplings: {
    [k: string]: Coupling;
  };
  /**
   * Datos persistentes de cada plugin, bajo su propio id
   */
  ext: {
    [k: string]: {
      [k: string]: unknown;
    };
  };
  geometries: {
    [k: string]: Geometry;
  };
  groups: {
    [k: string]: Group;
  };
  id: string;
  joints: {
    [k: string]: Joint;
  };
  materials: {
    [k: string]: Material;
  };
  name: string;
  parts: {
    [k: string]: Part;
  };
  steps: Step[];
  units: Units;
}
/**
 * Recorrido físico de un cable o manguera. No describe conexiones ni circuitos.
 */
export interface Cable {
  color: string;
  /**
   * Diámetro exterior, mm
   */
  diameter: number;
  id: string;
  kind: "cable" | "hose" | "tube";
  /**
   * Radio mínimo de curvatura al eje, mm
   */
  min_bend_radius: number;
  name: string;
  /**
   * Del origen al destino
   *
   * @minItems 2
   * @maxItems 200
   */
  points: [CablePoint, CablePoint, ...CablePoint[]];
  /**
   * Holgura añadida a la longitud, 0.05 = 5 %
   */
  slack: number;
  /**
   * Tipo o referencia, para la lista de materiales
   */
  spec: string;
}
export interface CablePoint {
  anchor: Anchor;
  /**
   * Hay una sujeción en este punto
   */
  clamp: boolean;
  name: string;
}
/**
 * Dos juntas que se mueven juntas: ruedas dentadas, piñón y cremallera, tornillo, correa.
 * Con el grado principal de cada una, desde la posición de montaje: segunda = ratio · primera.
 */
export interface Coupling {
  /**
   * Juego total entre dientes, en lo que mide la segunda: grados o mm. null = ninguno
   */
  backlash: number | null;
  /**
   * Junta
   */
  first: string;
  id: string;
  kind: "gear" | "rack" | "screw" | "belt" | "ratio";
  /**
   * Parte del esfuerzo que se pierde por rozamiento, de 0 a 1. null = ninguna
   */
  loss: number | null;
  name: string;
  /**
   * grados: ángulo de presión de los dientes; null = 20
   */
  pressure: number | null;
  /**
   * mm: radio primitivo de la polea de `first`, en una correa
   */
  radius: number | null;
  /**
   * Cuánto avanza la segunda por cada grado o mm de la primera; negativo = al revés
   */
  ratio: number;
  /**
   * Junta que la sigue. Mover cualquiera de las dos mueve la otra
   */
  second: string;
  /**
   * Medidas de sus dientes, si se saben
   */
  teeth: Teeth | null;
}
/**
 * Una pareja que engrana, para calcular lo que aguantan sus dientes.
 */
export interface Teeth {
  /**
   * Dientes de la rueda de `first`
   */
  first: number;
  /**
   * grados
   */
  helix: number;
  /**
   * mm
   */
  module: number;
  /**
   * mm de juego en la línea de paso, por la holgura de los dientes y la distancia entre ejes
   */
  play: number;
  /**
   * Una de las dos es corona interior
   */
  ring: boolean;
  /**
   * Dientes de la otra; 0 = cremallera
   */
  second: number;
  /**
   * mm de diente que engranan
   */
  width: number;
}
/**
 * Forma inmutable compartida por una o más piezas. La B-Rep vive en geometria.step.
 */
export interface Geometry {
  area: number;
  /**
   * @minItems 3
   * @maxItems 3
   */
  bbox_max: [number, number, number];
  /**
   * @minItems 3
   * @maxItems 3
   */
  bbox_min: [number, number, number];
  /**
   * @minItems 3
   * @maxItems 3
   */
  center_of_mass: [number, number, number];
  /**
   * Falso si la superficie tiene huecos o está dañada: volumen y masa no son fiables
   */
  closed: boolean;
  faces: Face[];
  id: string;
  /**
   * Problemas encontrados al importar, para mostrarlos
   */
  issues: string[];
  name: string;
  solids: number;
  /**
   * mesh = viene de STL o 3MF: sin superficies exactas; sus caras son zonas detectadas
   */
  source: "brep" | "mesh";
  triangles: number;
  /**
   * mm³; 0 si no es un sólido cerrado
   */
  volume: number;
}
export interface Face {
  /**
   * mm²
   */
  area: number;
  /**
   * Eje de cilindros, conos y toros
   */
  axis: [number, number, number] | null;
  axis_origin: [number, number, number] | null;
  /**
   * Punto representativo, en coordenadas locales de la pieza (mm)
   *
   * @minItems 3
   * @maxItems 3
   */
  center: [number, number, number];
  id: string;
  kind: "plane" | "cylinder" | "cone" | "sphere" | "torus" | "bspline" | "other";
  /**
   * Normal exterior en `center`, coordenadas locales
   */
  normal: [number, number, number] | null;
  radius: number | null;
}
export interface Group {
  id: string;
  name: string;
  parent: string | null;
}
export interface Joint {
  /**
   * Eje de giro o avance, en el mundo con piezas en `home`
   *
   * @minItems 3
   * @maxItems 3
   */
  axis: [number, number, number];
  /**
   * Dirección de la ranura en pin_slot
   */
  axis2: [number, number, number] | null;
  child: string;
  /**
   * N·m·s/rad en giros, N·s/m en deslizamientos
   */
  damping: number;
  /**
   * N·m en giros, N en deslizamientos
   */
  friction: number;
  id: string;
  /**
   * grados en giros, mm en deslizamientos
   */
  limits: Limits | null;
  /**
   * Segundo grado de libertad: mm en cylindrical y pin_slot
   */
  limits2: Limits | null;
  motor: Motor | null;
  name: string;
  /**
   * Punto de la junta en el mundo con las piezas en `home` (mm)
   *
   * @minItems 3
   * @maxItems 3
   */
  origin: [number, number, number];
  /**
   * Pieza base; null = suelo
   */
  parent: string | null;
  /**
   * Muelle que la devuelve a su sitio. En cylindrical, pin_slot y planar, del primer grado de libertad
   */
  spring: Spring | null;
  type: "fixed" | "revolute" | "slider" | "cylindrical" | "ball" | "planar" | "pin_slot";
  /**
   * Posición actual (grados o mm)
   */
  value: number;
}
export interface Limits {
  lower: number;
  upper: number;
}
export interface Motor {
  /**
   * Ganancia derivativa
   */
  damping: number | null;
  enabled: boolean;
  kind: "position" | "velocity" | "torque";
  /**
   * N·m en giros, N en deslizamientos
   */
  max_force: number | null;
  /**
   * Ganancia proporcional
   */
  stiffness: number | null;
  /**
   * grados o mm; grados/s o mm/s; N·m o N, según `kind`
   */
  target: number;
}
/**
 * Un muelle en la junta: empuja hacia `rest` con tanta más fuerza cuanto más lejos está.
 */
export interface Spring {
  /**
   * Posición de la junta donde no empuja, grados o mm. Si queda fuera de los topes, el muelle va precargado: a 5 mm del tope con 2 N/mm, ya empuja con 10 N
   */
  rest: number;
  /**
   * N·m por grado en giros, N/mm en avances
   */
  stiffness: number;
}
export interface Material {
  color: string;
  /**
   * kg/m³
   */
  density: number;
  /**
   * Coeficiente de fricción de Coulomb aproximado
   */
  friction: number;
  id: string;
  metalness: number;
  name: string;
  poisson: number | null;
  roughness: number;
  /**
   * Origen de los valores
   */
  source: string | null;
  /**
   * Resistencia última, MPa
   */
  ultimate_strength: number | null;
  /**
   * Límite elástico, MPa
   */
  yield_strength: number | null;
  /**
   * Módulo de Young, MPa
   */
  young: number | null;
}
export interface Part {
  /**
   * Sustituye al color del material, #rrggbb
   */
  color: string | null;
  /**
   * Sustituye a la del material
   */
  density: number | null;
  /**
   * Acabado: mate, satinado, brillante, espejo, goma o translúcido. Solo cambia el aspecto; null = el del material
   */
  finish: ("matte" | "satin" | "gloss" | "mirror" | "rubber" | "translucent") | null;
  geometry: string;
  home: Pose;
  id: string;
  locked: boolean;
  material: string | null;
  name: string;
  /**
   * Grupo que la contiene
   */
  parent: string | null;
  pose: Pose1;
  purchase: Purchase | null;
  /**
   * Comprar, imprimir, cortar u otro proceso; null = sin decidir
   */
  supply: ("buy" | "print" | "cut" | "make") | null;
  visible: boolean;
}
/**
 * Pose ensamblada de referencia
 */
export interface Pose {
  /**
   * @minItems 3
   * @maxItems 3
   */
  position: [number, number, number];
  /**
   * Cuaternión unitario [x, y, z, w]
   *
   * @minItems 4
   * @maxItems 4
   */
  quat: [number, number, number, number];
}
/**
 * Pose actual, absoluta
 */
export interface Pose1 {
  /**
   * @minItems 3
   * @maxItems 3
   */
  position: [number, number, number];
  /**
   * Cuaternión unitario [x, y, z, w]
   *
   * @minItems 4
   * @maxItems 4
   */
  quat: [number, number, number, number];
}
/**
 * Cómo conseguir una pieza comercial. Son datos escritos por alguien, no una oferta comprobada.
 */
export interface Purchase {
  reference: string;
  /**
   * Especificación que basta para comprarla, por ejemplo «Tornillo ISO 4762 M6×40, 8.8»
   */
  spec: string;
  supplier: string;
  url: string | null;
}
export interface Step {
  action: "place" | "insert" | "screw" | "snap" | "press" | "glue" | "other";
  axis: [number, number, number] | null;
  /**
   * Cables o mangueras que se tienden en este paso
   */
  cables: string[];
  description: string;
  /**
   * s
   */
  duration: number;
  gesture: "none" | "pinch" | "grip" | "twist" | "uncap" | "press";
  id: string;
  /**
   * Piezas que se colocan en este paso
   */
  parts: string[];
  /**
   * Desplazamiento de entrada relativo a `home`, del punto de partida al final. El último punto se asume identidad aunque no aparezca.
   */
  path: Pose2[];
  title: string;
  tool: string | null;
  /**
   * Vueltas alrededor de `axis` durante la inserción
   */
  turns: number;
  warnings: string[];
}
export interface Pose2 {
  /**
   * @minItems 3
   * @maxItems 3
   */
  position: [number, number, number];
  /**
   * Cuaternión unitario [x, y, z, w]
   *
   * @minItems 4
   * @maxItems 4
   */
  quat: [number, number, number, number];
}
export interface Units {
  angle: "deg";
  density: "kg/m^3";
  force: "N";
  length: "mm";
  mass: "kg";
  stress: "MPa";
  time: "s";
  torque: "N*m";
}
export interface HistoryInfo {
  can_redo: boolean;
  can_undo: boolean;
  redo_label: string | null;
  undo_label: string | null;
}
export interface JobInfo {
  actor: "human" | "agent" | "system";
  /**
   * Nombre de la IA que lo lanzó, si trabaja en equipo
   */
  by: string | null;
  cached: boolean;
  command: string;
  created: number;
  /**
   * Solo si el trabajo descarga algo
   */
  download: Download | null;
  /**
   * Resultado aproximado
   */
  draft: boolean;
  error: {
    [k: string]: unknown;
  } | null;
  finished: number | null;
  id: string;
  message: string;
  /**
   * null = indeterminado
   */
  progress: number | null;
  result: {
    [k: string]: unknown;
  };
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  title: string;
}
export interface Download {
  items: DownloadItem[];
  /**
   * Con qué repetir el trabajo si falla
   */
  params: {
    [k: string]: unknown;
  };
  /**
   * Bytes por segundo del paquete en curso
   */
  speed: number | null;
}
export interface DownloadItem {
  done: number;
  name: string;
  /**
   * Bytes. null = no se sabe
   */
  size: number | null;
  state: "waiting" | "downloading" | "installing" | "done" | "failed";
}
export interface Session {
  camera: Camera;
  edges: boolean;
  environment: string;
  explode: number;
  ext: {
    [k: string]: {
      [k: string]: unknown;
    };
  };
  finish: "solid" | "color";
  grid: boolean;
  /**
   * Banco de trabajo activo
   */
  mode: string;
  section: SectionPlane;
  selection: Selection;
  shadows: boolean;
}
export interface Selection {
  faces: FaceRef[];
  parts: string[];
}
export interface FaceRef {
  face: string;
  part: string;
}
export interface CommandRequest {
  actor: "human" | "agent" | "system";
  /**
   * Nombre de la IA que llama, si entró con team.join
   */
  by: string | null;
  /**
   * Id del cliente que originó el comando
   */
  client: string | null;
  /**
   * El usuario ya aprobó un comando que exige confirmación
   */
  confirmed: boolean;
  params: {
    [k: string]: unknown;
  };
}
export interface CommandResponse {
  command: string;
  error: {
    [k: string]: unknown;
  } | null;
  job: JobInfo | null;
  ok: boolean;
  result: {
    [k: string]: unknown;
  };
  revision: number;
}
/**
 * Algo que se puede medir o señalar: una cara, una arista o un punto de una pieza.
 */
export interface EntityRef {
  edge: string | null;
  face: string | null;
  part: string;
  /**
   * mm, local a la pieza
   */
  point: [number, number, number] | null;
  /**
   * Qué tomar de la entidad
   */
  use: "surface" | "axis" | "center";
}
export interface Event {
  actor: "human" | "agent" | "system";
  /**
   * Nombre de la IA, si trabaja en equipo
   */
  by: string | null;
  data: {
    [k: string]: unknown;
  };
  seq: number;
  time: number;
  type: string;
}
export interface InputJoint {
  /**
   * @minItems 3
   * @maxItems 3
   */
  axis: [number, number, number];
  axis2: [number, number, number] | null;
  child: string;
  damping: number;
  friction: number;
  limits: Limits | null;
  limits2: Limits | null;
  motor: Motor | null;
  name: string;
  /**
   * @minItems 3
   * @maxItems 3
   */
  origin: [number, number, number];
  /**
   * Nombre o ruta en el STEP; null = suelo
   */
  parent: string | null;
  spring: Spring | null;
  type: "fixed" | "revolute" | "slider" | "cylindrical" | "ball" | "planar" | "pin_slot";
}
/**
 * JSON que acompaña al STEP que entrega la herramienta de CAD.
 */
export interface InputManifest {
  format: "agent3d.input";
  joints: InputJoint[];
  materials: Material[];
  name: string | null;
  parts: InputPart[];
  steps: InputStep[];
  units: Units;
  /**
   * Eje que apunta hacia arriba en el STEP. SolidWorks suele usar y. Las juntas y pasos van en los ejes del STEP
   */
  up: "x" | "y" | "z";
  version: 1;
}
export interface InputPart {
  color: string | null;
  density: number | null;
  /**
   * Nombre de la pieza en el STEP, o ruta «Conjunto/Sub/Pieza»; admite * y ?
   */
  match: string;
  /**
   * Id de material de catálogo o de `materials`
   */
  material: string | null;
  name: string | null;
}
export interface InputStep {
  action: "place" | "insert" | "screw" | "snap" | "press" | "glue" | "other";
  axis: [number, number, number] | null;
  description: string;
  duration: number;
  gesture: "none" | "pinch" | "grip" | "twist" | "uncap" | "press";
  parts: string[];
  path: Pose2[];
  title: string;
  tool: string | null;
  turns: number;
}
/**
 * manifest.json dentro de un .a3d
 */
export interface Manifest {
  document: Document;
  format: "agent3d";
  generator: string;
  saved: string;
  version: number;
  /**
   * Última sesión de vista; opcional
   */
  view: {
    [k: string]: unknown;
  };
}
