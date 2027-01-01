"""La ayuda sale del registro: una operación nueva aparece aquí, en la referencia y en los errores sin escribir nada más."""

from __future__ import annotations

from ...core.errors import A3DError
from ...core.finishes import FINISHES
from ...core.materials import CATALOG, ELASTOMERS, USES
from . import ops  # noqa: F401
from .evaluate import close
from .registry import (
    ASSEMBLY_OPS,
    DRAWS,
    FUNCS,
    KINDS,
    MASSES,
    OPS,
    PLACE,
    SCULPTS,
    SHAPES,
    SURFACE_SHAPES,
    SURFS,
    Entry,
    Field,
)

EXAMPLE = '''forgedown 1
part "Escuadra" {
  material petg
  param ancho  = 40 mm in 24..80 "Ancho"
  param fondo  = 60 mm in 40..120 "Fondo"
  param alto   = 50 mm in 40..100 "Alto"
  param grueso = 5 mm in 3..8 "Grueso"

  pie       = add box [ancho, fondo, grueso] at [0, -fondo/2, 0]
  pared     = add box [ancho, grueso, alto] at [0, -grueso/2, 0]
  tornillos = hole M4 on pie.top at row([-ancho/4, -fondo/5], [ancho/4, -fondo/5], 2)
  refuerzo  = round 3 mm edges pie.top & pared.front   // el rincón
  cantos    = round 1 mm edges pie.sides & pie.top convex

  must mass < 60 g "que no pese"
}'''

RULES = """ForgeDown describe una pieza en texto, o varias que encajan: assembly (tema assembly). Cada línea es una orden, de arriba abajo. mm, Z arriba, X a la derecha, −Y hacia quien mira.

ÓRDENES
  param nombre = 40 mm in 20..80 "Etiqueta"  medida que se puede cambiar. También: param talla = M4 of [M3, M4, M5]
  let nombre = fórmula o lista  valor calculado
  nombre = operación valores campo valor …  un paso. Al final puede llevar «when alto > 50 mm»
  must mass < 60 g "motivo"  se comprueba: volume, area, mass (con material), wall (la pared más fina, medida por muestras), size.x, size.y, size.z o tus medidas
  material aluminum · color "#3366cc" · supply print|buy|cut|make
  finish {looks}  solo el aspecto
  // comentario

{materials}

UNIDADES. Toda longitud y ángulo las lleva: 5 mm, 30 deg. En una lista pueden ir al final: [0, 10, 5] mm. Un número suelto es una proporción: 2*grueso vale; grueso + 2 no.
SITIO. at [x, y, z] es el centro de la base. on cara apoya en ella: add sale, cut y hole entran; entonces at [x, y] se cuenta desde el CENTRO de esa cara (de frente: x a la derecha, y arriba; en una horizontal, X e Y del diseño). on xy|xz|yz apoya en ese plano, que mira a +Z, −Y y +X. Con center, la forma queda mitad a cada lado de su base.
RECORRIDOS. tube, sweep y coil siguen una lista de puntos [x, y, z] en los ejes de la forma, que es lo que se coloca con at. Los quiebros se redondean con bend; un corte recorre los puntos hacia dentro. Repitiendo el primer punto al final se cierra. Caras: start, end, sides, side[0] por tramo, y bore el hueco.
CARAS. Se nombran paso.cara, y siguen siendo esa cara aunque cambien las medidas: pie.top bottom left right front back, start (su base), end (la otra), sides, side[0]. En un corte, bottom es el fondo. Varias: a.top + b.top.
ARISTAS. a.top & b.front = donde se tocan; varias parejas: a & b + c & d; a.top = todas las suyas; all. Con convex o concave se filtran.
ORDEN. Formas y cortes, copias, hollow, y al final round y chamfer. Las esquinas que el vaciado deba seguir van antes de hollow (o con r en box). Lo redondeado no se copia: copia primero. Tras «round … all convex» se taladra, no antes.
COMPONENTES. Fuera de part: component pata(d: 8 mm, h: 20 mm) { cuerpo = add cylinder d d h h at [0, 0, 0] }. Se usa como una operación: p1 = pata h 30 mm on pie.bottom at [10, 10] mm. Sus caras: p1.cuerpo.end.
CHAPA. sheet, luego relief en la esquina, bend en cada canto (largo ≥ radio + 2*grosor) y unfold al final."""


def materials() -> str:
    """Los ids del catálogo, por grupos y con su uso. Va en la página que se lee en cada diseño: cuanto más corta, mejor."""
    groups = [f"  {group}: " + (" · " if any(ids.values()) else " ").join(f"{k} {use}".rstrip() for k, use in ids.items()) for group, ids in USES.items()]
    return "\n".join(["MATERIALES. A cada pieza, el suyo: una correa es rubber, no pla. Cifras: tema materials.", *groups])


