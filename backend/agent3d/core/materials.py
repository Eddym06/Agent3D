"""Catálogo de materiales. Valores nominales a 20 °C: sirven para comparar, no para certificar.

Metales: valores típicos de hojas de datos públicas (EN 10025, EN 573/755, EN 10088).
Plásticos: hojas de fabricantes; en piezas impresas la resistencia real depende de la orientación,
el relleno y la adhesión entre capas, y suele ser menor.
"""

from __future__ import annotations

import re

from .models import Material

_T = "Valor nominal típico"
_IMPRESA = "Probetas impresas macizas del fabricante, en el plano de la capa; Poisson supuesto, como el plástico sin fibra"
_P = "Valor nominal de probeta maciza; una pieza impresa resiste menos, sobre todo entre capas"


def _m(id: str, name: str, density: float, color: str, rough: float, metal: float, mu: float, E: float | None,
       nu: float | None, sy: float | None, su: float | None, source: str) -> Material:
    return Material(id=id, name=name, density=density, color=color, roughness=rough, metalness=metal, friction=mu,
                    young=E, poisson=nu, yield_strength=sy, ultimate_strength=su, source=source)


CATALOG: dict[str, Material] = {
    m.id: m
    for m in [
        _m("steel", "Acero S235", 7850, "#8c959c", 0.38, 0.9, 0.5, 210000, 0.30, 235, 360, _T),
        _m("steel_hard", "Acero 42CrMo4", 7850, "#5f676e", 0.32, 0.95, 0.5, 210000, 0.30, 650, 900, _T),
        _m("stainless", "Inoxidable 304", 7930, "#b4babf", 0.25, 1.0, 0.5, 193000, 0.29, 210, 520, _T),
        _m("aluminum", "Aluminio 6061-T6", 2700, "#c3c8cc", 0.42, 0.85, 0.45, 68900, 0.33, 276, 310, _T),
        _m("brass", "Latón CW614N", 8470, "#c2a14d", 0.3, 0.95, 0.35, 97000, 0.35, 200, 400, _T),
        _m("cast_iron", "Fundición gris GJL-250", 7200, "#4d5256", 0.75, 0.5, 0.4, 110000, 0.26, None, 250,
           _T + "; frágil, sin límite elástico definido"),
        _m("pla", "PLA", 1240, "#d8d5cc", 0.55, 0, 0.35, 3300, 0.36, 50, 55, _P),
        _m("petg", "PETG", 1270, "#6f9bb0", 0.35, 0, 0.35, 2050, 0.38, 47, 50, _P),
        _m("abs", "ABS", 1040, "#3b3f43", 0.6, 0, 0.35, 2200, 0.37, 40, 43, _P),
        _m("nylon", "Nailon PA12", 1010, "#e6e4dc", 0.6, 0, 0.3, 1700, 0.39, 45, 48, _P),
        _m("tpu", "TPU 95A", 1210, "#2c2f31", 0.7, 0, 0.7, 26, 0.48, None, 45,
           _P + "; elástico no lineal, el módulo solo vale para deformaciones pequeñas"),
        # Medidos en probetas impresas. La resistencia entre capas, en ACROSS.
        _m("asa", "ASA", 1130, "#4a4f45", 0.6, 0, 0.35, 2379, 0.37, 43.8, 43.8, f"{_IMPRESA}. Polymaker ASA; se toma como límite elástico la resistencia"),
        _m("pc", "Policarbonato (PC)", 1190, "#c9d3d8", 0.3, 0, 0.35, 2497, 0.37, 69.1, 69.1, f"{_IMPRESA}. PolyLite PC; se toma como límite elástico la resistencia"),
        _m("pc_abs", "PC-ABS", 1100, "#33373b", 0.55, 0, 0.35, 1835, 0.37, 39.9, 39.9, f"{_IMPRESA}. Polymaker PC-ABS; se toma como límite elástico la resistencia"),
        _m("pctg", "PCTG", 1230, "#8fb3bf", 0.35, 0, 0.35, 1810, 0.38, 44, 44, f"{_IMPRESA}. Essentium PCTG; se toma como límite elástico la resistencia"),
        _m("pp", "Polipropileno (PP)", 900, "#e4e6e2", 0.55, 0, 0.3, 541, 0.42, 15.5, 15.5, f"{_IMPRESA}. Ultrafuse PP; la densidad es la típica del PP; se toma como límite elástico la resistencia"),
        _m("pei", "PEI (Ultem 9085)", 1270, "#b98a3a", 0.45, 0, 0.35, 2520, 0.37, 69.2, 69.2, f"{_IMPRESA}. Stratasys ULTEM 9085; densidad típica. Exige una máquina de alta temperatura"),
        _m("pla_cf", "PLA con fibra de carbono", 1220, "#2f3236", 0.8, 0, 0.35, 2790, 0.36, None, 38, f"{_IMPRESA}. Bambu PLA-CF"),
        _m("petg_cf", "PETG con fibra de carbono", 1230, "#30363a", 0.8, 0, 0.35, 2460, 0.38, None, 35, f"{_IMPRESA}. Bambu PETG-CF: la hoja anterior daba 59 MPa y se usa la nueva, que es menor; densidad de otra marca"),
        _m("abs_cf", "ABS con fibra de carbono", 1097, "#2b2e31", 0.8, 0, 0.35, 3342, 0.37, None, 37.7, f"{_IMPRESA}. Stratasys ABS-CF10"),
        _m("pa6_cf", "Nailon PA6 con fibra de carbono", 1170, "#26292c", 0.8, 0, 0.3, 2508, 0.39, None, 54.7, f"{_IMPRESA}. Fiberon PA6-CF20, ya húmedo; recién secado da 8637 y 109 MPa"),
        _m("pa6_gf", "Nailon PA6 con fibra de vidrio", 1200, "#5b6166", 0.75, 0, 0.3, 1794, 0.39, None, 40.2, f"{_IMPRESA}. Fiberon PA6-GF25, ya húmedo; recién secado da 5357 y 80 MPa"),
        _m("pa12_cf", "Nailon PA12 con fibra de carbono", 1060, "#292c2f", 0.8, 0, 0.3, 3132, 0.39, None, 71.7, f"{_IMPRESA}. Fiberon PA12-CF10 recocido y ya húmedo"),
        _m("paht_cf", "PAHT-CF (nailon de alta temperatura)", 1060, "#25282b", 0.8, 0, 0.3, 3860, 0.39, None, 92, f"{_IMPRESA}. Bambu PAHT-CF, seco: con humedad baja"),
        _m("pet_cf", "PET con fibra de carbono", 1290, "#24272a", 0.8, 0, 0.35, 4730, 0.38, None, 74, f"{_IMPRESA}. Bambu PET-CF"),
        _m("ppa_cf", "PPA con fibra de carbono", 1250, "#222528", 0.8, 0, 0.3, 11800, 0.39, None, 168, f"{_IMPRESA}. Bambu PPA-CF, seco y con la cabina a 110 °C: en una impresora corriente saldrá menos"),
        _m("pps_cf", "PPS con fibra de carbono", 1260, "#202326", 0.8, 0, 0.35, 8230, 0.38, None, 87, f"{_IMPRESA}. Bambu PPS-CF"),
        _m("pom", "POM (acetal)", 1410, "#f0efe9", 0.45, 0, 0.2, 2800, 0.37, 65, 70, _T),
        _m("rubber", "Caucho NBR 70", 1200, "#1f2123", 0.85, 0, 0.9, 6, 0.49, None, 15,
           _T + "; elástico no lineal"),
        _m("silicone", "Silicona 50 Shore A", 1130, "#d9dcd8", 0.6, 0, 0.5, 2.5, 0.49, None, 9.4,
           "Densidad y rotura: Wacker ELASTOSIL LR 3043/50 (ISO 37). Módulo calculado de su dureza con la relación de Gent (1958), no medido; "
           "Poisson entre 0,47 y 0,49 (AZoM). Fricción sin dato fiable: valor neutro. Elástico no lineal"),
        _m("glass", "Vidrio plano sodocálcico", 2500, "#cfe3e0", 0.08, 0, 0.5, 70000, 0.20, None, 45,
           "AGC Planibel (EN 572): la resistencia es la característica a flexión del vidrio recocido, sin templar; una raya o una carga mantenida la bajan mucho. "
           "Fricción sin dato fiable: valor neutro. Frágil"),
        _m("acrylic", "Acrílico (PMMA)", 1190, "#dfe9ee", 0.1, 0, 0.45, 3300, 0.37, None, 72,
           "PLEXIGLAS XT, ISO 527; en plancha colada llega a 80 MPa. Fricción de acero sobre acrílico. Frágil, sin límite elástico definido"),
        # Flexibles y distintos en cada dirección: lo que nadie ha medido como si fueran un sólido se queda vacío, y los cálculos lo dicen.
        _m("leather", "Cuero vacuno curtido vegetal", 610, "#8a5a3a", 0.7, 0, 0.5, 36, None, None, 8.4,
           "Media de nueve muestras de tres pieles, ensayadas con ISO 2420 y 3376 (Materials 2021, doi 10.3390/ma14081894 en PMC8070376): de 24 a 53 MPa de rigidez y de 5,6 a 11,5 de rotura "
           "según la zona de la piel. Poisson vacío: medido sale 0,6 o más (PMC9331295), imposible en un sólido igual en todas direcciones. Fricción sin dato fiable: valor neutro"),
        _m("nylon_woven", "Nailon tejido (cinta)", 820, "#2b2f36", 0.8, 0, 0.5, None, None, None, 290,
           "Calculado con el ancho, el grosor medio, el peso y la rotura mínima de 16 cintas de la norma MIL-W-4088 (tabla de Bally Ribbon Mills): cuenta el aire entre los hilos y vale solo a lo largo de la cinta. "
           "Young y Poisson vacíos: sin fuente fiable. Fricción sin dato fiable: valor neutro"),
        _m("cotton", "Algodón tejido (loneta)", 600, "#d8cdb4", 0.95, 0, 0.5, None, None, None, 45,
           "Densidad con el aire entre los hilos: cuatro telas lisas de 550 a 640 kg/m³ (arXiv 1304.6714). Rotura calculada con ella y con los mínimos por trama de seis telas Ventile (ISO 13934-1): de 37 a 56 MPa. "
           "Young y Poisson vacíos: sin fuente fiable. Fricción sin dato fiable: valor neutro"),
        _m("plywood", "Contrachapado de abedul", 680, "#c9a877", 0.8, 0, 0.4, 9000, 0.3, None, 40,
           _T + "; anisótropo, aquí se trata como isótropo"),
    ]
}


