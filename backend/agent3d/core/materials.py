"""Catálogo de materiales. Valores nominales a 20 °C: sirven para comparar, no para certificar.

Metales: valores típicos de hojas de datos públicas (EN 10025, EN 573/755, EN 10088).
Plásticos: hojas de fabricantes; en piezas impresas la resistencia real depende de la orientación,
el relleno y la adhesión entre capas, y suele ser menor.
"""

from __future__ import annotations

import re

from .models import Material

_T = "Valor nominal típico"
_P = "Valor nominal de probeta maciza; una pieza impresa resiste menos, sobre todo entre capas"


def _m(id: str, name: str, density: float, color: str, rough: float, metal: float, mu: float, E: float,
       nu: float, sy: float | None, su: float | None, source: str) -> Material:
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
        _m("pom", "POM (acetal)", 1410, "#f0efe9", 0.45, 0, 0.2, 2800, 0.37, 65, 70, _T),
        _m("rubber", "Caucho NBR 70", 1200, "#1f2123", 0.85, 0, 0.9, 6, 0.49, None, 15,
           _T + "; elástico no lineal"),
        _m("plywood", "Contrachapado de abedul", 680, "#c9a877", 0.8, 0, 0.4, 9000, 0.3, None, 40,
           _T + "; anisótropo, aquí se trata como isótropo"),
    ]
}


def family(material: str | None) -> str | None:
    """A qué material del catálogo se parece. Los que vienen de un CAD lo llevan delante: `stainless__aisi_316l`."""
    return material.split("__", 1)[0] if material else None


# Palabras de los nombres de material de los CAD, en orden: «Cast Stainless Steel» es inoxidable antes que acero o fundición.
_WORDS = (("stainless", r"stainless|inoxidable|\binox|aisi 3\d\d|\b1\.4\d{3}"), ("cast_iron", r"cast iron|(gray|grey|ductile|malleable) .*iron|fundici|hierro (gris|colado)"),
          ("aluminum", r"alum|\b[1-7]\d{3}[- ]?(t\d|o\b|h\d)"), ("brass", r"brass|lat[oó]n|bronze|bronce"), ("steel", r"steel|acero"), ("petg", r"\bpetg?\b"), ("pla", r"\bpla\b"), ("abs", r"\babs\b"),
          ("nylon", r"nylon|nail[oó]n|\bpa ?(6|11|12|66)\b|poliamid"), ("tpu", r"\btp[ue]\b"), ("pom", r"\bpom\b|acetal|delrin"), ("rubber", r"rubber|caucho|goma|neopren|silicon|nbr|epdm"),
          ("plywood", r"plywood|contrachapado"))


def recognise(name: str, density: float | None = None, yield_strength: float | None = None) -> str | None:
    """Material del catálogo que mejor lo representa al fresar, imprimir o avisar de riesgos; None si no hay ninguno parecido. Sus números propios se conservan aparte."""
    found = next((k for k, pattern in _WORDS if re.search(pattern, name, re.IGNORECASE)), None)
    if found and density and not 0.75 < density / CATALOG[found].density < 1.33:
        return None  # El nombre dice una cosa y el peso otra.
    return "steel_hard" if found == "steel" and (yield_strength or 0) >= 450 else found


def default_materials() -> dict[str, Material]:
    return {k: v.model_copy() for k, v in CATALOG.items()}


# Alargamiento uniforme (hasta la resistencia última) que se supone al calcular con plasticidad. Valores típicos:
# aceros y latón, de sus normas de producto; plásticos, de hojas de fabricantes con probeta maciza.
UNIFORM_ELONGATION = {"steel": 0.18, "steel_hard": 0.07, "stainless": 0.35, "aluminum": 0.08, "brass": 0.12,
                      "pla": 0.02, "petg": 0.035, "abs": 0.025, "nylon": 0.08, "pom": 0.10}
# Se imprimen en capas: resisten menos en la dirección que las separa.
PRINTED = ("pla", "petg", "abs", "nylon", "tpu")
# Se estiran mucho y no siguen una recta: necesitan el modelo hiperelástico.
ELASTOMERS = ("tpu", "rubber")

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
    "pom": {"conductivity": 0.31, "expansion": 110e-6, "specific_heat": 1460.0, "softening": 110.0,
            "source": "POM (acetal) de fabricante: k≈0,31 W/m·K, α≈110·10⁻⁶ 1/K, cp≈1460 J/kg·K; HDT≈110 °C."},
    "rubber": {"conductivity": 0.20, "expansion": 180e-6, "specific_heat": 1400.0, "softening": 100.0,
               "source": "Caucho NBR 70 típico: k≈0,20 W/m·K, α≈180·10⁻⁶ 1/K, cp≈1400 J/kg·K; se degrada hacia 100 °C."},
    "plywood": {"conductivity": 0.13, "expansion": 12e-6, "specific_heat": 1600.0, "softening": 100.0,
                "source": "Contrachapado de abedul: k≈0,13 W/m·K de media (anisótropo), α≈12·10⁻⁶ 1/K efectivo, cp≈1600 J/kg·K; la resina se ablanda hacia 100 °C."},
}


def thermal_of(material: str | None, name: str | None = None) -> dict[str, float | str] | None:
    """Propiedades térmicas de la familia del material, o None si no está en la tabla."""
    key = family(material)
    if key in THERMAL:
        return dict(THERMAL[key])
    found = recognise(name or "", None, None) if name else None
    return dict(THERMAL[found]) if found in THERMAL else None