def material_sheet() -> str:
    """El tema `materials`: lo que hace falta para elegir con números."""
    say = lambda v, digits=0: "?" if v is None else f"{v:.{digits}f}".replace(".", ",")  # noqa: E731
    rows = []
    for group, ids in USES.items():
        rows.append(f"\n{group.upper()}")
        for k, use in ids.items():
            m = CATALOG[k]
            limit = f"cede a {say(m.yield_strength)} MPa" if m.yield_strength else f"rompe a {say(m.ultimate_strength, 1 if (m.ultimate_strength or 0) < 10 else 0)} MPa, sin límite elástico"
            rows.append(f"  {k}: {m.name}{f', {use}' if use else ''}. {say(m.density)} kg/m³, E {say(m.young, 1 if (m.young or 0) < 10 else 0)} MPa, {limit}{', se calcula como hiperelástico' if k in ELASTOMERS else ''}")
    looks = " · ".join(f"{k} {v.name}" for k, v in FINISHES.items())
    return ("MATERIALES (tema materials). `material id` dentro de una piece manda sobre el del conjunto. Valores nominales, para comparar. ? = sin fuente fiable: los cálculos lo avisan.\n" + "\n".join(rows)
            + f"\n\nACABADOS. `finish id`: {looks}. Solo cambian cómo se ve; ni la masa ni la resistencia. Sin finish, el de su material."
              "\nglass y acrylic se dibujan opacos: ponles finish translucent si se ve a través. Un espejo: material glass, finish mirror."
              "\nUn conjunto de 4 piezas o más todo del mismo material avisa; si es a propósito, dilo junto a él: material pla  // todo sale de la misma impresión")


RULES = RULES.replace("{looks}", "|".join(FINISHES)).replace("{materials}", materials())

ASSEMBLY = """CONJUNTOS: varias piezas con medidas comunes. Cada `piece` sale como una pieza del proyecto, colocada y con sus juntas.

forgedown 1
assembly "Bisagra" {
  material petg
  param eje     = 5 mm in 4..8 "Pasador"
  param holgura = 0.25 mm in 0.1..0.5 "Holgura por lado"

  piece hoja "Hoja" {
    rulo    = add cylinder d eje + 5 mm h 30 mm at [0, 0, 0]
    ala     = add box [30, 3, 30] mm at [18, 0, 0] mm
    taladro = cut cylinder d eje + 2*holgura h 32 mm at [0, 0, -1] mm
  }
  piece pasador "Pasador" {
    material steel                                  // cada pieza, del suyo
    cuerpo = add cylinder d eje h 40 mm at [0, 0, 0]
  }

  place hoja at [0, 0, 0]
  place pasador on axis hoja.taladro.side
  joint giro = revolute hoja pasador on pasador.cuerpo.side limits -90 deg to 90 deg
  fit encaje = pasador.cuerpo.side in hoja.taladro.side kind turn clearance holgura
}

ORDEN: medidas comunes (param, let, must, material, color, finish, supply), piezas y, al final, place, joint y fit. Las medidas que se cambian van arriba; dentro de una pieza se usan. Fuera de su pieza, una cara se nombra pieza.paso.cara.
ESPEJO: piece derecha "Derecha" mirror izquierda across yz [shift 10 mm]. Sin llaves ni place: su forma y su sitio salen siempre de la original, al otro lado de ese plano del conjunto. Vale en joint, fit y place de otras.
place, una vez por pieza; la de referencia, antes:
  place p at [x, y, z] dir x turn 30 deg         su origen en ese punto y su Z hacia dir
  place p on otra.paso.top at [x, y] lift 2 mm   apoyada en una cara plana, desde su centro
  place p on axis otra.paso.side lift 5 mm flip  su Z en el eje de un cilindro o agujero, desde donde empieza; flip le da la vuelta
joint nombre = fixed | revolute | slider | ball | cylindrical base móvil. El eje, con on cara, o axis x at [x, y, z]. Topes: limits a to b (y slide a to b en cylindrical). Un motor se declara en la unión (tema coupled). Una por pareja de piezas.
fit nombre = eje in agujero kind press | snap | turn | slide clearance holgura. Es por lado y se comprueba: el agujero mide eje + 2*holgura.
SI ALGO FALLA, lo demás se queda. create y edit crean las piezas que salen y dan juntos todos los errores: `failed` (qué, línea, causa y arreglo), `omitted` (lo que solo esperaba a algo que falló: no es otro error) y `overlaps` (piezas buenas que se cortan). Mientras haya algo ahí, el conjunto está incompleto y exportar, imprimir o simular lo avisa. No lo vuelvas a crear: arregla las líneas, todas a la vez, con un solo forge.edit. Una pieza que ya estaba y ahora falla conserva su última forma buena (`kept_last_shape`).
`overlaps` es del montaje. Los choques al mover, en motion.
CAMBIAR: forge.edit con cualquiera de sus piezas. Una pieza sigue siendo la misma mientras conserve su nombre en el texto.
COPIAS Y SUBCONJUNTOS: tema subassemblies (place con varios puntos, fila o círculo; assembly con nombre y medidas de entrada)."""