# Para qué sirve cada uno, por grupos. Lo lee la IA en la ayuda de ForgeDown: pocas palabras. Vacío = basta con el grupo.
USES: dict[str, dict[str, str]] = {
    "goma": {"rubber": "juntas y correas", "silicone": "sellos, ventosas y piel", "tpu": "flexible impreso"},
    "tela y piel": {"leather": "", "nylon_woven": "cintas", "cotton": "lona"},
    "transparente": {"acrylic": "lentes y tapas", "glass": "", "pc": "visores fuertes"},
    "metal": {"steel": "ejes y tornillos", "steel_hard": "piñones", "stainless": "agua", "aluminum": "ligero", "brass": "casquillos", "cast_iron": "bancadas"},
    "plástico impreso": {"pla": "", "petg": "", "abs": "", "asa": "sol", "pctg": "", "pc_abs": "", "pp": "bisagras", "nylon": "roce", "pei": "calor"},
    "plástico macizo y madera": {"pom": "engranajes", "plywood": "tableros"},
    "con fibra, rígidos": {k: "" for k in ("pla_cf", "petg_cf", "abs_cf", "pa6_cf", "pa6_gf", "pa12_cf", "paht_cf", "pet_cf", "ppa_cf", "pps_cf")},
}


def family(material: str | None) -> str | None:
    """A qué material del catálogo se parece. Los que vienen de un CAD lo llevan delante: `stainless__aisi_316l`."""
    return material.split("__", 1)[0] if material else None


