"""Qué herramientas ve la IA. Los comandos no cambian: aquí varios se juntan en una herramienta y se elige con `do`.

Lo que no está en GROUPS sigue siendo una herramienta propia. Los nombres antiguos (parts_move) se siguen aceptando.
"""

from __future__ import annotations


def _group(title: str, area: str, actions: str, **renamed: str) -> tuple[str, dict[str, str]]:
    """`actions` son verbos de `area`; `renamed` son los que se llaman de otra forma o vienen de otra área."""
    return title, {**{a: f"{area}.{a}" for a in actions.split()}, **renamed}


GROUPS: dict[str, tuple[str, dict[str, str]]] = {
    "project_file": _group("Abrir, guardar y nombrar proyectos", "project", "list_files open new save rename recover"),
    "project_history": _group("Deshacer, rehacer y puntos de control", "project", "undo redo checkpoint restore"),
    "import_file": _group("Importar STEP, STL, 3MF o SolidWorks", "import", "step mesh mesh_info", find_cad="cad.find", solidworks="cad.convert"),
    "parts_edit": _group("Nombre, color, material, acabado y visibilidad de piezas", "parts", "rename isolate show_all",
                         color="parts.set_color", material="parts.set_material", finish="parts.set_finish", density="parts.set_density", visible="parts.set_visible", lock="parts.set_locked"),
    "parts_place": _group("Mover y encajar piezas", "parts", "move snap snap_preview set_home", drop="parts.drop_to_plane", reset="parts.reset_pose"),
    "groups": _group("Grupos de piezas", "groups", "create move rename dissolve"),
    "view": _group("Lo que la persona ve: encuadre, corte, selección y aspecto", "view", "look section select set", say="agent.say"),
    "phone": _group("Ver el montaje con la cámara del móvil, sobre una mesa", "phone", "open close"),
    "measure": _group("Medir y listar caras y aristas", "measure", "take entities add list update delete"),
    "annotations": _group("Notas sobre las piezas", "annotations", "add draw edit delete show list read"),
    "photos": _group("Fotos del objeto real que se copia: compararlas con el modelo, su cámara y su escala", "photos", "add list look set review remove"),
    "joints": _group("Juntas: crear, cambiar y posicionar", "joints", "create update delete list suggest import set_value reach hold reset fix_hardware couple clutch"),
    "motion_results": _group("Simulaciones guardadas", "motion", "playback apply", list="motion.list_runs", get="motion.get_result",
                             series="motion.get_series", poses="motion.get_poses", delete="motion.delete_run"),
    "motion_live": _group("Física en vivo", "motion", "", start="motion.live_start", control="motion.live_control", drive="motion.live_drive",
                          pull="motion.live_pull", release="motion.live_release", read="motion.live_read", apply="motion.live_apply"),
    "steps": _group("Pasos de armado y lista de materiales", "steps", "list create update delete reorder propose verify show bom"),
    "guide": _group("Guía de construcción", "guide", "get read set_intro set_purchase propose assign accept mark issue illustrate show"),
    "making": _group("Cómo se fabrica cada pieza", "making", "get set_process set_operations show"),
    "hands": _group("Manos que arman", "hands", "plan preview", show="hands.set_visible"),
    "gestures": _group("Gestos grabados por la persona", "gestures",
                       "list get status plan tools open trim update assign delete import export export_dataset install_model"),
    "cables": _group("Cables", "cables", "create lay_circuit update delete list check show set_step add_point set_point remove_point"),
    "electronics": _group("Circuito y componentes", "electronics", "catalog get apply start read spice transient import_board board_check thermal figures"),
    "firmware": _group("Programas de las placas", "firmware", "set_program compile send", status="firmware.tools", install="firmware.install_tools"),
    "fea_study": _group("Estudio de resistencia: sujeciones y cargas", "fea", "set_fixture set_load remove_condition", create="fea.create_study",
                        update="fea.update_study", delete="fea.delete_study", duplicate="fea.duplicate_study", list="fea.list_studies"),
    "fea_results": _group("Resultados de resistencia", "fea", "probe show from_motion modes buckling thermal warp warp_measure", list="fea.list_results", get="fea.get_result", delete="fea.delete_result"),
    "fea_install": _group("Gmsh, CalculiX y emuladores", "fea", "", status="fea.tools", install="fea.install_tools", basics="basics.status", install_basics="basics.install"),
    "checks": _group("Requisitos que el diseño tiene que cumplir", "checks", "add update remove list run final not_needed"),
    "verify": _group("Verificación geométrica", "verify", "run accept", report="verify.get_report"),
    "safety": _group("Revisión de riesgos", "safety", "set_context review note", report="safety.get_report"),
    "fits": _group("Ajustes y probetas", "fits", "recommend check stack create_coupon remove_coupon record forget list"),
    "print_prepare": _group("Preparar la impresión", "print", "setup include parts profiles orient together layout programs slicer install_slicer"),
    "export": _group("Exportar", "export", "model outline"),
    "video": _group("Hacer un video del proyecto: vuelta, despiece, montaje, corte y movimiento", "video", "make"),
    "print_make": _group("Revisar, buscar la mejor opción y laminar", "print", "check explore options choose slice"),
    "print_simulator": _group("Simular la impresora y abrir en otro programa", "print", "simulate machine open"),
    "cnc": _group("Fresadora y láser simulados", "cnc", "simulate mill_program laser laser_program engrave engrave_remove machine"),
    "scenes": _group("Escenas de uso", "scenes", "list get create update delete put remove play example"),
    "demo": _group("Demo en vivo del conjunto", "scenes", "", open="scenes.demo", get="scenes.demo_get", edit="scenes.demo_edit",
                   press="scenes.demo_press", delete="scenes.demo_delete", places="scenes.places", save_place="scenes.place_save"),
    "shape_info": _group("Agujeros y lista de retoques", "shape", "holes changes"),
    "shape_edit": _group("Cambiar la forma de una pieza", "shape", "build edit_hole add_hole round_edges move_face split reapply"),
    "forge": _group("Diseñar piezas en texto con ForgeDown", "forge", "learn create read edit try fix lighten adopt"),
    "team": _group("Varias IA a la vez: quién hace qué, encajes, peticiones y entregas", "team", "join leave status plan ask answer deliver review wait"),
    "versions": _group("Versiones del diseño", "versions", "save list compare show restore edit delete"),
    "panels": _group("Paneles propios", "panels", "create update delete list read set"),
    "jobs": _group("Cálculos en segundo plano", "jobs", "wait get list cancel"),
}

# Se usan en pocos encargos y sus campos son muchos: salen con sus nombres y tipos, y la explicación se pide con do="help".
LIGHT = {"cables", "cnc", "demo", "fits", "gestures", "hands", "making", "motion_live", "panels", "photos", "print_make", "print_simulator", "scenes", "video"}

# Comando → (herramienta, do)
ALIASES: dict[str, tuple[str, str]] = {command: (tool, action) for tool, (_, actions) in GROUPS.items() for action, command in actions.items()}