COUPLED = """UNIONES ACOPLADAS, ENGRANAJES Y MOTORES (tema coupled)

UNIONES. fixed, revolute, slider, ball y cylindrical. ball lleva su punto (at o una cara) y topes en grados. cylindrical gira y avanza por el mismo eje: limits para el giro (grados) y slide para el avance (mm).
  joint r = ball base bola at [0, 0, 10] mm limits -30 deg to 30 deg
  joint c = cylindrical base eje on base.eje.side limits -90 deg to 90 deg slide 0 mm to 8 mm
MOTOR. En una unión móvil: motor torque 2 Nm speed 60 deg/s (giros) o motor force 20 N speed 30 mm/s (avances). Dice qué motor lleva, apagado: se enciende en la junta. Una rótula o una unión fija no lo admiten.
MUELLE. También en la unión: spring 0.5 N/mm rest -8 mm (avances) o spring 0.01 Nm/deg rest -20 deg (giros). Empuja siempre hacia rest, donde no hace fuerza; 0 es la posición de montaje. Con rest más allá del tope queda precargado: limits 0 mm to 10 mm spring 0.5 N/mm rest -8 mm empuja ya con 4 N en reposo. Para gatillos, pinzas, pulsadores y retornos.
ENGRANAR Y COLOCAR. Mesh coloca la pieza B engranada con A, con distancia entre ejes y giro inicial calculados (también corona interior y desplazamiento de perfil):
  mesh malla = entrada.rueda intermedio.grande [turn 0 deg]
  place salida on gear intermedio.pinon with salida.rueda
El segundo queda en línea con el primero (en X si no lo giras); turn 90 deg lo pone a un lado. create dice en `teeth` cuánto par aguantan.
Helicoidal: add gear … helix 20 deg; la otra, −20 (corona y piñón, el mismo signo); empuja a lo largo del eje, salvo con herringbone. Cónico: add gear … bevel dientes_de_la_otra [axes 90 deg], con h = largo del diente; mesh junta los vértices.
ACOPLAR. Enlaza dos uniones; el valor de la segunda es la relación por el de la primera:
  couple etapa = gear giro1 entrada.rueda giro2 intermedio.grande   // dientes; exterior gira al revés, corona al mismo lado
  couple cremallera = rack giro_pinon pinon.rueda desliza cremallera.rack   // o, si los dientes no son de `gear`: rack giro desliza radius 7 mm (radio de paso; negativo si va al revés)
  couple husillo = screw giro desliza pitch 2 mm
  couple correa = belt giro1 rueda1 giro2 rueda2   // o belt giro1 giro2 ratio 2, o ratio giro1 giro2 2
Al final, si se quiere en la física: backlash auto (de la holgura de los dientes) o 0.5 deg, y loss 0.03 (lo que se pierde rozando). motion.simulate dice en `teeth` cuánto aguantan.
Si los engranajes de la pieza no son uno solo, nómbralos como pieza.paso. En el proyecto, mover una de esas juntas mueve la otra, también en la física.
SE NIEGA un lazo cuyas relaciones no vuelvan al mismo valor (tres ruedas engranadas en triángulo) unos ejes que no son paralelos (salvo cónicos), ruedas que no están a la distancia de engranar y uniones que no salen de la misma pieza (en un planetario con el brazo móvil, todas salen del brazo). Un tren de tres ruedas sí vale."""

MOTION = """CHOQUES EN TODO EL MOVIMIENTO Y ALCANCE (tema motion)

`clear` recorre las uniones entre sus topes y busca choques; `reach` da la caja o la nube de puntos a la que llega una cara y si llega a un punto. Son reglas del conjunto: se escriben después de las piezas, con nombre.
  clear libre = min 0.5 mm time 15 s "el brazo gira sin chocar"
  reach punta = brazo.pie.end box at [80 mm, 0, 5 mm] tolerance 0.1 mm "llega al tope"
  reach barrido = brazo.pie.end cloud samples 300

CLEAR. Recorre cada unión entre sus topes. Las acopladas se mueven juntas. Primero mueve cada una por separado y sus extremos; después combinaciones repartidas y repetibles (Halton) y afina alrededor de lo más cercano a chocar. Dice qué dos piezas chocan, los valores de cada unión en el primer contacto y cuánto se meten, más la holgura mínima y dónde ocurre. Descarta por cajas, busca con mallas de error conocido y confirma con el sólido exacto. Las piezas que siempre se tocan (un eje y su soporte) no son choque; las unidas por una unión se miran con la misma vara que en el montaje. `min` exige además una holgura mínima. `time` corta en segundos; si se corta, el resultado dice que está incompleto y `ok` es falso.
Siempre se devuelven `positions` (cuántas posiciones se miraron) y un aviso: no encontrar un choque no demuestra que no exista en todo el movimiento. Es aproximado. No se pueden recorrer uniones que formen un ciclo, ni escribir `clear` o `reach` dentro de un subconjunto reutilizable.

REACH. `box` (por defecto) da la caja que barre la cara elegida; `cloud` da una nube de puntos (`samples` como máximo). Con `at [x, y, z]` dice si la cara llega al punto, con qué distancia y en qué valores de las uniones; `tolerance` (0.1 mm por defecto) decide qué es llegar. También es aproximado y dice cuántas posiciones miró.

La ayuda de cada campo está en la referencia. Al arrastrar una medida en el editor estas reglas se saltan y salen en `skipped`: se calculan al soltar."""

SUBASSEMBLIES = """REPETIR PIEZAS Y SUBCONJUNTOS

COPIAS DE UNA PIEZA. Se declara una vez y se coloca varias. La geometría se calcula una vez y se comparte.
  place pata at ring(radio, 6)                         seis copias en círculo: pata[0] … pata[5]
  place pata at row([x0, y0, z0], [x1, y1, z1], 4)    en fila (también [ [x, y, z], [x, y, z], … ])
  place pata at ring(radio, 6) turn giros              turn puede ser un ángulo o una lista con uno por copia
  place pata as pata_izq at [0, 0, 0]                  nombre propio para una copia
  place pata as pata_der at [20 mm, 0, 0]
Las copias se numeran desde 0, como las de un taladro repetido, también si solo hay una, y añadir una al final no cambia el nombre de las demás.
Una unión o un encaje con el nombre del grupo vale para todas: joint fija = fixed base pata da fija[0], fija[1]… Con pata[0] es solo esa. Así el número de copias puede ser una medida.
Se niegan dos copias con el mismo nombre; las que se cortan entre sí se crean y salen en `overlaps`.

SUBCONJUNTOS. Un assembly con nombre y medidas de entrada se declara fuera del principal y se usa como un bloque:
  assembly pinza "Pinza" {
    param largo = 24 mm in 16..30
    param alto  = 8 mm in 6..12
    piece cuerpo "Cuerpo" { c = add box [largo, 8 mm, alto] at [0, 0, 0] }
    piece dedo "Dedo" { c = add box [largo/2, 6 mm, alto] at [0, 0, 0] }
    place cuerpo at [0, 0, 0]
    place dedo on cuerpo.c.top at [0, 0]
    joint giro = fixed cuerpo dedo
  }
  assembly "Brazo" {
    piece brazo "Brazo" { c = add box [100 mm, 12 mm, 6 mm] at [0, 0, 0] }
    use pinza_izq = pinza largo 20 mm            // las que no se dan toman su valor por defecto
    use pinza_der = pinza largo 28 mm alto 9 mm
    place brazo at [0, 0, 0]
    place pinza_izq on brazo.c.top at [-30, 0]
    place pinza_der on brazo.c.top at [30, 0]
    joint izq = fixed brazo pinza_izq.cuerpo
  }
Cada uso es una copia entera: se coloca con place como un bloque y conserva sus uniones y encajes, con los nombres prefijados (pinza_izq.giro). Sus caras se nombran pinza_izq.dedo.c.top. Hasta tres niveles de subconjuntos.
Se niegan un subconjunto que se contiene a sí mismo (directo o por otro), y dos copias con el mismo nombre. make_assembly devuelve todo ya aplanado y dice en shared qué piezas comparten forma."""