# Palabras de los nombres de material de los CAD, en orden: «Cast Stainless Steel» es inoxidable antes que acero o fundición.
_GF, _FILLED = r"[^,;]*(\bgf\d*\b|glass|vidrio)", r"[^,;]*(\b[cg]f\d*\b|carbon|fibra|fib(er|re)|glass|vidrio)"
_WORDS = (("pa6_gf", r"\bpa ?6\b" + _GF), ("pa12_cf", r"\bpa ?(612|12)\b" + _FILLED), ("paht_cf", r"\bpaht\b"), ("pa6_cf", r"(\bpa ?6?\b|nylon|nail[oó]n|poliamid)" + _FILLED), ("ppa_cf", r"\bppa\b" + _FILLED),
          ("pps_cf", r"\bpps\b" + _FILLED), ("petg_cf", r"\bpetg\b" + _FILLED), ("pet_cf", r"\bpet\b" + _FILLED), ("pla_cf", r"\bpla\b" + _FILLED), ("pc_abs", r"\bpc[ /+_-]*abs\b"), ("abs_cf", r"\babs\b" + _FILLED),
          ("asa", r"\basa\b"), ("pctg", r"\bpctg\b"), ("pei", r"\bpei\b|ultem"), ("pp", r"\bpp\b|polipropilen|polypropylen"), ("pc", r"\bpc\b|policarbonat|polycarbonat"),
          ("stainless", r"stainless|inoxidable|\binox|aisi 3\d\d|\b1\.4\d{3}"), ("cast_iron", r"cast iron|(gray|grey|ductile|malleable) .*iron|fundici|hierro (gris|colado)"),
          ("aluminum", r"alum|\b[1-7]\d{3}[- ]?(t\d|o\b|h\d)"), ("brass", r"brass|lat[oó]n|bronze|bronce"), ("steel", r"steel|acero"), ("petg", r"\bpetg?\b"), ("pla", r"\bpla\b"), ("abs", r"\babs\b"),
          ("nylon_woven", r"cordura|webbing|(nylon|nail[oó]n).*(web|strap|fabric|cloth|woven|tejid|cinta|tela)|(cinta|tejido|tela)\b.*nail[oó]n"), ("leather", r"\bleather\b|\bcuero\b"),
          ("cotton", r"\bcotton\b|algod[oó]n|\bcanvas\b"),
          ("nylon", r"nylon|nail[oó]n|\bpa ?(6|11|12|66)?\b|poliamid"), ("tpu", r"\btp[ue]\b"), ("pom", r"\bpom\b|acetal|delrin"), ("silicone", r"silicon[ae]\b|\bvmq\b|\blsr\b"), ("rubber", r"rubber|caucho|goma|neopren|nbr|epdm"),
          ("acrylic", r"acr[iíy]lic|\bpmma\b|metacrilato|plexiglas|perspex"), ("glass", r"^(?!.*(fib|fill|refor|carga)).*(\bglass\b|vidrio)"),
          ("plywood", r"plywood|contrachapado"))


