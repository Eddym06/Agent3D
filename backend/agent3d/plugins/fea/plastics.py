"""Cuánto tira cada plástico al enfriarse, y de dónde sale el dato.

El tirón es lo que dilata en el plano de la capa por los grados que baja desde que se pone rígido. En el nailon esa temperatura es la de cristalizar.
Las fibras frenan la dilatación: en los tres plásticos con medidas de los dos (ABS, PETG y nailon) la dejan en torno a un tercio.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PARTS = "https://doi.org/10.1016/j.rcim.2017.09.007"  # ABS: 33 tamaños de barras y placas, escaneados
PLA_PARTS = "https://escholarship.org/uc/item/4hz237sk"  # PLA: ocho barras escaneadas
PLATES = "https://patents.google.com/patent/US11718732B2/en"  # La misma pared en ABS, nailon PA12 y con fibras, medida con calibre
FIBRE = "https://www.mdpi.com/1996-1944/15/8/2764"  # Dilatación de ABS, PETG y PC, solos y con fibra
NYLON = "https://www.mdpi.com/1996-1944/17/18/4668"  # Dilatación de nailon, solo y con fibra
ONYX = "https://www.mdpi.com/2073-4360/13/21/3637"  # Nailon con fibra de carbono a ±45°
BAMBU = "https://www.additive-x.com/shop/mpattachments/file/viewonline/id/"  # Hojas de Bambu: temperatura a la que cristaliza cada uno
HIPS = "https://doi.org/10.3390/polym13213849"  # Simulación y medida de probetas de ABS y de ABS con HIPS
PC_ABS = "https://cdn.goengineer.com"  # Stratasys PC-ABS, hoja 0920a
ABS_CF = "https://www.stratasys.com"  # Stratasys ABS-CF10
ULTEM = "https://www.stratasys.com"  # Stratasys ULTEM 9085, hoja 0426a
ASA = "https://prod.stratasys.com/contentassets/6da978b5d061469987285d6d62171061/mds_fdm_asa_0824a.pdf"


@dataclass(frozen=True)
class Plastic:
    name: str
    expansion: float  # 1/K en el plano de la capa, media de lo largo y lo ancho del cordón
    sets: float  # °C a los que deja de fluir y empieza a tirar
    trust: str  # parts = comparado con piezas medidas; ratio = ajustado a una pieza medida frente al ABS; data = dilatación medida; guess = por parecido
    source: str
    note: str


PLASTICS: dict[str, Plastic] = {
    "pla": Plastic("PLA", 68e-6, 60, "parts", PLA_PARTS, "Comparado con barras de PLA de 140 y 170 mm impresas y escaneadas por otros."),
    "petg": Plastic("PETG", 65e-6, 78, "data", FIBRE, "Dilatación medida; no se encontró ninguna pieza de PETG con su deformación medida."),
    "abs": Plastic("ABS", 90e-6, 105, "parts", PARTS, "Ajustado a 33 tamaños de piezas de ABS impresas y escaneadas por otros."),
    "asa": Plastic("ASA", 85e-6, 108, "data", ASA, "Dilatación de la hoja del fabricante; sin piezas medidas."),
    "pc": Plastic("PC", 62e-6, 149, "data", FIBRE, "Dilatación medida; sin piezas medidas."),
    "nylon": Plastic("Nailon", 118e-6, 151, "ratio", PLATES, "Ajustado a una sola pared de nailon PA12, que se curvó 3,1 mm donde la de ABS 1,5. El PA6 no está comprobado, y con humedad cambia."),
    "pla_cf": Plastic("PLA con fibra", 23e-6, 60, "guess", FIBRE, "No hay medidas: se supone que la fibra reduce la dilatación a un tercio, como en ABS, PETG y nailon."),
    "petg_cf": Plastic("PETG con fibra", 23e-6, 76, "data", FIBRE, "Dilatación medida con un 30 % de fibra de vidrio y cordón grueso. Con menos fibra se curvará más."),
    "abs_cf": Plastic("ABS con fibra", 29e-6, 107, "data", FIBRE, "Dilatación medida con un 20 % de fibra de carbono y cordón grueso."),
    "nylon_cf": Plastic("Nailon con fibra", 36e-6, 151, "data", ONYX, "Dilatación medida a ±45°. En otra prueba, las fibras dejaron la deformación del PA12 entre un 10 y un 65 % según cuál y cuánta."),
    "pc_abs": Plastic("PC-ABS", 73e-6, 109, "data", PC_ABS, "Dilatación de la hoja de Stratasys; sin piezas medidas."),
    "pctg": Plastic("PCTG", 65e-6, 76, "guess", FIBRE, "Sin medidas: se toma la dilatación del PETG, que es de la misma familia."),
    "pei": Plastic("PEI (Ultem 9085)", 45e-6, 177, "data", ULTEM, "Dilatación medida por Stratasys en piezas impresas; sin su deformación medida."),
    "pa6_cf": Plastic("Nailon PA6 con carbono", 36e-6, 183, "guess", ONYX, "Dilatación medida en Onyx, un nailon con carbono; cristaliza a 183 °C según la hoja del PA6-GF de Bambu."),
    "pa6_gf": Plastic("Nailon PA6 con vidrio", 36e-6, 183, "guess", BAMBU + "886", "Se supone que el vidrio frena tanto como el carbono; cristaliza a 183 °C según la hoja de Bambu."),
    "pa12_cf": Plastic("Nailon PA12 con carbono", 36e-6, 151, "guess", ONYX, "Dilatación medida en Onyx, que es otro nailon con carbono."),
    "paht_cf": Plastic("PAHT-CF", 36e-6, 140, "guess", ONYX, "Dilatación medida en Onyx, que es otro nailon con carbono."),
    "pet_cf": Plastic("PET con carbono", 23e-6, 130, "guess", BAMBU + "593", "Sin medidas: se toma la dilatación del PETG con fibra; cristaliza a 130 °C según la hoja de Bambu."),
    "hips": Plastic("HIPS", 67e-6, 100, "guess", HIPS, "Dilatación y temperatura que usó un estudio de piezas de ABS con HIPS; no hay ninguna pieza solo de HIPS medida."),
    "ppa_cf": Plastic("PPA con carbono", 36e-6, 178, "guess", BAMBU + "916", "Sin medidas: se toma la dilatación del nailon con carbono; cristaliza a 178 °C según la hoja de Bambu."),
}
_FIBRE = re.compile(r"\b(cf|gf)\d*\b|[- _](cf|gf)|fibra|fiber|fibre|carbon|onyx", re.IGNORECASE)


def pull(plastic: str, air: float) -> float:
    """Lo que encoge ya rígido, en tanto por uno."""
    p = PLASTICS[plastic]
    return p.expansion * max(p.sets - air, 3.0)


def guess(family: str | None, name: str) -> str | None:
    """Cuál de estos es un material del proyecto, por su familia y su nombre. None si no está."""
    if family is None:
        return None
    filled = f"{family}_cf"
    return filled if filled in PLASTICS and _FIBRE.search(name) else family if family in PLASTICS else None