BOUGHT = """PIEZAS COMPRADAS Y PUNTOS DE MONTAJE (tema bought)

TORNILLERÍA. Tornillos, tuercas y arandelas no hace falta importarlos: `add screw M4 length 12 mm head button`, `add nut M4 lock`, `add washer M4`, `add insert M3` (inserto metálico, para `hole M3 insert`). Salen comprados y de acero.
  El origen de un inserto es su cara de arriba, a ras de la boca, y entra hacia -z: ponlo donde empieza su `hole M3 insert`. Ø × largo: M2 3,2 × 4 · M2.5 y M3 4 × 5,7 · M4 5,6 × 8,1 · M5 6,4 × 9,5.
  piece m4 "Tornillo M4x12" { t = add screw M4 length 12 mm at [0, 0, 0] }   // el origen es donde apoya la cabeza y la caña va hacia -z
  place m4 as m4_a on base.taladro.start …   // o at [x, y, z] con dir hacia donde queda la cabeza; `as` para cada copia
En un agujero roscado o piloto, más estrecho que la rosca, usa `tapped`: si no, cuenta como choque.

Dentro de un assembly, una pieza puede venir de una forma ya importada en el proyecto. El texto la nombra por su nombre o su id en el proyecto: impórtala antes con import.step y escribe `import bought "su nombre"` como primer paso de una piece. El diseño recuerda su forma, así que la pieza suelta de partida se puede borrar; con un STEP nuevo, forge.edit con refresh la toma otra vez.
  piece servo "Servo" {
    cuerpo = import bought "servo35"        // primer paso; la pieza es intocable y lleva supply buy por defecto
    salida = mount axis d 6 mm at [8, 0, 40] mm dir z
    apoyo  = mount face dir -z at [0, 0, 0] mm
    tornillos = mount pattern d 3.2 mm dir z
  }
`weighs 13 g` dentro de una piece dice su peso real, que manda sobre el del material. Servos, motores y pilas con su electrónica ya están en la biblioteca (tema biblioteca).
Sobre una pieza comprada solo valen puntos de montaje (mount); cualquier operación que cambie su forma se niega. mount busca caras por tipo (`type`), diámetro (`d`), punto (`at`) y normal o eje (`dir`), nunca por el orden del STEP. Si no encuentra ninguna o, para un axis o face, hay dos candidatas, se niega y dice por qué; un pattern admite varias caras cilíndricas paralelas.
  place tapa on servo.apoyo at [10, 0] mm     // una cara de apoyo con nombre
  place eje on axis servo.salida              // el eje de salida
  joint giro = revolute servo eje on servo.salida limits -90 deg to 90 deg
En otra pieza anterior del conjunto, `hueco = pocket servo clearance 0.25 mm` sustituye a la forma por su dilatada y deja el hueco con esa holgura por lado. `taladros = pattern servo.tornillos d M3` taladra en la pieza los mismos ejes del patrón con el diámetro de paso dado (M3 = de paso, o un diámetro). Las dos trabajan en los ejes locales de la pieza de origen: coloca el soporte y la comprada en el mismo sitio para que coincidan. El patrón se niega si el punto no existe o no es un pattern."""

ORDERS = {"param", "let", "must", "when", "material", "color", "finish", "supply", "weighs", "unidades", "units"}  # Se explican juntas

DRAWN = """DIBUJOS PLANOS (en z=0, no cambian la pieza). Formas, todas con at [x, y] (una lista lo repite) y turn:
  rect [x, y] r? · circle d · polygon sides across · capsule length width · trace [[x, y]…] (un tercer valor redondea la esquina) · svg "M …" · dxf texto
Combinar: join a b · minus a b · common a b · fillet dibujo r [concave] · offset dibujo by 2 mm
Restringir: constrain dibujo [horizontal(side[0]), distance(a, 40 mm), …]. Tema: constrain.
Se usan con add, cut y keep (con h; sin él atraviesan), revolve (x es el radio) y sweep. Cada tramo del borde da una cara: paso.side[i], o corner[i] en los arcos. Ej.: base = rect [80, 50] mm r 4 mm · placa = add base h 5 mm at [0, 0, 0] · forma = join cuerpo oreja"""