def recognise(name: str, density: float | None = None, yield_strength: float | None = None) -> str | None:
    """Material del catálogo que mejor lo representa al fresar, imprimir o avisar de riesgos; None si no hay ninguno parecido. Sus números propios se conservan aparte."""
    found = next((k for k, pattern in _WORDS if re.search(pattern, name.replace("_", " "), re.IGNORECASE)), None)
    if found and density and not 0.75 < density / CATALOG[found].density < 1.33:
        return None  # El nombre dice una cosa y el peso otra.
    return "steel_hard" if found == "steel" and (yield_strength or 0) >= 450 else found


def default_materials() -> dict[str, Material]:
    return {k: v.model_copy() for k, v in CATALOG.items()}


# Alargamiento uniforme (hasta la resistencia última) que se supone al calcular con plasticidad. Valores típicos:
# aceros y latón, de sus normas de producto; plásticos, de hojas de fabricantes con probeta maciza.
UNIFORM_ELONGATION = {"steel": 0.18, "steel_hard": 0.07, "stainless": 0.35, "aluminum": 0.08, "brass": 0.12,
                      "pla": 0.02, "petg": 0.035, "abs": 0.025, "asa": 0.025, "nylon": 0.08, "pom": 0.10}
# Se imprimen en capas: resisten menos en la dirección que las separa.
PRINTED = ("pla", "petg", "abs", "asa", "pc", "pc_abs", "pctg", "pp", "nylon", "tpu", "pei", "pla_cf", "petg_cf", "abs_cf", "pa6_cf", "pa6_gf", "pa12_cf", "paht_cf", "pet_cf", "ppa_cf", "pps_cf")
# Resistencia entre capas (MPa) de las mismas probetas impresas: se tira de una puesta de pie. Una impresión propia puede dar menos.
ACROSS: dict[str, tuple[float, str]] = {
    "asa": (32, "https://wiki.polymaker.com"), "pc": (52.8, "https://wiki.polymaker.com"), "pc_abs": (22.9, "https://wiki.polymaker.com"),
    "pp": (9.0, "https://www.matterhackers.com/r/2Nvck2"), "pei": (39.4, "https://www.stratasys.com"), "abs_cf": (21.2, "https://www.stratasys.com"),
    "pla_cf": (26, "https://bambulab.com"), "petg_cf": (29, "https://polyalkemi.no/wp-content/uploads/2023/08/Bambu_PETG-CF_Technical_Data_Sheet_V2.pdf"),
    "pa6_cf": (25.5, "https://fiberon.polymaker.com/material-comparison"), "pa6_gf": (26.3, "https://fiberon.polymaker.com/material-comparison"),
    "pa12_cf": (42.1, "https://fiberon.polymaker.com/material-comparison"),
    "paht_cf": (47, "https://uwaterloo.ca/rapid-prototyping-centre/sites/default/files/uploads/documents/bambu_paht-cf_technical_data_sheet_v2.pdf"),
    "pet_cf": (35, "https://cdn.shopify.com/s/files/1/0224/5205/files/Bambu_PET-CF_Technical_Data_Sheet.pdf"),
    "ppa_cf": (57, "https://www.additive-x.com/shop/mpattachments/file/viewonline/id/916"), "pps_cf": (24, "https://www.additive-x.com/shop/mpattachments/file/viewonline/id/918"),
}
# Se estiran mucho y no siguen una recta: necesitan el modelo hiperelástico.
ELASTOMERS = ("tpu", "rubber", "silicone")
# Tienen huecos o fibras y ceden distinto en cada dirección: sin rigidez de sólido fiable, no se calculan.
CLOTH = ("leather", "nylon_woven", "cotton")