SURFACES = """SUPERFICIES (tema surfaces). No son dibujos planos: son superficies en 3D o sólidos que nacen de alturas.

  piel = skin [contornos…] h alto [levels [alturas…]] [guides [caminos…]]
      Contornos: puntos [x, y] o dibujos planos (rect, circle…), el primero abajo. `levels` da la altura de cada contorno después del primero; la última es h. Sin `levels`, se reparten a igual distancia.
      Con guías, cada guía es un camino [[x, y, z], …] que pasa por todos los contornos y cada tramo entre dos guías de un contorno tiene que ser una sola recta o arco: pon las guías en los vértices.

  cuerpo = add heightmap [[z…], …] mm size [ancho, fondo] mm at [x, y, z]
      Sólido entre la base plana z=0 y la superficie que pasa por la rejilla de alturas (filas en y, columnas en x). Todas las alturas son de 0 en adelante. Caras: surface, bottom, sides, side[0]…3.

  pieza = add thicken piel by 2 mm at [x, y, z]
      Da grosor a una superficie hecha con skin: positivo hacia su normal, negativo al otro lado. La superficie tiene que ser anterior (piel = skin …). Caras: skin (la original), offset (la desplazada) y rim (los cantos).

Se niegan: guías que se cruzan o no siguen el mismo orden, superficies que se atraviesan, una rejilla que se dobla o baja de la base, un grosor mayor que el radio de curvatura y un sólido que no cierra.
Ejemplo: base = rect [40, 30] mm r 4 mm · boca = circle d 20 mm · piel = skin [base, boca] h 20 mm · plato = add thicken piel by 2 mm at [0, 0, 0]"""


STRAND = """PIEZAS LARGAS (tema strand): bandas, correas, hilos, cuerdas, mangueras, juntas, burletes, asas, varillas y molduras. Dices el perfil, por dónde pasa y las medidas; la curva se calcula sola.
Es una forma FIJA: ni se estira ni se mueve como goma o cuerda de verdad.

PERFILES. nombre = add strand PERFIL medidas through [puntos]
  hilo     = add strand round d 1 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
  manguera = add strand tube d 12 mm wall 2 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
  correa   = add strand flat wide 20 mm thick 2 mm r 0.5 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm   // cantos redondeados; r = medio grosor, redondos del todo
  asa      = add strand oval wide 14 mm thick 8 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
  varilla  = add strand square wide 5 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
  liston   = add strand rect wide 10 mm thick 4 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
  barra    = add strand hex wide 6 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
  moldura  = add strand dshape wide 10 mm high 6 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
  canaleta = add strand channel wide 12 mm high 8 mm wall 1.5 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
  angular  = add strand angle wide 12 mm high 10 mm wall 2 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
  cuerda   = add strand rope d 8 mm strands 3 pitch 25 mm through [[0, 0, 0], [40, 0, 25], [80, 0, 0]] mm
Propio, con huecos si los tiene. Su [0, 0] va por el recorrido, x a la derecha e y arriba:
  fuera   = rect [8, 6] mm r 1 mm
  dentro  = circle d 3 mm
  mio     = minus fuera dentro
  burlete = add strand profile mio through [[0, 0, 0], [60, 0, 0], [60, 40, 0], [0, 40, 0]] mm bend 12 mm closed

MEDIDAS. Una sola, dos (principio y final) o una por punto: d [16, 12, 12] mm. Cambian poco a poco.
RECORRIDO. Curva suave por pocos puntos; tres o cuatro de una circunferencia dan ese arco. bend 10 mm: rectas con esquinas de ese radio. closed lo cierra; no repitas el primer punto.
ORIENTACIÓN. Una cinta dobla sola por su lado fácil. up z: hacia dónde mira su lado ancho; edge, de canto; twist 180 deg, torsión total, o una por punto.
LARGO. Siempre dice `length_mm` y `min_radius_mm`. length 120 mm lo fija: los extremos no se mueven, y la curva deja de pasar justo por los puntos de en medio. hang length 120 mm, entre dos extremos: cuelga por su peso; aproximado.
EXTREMOS. head y tail (principio y final): flat, round o point. Cuentan en el largo.
A LO LARGO. Sobre una cara de la pieza, `at` es [lo recorrido desde el principio, hacia un lado], y lo que pongas la sigue:
  agujeros = hole 2 mm on correa.over at row([20 mm, 0], [56 mm, 0], 7)
  dientes  = add box [2, 20, 1] mm on correa.under at every(5 mm)     // every(12): doce repartidos; el lado x del diente va a lo largo
CARAS. start y end (las bocas), sides; over y under (lados anchos), edge (cantos), bore (por dentro).

EN UN CONJUNTO pasa por otras piezas y las sigue si se mueven o cambian de medidas. No lleva place: su recorrido dice dónde va (solo si todo son puntos se coloca como las demás). En `through`:
  pieza.paso.cara          una cara plana: sale o llega de frente a su centro. Un agujero: lo cruza por su eje
  spot(pieza.paso.cara, [15, 10] mm)   otro punto de esa cara plana, contado desde su centro, para no caer en lo que haya en medio
  pieza.paso               el centro de ese paso, para una ranura
  around(pieza.paso.side)  rodea una polea y queda tangente; around(…, back) por el otro lado, como un tensor que aprieta desde fuera
  [x, y, z] mm             un punto del conjunto
  along(correa.banda.over, 5 mm)   todo el recorrido de otra pieza larga, apoyado en esa cara y a 5 mm del centro. Así se hace una franja de otro color: una pieza solo tiene uno.
                           Un filo: along(correa.banda.edge), y el otro canto along(correa.banda.edge, back)

forgedown 1
assembly "Manguera y correa" {
  material petg
  piece bomba "Bomba" {
    caja = add box [40, 40, 40] mm at [0, 0, 0]
    boca = add tube [[0, 0, 0], [0, 0, 15]] mm d 12 mm hole 8 mm on caja.top
  }
  piece filtro "Filtro" {
    caja = add box [40, 40, 40] mm at [0, 0, 0]
    boca = add tube [[0, 0, 0], [0, 0, 15]] mm d 12 mm hole 8 mm on caja.top
  }
  piece grande "Polea grande" { rueda = add cylinder d 40 mm h 12 mm at [0, 0, 0] }
  piece chica "Polea chica" { rueda = add cylinder d 20 mm h 12 mm at [0, 0, 0] }
  piece manguera "Manguera" {
    material rubber
    tubo = add strand tube d 12 mm wall 2 mm through [bomba.boca.end, filtro.boca.end]
  }
  piece correa "Correa" {
    material rubber
    banda = add strand flat wide 10 mm thick 2 mm through [around(grande.rueda.side), around(chica.rueda.side)] closed
  }
  place bomba at [0, 0, 0]
  place filtro at [120, 0, 0] mm
  place grande at [0, 100, 0] mm
  place chica at [100, 100, 0] mm
}

SE NIEGA, y dice dónde, cuánto y qué cabría, si se cruza consigo misma, si la curva es más cerrada que el perfil o si atraviesa otra pieza. Avisa si doblarla así dañaría su material.
NO HAY trenza: rope son cabos torcidos."""


GRIP = """EMPUÑADURA para una mano mediana, hueca y con sitio para los dedos. Copia el texto y ajusta sus medidas; son un punto de partida, no una talla comprobada.

forgedown 1
part "Empuñadura" {
  param largo = 115 mm in 95..135 "Largo"
  param ancho = 30 mm in 25..38 "Ancho, de lado a lado"
  param fondo = 38 mm in 32..46 "Fondo, de la palma a los dedos"
  param pared = 3 mm in 2.4..5 "Pared"
  cuerpo = blob ovals [[0, ancho, fondo], [0.35*largo, 1.02*ancho, 1.03*fondo], [0.7*largo, 0.9*ancho, 0.9*fondo], [largo, 1.05*ancho, 1.02*fondo]] mm at [0, 0, 0] detail 1.2 mm
  dedos  = dent side -y along [0.18, 0.38, 0.58, 0.78] r 13 mm depth 1.8 mm
  pulgar = dent side x along 0.74 r 14 mm depth 1.5 mm mirror x
  liso   = smooth all by 2 mm
  base   = cut box [90, 90, 20] mm at [0, 0, -18] mm
  hueco  = hollow pared open base.end
}"""


SCULPT = """ESCULPIR: formas orgánicas (mangos, figuras) con masas que se funden y retoques. El resultado es una pieza de MALLA, no exacta.

forgedown 1
part "Pájaro" {
  cuerpo = blob ellipsoid [30, 42, 30] mm at [0, 0, 15] mm detail 0.6 mm    // primero, una masa
  cabeza = blob sphere 22 mm at [0, -16, 34] mm soft 5 mm                  // se funde con un empalme de 5 mm
  cola   = blob limb [[0, 16, 14], [0, 30, 24], [0, 36, 34]] mm d [14, 9, 4] mm soft 4 mm
  pico   = pull at [0, -27, 34] mm r 8 mm by [0, -4, -1] mm                // retoque local
  ojos   = carve sphere 4 mm at [8, -23.5, 38] mm soft 0.6 mm mirror x     // simétrico respecto de x = 0
  base   = cut box [80, 80, 20] mm at [0, 0, -18] mm                       // lo exacto, al final: apoyo plano
}

MASAS: blob suma y carve quita. blob|carve MASA campos… soft r (radio del empalme) mirror x|y|z.
  sphere d · ellipsoid [x, y, z] · cushion [x, y, z] r (caja toda redondeada) · limb [[x, y, z]…] d [d1, d2…] [straight] (el grosor varía a lo largo)
  ovals [[altura, ancho x, ancho y]…] (piel lisa por esos óvalos: un mango que no nace redondo)
  y cualquier forma de add: box, cylinder, cone, revolve, profile, gear, un dibujo plano… Van con at, dir, turn y lift; no con on.
  El centro de sphere, ellipsoid y cushion está en `at`; box, cylinder, cone tienen ahí su base, como en add.
RETOQUES: llevan r (radio de la zona, con caída suave), y at (un punto, o varios) o path (un recorrido), y mirror.
  swell by h (infla) · dent depth h (hunde) · pull by [x, y, z] (arrastra) · pinch by h (levanta un filo) · smooth [by s] (redondea con radio s; sin él r/3; `smooth all [by s]`, toda la pieza) · flatten [dir d]
  Tope de fuerza: swell y dent 0,5·r, pull 0,55·r, pinch 0,35·r. El punto va sobre la superficie; si queda fuera, el error dice a cuánto y dónde está.
SOBRE LA PIEL, sin calcular coordenadas y siguiéndola si cambia de medidas: en vez de at, side d along s [axis x|y|z] [shift m]. d es desde dónde se mira y s, la parte del largo (0 a 1, o varias; el largo es z si no dices axis).
  dedos = dent side -y along [0.2, 0.4, 0.6] r 12 mm depth 2 mm · carve sphere 14 mm side x along 0.7 lift 4 mm (blob y carve miran hacia fuera de la piel)
TEXTURAS (hunden, en la zona): ribs pitch p depth h [dir d] (anillos) · flutes count n depth h [dir d] (canales alrededor de un eje que pasa por la zona) · grain pitch p depth h (rugosidad). h como mucho p/2.
DETALLE: `detail` (solo en el primer blob) es el lado de la celda. Sin él sale del tamaño. Lo más fino que se ve: masas de 2 celdas, texturas con paso de 4.
LO EXACTO va después de esculpir: add, cut, keep, hole y hollow (repeat, spin, mirror de los cuatro primeros). Un hole de 8 mm mide 8 mm (±0,003) y un corte plano es plano. Se colocan con at y dir, o con on sobre la cara plana que dejó un corte: hole 8 mm on base.end.
CARAS: cada masa da paso.skin (la piel que le toca); un corte exacto da sus caras de siempre (base.end, agujero.side).
EN UN ASSEMBLY va como cualquier pieza, por sus caras exactas: corte plano donde apoya, taladro donde gira (place, joint, fit). La piel no sirve de referencia.
VACIAR: hueco = hollow 3 mm open base.end deja esa pared y abre por la cara plana de un corte. Sin open queda cerrado; un hole después lo abre. La pared, de 1,5 celdas o más.
NO SE PUEDE: round, chamfer, push, sheet, alojarla con pocket ni STEP: es una malla. La resistencia sí se calcula (`fea`), como borrador. Redondea con soft o con smooth.
LISTA PARA AJUSTAR: una empuñadura de mano mediana, forge learn empuñadura.
PARA ACERTAR: construye de grande a pequeño; que cada masa se meta bien en la anterior; soft menor que la masa; mira la imagen desde varios ángulos y corrige."""