# Propiedades térmicas por familia: conductividad (W/m·K), dilatación (1/K), calor específico (J/kg·K)
# y temperatura a la que se ablanda (°C). Valores nominales típicos a 20 °C, no de un lote concreto.
# En un plástico impreso la conductividad real es menor que la maciza y depende de la dirección y el relleno.
THERMAL: dict[str, dict[str, float | str]] = {
    "steel": {"conductivity": 50.0, "expansion": 12e-6, "specific_heat": 490.0, "softening": 500.0,
              "source": "Acero al carbono S235 (EN 10025) y tablas de aceros: k≈50 W/m·K, α≈12·10⁻⁶ 1/K, cp≈490 J/kg·K; pierde resistencia apreciable hacia 500 °C."},
    "steel_hard": {"conductivity": 42.0, "expansion": 11.5e-6, "specific_heat": 460.0, "softening": 400.0,
                   "source": "Acero aleado 42CrMo4: k≈42 W/m·K, α≈11,5·10⁻⁶ 1/K, cp≈460 J/kg·K; el revenido pierde dureza hacia 400 °C."},
    "stainless": {"conductivity": 16.0, "expansion": 17e-6, "specific_heat": 500.0, "softening": 550.0,
                  "source": "Inoxidable AISI 304: k≈16 W/m·K, α≈17·10⁻⁶ 1/K, cp≈500 J/kg·K; la resistencia cae de forma apreciable hacia 550 °C."},
    "aluminum": {"conductivity": 167.0, "expansion": 23.6e-6, "specific_heat": 896.0, "softening": 150.0,
                 "source": "Aluminio 6061-T6: k≈167 W/m·K, α≈23,6·10⁻⁶ 1/K, cp≈896 J/kg·K; el T6 sobreenvejece y se ablanda por encima de 150 °C."},
    "brass": {"conductivity": 120.0, "expansion": 19e-6, "specific_heat": 380.0, "softening": 200.0,
              "source": "Latón CW614N: k≈120 W/m·K, α≈19·10⁻⁶ 1/K, cp≈380 J/kg·K; pierde temple hacia 200 °C."},
    "cast_iron": {"conductivity": 45.0, "expansion": 11e-6, "specific_heat": 460.0, "softening": 400.0,
                  "source": "Fundición gris GJL-250: k≈45 W/m·K, α≈11·10⁻⁶ 1/K, cp≈460 J/kg·K; propiedades estables hasta unos 400 °C."},
    "pla": {"conductivity": 0.13, "expansion": 68e-6, "specific_heat": 1800.0, "softening": 60.0,
            "source": "PLA de fabricante: k≈0,13 W/m·K, α≈68·10⁻⁶ 1/K, cp≈1800 J/kg·K; HDT≈55–60 °C. Impreso con relleno conduce menos y distinto por dirección."},
    "petg": {"conductivity": 0.20, "expansion": 65e-6, "specific_heat": 1200.0, "softening": 80.0,
             "source": "PETG de fabricante: k≈0,20 W/m·K, α≈65·10⁻⁶ 1/K, cp≈1200 J/kg·K; HDT≈75–80 °C. Impreso con relleno conduce menos y distinto por dirección."},
    "abs": {"conductivity": 0.18, "expansion": 90e-6, "specific_heat": 1400.0, "softening": 95.0,
            "source": "ABS de fabricante: k≈0,18 W/m·K, α≈90·10⁻⁶ 1/K, cp≈1400 J/kg·K; HDT≈90–100 °C. Impreso con relleno conduce menos y distinto por dirección."},
    "nylon": {"conductivity": 0.25, "expansion": 90e-6, "specific_heat": 1700.0, "softening": 120.0,
              "source": "Nailon PA12 de fabricante: k≈0,25 W/m·K, α≈90·10⁻⁶ 1/K, cp≈1700 J/kg·K; HDT≈110–130 °C. Impreso con relleno conduce menos y distinto por dirección."},
    "tpu": {"conductivity": 0.20, "expansion": 120e-6, "specific_heat": 1500.0, "softening": 80.0,
            "source": "TPU 95A de fabricante: k≈0,20 W/m·K, α≈120·10⁻⁶ 1/K, cp≈1500 J/kg·K; pierde rigidez hacia 80 °C."},
    "asa": {"conductivity": 0.18, "expansion": 85e-6, "specific_heat": 1400.0, "softening": 103.0,
            "source": "ASA: α≈85·10⁻⁶ 1/K (Stratasys) y HDT 103 °C (Polymaker). Conductividad y calor específico supuestos, como el ABS."},
    "pc": {"conductivity": 0.2, "expansion": 62e-6, "specific_heat": 1200.0, "softening": 111.0,
            "source": "PC: α≈62·10⁻⁶ 1/K medida en piezas impresas y HDT 111 °C (PolyLite PC). Conductividad y calor específico típicos del PC."},
    "pc_abs": {"conductivity": 0.19, "expansion": 73e-6, "specific_heat": 1300.0, "softening": 112.0,
            "source": "PC-ABS: α≈73·10⁻⁶ 1/K (Stratasys, ASTM E831) y HDT 112 °C (Polymaker). Conductividad y calor específico supuestos, entre el PC y el ABS."},
    "pei": {"conductivity": 0.21, "expansion": 45e-6, "specific_heat": 1200.0, "softening": 177.0,
            "source": "ULTEM 9085 (Stratasys): k≈0,21 W/m·K, α≈45·10⁻⁶ 1/K, HDT 177 °C. Calor específico supuesto."},
    "abs_cf": {"conductivity": 0.18, "expansion": 19e-6, "specific_heat": 1400.0, "softening": 100.0,
            "source": "Stratasys ABS-CF10: α 19·10⁻⁶ 1/K en el plano de la capa y 76 entre capas; HDT 100 °C. Conductividad y calor específico supuestos, como el plástico sin fibra."},
    "petg_cf": {"conductivity": 0.2, "expansion": 23e-6, "specific_heat": 1200.0, "softening": 70.0,
            "source": "PETG con fibra: α≈23·10⁻⁶ 1/K medida con un 30 % de vidrio; HDT 70 °C. Conductividad y calor específico supuestos, como el plástico sin fibra."},
    "pa6_cf": {"conductivity": 0.25, "expansion": 36e-6, "specific_heat": 1700.0, "softening": 180.0,
            "source": "PA6 con carbono: α≈36·10⁻⁶ 1/K medida en Onyx a ±45°; se limita a 180 °C aunque la hoja da un HDT de 215 °C en seco. Conductividad y calor específico supuestos, como el plástico sin fibra."},
    "pa6_gf": {"conductivity": 0.25, "expansion": 36e-6, "specific_heat": 1700.0, "softening": 180.0,
            "source": "PA6 con vidrio: α supuesta igual que con carbono; HDT 182-191 °C en seco. Conductividad y calor específico supuestos, como el plástico sin fibra."},
    "pa12_cf": {"conductivity": 0.25, "expansion": 36e-6, "specific_heat": 1700.0, "softening": 131.0,
            "source": "PA12 con carbono: α supuesta como en Onyx; HDT 131 °C. Conductividad y calor específico supuestos, como el plástico sin fibra."},
    "paht_cf": {"conductivity": 0.25, "expansion": 36e-6, "specific_heat": 1700.0, "softening": 170.0,
            "source": "PAHT-CF: α supuesta como en Onyx; HDT 170 °C con más carga. Conductividad y calor específico supuestos, como el plástico sin fibra."},
    "pom": {"conductivity": 0.31, "expansion": 110e-6, "specific_heat": 1460.0, "softening": 110.0,
            "source": "POM (acetal) de fabricante: k≈0,31 W/m·K, α≈110·10⁻⁶ 1/K, cp≈1460 J/kg·K; HDT≈110 °C."},
    "rubber": {"conductivity": 0.20, "expansion": 180e-6, "specific_heat": 1400.0, "softening": 100.0,
               "source": "Caucho NBR 70 típico: k≈0,20 W/m·K, α≈180·10⁻⁶ 1/K, cp≈1400 J/kg·K; se degrada hacia 100 °C."},
    "silicone": {"conductivity": 0.20, "expansion": 275e-6, "specific_heat": 1175.0, "softening": 180.0,
                 "source": "Silicona: k 0,15-0,25 W/m·K y uso continuo hasta 180 °C (Wacker, «Solid and liquid silicone rubber»); α 250-300·10⁻⁶ 1/K y cp 1050-1300 J/kg·K (AZoM), de los que se toma el centro. No se ablanda: a partir de ahí envejece."},
    "glass": {"conductivity": 0.94, "expansion": 9e-6, "specific_heat": 720.0, "softening": 511.0,
              "source": "Vidrio sodocálcico: α 9·10⁻⁶ 1/K y cp 720 J/kg·K (AGC Planibel); k 0,937 W/m·K y punto de deformación 511 °C (Pilkington ATS-129). Se ablanda hacia 715-725 °C, pero recocido se rompe mucho antes si una zona se calienta más que otra."},
    "acrylic": {"conductivity": 0.19, "expansion": 70e-6, "specific_heat": 1470.0, "softening": 103.0,
                "source": "PLEXIGLAS XT: k 0,19 W/m·K, α 70·10⁻⁶ 1/K, cp 1470 J/kg·K y Vicat B50 103 °C. Para uso continuo, su fabricante da 70 °C."},
    "plywood": {"conductivity": 0.13, "expansion": 12e-6, "specific_heat": 1600.0, "softening": 100.0,
                "source": "Contrachapado de abedul: k≈0,13 W/m·K de media (anisótropo), α≈12·10⁻⁶ 1/K efectivo, cp≈1600 J/kg·K; la resina se ablanda hacia 100 °C."},
}


def stiffness_hint(material: str | None) -> str:
    """Qué hacer si a un material le falta la rigidez: en el catálogo solo pasa donde nadie la ha medido para un sólido."""
    if family(material) in CLOTH:
        return "Las telas y el cuero ceden distinto en cada dirección y no hay un dato fiable para tratarlos como un sólido. Calcula las piezas rígidas que los sujetan."
    return "Elige un material del catálogo o define sus propiedades."


def across_of(material: str | None) -> tuple[float, str] | None:
    """(MPa que aguanta entre capas, de dónde sale), solo si la hoja del fabricante lo mide."""
    return ACROSS.get(family(material) or "")


def thermal_of(material: str | None, name: str | None = None) -> dict[str, float | str] | None:
    """Propiedades térmicas de la familia del material, o None si no está en la tabla."""
    key = family(material)
    if key in THERMAL:
        return dict(THERMAL[key])
    found = recognise(name or "", None, None) if name else None
    return dict(THERMAL[found]) if found in THERMAL else None