def _field(f: Field) -> str:
    name = f.name if not f.bare else f"({f.name})"
    return name + ("" if f.required or f.kind == "flag" else "?")


def _line(e: Entry, brief: bool = False) -> str:
    """`brief` deja solo el principio de su explicación, si la entera está en su tema."""
    return f"  {e.name}: {e.doc.split(';')[0] + ' (tema ' + e.name + ')' if brief else e.doc}. {' '.join(_field(f) for f in e.fields if f not in PLACE)}".rstrip()


RARE = {"slice", "keep", "import", "sheet", "bend", "relief", "unfold", "resize", "remove", "draft", "face"}  # Sin ejemplo en la página de siempre: está en su tema
PLAIN = {"sin", "cos", "tan", "asin", "acos", "atan", "floor", "ceil", "sqrt", "abs", "min", "max"}  # Se usan como en cualquier lenguaje: basta el nombre


BRIEF = {"strand": "banda, correa, hilo, cuerda, manguera, junta, burlete, asa o moldura: un perfil por un recorrido (tema strand)."}  # Lo que no cabe en la página de siempre


def overview() -> str:
    last = lambda x: x.example.splitlines()[-1]  # noqa: E731
    return "\n".join([RULES, "", "FORMAS para add, cut y keep. Entre paréntesis lo que va sin nombre; con ? lo opcional. Además, todas: on at dir turn lift center.", *(f"  {x.name}: {BRIEF[x.name]}" if x.name in BRIEF else f"{_line(x, x.name == 'gear')}  Ej. {last(x)}" for x in SHAPES.values() if x.name not in ("screw", "nut", "washer", "insert")),
                      "", "OPERACIONES. El ejemplo que falte, en su tema.", *(_line(x) + ("" if x.name in RARE else f"  Ej. {last(x)}") for x in OPS.values()), "", DRAWN,
                      "SUPERFICIES: tema surfaces. COMPRADAS, TORNILLOS (screw, nut, washer, insert): tema bought. ENGRANAR Y MOTORES: tema coupled. ESCULPIR: tema sculpt. CHOQUES Y ALCANCE: tema motion. BIBLIOTECA: tema biblioteca",
                      "", "FUNCIONES: " + " ".join(n for n in FUNCS if n in PLAIN) + " · " + " · ".join(x.example for n, x in FUNCS.items() if n not in PLAIN and n != "every"), "", "EJEMPLO", EXAMPLE])


def describe(e: Entry) -> str:
    out = [f"{e.name}: {e.doc}.", ""]
    for f in e.fields:
        marks = [KINDS[f.kind] if f.kind != "word" else " | ".join(f.words), *(["obligatorio"] if f.required else []), *(["puede ir sin su nombre"] if f.bare else []), *([f"por defecto {f.default}"] if f.default not in (None, "") else [])]
        out.append(f"- {f.name} ({', '.join(marks)}): {f.doc}")
    if e.faces:
        out += ["", ("Tramos: " if e.group == "draw" else "Caras: ") + "; ".join(f"{k}, {v}" for k, v in e.faces.items())]
    return "\n".join([*out, "", "Ejemplo:", *("  " + x for x in e.example.splitlines())])


def _hole_sizes() -> str:
    from ..retouch import build as old

    say = lambda v: f"{v:g}".replace(".", ",")  # noqa: E731
    rows = [f"  {m}: paso {say(old.SCREWS[m][0])} · tap {say(old.TAP[m])}" + (f" · insert {say(old.INSERT[m][0])}, hondo {say(old.INSERT[m][1] + 1)}" if m in old.INSERT else "")
            + f" · counterbore {say(old.SCREWS[m][1])}, hondo {say(old.SCREWS[m][2])} · countersink {say(round(2.24 * float(m[1:]) + old.SCREWS[m][0] - float(m[1:]), 2))}" for m in old.SCREWS]
    return ("\n\nMEDIDAS, en mm de diámetro:\n" + "\n".join(rows)
            + "\n\nEN LA PARED DE UN CILINDRO (un prisionero en un cubo): sin on, con un punto de la pared y hacia dónde entra. Puede empezar fuera de la pieza y entra donde la encuentra. Así también en una forma esculpida: `at` por fuera de la piel, con dir, y la cabeza queda a ras:\n"
              "  prisionero = hole M3 tap at [0, radio, z] dir [0, -1, 0] depth 6 mm")


MORE = {"hole": _hole_sizes,
        "constrain": lambda: "\n\nVale también angle(a, b, 90 deg) y radius(corner[0], 6 mm); origin, x e y son los ejes. Da la solución más cercana a lo escrito, dice los grados libres que quedan y falla si no cumple a 0,001 mm.",
        "gear": lambda: "\n\nEn una helicoidal `module` es el de frente (transversal): el diámetro de paso sigue siendo módulo × dientes. El de catálogo suele ser el normal: "
                        "para usarlo, module = normal / cos(hélice).\nchamfer 0.4 mm edges rueda.start + rueda.end quita la esquina de los dientes; en una helicoidal, solo en la punta."}


def topic(name: str) -> str:
    table = {**OPS, **ASSEMBLY_OPS, **SHAPES, **DRAWS, **SURFS, **SURFACE_SHAPES, **FUNCS}
    if name in ("assembly", "piece", "place", "joint", "fit", "conjuntos"):
        return ASSEMBLY
    if name in ("coupled", "couplings", "couple", "coupling", "acoples", "acople", "motor", "motores", "ball", "cylindrical", "mesh", "engranar"):
        return COUPLED
    if name in ("subassemblies", "subassembly", "subconjunto", "subconjuntos", "copias", "repetir"):
        return SUBASSEMBLIES
    if name in ("motion", "movimiento", "clear", "reach", "alcance", "choques", "colisiones"):
        return MOTION
    if name in ("surfaces", "superficies", "surface", "superficie"):
        return SURFACES
    if name in ("materials", "material", "materiales", "finish", "acabado", "acabados"):
        return material_sheet()
    if name in ("bought", "purchased", "compradas", "comprada", "montajes", "mounts"):
        return BOUGHT
    if name in ("sculpt", "esculpir", "esculpido", "organico", "orgánico"):
        return SCULPT
    if name in ("strand", "strands", "around", "recorrido", "recorridos", "banda", "correa", "manguera", "cuerda", "hilo", "junta", "burlete", "asa"):
        return STRAND + "\n\nCAMPOS\n\n" + describe(SHAPES["strand"])
    if name in ("empuñadura", "empunadura", "grip", "mango"):
        return GRIP
    if name in ("biblioteca", "bibliotecas", "library", "libreria", "librería"):
        from . import library

        return library.help_text()
    from . import library

    if name.startswith("biblioteca ") and (words := name.split()[1:]):
        return library.help_text(words)

    if entry := library.entries().get(name.removeprefix("biblioteca.")):
        return entry.source
    if name in MASSES or name in SCULPTS:
        e = MASSES.get(name) or SCULPTS[name]
        return describe(e) + "\n\nCómo se combina con lo demás: tema sculpt."
    if name in ORDERS:
        return RULES.split("SITIO.")[0].split("\n\n", 1)[1].rstrip()
    if name in {f.name for f in PLACE}:
        return "Dónde se pone una forma:\n" + "\n".join(f"- {f.name} ({KINDS[f.kind]}): {f.doc}" for f in PLACE)
    if name == "all":
        return "\n\n".join(describe(e) for e in table.values())
    if name not in table:
        raise A3DError("topic_unknown", f"No hay ayuda de «{name}».{close(name, table)}", status=404, hint=f"Operaciones: {', '.join(OPS)}. Montajes: {', '.join(ASSEMBLY_OPS)}. Formas: {', '.join(SHAPES)}. Dibujos: {', '.join(DRAWS)}. Superficies: {', '.join([*SURFS, *SURFACE_SHAPES])}. Funciones: {', '.join(FUNCS)}.")
    return describe(table[name]) + MORE.get(name, lambda: "")()


def reference() -> str:
    """`docs/forgedown/referencia.md`, entera."""
    out = ["# Referencia de ForgeDown 1", "", "La escribe `python -m agent3d.cli skill` a partir del registro (`backend/agent3d/plugins/forge/`). No la edites a mano.", ""]
    for title, table in (("Operaciones", OPS), ("Piezas compradas y montajes", ASSEMBLY_OPS), ("Formas", SHAPES), ("Dibujos", DRAWS), ("Superficies", {**SURFS, **SURFACE_SHAPES}), ("Esculpir", SCULPTS), ("Masas propias de blob y carve", MASSES), ("Funciones", FUNCS)):
        out += [f"## {title}", ""]
        for e in table.values():
            out += [f"### `{e.name}`", f"{e.doc}.", ""]
            if e.fields:
                out += ["| Campo | Qué es | |", "|---|---|---|"]
                for f in e.fields:
                    kind = KINDS[f.kind] if f.kind != "word" else " o ".join(f"`{w}`" for w in f.words)
                    flags = "; ".join([*(["obligatorio"] if f.required else []), *(["sin nombre"] if f.bare else []),
                                       *([f"por defecto {f.default}"] if f.kind != "flag" and f.default not in (None, "") else [])])
                    out.append(f"| `{f.name}` | {f.doc}. {kind[0].upper() + kind[1:]} | {flags} |")
                out.append("")
            if e.faces:
                out += [("Tramos: " if e.group == "draw" else "Caras: ") + "; ".join(f"`{k}`, {v}" for k, v in e.faces.items()) + ".", ""]
            out += ["```", e.example, "```", ""]
    return "\n".join(out).rstrip() + "\n"
