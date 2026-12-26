"""Piezas sueltas: cómo se comporta cada una, con sus cifras de hoja convertidas en parámetros.

Es una biblioteca de datos y cuentas, sin tocar el documento ni la física. Cada cifra dice de dónde sale o se marca
`assumed`. Lo que no se simula se dice en `NOT_SIMULATED`. Las temperaturas van en °C y las magnitudes en V, A, Ω, F, H y s.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ...core.errors import A3DError

K_B = 1.380649e-23
Q_E = 1.602176634e-19
ZERO_C = 273.15
DEFAULT_AMBIENT = 25.0
_SERIAL = 0


def _next_serial() -> int:
    global _SERIAL
    _SERIAL += 1
    return _SERIAL


def vt(temp_c: float = DEFAULT_AMBIENT) -> float:
    """Tensión térmica, V."""
    return K_B * (temp_c + ZERO_C) / Q_E


def _fig(value: Any, what: str, unit: str = "", source: str | None = None, assumed: bool = False) -> dict[str, Any]:
    if assumed == bool(source):
        raise ValueError(f"«{what}»: una cifra lleva `source` o `assumed`, no las dos ni ninguna")
    out: dict[str, Any] = {"value": value, "what": what, "unit": unit}
    if source:
        out["source"] = source
    else:
        out["assumed"] = True
    return out


# --- Fichas de cada clase de pieza -----------------------------------------------------------------

VISH_DIODE = "https://www.vishay.com/docs/81857/1n4148.pdf"
VISH_SCHOTTKY = "https://www.vishay.com/docs/88525/1n5817.pdf"
VISHAY_ZENER = "https://www.vishay.com/docs/85114/1n4728a.pdf"
LED_DATASHEET = "https://www.kingbrightusa.com/images/catalog/SPEC/WP7113SRD.pdf"
NPN_DATASHEET = "https://www.onsemi.com/pdf/datasheet/p2n2222a-d.pdf"
PNP_DATASHEET = "https://www.onsemi.com/pdf/datasheet/p2n2907a-d.pdf"
NMOS_DATASHEET = "https://www.onsemi.com/pdf/datasheet/2n7000-d.pdf"
PMOS_DATASHEET = "https://www.aosmd.com/res/datasheets/AO3401A.pdf"
SCR_DATASHEET = "https://www.vishay.com/docs/81235/2n5060.pdf"
TRIAC_DATASHEET = "https://www.st.com/resource/en/datasheet/bt136.pdf"
OPTO_DATASHEET = "https://www.vishay.com/docs/83751/pc817.pdf"
RELAY_DATASHEET = "https://www.circuitbasics.com/wp-content/uploads/2015/11/SRD-05VDC-SL-C-Datasheet.pdf"
OPAMP_DATASHEET = "https://www.ti.com/lit/ds/symlink/lm358.pdf"
COMP_DATASHEET = "https://www.ti.com/lit/ds/symlink/lm393.pdf"
REG_DATASHEET = "https://www.ti.com/lit/ds/symlink/lm7805.pdf"
HC_DATASHEET = "https://assets.nexperia.com/documents/data-sheet/74HC_HCT00.pdf"
DFF_DATASHEET = "https://assets.nexperia.com/documents/data-sheet/74HC_HCT74.pdf"
SR_DATASHEET = "https://assets.nexperia.com/documents/data-sheet/74HC_HCT595.pdf"


def _thermal(rth: float, tau: float, tmax: float = 125.0, pmax: float | None = None) -> dict[str, Any]:
    out = {
        "rth_ja": _fig(rth, "Resistencia térmica de la unión al aire", "K/W", assumed=True),
        "tau_s": _fig(tau, "Constante de tiempo térmica", "s", assumed=True),
        "tmax_c": _fig(tmax, "Temperatura máxima de la unión", "°C", assumed=True),
    }
    if pmax is not None:
        out["pmax_w"] = _fig(pmax, "Potencia máxima disipada", "W", assumed=True)
    return out


def _diode_figures(*, vf: float, if_vf: float, vrrm: float, ir: float, vr_ir: float, vz: float, iz: float,
                   cj: float, trr: float, if_max: float, source: str, n: float = 1.0, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    figs: dict[str, Any] = {
        "vf": _fig(vf, "Tensión directa a la corriente de prueba", "V", source=source),
        "if_vf": _fig(if_vf, "Corriente de prueba de la tensión directa", "A", source=source),
        "vrrm": _fig(vrrm, "Tensión inversa repetitiva máxima", "V", source=source),
        "ir": _fig(ir, "Corriente inversa de fuga", "A", source=source),
        "vr_ir": _fig(vr_ir, "Tensión a la que se mide la fuga inversa", "V", assumed=True),
        "vz": _fig(vz, "Tensión de avalancha o Zener", "V", assumed=True),
        "iz": _fig(iz, "Corriente de prueba en la avalancha", "A", assumed=True),
        "cj": _fig(cj, "Capacidad de unión a 0 V", "F", assumed=True),
        "trr": _fig(trr, "Tiempo de recuperación inversa", "s", source=source),
        "n": _fig(n, "Factor de idealidad de la unión", "", assumed=True),
        "if_max": _fig(if_max, "Corriente directa continua máxima", "A", assumed=True),
    }
    figs.update(_thermal(300.0, 1.0, 150.0, pmax=0.5))
    if extra:
        figs.update(extra)
    return figs


DEVICES: dict[str, dict[str, Any]] = {
    "resistor": {
        "name": "Resistencia", "failure": "open",
        "about": "Dos bornes. Disipa calor con su resistencia térmica; si se pasa de potencia se abre.",
        "pins": ("1", "2"),
        "figures": {
            "ohms": _fig(1000.0, "Resistencia", "Ω", assumed=True),
            "pmax_w": _fig(0.25, "Potencia máxima a 25 °C", "W", assumed=True),
            "vmax": _fig(200.0, "Tensión máxima de trabajo", "V", assumed=True),
            "tcr": _fig(1e-4, "Coeficiente de temperatura", "1/K", assumed=True),
            **_thermal(125.0, 30.0, 155.0),
        },
    },
    "capacitor": {
        "name": "Condensador", "failure": "short",
        "about": "Capacidad en serie con su ESR. Al pasarse de tensión puede perforarse y quedar en corto.",
        "pins": ("1", "2"),
        "figures": {
            "farads": _fig(1e-6, "Capacidad", "F", assumed=True),
            "esr": _fig(0.05, "Resistencia serie equivalente", "Ω", assumed=True),
            "vmax": _fig(50.0, "Tensión máxima", "V", assumed=True),
            "imax": _fig(0.2, "Corriente de rizo máxima", "A", assumed=True),
            "leak_ohms": _fig(1e9, "Resistencia de fuga", "Ω", assumed=True),
            **_thermal(50.0, 60.0, 105.0),
        },
    },
    "inductor": {
        "name": "Bobina", "failure": "open",
        "about": "Inductancia con su resistencia de cobre y saturación opcional. Al saturarse pierde inductancia.",
        "pins": ("1", "2"),
        "figures": {
            "henries": _fig(1e-3, "Inductancia", "H", assumed=True),
            "dcr": _fig(0.1, "Resistencia del cobre", "Ω", assumed=True),
            "isat": _fig(0.0, "Corriente de saturación; 0 = sin saturación", "A", assumed=True),
            "imax": _fig(1.0, "Corriente máxima", "A", assumed=True),
            "vmax": _fig(100.0, "Tensión máxima", "V", assumed=True),
            **_thermal(100.0, 60.0, 125.0),
        },
    },
    "potentiometer": {
        "name": "Potenciómetro", "failure": "open",
        "about": "Tres bornes: 1 y 3 son los extremos y 2 el cursor. La posición va de 0 a 1.",
        "pins": ("1", "2", "3"),
        "figures": {
            "ohms": _fig(10000.0, "Resistencia total", "Ω", assumed=True),
            "position": _fig(0.5, "Posición del cursor, de 0 a 1", "", assumed=True),
            "rmin": _fig(1e-3, "Resistencia mínima en un extremo", "Ω", assumed=True),
            "pmax_w": _fig(0.25, "Potencia máxima", "W", assumed=True),
            "vmax": _fig(200.0, "Tensión máxima", "V", assumed=True),
            **_thermal(125.0, 30.0, 155.0),
        },
    },
    "switch": {
        "name": "Interruptor", "failure": "open",
        "about": "Dos bornes. `closed` = 1 lo cierra. Cierra con una resistencia pequeña y abre con una muy grande.",
        "pins": ("1", "2"),
        "figures": {
            "closed": _fig(0, "1 cerrado, 0 abierto", "", assumed=True),
            "ron": _fig(0.05, "Resistencia cerrado", "Ω", assumed=True),
            "roff": _fig(1e9, "Resistencia abierto", "Ω", assumed=True),
            "imax": _fig(1.0, "Corriente máxima", "A", assumed=True),
            "vmax": _fig(50.0, "Tensión máxima", "V", assumed=True),
            **_thermal(150.0, 30.0, 155.0),
        },
    },
    "diode": {
        "name": "Diodo 1N4148", "failure": "short",
        "about": "Diodo de señal. La curva directa sale de `vf` a `if_vf`; la fuga de `ir`; la ruptura de `vz` e `iz`.",
        "pins": ("A", "K"),
        "figures": _diode_figures(vf=0.72, if_vf=0.01, vrrm=100.0, ir=25e-9, vr_ir=20.0, vz=100.0, iz=5e-6,
                                  cj=4e-12, trr=4e-9, if_max=0.2, source=VISH_DIODE),
    },
    "schottky": {
        "name": "Diodo Schottky 1N5819", "failure": "short",
        "about": "Diodo rápido de baja tensión directa. Casi sin recuperación inversa.",
        "pins": ("A", "K"),
        "figures": _diode_figures(vf=0.45, if_vf=1.0, vrrm=40.0, ir=0.5e-3, vr_ir=40.0, vz=45.0, iz=1e-3,
                                  cj=110e-12, trr=0.0, if_max=1.0, source=VISH_SCHOTTKY, n=1.05),
    },
    "zener": {
        "name": "Diodo Zener 1N4733A (5,1 V)", "failure": "short",
        "about": "Regula en inversa a `vz` con `iz`; la resistencia dinámica se aproxima con `rz`.",
        "pins": ("A", "K"),
        "figures": _diode_figures(vf=0.9, if_vf=0.01, vrrm=5.1, ir=10e-6, vr_ir=1.0, vz=5.1, iz=0.049,
                                  cj=100e-12, trr=0.0, if_max=0.5, source=VISHAY_ZENER, extra={
                                      "rz": _fig(7.0, "Impedancia dinámica a iz", "Ω", assumed=True),
                                      "pmax_w": _fig(1.0, "Potencia máxima", "W", assumed=True),
                                  }),
    },
    "led": {
        "name": "LED 5 mm", "failure": "open",
        "about": "Diodo emisor. `color` elige rojo, verde, amarillo, azul o blanco; el brillo sigue a la corriente.",
        "pins": ("A", "K"),
        "figures": _diode_figures(vf=2.0, if_vf=0.02, vrrm=5.0, ir=10e-6, vr_ir=5.0, vz=5.0, iz=1e-3,
                                  cj=20e-12, trr=0.0, if_max=0.03, source=LED_DATASHEET, n=2.2, extra={
                                      "color": _fig("red", "Color: red, green, yellow, blue o white", "", assumed=True),
                                      "if_nominal": _fig(0.02, "Corriente nominal", "A", assumed=True),
                                      "iv_mcd": _fig(100.0, "Intensidad luminosa a la corriente nominal", "mcd", assumed=True),
                                      "pmax_w": _fig(0.1, "Potencia máxima", "W", assumed=True),
                                  }),
    },
    "npn": {
        "name": "Transistor NPN 2N2222A", "failure": "short",
        "about": "Ebers-Moll sin resistencia serie ni efecto Early. Se satura y corta como el de verdad.",
        "pins": ("B", "C", "E"),
        "figures": {
            "polarity": _fig("N", "Tipo NPN", "", assumed=True),
            "vbe_on": _fig(0.7, "Tensión base-emisor en activa", "V", source=NPN_DATASHEET),
            "ic_vbe": _fig(0.01, "Corriente de colector en la prueba de vbe", "A", assumed=True),
            "hfe": _fig(200.0, "Ganancia de corriente continua", "", source=NPN_DATASHEET),
            "ic_hfe": _fig(0.01, "Corriente de colector de la prueba de hfe", "A", assumed=True),
            "vceo": _fig(40.0, "Tensión colector-emisor máxima", "V", source=NPN_DATASHEET),
            "vebo": _fig(5.0, "Tensión emisor-base inversa máxima", "V", assumed=True),
            "ic_max": _fig(0.6, "Corriente de colector máxima", "A", source=NPN_DATASHEET),
            "pd_max": _fig(0.625, "Potencia máxima", "W", source=NPN_DATASHEET),
            "cj": _fig(8e-12, "Capacidad colector-base", "F", assumed=True),
            "ft": _fig(300e6, "Frecuencia de transición", "Hz", source=NPN_DATASHEET),
            "n": _fig(1.0, "Factor de idealidad", "", assumed=True),
            "br": _fig(1.0, "Ganancia inversa", "", assumed=True),
            **{k: v for k, v in _thermal(200.0, 10.0, 150.0).items() if k != "pmax_w"},
        },
    },
    "pnp": {
        "name": "Transistor PNP 2N2907A", "failure": "short",
        "about": "Complementario del NPN: cambian los signos de tensión y corriente.",
        "pins": ("B", "C", "E"),
        "figures": {
            "polarity": _fig("P", "Tipo PNP", "", assumed=True),
            "vbe_on": _fig(0.7, "Tensión emisor-base en activa", "V", source=PNP_DATASHEET),
            "ic_vbe": _fig(0.01, "Corriente de colector en la prueba de vbe", "A", assumed=True),
            "hfe": _fig(200.0, "Ganancia de corriente continua", "", source=PNP_DATASHEET),
            "ic_hfe": _fig(0.01, "Corriente de colector de la prueba de hfe", "A", assumed=True),
            "vceo": _fig(40.0, "Tensión colector-emisor máxima", "V", source=PNP_DATASHEET),
            "vebo": _fig(5.0, "Tensión emisor-base inversa máxima", "V", assumed=True),
            "ic_max": _fig(0.6, "Corriente de colector máxima", "A", source=PNP_DATASHEET),
            "pd_max": _fig(0.625, "Potencia máxima", "W", source=PNP_DATASHEET),
            "cj": _fig(8e-12, "Capacidad colector-base", "F", assumed=True),
            "ft": _fig(200e6, "Frecuencia de transición", "Hz", source=PNP_DATASHEET),
            "n": _fig(1.0, "Factor de idealidad", "", assumed=True),
            "br": _fig(1.0, "Ganancia inversa", "", assumed=True),
            **{k: v for k, v in _thermal(200.0, 10.0, 150.0).items() if k != "pmax_w"},
        },
    },
    "nmos": {
        "name": "MOSFET N 2N7000", "failure": "short",
        "about": "Canal N con su diodo interno. `k` sale de `rds_on`, `vgs_rds_on` e `id_rds_on`.",
        "pins": ("G", "D", "S"),
        "figures": {
            "polarity": _fig("N", "Canal N", "", assumed=True),
            "vds_max": _fig(60.0, "Tensión drenador-fuente máxima", "V", source=NMOS_DATASHEET),
            "id_max": _fig(0.2, "Corriente de drenador continua máxima", "A", source=NMOS_DATASHEET),
            "vgs_th": _fig(2.1, "Tensión umbral puerta-fuente", "V", source=NMOS_DATASHEET),
            "rds_on": _fig(5.3, "Resistencia en conducción", "Ω", source=NMOS_DATASHEET),
            "vgs_rds_on": _fig(10.0, "Tensión puerta-fuente de la prueba de rds_on", "V", source=NMOS_DATASHEET),
            "id_rds_on": _fig(0.5, "Corriente de drenador de la prueba de rds_on", "A", source=NMOS_DATASHEET),
            "ciss": _fig(60e-12, "Capacidad de entrada", "F", source=NMOS_DATASHEET),
            "vgs_max": _fig(20.0, "Tensión puerta-fuente máxima", "V", assumed=True),
            "lambda": _fig(0.01, "Modulación de longitud de canal", "1/V", assumed=True),
            "body_vf": _fig(0.8, "Tensión directa del diodo interno", "V", assumed=True),
            "body_if": _fig(1.0, "Corriente de la prueba del diodo interno", "A", assumed=True),
            **{k: v for k, v in _thermal(300.0, 5.0, 150.0, pmax=0.4).items()},
        },
    },
    "pmos": {
        "name": "MOSFET P AO3401A", "failure": "short",
        "about": "Canal P con su diodo interno. Las tensiones y corrientes van con el signo contrario.",
        "pins": ("G", "D", "S"),
        "figures": {
            "polarity": _fig("P", "Canal P", "", assumed=True),
            "vds_max": _fig(30.0, "Tensión drenador-fuente máxima", "V", source=PMOS_DATASHEET),
            "id_max": _fig(4.0, "Corriente de drenador continua máxima", "A", source=PMOS_DATASHEET),
            "vgs_th": _fig(0.9, "Tensión umbral puerta-fuente", "V", source=PMOS_DATASHEET),
            "rds_on": _fig(0.05, "Resistencia en conducción", "Ω", source=PMOS_DATASHEET),
            "vgs_rds_on": _fig(4.5, "Tensión puerta-fuente de la prueba de rds_on", "V", source=PMOS_DATASHEET),
            "id_rds_on": _fig(4.0, "Corriente de drenador de la prueba de rds_on", "A", source=PMOS_DATASHEET),
            "ciss": _fig(1400e-12, "Capacidad de entrada", "F", source=PMOS_DATASHEET),
            "vgs_max": _fig(20.0, "Tensión puerta-fuente máxima", "V", assumed=True),
            "lambda": _fig(0.01, "Modulación de longitud de canal", "1/V", assumed=True),
            "body_vf": _fig(0.8, "Tensión directa del diodo interno", "V", assumed=True),
            "body_if": _fig(1.0, "Corriente de la prueba del diodo interno", "A", assumed=True),
            **{k: v for k, v in _thermal(120.0, 5.0, 150.0, pmax=1.4).items()},
        },
    },
    "scr": {
        "name": "Tiristor 2N5060", "failure": "short",
        "about": "Se dispara con corriente de puerta y se queda encendido hasta que la corriente baja de `ih`.",
        "pins": ("A", "K", "G"),
        "figures": {
            "vt": _fig(1.6, "Tensión directa en conducción", "V", source=SCR_DATASHEET),
            "it": _fig(1.0, "Corriente de la prueba de vt", "A", source=SCR_DATASHEET),
            "ih": _fig(0.005, "Corriente de mantenimiento", "A", source=SCR_DATASHEET),
            "igt": _fig(0.0002, "Corriente de disparo de puerta", "A", source=SCR_DATASHEET),
            "vgt": _fig(0.7, "Tensión de disparo de puerta", "V", assumed=True),
            "vdrm": _fig(100.0, "Tensión repetitiva máxima", "V", source=SCR_DATASHEET),
            "itav": _fig(0.8, "Corriente media máxima", "A", source=SCR_DATASHEET),
            "itsm": _fig(8.0, "Corriente de pico", "A", assumed=True),
            "von": _fig(0.8, "Tensión de codo en conducción", "V", assumed=True),
            "ton_us": _fig(1.0, "Retardo de encendido", "µs", assumed=True),
            **_thermal(100.0, 1.0, 125.0, pmax=1.0),
        },
    },
    "triac": {
        "name": "Triac BT136", "failure": "short",
        "about": "Conduce en los dos sentidos tras un pulso de puerta; se apaga al bajar de `ih`.",
        "pins": ("MT1", "MT2", "G"),
        "figures": {
            "vt": _fig(1.7, "Tensión directa en conducción", "V", source=TRIAC_DATASHEET),
            "it": _fig(4.0, "Corriente de la prueba de vt", "A", source=TRIAC_DATASHEET),
            "ih": _fig(0.01, "Corriente de mantenimiento", "A", source=TRIAC_DATASHEET),
            "igt": _fig(0.01, "Corriente de disparo de puerta", "A", source=TRIAC_DATASHEET),
            "vgt": _fig(1.5, "Tensión de disparo de puerta", "V", assumed=True),
            "vdrm": _fig(600.0, "Tensión repetitiva máxima", "V", source=TRIAC_DATASHEET),
            "itav": _fig(4.0, "Corriente media máxima", "A", source=TRIAC_DATASHEET),
            "von": _fig(0.8, "Tensión de codo en conducción", "V", assumed=True),
            "ton_us": _fig(2.0, "Retardo de encendido", "µs", assumed=True),
            **_thermal(50.0, 1.0, 125.0, pmax=4.0),
        },
    },
    "optocoupler": {
        "name": "Optoacoplador PC817", "failure": "open",
        "about": "LED a un lado y fototransistor al otro; los dos circuitos quedan aislados.",
        "pins": ("A", "K", "C", "E"),
        "internal": ("B",),
        "figures": {
            "vf": _fig(1.2, "Tensión directa del LED", "V", source=OPTO_DATASHEET),
            "if_vf": _fig(0.02, "Corriente de prueba de vf", "A", source=OPTO_DATASHEET),
            "vrrm": _fig(6.0, "Tensión inversa máxima del LED", "V", source=OPTO_DATASHEET),
            "ir": _fig(10e-6, "Corriente inversa del LED", "A", assumed=True),
            "vr_ir": _fig(5.0, "Tensión de la fuga inversa", "V", assumed=True),
            "vz": _fig(6.0, "Avalancha del LED", "V", assumed=True),
            "iz": _fig(1e-3, "Corriente de avalancha", "A", assumed=True),
            "cj": _fig(30e-12, "Capacidad del fototransistor", "F", assumed=True),
            "trr": _fig(0.0, "Recuperación del LED", "s", assumed=True),
            "n": _fig(1.4, "Idealidad del LED", "", assumed=True),
            "ctr": _fig(0.8, "Relación de transferencia de corriente", "", source=OPTO_DATASHEET),
            "ic_ctr": _fig(0.005, "Corriente de colector de la prueba de CTR", "A", source=OPTO_DATASHEET),
            "ic_max": _fig(0.05, "Corriente de colector máxima", "A", source=OPTO_DATASHEET),
            "vceo": _fig(80.0, "Tensión colector-emisor máxima", "V", source=OPTO_DATASHEET),
            "vce_sat": _fig(0.2, "Tensión de saturación", "V", source=OPTO_DATASHEET),
            "hfe": _fig(100.0, "Ganancia del fototransistor", "", assumed=True),
            "if_max": _fig(0.05, "Corriente máxima del LED", "A", source=OPTO_DATASHEET),
            "ton_us": _fig(4.0, "Retardo de encendido", "µs", assumed=True),
            "toff_us": _fig(3.0, "Retardo de apagado", "µs", assumed=True),
            **_thermal(200.0, 5.0, 100.0, pmax=0.15),
        },
    },
    "relay": {
        "name": "Relé SRD-05VDC-SL-C", "failure": "open",
        "about": "Bobina de 5 V y un conmutador COM-NO-NC aislado. Tarda en cerrar y en soltar.",
        "pins": ("COIL1", "COIL2", "COM", "NO", "NC"),
        "figures": {
            "coil_v": _fig(5.0, "Tensión nominal de la bobina", "V", source=RELAY_DATASHEET),
            "coil_ohms": _fig(70.0, "Resistencia de la bobina", "Ω", source=RELAY_DATASHEET),
            "coil_henries": _fig(0.2, "Inductancia de la bobina", "H", assumed=True),
            "pull_v": _fig(3.75, "Tensión de atracción", "V", assumed=True),
            "release_v": _fig(0.5, "Tensión de suelta", "V", assumed=True),
            "pull_ms": _fig(10.0, "Retardo de atracción", "ms", source=RELAY_DATASHEET),
            "release_ms": _fig(5.0, "Retardo de suelta", "ms", source=RELAY_DATASHEET),
            "contact_ohms": _fig(0.1, "Resistencia del contacto cerrado", "Ω", assumed=True),
            "isolation_ohms": _fig(1e9, "Resistencia del contacto abierto", "Ω", assumed=True),
            "contact_a": _fig(10.0, "Corriente máxima del contacto", "A", source=RELAY_DATASHEET),
            "contact_v": _fig(30.0, "Tensión máxima del contacto en continua", "V", assumed=True),
            "pmax_w": _fig(0.36, "Potencia máxima de la bobina", "W", assumed=True),
            **_thermal(50.0, 60.0, 125.0),
        },
    },
    "fuse": {
        "name": "Fusible 1 A", "failure": "open",
        "about": "Resistencia pequeña que se funde cuando la integral de i² supera su I²t.",
        "pins": ("1", "2"),
        "figures": {
            "rated_a": _fig(1.0, "Corriente nominal", "A", assumed=True),
            "ohms": _fig(0.05, "Resistencia en frío", "Ω", assumed=True),
            "i2t": _fig(0.02, "Energía de fusión I²t", "A²·s", assumed=True),
            "vmax": _fig(32.0, "Tensión máxima", "V", assumed=True),
            **_thermal(50.0, 10.0, 125.0),
        },
    },
    "opamp": {
        "name": "Operacional LM358", "failure": "open",
        "about": "Ganancia alta, saturación cerca de las alimentaciones, límite de corriente y velocidad de subida.",
        "pins": ("IN+", "IN-", "V+", "V-", "OUT"),
        "figures": {
            "gain": _fig(1e5, "Ganancia en lazo abierto", "", source=OPAMP_DATASHEET),
            "gbw": _fig(1e6, "Producto ganancia-ancho de banda", "Hz", source=OPAMP_DATASHEET),
            "slew": _fig(0.5e6, "Velocidad de subida", "V/s", source=OPAMP_DATASHEET),
            "voh_drop": _fig(1.5, "Caída del máximo de salida respecto a V+", "V", source=OPAMP_DATASHEET),
            "vol_margin": _fig(0.02, "Margen mínimo por encima de V-", "V", assumed=True),
            "ilim": _fig(0.04, "Corriente máxima de salida", "A", source=OPAMP_DATASHEET),
            "rout": _fig(50.0, "Resistencia de salida", "Ω", assumed=True),
            "iq": _fig(0.7e-3, "Corriente de reposo", "A", source=OPAMP_DATASHEET),
            "offset": _fig(2e-3, "Tensión de desfase de entrada", "V", source=OPAMP_DATASHEET),
            "ibias": _fig(45e-9, "Corriente de polarización de entrada", "A", source=OPAMP_DATASHEET),
            "vmax": _fig(32.0, "Tensión máxima entre alimentaciones", "V", source=OPAMP_DATASHEET),
            **_thermal(120.0, 20.0, 125.0, pmax=0.5),
        },
    },
    "comparator": {
        "name": "Comparador LM393", "failure": "open",
        "about": "Saca nivel alto o bajo según IN+ respecto a IN-, con histéresis, retardo y límite de corriente.",
        "pins": ("IN+", "IN-", "V+", "V-", "OUT"),
        "figures": {
            "gain": _fig(1e5, "Ganancia", "", assumed=True),
            "offset": _fig(2e-3, "Tensión de desfase de entrada", "V", source=COMP_DATASHEET),
            "hysteresis": _fig(0.0, "Histéresis", "V", assumed=True),
            "tpd": _fig(1.3e-6, "Retardo de propagación", "s", source=COMP_DATASHEET),
            "voh_drop": _fig(0.1, "Caída del nivel alto", "V", assumed=True),
            "vol_margin": _fig(0.1, "Margen del nivel bajo", "V", assumed=True),
            "ilim": _fig(0.016, "Corriente máxima de salida", "A", source=COMP_DATASHEET),
            "rout": _fig(50.0, "Resistencia de salida", "Ω", assumed=True),
            "iq": _fig(0.4e-3, "Corriente de reposo", "A", source=COMP_DATASHEET),
            "ibias": _fig(25e-9, "Corriente de polarización de entrada", "A", source=COMP_DATASHEET),
            "open_collector": _fig(0, "1 = salida de colector abierto", "", assumed=True),
            "vmax": _fig(36.0, "Tensión máxima entre alimentaciones", "V", source=COMP_DATASHEET),
            **_thermal(120.0, 20.0, 125.0, pmax=0.5),
        },
    },
    "regulator": {
        "name": "Regulador lineal LM7805", "failure": "short",
        "about": "Saca `vout` mientras la entrada supere la caída; en sobrecarga limita la corriente y avisa.",
        "pins": ("IN", "OUT", "GND"),
        "figures": {
            "vout": _fig(5.0, "Tensión de salida", "V", source=REG_DATASHEET),
            "dropout": _fig(2.0, "Tensión mínima de entrada por encima de la salida", "V", source=REG_DATASHEET),
            "imax": _fig(1.0, "Corriente máxima de salida", "A", source=REG_DATASHEET),
            "iq": _fig(0.005, "Corriente de reposo", "A", source=REG_DATASHEET),
            "vmax_in": _fig(35.0, "Tensión máxima de entrada", "V", source=REG_DATASHEET),
            "rout": _fig(0.05, "Resistencia de salida", "Ω", assumed=True),
            "thermal_c": _fig(150.0, "Temperatura de apagado térmico", "°C", assumed=True),
            **_thermal(65.0, 20.0, 125.0, pmax=15.0),
        },
    },
}


def _digital_spec(name: str, about: str, pins: tuple[str, ...], tpd: float, source: str = HC_DATASHEET, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    figs: dict[str, Any] = {
        "vdd_min": _fig(2.0, "Tensión mínima de alimentación", "V", source=source),
        "vdd_max": _fig(6.0, "Tensión máxima de alimentación", "V", source=source),
        "vth_ratio": _fig(0.5, "Umbral respecto a VDD", "", assumed=True),
        "hyst_ratio": _fig(0.05, "Histéresis respecto a VDD", "", assumed=True),
        "tpd": _fig(tpd, "Retardo de propagación a 5 V", "s", source=source),
        "ilim": _fig(0.025, "Corriente máxima de salida", "A", assumed=True),
        "rout": _fig(70.0, "Resistencia de salida", "Ω", assumed=True),
        "vdrop_high": _fig(0.05, "Caída del nivel alto", "V", assumed=True),
        "vdrop_low": _fig(0.05, "Margen del nivel bajo", "V", assumed=True),
        "iq": _fig(1e-6, "Corriente de reposo", "A", assumed=True),
        "vmax": _fig(7.0, "Tensión máxima de alimentación", "V", assumed=True),
        **_thermal(100.0, 1.0, 125.0, pmax=0.5),
    }
    if extra:
        figs.update(extra)
    return {"name": name, "failure": "open", "about": about, "pins": pins, "figures": figs}


DEVICES |= {
    "not": _digital_spec("Inversor 74HC04", "Una entrada; la salida es lo contrario.", ("VCC", "GND", "A", "Y"), 9e-9),
    "and": _digital_spec("Puerta AND 74HC08", "Dos entradas; la salida es alta solo si las dos lo son.", ("VCC", "GND", "A", "B", "Y"), 13e-9),
    "or": _digital_spec("Puerta OR 74HC32", "Dos entradas; la salida es alta si alguna lo es.", ("VCC", "GND", "A", "B", "Y"), 12e-9),
    "nand": _digital_spec("Puerta NAND 74HC00", "Dos entradas; salida baja solo con las dos altas.", ("VCC", "GND", "A", "B", "Y"), 9e-9),
    "nor": _digital_spec("Puerta NOR 74HC02", "Dos entradas; salida alta solo con las dos bajas.", ("VCC", "GND", "A", "B", "Y"), 10e-9),
    "xor": _digital_spec("Puerta XOR 74HC86", "Dos entradas; salida alta si son distintas.", ("VCC", "GND", "A", "B", "Y"), 14e-9),
    "dff": _digital_spec("Biestable D 74HC74", "Copia D en Q al subir CLK; QN es lo contrario.", ("VCC", "GND", "D", "CLK", "Q", "QN"), 20e-9, DFF_DATASHEET),
    "hc595": _digital_spec("Registro de desplazamiento 74HC595", "Entra en serie por SER, se desplaza con SRCLK y sale a QA..QH con RCLK.",
                           ("VCC", "GND", "SER", "SRCLK", "RCLK", "OE", "MR", "QA", "QB", "QC", "QD", "QE", "QF", "QG", "QH", "Q7S"), 20e-9, SR_DATASHEET),
}

ALIASES = {
    "diode_1n4148": "diode", "schottky_1n5819": "schottky", "zener_5v1": "zener", "led_5mm": "led",
    "bjt_npn": "npn", "bjt_pnp": "pnp", "mosfet_n": "nmos", "mosfet_p": "pmos", "regulator_linear": "regulator",
    "d_flip_flop": "dff", "shift_register": "hc595", "inverter": "not",
}

CONTROLS = {"closed", "position", "color", "breaks", "temp_c", "rth_ja", "tau_s"}
LED_COLORS = {"red": (2.0, 625.0), "green": (2.2, 565.0), "yellow": (2.1, 590.0), "blue": (3.2, 470.0), "white": (3.2, 550.0)}
NOT_SIMULATED = {
    "diode": "La capacidad de unión depende de la tensión; se usa el valor a 0 V.",
    "schottky": "La capacidad de unión depende de la tensión; se usa el valor a 0 V.",
    "zener": "La resistencia dinámica se ajusta con `rz`, pero la curva de codo es exponencial.",
    "led": "El color se usa para el brillo y la tensión típica; no se calcula el espectro.",
    "npn": "No hay efecto Early ni resistencia serie; la ganancia no cae a corrientes altas.",
    "pnp": "No hay efecto Early ni resistencia serie; la ganancia no cae a corrientes altas.",
    "nmos": "No hay subumbral ni resistencia de puerta; las capacidades se reparten de `ciss`.",
    "pmos": "No hay subumbral ni resistencia de puerta; las capacidades se reparten de `ciss`.",
    "scr": "El apagado se decide al final de cada paso; el disparo es por umbral de puerta.",
    "triac": "El apagado se decide al final de cada paso; no se simulan dv/dt ni conmutación inductiva.",
    "optocoupler": "No se simulan los retardos de conmutación ni el aislamiento capacitivo.",
    "relay": "No se simula el rebote de los contactos ni el ruido; el contacto abre y cierra con retardo.",
    "fuse": "Solo se integra I²t; el calentamiento previo no cambia la resistencia.",
    "opamp": "Un polo dominante simplificado con velocidad de subida; sin ruido ni distorsión.",
    "comparator": "Sin histéresis salvo la que se pida en `hysteresis`; el retardo es un tiempo fijo.",
    "regulator": "La caída es constante y no cambia con la corriente; hay apagado térmico.",
    "not": "La entrada es de alta impedancia y el umbral es una fracción de VDD, no una curva real.",
    "and": "La entrada es de alta impedancia y el umbral es una fracción de VDD, no una curva real.",
    "or": "La entrada es de alta impedancia y el umbral es una fracción de VDD, no una curva real.",
    "nand": "La entrada es de alta impedancia y el umbral es una fracción de VDD, no una curva real.",
    "nor": "La entrada es de alta impedancia y el umbral es una fracción de VDD, no una curva real.",
    "xor": "La entrada es de alta impedancia y el umbral es una fracción de VDD, no una curva real.",
    "dff": "No se comprueban tiempos de establecimiento y retención.",
    "hc595": "No se comprueban tiempos de establecimiento y retención ni la corriente de Q7S por separado.",
}


# --- Utilidades de catálogo y conversión -----------------------------------------------------------

def kind_of(kind: str) -> str:
    out = ALIASES.get(kind, kind)
    if out not in DEVICES:
        raise A3DError("device_not_found", f"No existe la pieza «{kind}».", status=404,
                       hint=f"Piezas: {', '.join(sorted(DEVICES))}.", details={"known": sorted(DEVICES)})
    return out


def spec(kind: str) -> dict[str, Any]:
    """La ficha de una pieza, con sus cifras y de dónde sale cada una."""
    return DEVICES[kind_of(kind)]


def catalog() -> dict[str, dict[str, Any]]:
    """Todas las piezas: pines, cifras, su origen y lo que no se simula."""
    out: dict[str, dict[str, Any]] = {}
    for name, raw in DEVICES.items():
        figures = []
        for key, f in raw["figures"].items():
            item = {"name": key, "what": f["what"], "value": f["value"], "unit": f.get("unit", "")}
            if "source" in f:
                item["source"] = f["source"]
            else:
                item["assumed"] = True
            figures.append(item)
        out[name] = {"name": raw["name"], "kind": name, "about": raw["about"], "pins": list(raw["pins"]),
                     "internal": list(raw.get("internal", ())), "failure": raw["failure"], "figures": figures,
                     "not_simulated": NOT_SIMULATED.get(name, "")}
    return out


def _overrides(kind: str, props: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Separa las cifras que se cambian de los controles de la instancia."""
    raw = spec(kind)
    figs = {k: v["value"] for k, v in raw["figures"].items()}
    controls: dict[str, Any] = {}
    for key, value in (props or {}).items():
        if key in figs:
            figs[key] = value
        elif key in CONTROLS:
            controls[key] = value
        else:
            raise A3DError("device_props", f"La pieza «{kind}» no tiene la cifra «{key}».", status=422,
                           hint=f"Cifras: {', '.join(sorted(figs))}; controles: {', '.join(sorted(CONTROLS))}.",
                           details={"known": sorted([*figs, *CONTROLS])})
    if kind_of(kind) == "led" and "vf" not in (props or {}):
        color = str(figs["color"])
        if color in LED_COLORS:
            figs["vf"] = LED_COLORS[color][0]
    return figs, controls


def _num(value: Any, name: str, *, gt: float | None = None, ge: float | None = None) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise A3DError("device_props", f"«{name}» tiene que ser un número.", status=422) from exc
    if not math.isfinite(out) or (gt is not None and out <= gt) or (ge is not None and out < ge):
        limit = f"mayor que {gt:g}" if gt is not None else f"mayor o igual que {ge:g}"
        raise A3DError("device_props", f"«{name}» = {value}: tiene que ser {limit}.", status=422, hint="Corrige la cifra.")
    return out


def _diode_params(figs: dict[str, Any], temp_c: float) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    n = _num(figs["n"], "n", gt=0)
    vf, i_f = _num(figs["vf"], "vf", gt=0), _num(figs["if_vf"], "if_vf", gt=0)
    vth = vt(temp_c)
    exp_arg = vf / (n * vth)
    if exp_arg > 700:
        i_sat = i_f * math.exp(-exp_arg)
    else:
        i_sat = i_f / math.expm1(exp_arg)
    g_leak = _num(figs["ir"], "ir", ge=0) / max(_num(figs["vr_ir"], "vr_ir", gt=0), 1e-6)
    bv = _num(figs["vz"], "vz", gt=0)
    ibv = _num(figs["iz"], "iz", gt=0)
    rz = _num(figs.get("rz", 0.0), "rz", ge=0)
    n_bv = max(1.0, rz * ibv / vth) if rz > 0 else 1.0
    params = {
        "isat": i_sat, "n": n, "vt": vth, "g_leak": g_leak, "bv": bv, "ibv": ibv, "n_bv": n_bv,
        "cj": _num(figs["cj"], "cj", ge=0), "tt": _num(figs["trr"], "trr", ge=0),
        "vmax": _num(figs["vrrm"], "vrrm", gt=0), "imax": _num(figs["if_max"], "if_max", gt=0),
        "pmax": _num(figs.get("pmax_w", 0.5), "pmax_w", gt=0),
        "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
        "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c,
    }
    notes = [
        {"parameter": "isat", "value": i_sat, "from": ["vf", "if_vf", "n"], "assumed": True, "what": "Corriente de saturación ajustada a vf con if_vf"},
        {"parameter": "g_leak", "value": g_leak, "from": ["ir", "vr_ir"], "assumed": True, "what": "Fuga inversa lineal equivalente"},
        {"parameter": "bv", "value": bv, "from": ["vz"], "assumed": False, "what": "Tensión de avalancha"},
        {"parameter": "ibv", "value": ibv, "from": ["iz"], "assumed": False, "what": "Corriente de avalancha a bv"},
        {"parameter": "n_bv", "value": n_bv, "from": ["rz", "iz"], "assumed": True, "what": "Pendiente de la avalancha"},
        {"parameter": "tt", "value": params["tt"], "from": ["trr"], "assumed": True, "what": "Tiempo de tránsito aproximado"},
    ]
    return params, notes


def _params(kind: str, figs: dict[str, Any], temp_c: float) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    k = kind_of(kind)
    if k == "resistor":
        ohms = _num(figs["ohms"], "ohms", gt=0)
        return {"ohms": ohms, "pmax": _num(figs["pmax_w"], "pmax_w", gt=0), "vmax": _num(figs["vmax"], "vmax", gt=0),
                "tcr": float(figs["tcr"]), "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
                "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    if k == "capacitor":
        return {"farads": _num(figs["farads"], "farads", gt=0), "esr": _num(figs["esr"], "esr", ge=0),
                "vmax": _num(figs["vmax"], "vmax", gt=0), "imax": _num(figs["imax"], "imax", gt=0),
                "g_leak": 1.0 / _num(figs["leak_ohms"], "leak_ohms", gt=0), "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0),
                "tau": _num(figs["tau_s"], "tau_s", gt=0), "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    if k == "inductor":
        return {"henries": _num(figs["henries"], "henries", gt=0), "dcr": _num(figs["dcr"], "dcr", ge=0),
                "isat": _num(figs["isat"], "isat", ge=0), "imax": _num(figs["imax"], "imax", gt=0),
                "vmax": _num(figs["vmax"], "vmax", gt=0), "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0),
                "tau": _num(figs["tau_s"], "tau_s", gt=0), "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    if k == "potentiometer":
        pos = _num(figs["position"], "position")
        if not 0 <= pos <= 1:
            raise A3DError("device_props", "La posición del potenciómetro va de 0 a 1.", status=422, hint="Pon position entre 0 y 1.")
        return {"ohms": _num(figs["ohms"], "ohms", gt=0), "position": pos, "rmin": _num(figs["rmin"], "rmin", gt=0),
                "pmax": _num(figs["pmax_w"], "pmax_w", gt=0), "vmax": _num(figs["vmax"], "vmax", gt=0),
                "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
                "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    if k == "switch":
        return {"closed": bool(int(figs["closed"])), "ron": _num(figs["ron"], "ron", gt=0), "roff": _num(figs["roff"], "roff", gt=0),
                "imax": _num(figs["imax"], "imax", gt=0), "vmax": _num(figs["vmax"], "vmax", gt=0),
                "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
                "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    if k in ("diode", "schottky", "zener"):
        return _diode_params(figs, temp_c)
    if k == "led":
        color = str(figs["color"])
        if color not in LED_COLORS:
            raise A3DError("device_props", f"Color de LED «{color}» no vale.", status=422, hint=f"Usa {', '.join(LED_COLORS)}.")
        out, notes = _diode_params(figs, temp_c)
        out |= {"color": color, "if_nominal": _num(figs["if_nominal"], "if_nominal", gt=0),
                "iv_mcd": _num(figs["iv_mcd"], "iv_mcd", ge=0)}
        notes.append({"parameter": "color", "value": color, "from": ["color"], "assumed": True, "what": "Color y tensión típica del LED"})
        return out, notes
    if k in ("npn", "pnp"):
        polarity = str(figs["polarity"])
        if polarity not in ("N", "P") or (k == "npn") != (polarity == "N"):
            raise A3DError("device_props", f"La polaridad «{polarity}» no casa con «{k}».", status=422, hint="npn lleva polarity N y pnp lleva P.")
        hfe = _num(figs["hfe"], "hfe", gt=1)
        ic_test = _num(figs["ic_vbe"], "ic_vbe", gt=0)
        vbe = _num(figs["vbe_on"], "vbe_on", gt=0)
        n = _num(figs["n"], "n", gt=0)
        vth = vt(temp_c)
        i_sat = ic_test / math.expm1(vbe / (n * vth))
        br = _num(figs["br"], "br", gt=0)
        cbc = _num(figs["cj"], "cj", ge=0)
        ft = _num(figs["ft"], "ft", gt=0)
        gm = ic_test / vth
        cbe = max(cbc, gm / (2 * math.pi * ft) - cbc, 3 * cbc)
        return {"polarity": polarity, "isat": i_sat, "bf": hfe, "br": br, "n": n, "vt": vth,
                "alpha_f": hfe / (hfe + 1.0), "alpha_r": br / (br + 1.0), "cbe": cbe, "cbc": cbc,
                "vceo": _num(figs["vceo"], "vceo", gt=0), "vebo": _num(figs["vebo"], "vebo", gt=0),
                "imax": _num(figs["ic_max"], "ic_max", gt=0), "vmax": _num(figs["vceo"], "vceo", gt=0),
                "pmax": _num(figs["pd_max"], "pd_max", gt=0), "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0),
                "tau": _num(figs["tau_s"], "tau_s", gt=0), "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, [
            {"parameter": "isat", "value": i_sat, "from": ["vbe_on", "ic_vbe", "hfe", "n"], "assumed": True, "what": "Is de Ebers-Moll ajustada a vbe_on"},
            {"parameter": "cbe", "value": cbe, "from": ["cj", "ft"], "assumed": True, "what": "Capacidad base-emisor aproximada"},
        ]
    if k in ("nmos", "pmos"):
        polarity = str(figs["polarity"])
        if polarity not in ("N", "P") or (k == "nmos") != (polarity == "N"):
            raise A3DError("device_props", f"La polaridad «{polarity}» no casa con «{k}».", status=422, hint="nmos lleva polarity N y pmos lleva P.")
        vth_m = _num(figs["vgs_th"], "vgs_th", gt=0)
        rds = _num(figs["rds_on"], "rds_on", gt=0)
        vgs_on = _num(figs["vgs_rds_on"], "vgs_rds_on", gt=vth_m)
        id_on = _num(figs["id_rds_on"], "id_rds_on", gt=0)
        vds_test = rds * id_on
        denom = (vgs_on - vth_m) * vds_test - 0.5 * vds_test**2
        k_mos = id_on / denom if denom > 0 else 1.0 / (rds * (vgs_on - vth_m))
        vth = vt(temp_c)
        body_is = _num(figs["body_if"], "body_if", gt=0) / math.expm1(_num(figs["body_vf"], "body_vf", gt=0) / vth)
        ciss = _num(figs["ciss"], "ciss", ge=0)
        return {"polarity": polarity, "vth": vth_m, "k": k_mos, "lambda_": _num(figs["lambda"], "lambda", ge=0),
                "rds_on": rds, "vgs_on": vgs_on, "id_on": id_on, "cgs": 0.7 * ciss, "cgd": 0.2 * ciss, "cds": 0.1 * ciss,
                "body_isat": body_is, "body_n": 1.0, "vt": vth,
                "vds_max": _num(figs["vds_max"], "vds_max", gt=0), "id_max": _num(figs["id_max"], "id_max", gt=0),
                "vgs_max": _num(figs["vgs_max"], "vgs_max", gt=0), "vmax": _num(figs["vds_max"], "vds_max", gt=0),
                "imax": _num(figs["id_max"], "id_max", gt=0), "pmax": _num(figs["pmax_w"], "pmax_w", gt=0),
                "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
                "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, [
            {"parameter": "k", "value": k_mos, "from": ["rds_on", "vgs_rds_on", "id_rds_on", "vgs_th"], "assumed": True, "what": "Transconductancia ajustada a la cifra de rds_on"},
            {"parameter": "cgs/cgd/cds", "value": [0.7, 0.2, 0.1], "from": ["ciss"], "assumed": True, "what": "Reparto supuesto de ciss"},
        ]
    if k == "scr":
        von = _num(figs["von"], "von", gt=0)
        vt_on, it = _num(figs["vt"], "vt", gt=0), _num(figs["it"], "it", gt=0)
        ron = max((vt_on - von) / it, 0.01)
        return {"von": von, "ron": ron, "vt": vt_on, "it": it, "ih": _num(figs["ih"], "ih", gt=0),
                "igt": _num(figs["igt"], "igt", gt=0), "vgt": _num(figs["vgt"], "vgt", gt=0),
                "vmax": _num(figs["vdrm"], "vdrm", gt=0), "imax": _num(figs["itav"], "itav", gt=0),
                "pmax": _num(figs["pmax_w"], "pmax_w", gt=0), "ton": _num(figs["ton_us"], "ton_us", gt=0) * 1e-6,
                "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
                "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, [
            {"parameter": "ron", "value": ron, "from": ["vt", "it", "von"], "assumed": True, "what": "Resistencia en conducción ajustada a vt en it"},
        ]
    if k == "triac":
        von = _num(figs["von"], "von", gt=0)
        vt_on, it = _num(figs["vt"], "vt", gt=0), _num(figs["it"], "it", gt=0)
        ron = max((vt_on - von) / it, 0.005)
        return {"von": von, "ron": ron, "vt": vt_on, "it": it, "ih": _num(figs["ih"], "ih", gt=0),
                "igt": _num(figs["igt"], "igt", gt=0), "vgt": _num(figs["vgt"], "vgt", gt=0),
                "vmax": _num(figs["vdrm"], "vdrm", gt=0), "imax": _num(figs["itav"], "itav", gt=0),
                "pmax": _num(figs["pmax_w"], "pmax_w", gt=0), "ton": _num(figs["ton_us"], "ton_us", gt=0) * 1e-6,
                "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
                "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    if k == "optocoupler":
        out, notes = _diode_params(figs, temp_c)
        hfe = _num(figs["hfe"], "hfe", gt=1)
        ctr = _num(figs["ctr"], "ctr", gt=0)
        out |= {"ctr": ctr, "hfe": hfe, "ic_max": _num(figs["ic_max"], "ic_max", gt=0),
                "vceo": _num(figs["vceo"], "vceo", gt=0),
                "imax": _num(figs["ic_max"], "ic_max", gt=0), "pmax": _num(figs["pmax_w"], "pmax_w", gt=0),
                "vce_sat": _num(figs["vce_sat"], "vce_sat", gt=0), "ton": _num(figs["ton_us"], "ton_us", ge=0) * 1e-6,
                "toff": _num(figs["toff_us"], "toff_us", ge=0) * 1e-6, "led_max": _num(figs["if_max"], "if_max", gt=0)}
        notes.append({"parameter": "ctr", "value": ctr, "from": ["ctr"], "assumed": False, "what": "Ganancia del optoacoplador"})
        return out, notes
    if k == "relay":
        return {"coil_ohms": _num(figs["coil_ohms"], "coil_ohms", gt=0), "coil_henries": _num(figs["coil_henries"], "coil_henries", ge=0),
                "coil_v": _num(figs["coil_v"], "coil_v", gt=0), "pull_v": _num(figs["pull_v"], "pull_v", gt=0),
                "release_v": _num(figs["release_v"], "release_v", ge=0), "pull": _num(figs["pull_ms"], "pull_ms", gt=0) * 1e-3,
                "release": _num(figs["release_ms"], "release_ms", gt=0) * 1e-3, "contact_ohms": _num(figs["contact_ohms"], "contact_ohms", gt=0),
                "isolation_ohms": _num(figs["isolation_ohms"], "isolation_ohms", gt=0), "vmax": _num(figs["contact_v"], "contact_v", gt=0),
                "imax": _num(figs["contact_a"], "contact_a", gt=0), "coil_pmax": _num(figs["pmax_w"], "pmax_w", gt=0),
                "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
                "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    if k == "fuse":
        return {"rated_a": _num(figs["rated_a"], "rated_a", gt=0), "ohms": _num(figs["ohms"], "ohms", gt=0),
                "i2t": _num(figs["i2t"], "i2t", gt=0), "vmax": _num(figs["vmax"], "vmax", gt=0),
                "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
                "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    if k == "opamp":
        gain = _num(figs["gain"], "gain", gt=0)
        slew = _num(figs["slew"], "slew", gt=0)
        return {"gain": gain, "gbw": _num(figs["gbw"], "gbw", gt=0), "slew": slew,
                "voh_drop": _num(figs["voh_drop"], "voh_drop", ge=0), "vol_margin": _num(figs["vol_margin"], "vol_margin", ge=0),
                "ilim": _num(figs["ilim"], "ilim", gt=0), "rout": _num(figs["rout"], "rout", gt=0),
                "iq": _num(figs["iq"], "iq", gt=0), "offset": _num(figs["offset"], "offset", ge=0),
                "ibias": _num(figs["ibias"], "ibias", ge=0), "vmax": _num(figs["vmax"], "vmax", gt=0),
                "pmax": _num(figs["pmax_w"], "pmax_w", gt=0), "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0),
                "tau": _num(figs["tau_s"], "tau_s", gt=0), "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, [
            {"parameter": "voh_drop/vol_margin", "value": [figs["voh_drop"], figs["vol_margin"]], "from": ["voh_drop", "vol_margin"], "assumed": False, "what": "Límites de salida"},
        ]
    if k == "comparator":
        return {"gain": _num(figs["gain"], "gain", gt=0), "offset": _num(figs["offset"], "offset", ge=0),
                "hysteresis": _num(figs["hysteresis"], "hysteresis", ge=0), "tpd": _num(figs["tpd"], "tpd", ge=0),
                "voh_drop": _num(figs["voh_drop"], "voh_drop", ge=0), "vol_margin": _num(figs["vol_margin"], "vol_margin", ge=0),
                "ilim": _num(figs["ilim"], "ilim", gt=0), "rout": _num(figs["rout"], "rout", gt=0),
                "iq": _num(figs["iq"], "iq", gt=0), "ibias": _num(figs["ibias"], "ibias", ge=0),
                "open_collector": bool(int(figs["open_collector"])), "vmax": _num(figs["vmax"], "vmax", gt=0),
                "pmax": _num(figs["pmax_w"], "pmax_w", gt=0), "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0),
                "tau": _num(figs["tau_s"], "tau_s", gt=0), "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    if k == "regulator":
        return {"vout": _num(figs["vout"], "vout", gt=0), "dropout": _num(figs["dropout"], "dropout", ge=0),
                "imax": _num(figs["imax"], "imax", gt=0), "iq": _num(figs["iq"], "iq", gt=0),
                "vmax": _num(figs["vmax_in"], "vmax_in", gt=0), "rout": _num(figs["rout"], "rout", gt=0),
                "thermal_c": _num(figs["thermal_c"], "thermal_c", gt=0), "pmax": _num(figs["pmax_w"], "pmax_w", gt=0),
                "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
                "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    if k in ("not", "and", "or", "nand", "nor", "xor", "dff", "hc595"):
        return {"vdd_min": _num(figs["vdd_min"], "vdd_min", gt=0), "vdd_max": _num(figs["vdd_max"], "vdd_max", gt=0),
                "vth_ratio": _num(figs["vth_ratio"], "vth_ratio", gt=0), "hyst_ratio": _num(figs["hyst_ratio"], "hyst_ratio", ge=0),
                "tpd": _num(figs["tpd"], "tpd", ge=0), "ilim": _num(figs["ilim"], "ilim", gt=0), "rout": _num(figs["rout"], "rout", gt=0),
                "vdrop_high": _num(figs["vdrop_high"], "vdrop_high", ge=0), "vdrop_low": _num(figs["vdrop_low"], "vdrop_low", ge=0),
                "iq": _num(figs["iq"], "iq", ge=0), "vmax": _num(figs["vmax"], "vmax", gt=0), "pmax": _num(figs["pmax_w"], "pmax_w", gt=0),
                "rth_ja": _num(figs["rth_ja"], "rth_ja", gt=0), "tau": _num(figs["tau_s"], "tau_s", gt=0),
                "tmax_c": _num(figs["tmax_c"], "tmax_c", gt=0), "temp_c": temp_c}, []
    raise A3DError("device_not_found", f"No hay conversión para «{kind}».", status=422)


def parameters(kind: str, props: dict[str, Any] | None = None, temp_c: float | None = None) -> dict[str, Any]:
    """Convierte las cifras de la ficha en los parámetros que usa el solucionador."""
    k = kind_of(kind)
    figs, controls = _overrides(k, props)
    temperature = DEFAULT_AMBIENT if temp_c is None else float(temp_c)
    if "temp_c" in controls:
        temperature = float(controls["temp_c"])
    out, _ = _params(k, figs, temperature)
    return out


def warmed(kind: str, p: dict[str, Any], temp_c: float) -> dict[str, Any]:
    """Los parámetros de `parameters` (a 25 °C) a otra temperatura, con las leyes de SPICE. Las uniones conducen antes y el MOSFET, abierto, peor."""
    k, t0 = kind_of(kind), DEFAULT_AMBIENT + 273.15
    ratio = (temp_c + 273.15) / t0

    def junction(isat: float, n: float, gap: float, xti: float) -> float:
        return isat * ratio ** (xti / n) * math.exp(gap / (n * vt(temp_c)) * (ratio - 1))

    if k in ("diode", "zener", "schottky", "led", "optocoupler"):
        drop = p["n"] * p["vt"] * math.log1p(p["if_nominal"] / p["isat"]) if k == "led" else 0.0
        gap, xti = {"schottky": (0.69, 2.0), "led": (drop + 0.6, 0.0)}.get(k, (1.11, 3.0))  # Un LED cae unos 2 mV menos por grado, sea del color que sea
        return {**p, "isat": junction(p["isat"], p["n"], gap, xti), "vt": vt(temp_c), "temp_c": temp_c}
    if k in ("npn", "pnp"):
        return {**p, "isat": junction(p["isat"], p["n"], 1.11, 3.0), "bf": p["bf"] * ratio**1.5, "vt": vt(temp_c), "temp_c": temp_c}
    if k in ("nmos", "pmos"):
        return {**p, "k": p["k"] * ratio**-2, "vth": p["vth"] * (1 - 0.0025 * (temp_c - DEFAULT_AMBIENT)),
                "body_isat": junction(p["body_isat"], p["body_n"], 1.11, 3.0), "vt": vt(temp_c), "temp_c": temp_c}
    if k == "regulator" and temp_c >= p["thermal_c"]:  # Se protege: deja de dar corriente
        return {**p, "imax": p["imax"] * 1e-3, "temp_c": temp_c}
    return {**p, "temp_c": temp_c}


def provenance(kind: str, props: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """De dónde sale cada cifra y cada parámetro derivado; marca lo supuesto."""
    k = kind_of(kind)
    figs, controls = _overrides(k, props)
    temperature = float(controls.get("temp_c", DEFAULT_AMBIENT))
    out: list[dict[str, Any]] = []
    for key, f in spec(k)["figures"].items():
        item = {"parameter": key, "value": figs.get(key, f["value"]), "what": f["what"], "unit": f.get("unit", "")}
        if "source" in f:
            item["source"] = f["source"]
        else:
            item["assumed"] = True
        out.append(item)
    _, notes = _params(k, figs, temperature)
    out.extend(notes)
    return out


# --- Ayudas numéricas ------------------------------------------------------------------------------

def pnjlim(vnew: float, vold: float, thermal: float, vcrit: float) -> float:
    """Límite de salto de una unión como en SPICE: no deja que la exponencial se dispare en un paso."""
    if vnew > vcrit and abs(vnew - vold) > 2.0 * thermal:
        if vold > 0:
            arg = 1.0 + (vnew - vold) / thermal
            vnew = vold + thermal * math.log(arg) if arg > 0 else vcrit
        else:
            vnew = thermal * math.log(max(vnew / thermal, 1e-12))
    return vnew


def _clip_exponential(v: float) -> float:
    """Exp con una prolongación lineal por encima de 600 para que no desborde."""
    if v > 600.0:
        return math.exp(600.0) * (1.0 + v - 600.0)
    return math.exp(v)


def _smooth_current(v: float, v0: float, r: float, knee: float = 0.05) -> tuple[float, float]:
    """Corriente creciente que pasa por v0 con pendiente 1/r, suavizada en una rodilla."""
    x = (v - v0) / knee
    if x > 40:
        e = _clip_exponential(x)
        return r**(-1) * knee * math.log1p(e), r**(-1) / (1 + math.exp(-min(x, 40)))
    if x < -40:
        e = math.exp(x)
        return r**(-1) * knee * e, r**(-1) * e / (1 + e)
    e = math.exp(x)
    return r**(-1) * knee * math.log1p(e), r**(-1) * e / (1 + e)


class Device:
    """Base de todas las piezas sueltas. Cada una añade su `stamp`, su `commit` y su estado."""

    def __init__(self, kind: str, props: dict[str, Any] | None = None, *, ambient_c: float = DEFAULT_AMBIENT, breaks: bool = False) -> None:
        self.kind = kind_of(kind)
        self.serial = _next_serial()
        self.spec = spec(self.kind)
        self.props = dict(props or {})
        self.pins = tuple(self.spec["pins"])
        self.internal = tuple(self.spec.get("internal", ()))
        self.breaks = bool(self.props.get("breaks", breaks))
        self.ambient_c = float(ambient_c)
        self.temperature = float(self.props.get("temp_c", ambient_c))
        self.params = parameters(self.kind, self.props, self.temperature)
        self.params["temp_c"] = self.temperature
        self.rth_ja = float(self.props.get("rth_ja", self.params.get("rth_ja", 100.0)))
        self.tau_s = float(self.props.get("tau_s", self.params.get("tau", 10.0)))
        self.tmax_c = float(self.params.get("tmax_c", 150.0))
        self._vlimit = self.params.get("vmax")
        self._ilimit = self.params.get("imax")
        self._plimit = self.params.get("pmax")
        self._exp_thermal = math.exp
        self.temp_c = self.temperature
        self.power = 0.0
        self.broken = False
        self.failure = self.spec["failure"]
        self.warnings: dict[str, dict[str, Any]] = {}
        self.nodes: dict[str, int] = {}
        self.limiting = False
        self.changed = False
        self.linear_pass = False
        self.needs_prev = False
        self._vprev: dict[str, float] = {p: 0.0 for p in (*self.pins, *self.internal)}
        self._viter: dict[str, float] = dict(self._vprev)
        self._extra: dict[str, Any] = {}
        self._loss_power: float | None = None
        self._last_i: dict[str, float] = {p: 0.0 for p in self.pins}
        self._setup()

    def _setup(self) -> None:
        pass

    def bind(self, nodes: list[int]) -> None:
        self.nodes = dict(zip((*self.pins, *self.internal), nodes, strict=True))

    def n(self, pin: str) -> int:
        return self.nodes[pin]

    def v(self, voltages: np.ndarray, pin: str) -> float:
        return float(voltages[self.nodes[pin]])

    def reset_iteration(self) -> None:
        """Al empezar cada Newton, las uniones parten del último punto aceptado."""
        self._viter = dict(self._vprev)
        self.limiting = False

    def warn(self, code: str, text: str, level: str = "warning") -> None:
        if code not in self.warnings:
            self.warnings[code] = {"code": code, "level": level, "text": text}

    def break_now(self, why: str) -> None:
        if not self.broken:
            self.broken = True
            self.warn("broken", f"La pieza «{self.kind}» se ha roto ({why}) y queda en {'corto' if self.failure == 'short' else 'abierto'}.", "error")

    def _thermal(self, power: float, dt: float) -> None:
        power = power if power > 0.0 else 0.0
        self.power = power
        steady = self.ambient_c + power * self.rth_ja
        if self.tau_s <= 0:
            self.temp_c = steady
        else:
            self.temp_c = steady + (self.temp_c - steady) * self._exp_thermal(-dt / self.tau_s)
        self.temperature = self.temp_c

    def _check_limits(self, voltage: float, current: float, *, extra_voltage: float | None = None) -> None:
        if self.warnings and "broken" in self.warnings:
            return
        v = abs(voltage)
        if extra_voltage is not None and abs(extra_voltage) > v:
            v = abs(extra_voltage)
        hit = None
        vmax, imax, pmax = self._vlimit, self._ilimit, self._plimit
        if vmax is not None and v > vmax:
            self.warn("overvoltage", f"«{self.kind}» recibe {v:.3g} V y aguanta {vmax:.3g} V.", "error")
            hit = hit or f"{v:.3g} V > {vmax:g} V"
        if imax is not None and abs(current) > imax:
            self.warn("overcurrent", f"«{self.kind}» lleva {abs(current):.3g} A y aguanta {imax:.3g} A.", "error")
            hit = hit or f"{abs(current):.3g} A > {imax:g} A"
        if pmax is not None and self.power > pmax:
            self.warn("overpower", f"«{self.kind}» disipa {self.power:.3g} W y aguanta {pmax:.3g} W.", "error")
            hit = hit or f"{self.power:.3g} W > {pmax:g} W"
        if self.temp_c > self.tmax_c:
            self.warn("overtemperature", f"«{self.kind}» está a {self.temp_c:.3g} °C y aguanta {self.tmax_c:.3g} °C.", "error")
            hit = hit or f"{self.temp_c:.3g} °C > {self.tmax_c:g} °C"
        if hit and self.breaks:
            self.break_now(hit)

    def _record(self, voltages: np.ndarray, currents: dict[str, float], dt: float, extra: dict[str, Any] | None = None) -> None:
        nodes, p = self.nodes, 0.0
        for pin, i in currents.items():
            p += float(voltages[nodes[pin]]) * i
        if self._loss_power is not None:
            p = self._loss_power
            self._loss_power = None
        self._last_i = currents
        self._thermal(p, dt)
        if self.needs_prev:
            prev = self._vprev
            for pin in (*self.pins, *self.internal):
                prev[pin] = float(voltages[nodes[pin]])
        if extra is not None:
            self._extra = extra

    def status(self) -> dict[str, Any]:
        out = {"kind": self.kind, "temp_c": round(self.temp_c, 3), "power_w": round(self.power, 6),
               "broken": self.broken, "warnings": list(self.warnings.values())}
        out.update(self._extra)
        return out

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        raise NotImplementedError

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        raise NotImplementedError

    def next_event(self) -> float | None:
        return None

    def advance(self, time: float) -> None:
        pass


# --- Piezas lineales ------------------------------------------------------------------------------

class Resistor(Device):
    def _setup(self) -> None:
        self.ohms = self.params["ohms"]
        self._r_ref = self.ohms

    @property
    def resistance(self) -> float:
        t = self.temp_c - DEFAULT_AMBIENT
        return max(self.ohms * (1.0 + self.params["tcr"] * t), 1e-9)

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        sys.add_g(self.n("1"), self.n("2"), 1.0 / self.resistance)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        v = float(voltages[self.nodes["1"]] - voltages[self.nodes["2"]])
        i = v / (1e9 if self.broken else self.resistance)
        self._volt = v
        self._record(voltages, {"1": i, "2": -i}, dt)
        self._check_limits(v, i)

    def status(self) -> dict[str, Any]:
        out = super().status()
        out.update({"current_A": round(self._last_i.get("1", 0.0), 6), "voltage_V": round(abs(getattr(self, "_volt", 0.0)), 6)})
        return out


class Capacitor(Device):
    def _setup(self) -> None:
        self.c = self.params["farads"]
        self.esr = self.params["esr"]
        self.g_leak = self.params["g_leak"]
        self.vc = float(self.props.get("v0", 0.0))
        self._current = 0.0
        if "v0" in self.props:
            self._vprev["1"], self._vprev["2"] = self.vc, 0.0

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            if self.failure == "short":
                sys.add_g(self.n("1"), self.n("2"), 1e3)
            return
        g_eff = self.c / (dt + self.esr * self.c) if self.esr > 0 else self.c / dt
        sys.add_g(self.n("1"), self.n("2"), g_eff)
        sys.add_i(self.n("1"), self.n("2"), -g_eff * self.vc)
        sys.add_g(self.n("1"), self.n("2"), self.g_leak)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            v = float(voltages[self.nodes["1"]] - voltages[self.nodes["2"]])
            i = v * 1e3 if self.failure == "short" else 0.0
            self._record(voltages, {"1": i, "2": -i}, dt)
            self._volt = v
            return
        g_eff = self.c / (dt + self.esr * self.c) if self.esr > 0 else self.c / dt
        v_term = float(voltages[self.nodes["1"]] - voltages[self.nodes["2"]])
        i = g_eff * (v_term - self.vc) + self.g_leak * v_term
        self.vc = v_term - self.esr * (i - self.g_leak * v_term)
        self._current, self._volt = i, v_term
        self._loss_power = self.esr * i * i + self.g_leak * v_term * v_term
        self._record(voltages, {"1": i, "2": -i}, dt)
        self._check_limits(v_term, i)

    def status(self) -> dict[str, Any]:
        out = super().status()
        out.update({"current_A": round(self._last_i.get("1", 0.0), 6), "voltage_V": round(getattr(self, "_volt", 0.0), 6),
                    "charge_C": round(self.c * self.vc, 9)})
        return out


class Inductor(Device):
    def _setup(self) -> None:
        self.l = self.params["henries"]
        self.dcr = self.params["dcr"]
        self.isat = self.params["isat"]
        self.i = float(self.props.get("i0", 0.0))
        self.flux = self._flux(self.i)
        self._v = 0.0

    def _flux(self, i: float) -> float:
        if self.isat <= 0:
            return self.l * i
        return self.l * self.isat * math.atan(i / self.isat)

    def _linc(self, i: float) -> float:
        if self.isat <= 0:
            return self.l
        return self.l / (1.0 + (i / self.isat) ** 2)

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        if self.isat <= 0:
            g = dt / (self.l + self.dcr * dt)
            i0 = self.i * self.l / (self.l + self.dcr * dt)
            sys.add_g(self.n("1"), self.n("2"), g)
            sys.add_i(self.n("1"), self.n("2"), i0)
            return
        a, b = self.n("1"), self.n("2")
        vdiff = self.v(voltages, "1") - self.v(voltages, "2")
        current = self.i
        for _ in range(20):
            linc = self._linc(current)
            dv = (self._flux(current) - self.flux) / dt + self.dcr * current - vdiff
            ddf = linc / dt + self.dcr
            step = dv / max(ddf, 1e-12)
            current -= max(min(step, self.isat * 2.0), -self.isat * 2.0)
            if abs(step) <= 1e-9 * max(abs(current), 1e-6):
                break
        linc = self._linc(current)
        g = 1.0 / (linc / dt + self.dcr) if (linc / dt + self.dcr) > 0 else 1e9
        i_lin = current
        sys.add_terms([a, b], [i_lin, -i_lin], [[g, -g], [-g, g]], [vdiff, 0.0])

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._v = float(voltages[self.nodes["1"]] - voltages[self.nodes["2"]])
            self._record(voltages, {"1": 0.0, "2": 0.0}, dt)
            return
        vdiff = float(voltages[self.nodes["1"]] - voltages[self.nodes["2"]])
        if self.isat <= 0:
            i = (dt * vdiff + self.l * self.i) / (self.l + self.dcr * dt)
        else:
            i = self.i
            for _ in range(20):
                linc = self._linc(i)
                f = (self._flux(i) - self.flux) / dt + self.dcr * i - vdiff
                df = linc / dt + self.dcr
                step = f / max(df, 1e-12)
                i -= max(min(step, self.isat * 2.0), -self.isat * 2.0)
                if abs(step) <= 1e-9 * max(abs(i), 1e-6):
                    break
        self.flux = self._flux(i)
        self.i = i
        self._v = vdiff
        self._loss_power = self.dcr * i * i
        self._record(voltages, {"1": i, "2": -i}, dt)
        self._check_limits(vdiff, i)

    def status(self) -> dict[str, Any]:
        out = super().status()
        out.update({"current_A": round(self._last_i.get("1", 0.0), 6), "voltage_V": round(getattr(self, "_v", 0.0), 6),
                    "flux_Wb": round(self.flux, 9)})
        return out


class Potentiometer(Device):
    def _setup(self) -> None:
        self.r = self.params["ohms"]
        self.pos = self.params["position"]
        self.rmin = self.params["rmin"]

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        r1 = max(self.r * self.pos, self.rmin)
        r3 = max(self.r * (1.0 - self.pos), self.rmin)
        sys.add_g(self.n("1"), self.n("2"), 1.0 / r1)
        sys.add_g(self.n("2"), self.n("3"), 1.0 / r3)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._record(voltages, {"1": 0.0, "2": 0.0, "3": 0.0}, dt, {"current_A": 0.0, "voltage_V": 0.0})
            return
        r1 = max(self.r * self.pos, self.rmin)
        r3 = max(self.r * (1.0 - self.pos), self.rmin)
        i12 = (self.v(voltages, "1") - self.v(voltages, "2")) / r1
        i23 = (self.v(voltages, "2") - self.v(voltages, "3")) / r3
        currents = {"1": i12, "2": i23 - i12, "3": -i23}
        self._record(voltages, currents, dt, {"current_A": round(max(abs(i12), abs(i23)), 6), "voltage_V": round(abs(self.v(voltages, "1") - self.v(voltages, "3")), 6)})
        self._check_limits(self.v(voltages, "1") - self.v(voltages, "3"), max(abs(i12), abs(i23)))


class Switch(Device):
    def _setup(self) -> None:
        self.closed = bool(self.params["closed"])

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        r = self.params["ron"] if self.closed else self.params["roff"]
        sys.add_g(self.n("1"), self.n("2"), 1.0 / r)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        r = 1e12 if self.broken else self.params["ron"] if self.closed else self.params["roff"]
        i = (self.v(voltages, "1") - self.v(voltages, "2")) / r
        self._record(voltages, {"1": i, "2": -i}, dt, {"current_A": round(i, 6), "voltage_V": round(self.v(voltages, "1") - self.v(voltages, "2"), 6), "closed": self.closed})
        self._check_limits(self.v(voltages, "1") - self.v(voltages, "2"), i)


class Fuse(Device):
    def _setup(self) -> None:
        self.i2t = 0.0
        self.blown = False

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken or self.blown:
            return
        sys.add_g(self.n("1"), self.n("2"), 1.0 / self.params["ohms"])

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken or self.blown:
            self._record(voltages, {"1": 0.0, "2": 0.0}, dt, {"current_A": 0.0, "voltage_V": round(self.v(voltages, "1") - self.v(voltages, "2"), 6), "i2t": round(self.i2t, 6), "blown": True})
            return
        i = (self.v(voltages, "1") - self.v(voltages, "2")) / self.params["ohms"]
        self.i2t += i * i * dt
        if self.i2t >= self.params["i2t"]:
            self.blown = True
            self.warn("blown", f"El fusible se ha fundido con {self.i2t:.3g} A²·s (aguanta {self.params['i2t']:.3g}).", "error")
        self._record(voltages, {"1": i if not self.blown else 0.0, "2": -i if not self.blown else 0.0}, dt,
                     {"current_A": round(i if not self.blown else 0.0, 6), "voltage_V": round(self.v(voltages, "1") - self.v(voltages, "2"), 6),
                      "i2t": round(self.i2t, 6), "blown": self.blown})
        if self.blown and self.breaks:
            self.break_now("corriente de fusión")
        self._check_limits(self.v(voltages, "1") - self.v(voltages, "2"), i)


# --- Diodos, LED y Zener --------------------------------------------------------------------------

class Diode(Device):
    """Diodo con unión exponencial, fuga, avalancha, capacidad y tiempo de tránsito."""

    def _setup(self) -> None:
        self.needs_prev = True
        p = self.params
        self.isat, self.ideal, self.vt = p["isat"], p["n"], p["vt"]
        self.g_leak, self.bv, self.ibv, self.n_bv = p["g_leak"], p["bv"], p["ibv"], p["n_bv"]
        self.cj, self.tt = p["cj"], p["tt"]
        self.q_prev = 0.0
        self._vcrit = self.ideal * self.vt * math.log(self.ideal * self.vt / (math.sqrt(2.0) * max(self.isat, 1e-30)))
        if "v0" in self.props:
            self._vprev["A"] = float(self.props["v0"])
            self.q_prev = self._charge(float(self.props["v0"]))[0]

    def _static(self, vd: float) -> tuple[float, float, float, float]:
        x = vd / (self.ideal * self.vt)
        ex = _clip_exponential(x)
        i_f = self.isat * (ex - 1.0)
        g_f = self.isat * ex / (self.ideal * self.vt)
        i = i_f + self.g_leak * vd
        g = g_f + self.g_leak
        if vd < -0.5 * self.bv:
            eb = _clip_exponential((-vd - self.bv) / (self.n_bv * self.vt))
            i -= self.ibv * eb
            g += self.ibv * eb / (self.n_bv * self.vt)
        return i, g, i_f, g_f

    def _charge(self, vd: float) -> tuple[float, float]:
        _, _, i_f, g_f = self._static(vd)
        return self.cj * vd + self.tt * i_f, self.cj + self.tt * g_f

    def _total(self, vd: float, dt: float) -> tuple[float, float]:
        i, g, _, _ = self._static(vd)
        q, dq = self._charge(vd)
        return i + (q - self.q_prev) / dt, g + dq / dt

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            if self.failure == "short":
                sys.add_g(self.n("A"), self.n("K"), 1e3)
            return
        vd = self.v(voltages, "A") - self.v(voltages, "K")
        vd_eval = pnjlim(vd, self._viter.get("A", self._vprev.get("A", 0.0)) - self._viter.get("K", self._vprev.get("K", 0.0)), self.ideal * self.vt, self._vcrit)
        self.limiting = abs(vd_eval - vd) > 1e-9
        self._viter["A"], self._viter["K"] = vd_eval, 0.0
        i, g = self._total(vd_eval, dt)
        sys.add_terms([self.n("A"), self.n("K")], [i, -i], [[g, -g], [-g, g]], [vd_eval, 0.0])

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            vd = self.v(voltages, "A") - self.v(voltages, "K")
            i = vd * 1e3 if self.failure == "short" else 0.0
            self._record(voltages, {"A": i, "K": -i}, dt, {"current_A": round(i, 6), "voltage_V": round(vd, 6), "brightness": 0.0})
            return
        vd = self.v(voltages, "A") - self.v(voltages, "K")
        i, _ = self._total(vd, dt)
        self.q_prev = self._charge(vd)[0]
        self._record(voltages, {"A": i, "K": -i}, dt, {"current_A": round(i, 6), "voltage_V": round(vd, 6), "brightness": 0.0})
        self._check_limits(abs(vd), i)


class Led(Diode):
    def _setup(self) -> None:
        super()._setup()
        self.color = self.params["color"]
        self.if_nominal = self.params["if_nominal"]
        self.iv_mcd = self.params["iv_mcd"]

    def _extra_state(self, vd: float, i: float) -> dict[str, Any]:
        ratio = max(i, 0.0) / max(self.if_nominal, 1e-9)
        return {"color": self.color, "brightness": round(min(max(ratio, 0.0), 1.0), 4),
                "luminous_mcd": round(max(i, 0.0) / max(self.if_nominal, 1e-9) * self.iv_mcd, 2)}

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        super().commit(voltages, dt, time)
        vd = self.v(voltages, "A") - self.v(voltages, "K")
        i = self._last_i.get("A", 0.0)
        self._extra = {**self._extra, **self._extra_state(vd, i)}


# --- Transistores ---------------------------------------------------------------------------------

class Bjt(Device):
    def _setup(self) -> None:
        self.needs_prev = True
        p = self.params
        self.polarity = p["polarity"]
        self.sign = 1.0 if self.polarity == "N" else -1.0
        self.isat, self.bf, self.br, self.ideal, self.vt = p["isat"], p["bf"], p["br"], p["n"], p["vt"]
        self.af, self.ar = p["alpha_f"], p["alpha_r"]
        self.cbe, self.cbc = p["cbe"], p["cbc"]

    def _core(self, vbe: float, vbc: float, dt: float, vbe_old: float, vbc_old: float) -> tuple[list[float], list[list[float]]]:
        vt_n = self.ideal * self.vt
        ef = _clip_exponential(vbe / vt_n)
        er = _clip_exponential(vbc / vt_n)
        i_f = self.isat * (ef - 1.0)
        i_r = self.isat * (er - 1.0)
        gf = self.isat * ef / vt_n
        gr = self.isat * er / vt_n
        ic = i_f - i_r
        ib = i_f / self.bf + i_r / self.br
        ie = -(ic + ib)
        # derivadas respecto a vbe y vbc
        dic_be, dic_bc = gf, -gr
        dib_be, dib_bc = gf / self.bf, gr / self.br
        currents = [ib, ic, ie]
        jac = [
            [dib_be + dib_bc, -dib_bc, -dib_be],
            [dic_be + dic_bc, -dic_bc, -dic_be],
            [-(dib_be + dic_be + dib_bc + dic_bc), dib_bc + dic_bc, dib_be + dic_be],
        ]
        return currents, jac

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            if self.failure == "short":
                sys.add_g(self.n("C"), self.n("E"), 1e3)
            return
        vb, vc, ve = self.v(voltages, "B"), self.v(voltages, "C"), self.v(voltages, "E")
        s = self.sign
        vbe_raw, vbc_raw = s * (vb - ve), s * (vb - vc)
        pvbe = s * (self._vprev.get("B", 0.0) - self._vprev.get("E", 0.0))
        pvbc = s * (self._vprev.get("B", 0.0) - self._vprev.get("C", 0.0))
        if hasattr(self, "_viter"):
            ivbe = s * (self._viter.get("B", 0.0) - self._viter.get("E", 0.0))
            ivbc = s * (self._viter.get("B", 0.0) - self._viter.get("C", 0.0))
        else:
            ivbe, ivbc = pvbe, pvbc
        vc_f = self.ideal * self.vt * math.log(self.ideal * self.vt / (math.sqrt(2.0) * max(self.isat, 1e-30)))
        vbe = pnjlim(vbe_raw, ivbe, self.ideal * self.vt, vc_f)
        vbc = pnjlim(vbc_raw, ivbc, self.ideal * self.vt, vc_f)
        self.limiting = abs(vbe - vbe_raw) > 1e-9 or abs(vbc - vbc_raw) > 1e-9
        self._viter["B"], self._viter["C"], self._viter["E"] = 0.0, -s * vbc, -s * vbe
        currents, jac = self._core(vbe, vbc, dt, pvbe, pvbc)
        actual = [s * i for i in currents]
        sys.add_terms([self.n("B"), self.n("C"), self.n("E")], actual, jac, [0.0, -s * vbc, -s * vbe])
        # capacidades lineales
        if self.cbe > 0:
            g = self.cbe / dt
            sys.add_g(self.n("B"), self.n("E"), g)
            sys.add_i(self.n("B"), self.n("E"), -g * (self._vprev.get("B", 0.0) - self._vprev.get("E", 0.0)))
        if self.cbc > 0:
            g = self.cbc / dt
            sys.add_g(self.n("B"), self.n("C"), g)
            sys.add_i(self.n("B"), self.n("C"), -g * (self._vprev.get("B", 0.0) - self._vprev.get("C", 0.0)))

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            vce = self.v(voltages, "C") - self.v(voltages, "E")
            i = vce * 1e3 if self.failure == "short" else 0.0
            self._record(voltages, {"B": 0.0, "C": i, "E": -i}, dt, {"current_A": round(i, 6), "voltage_V": round(vce, 6)})
            return
        s = self.sign
        vb, vc, ve = self.v(voltages, "B"), self.v(voltages, "C"), self.v(voltages, "E")
        vbe, vbc = s * (vb - ve), s * (vb - vc)
        currents, _ = self._core(vbe, vbc, dt, 0.0, 0.0)
        actual = {pin: s * currents[k] for k, pin in enumerate(("B", "C", "E"))}
        vce = vc - ve
        self._record(voltages, actual, dt, {"current_A": round(max(abs(x) for x in actual.values()), 6), "voltage_V": round(vce, 6),
                                             "vbe_V": round(vb - ve, 6), "vce_V": round(vce, 6)})
        self._check_limits(abs(vce), max(abs(x) for x in actual.values()))
        # comprobar tensiones inversas de la unión base-emisor
        vbe_fwd = s * (vb - ve)
        if self.params.get("vebo") and -vbe_fwd > self.params["vebo"]:
            self.warn("overvoltage", f"Unión base-emisor en inversa a {-vbe_fwd:.3g} V; aguanta {self.params['vebo']:.3g} V.", "error")
            if self.breaks:
                self.break_now("tensión inversa")

    def next_event(self) -> float | None:
        return None


class Mosfet(Device):
    def _setup(self) -> None:
        self.needs_prev = True
        p = self.params
        self.polarity = p["polarity"]
        self.sign = 1.0 if self.polarity == "N" else -1.0
        self.vth, self.k, self.lam = p["vth"], p["k"], p["lambda_"]
        self.cgs, self.cgd, self.cds = p["cgs"], p["cgd"], p["cds"]
        self.body_isat, self.body_n, self.vt = p["body_isat"], p["body_n"], p["vt"]
        self.vcrit = self.vt * math.log(self.vt / (math.sqrt(2.0) * max(self.body_isat, 1e-30)))

    def _channel(self, vgs: float, vds: float) -> tuple[float, float, float]:
        k, vth, lam = self.k, self.vth, self.lam
        if vgs <= vth:
            return 0.0, 0.0, 0.0
        vov = vgs - vth
        if vds < 0:
            # canal simétrico: se intercambian drenador y fuente
            i2, gm2, gds2 = self._channel(vgs - vds, -vds)
            return -i2, -gm2, gm2 + gds2
        if vds <= vov:
            base = (1.0 + lam * vds)
            i = k * (vov * vds - 0.5 * vds * vds) * base
            gm = k * vds * base
            gds = k * (vov - vds) * base + i * lam / max(base, 1e-12)
            return i, gm, gds
        base = 1.0 + lam * vds
        i = 0.5 * k * vov * vov * base
        gm = k * vov * base
        gds = 0.5 * k * vov * vov * lam
        return i, gm, gds

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            if self.failure == "short":
                sys.add_g(self.n("D"), self.n("S"), 1e3)
            return
        vg, vd, vs = self.v(voltages, "G"), self.v(voltages, "D"), self.v(voltages, "S")
        s = self.sign
        vgs, vds = s * (vg - vs), s * (vd - vs)
        id_ch, gm, gds = self._channel(vgs, vds)
        # corrientes de terminales reales: G=0, D=+s*id, S=-s*id
        currents = [0.0, s * id_ch, -s * id_ch]
        jac = [
            [0.0, 0.0, 0.0],
            [gm, gds, -(gm + gds)],
            [-gm, -gds, gm + gds],
        ]
        vref = [vg, vd, vs]
        # diodo interno
        if s > 0:
            a_idx, k_idx = 2, 1  # A=S, K=D
            vd_body = vs - vd
        else:
            a_idx, k_idx = 1, 2  # A=D, K=S
            vd_body = vd - vs
        x = vd_body / (self.body_n * self.vt)
        ex = _clip_exponential(x)
        i_body = self.body_isat * (ex - 1.0)
        g_body = self.body_isat * ex / (self.body_n * self.vt) + 1e-12
        # se suma al terminal A y se resta al K
        currents[a_idx] += i_body
        currents[k_idx] -= i_body
        jac[a_idx][a_idx] += g_body
        jac[a_idx][k_idx] -= g_body
        jac[k_idx][a_idx] -= g_body
        jac[k_idx][k_idx] += g_body
        sys.add_terms([self.n("G"), self.n("D"), self.n("S")], currents, jac, vref)
        # capacidades
        for a, b, c in (("G", "S", self.cgs), ("G", "D", self.cgd), ("D", "S", self.cds)):
            if c <= 0:
                continue
            g = c / dt
            sys.add_g(self.n(a), self.n(b), g)
            sys.add_i(self.n(a), self.n(b), -g * (self._vprev.get(a, 0.0) - self._vprev.get(b, 0.0)))

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            vds = self.v(voltages, "D") - self.v(voltages, "S")
            i = vds * 1e3 if self.failure == "short" else 0.0
            self._record(voltages, {"G": 0.0, "D": i, "S": -i}, dt, {"current_A": round(i, 6), "voltage_V": round(vds, 6)})
            return
        vg, vd, vs = self.v(voltages, "G"), self.v(voltages, "D"), self.v(voltages, "S")
        s = self.sign
        vgs, vds = s * (vg - vs), s * (vd - vs)
        id_ch, _, _ = self._channel(vgs, vds)
        vd_body = vs - vd if s > 0 else vd - vs
        i_body = self.body_isat * (_clip_exponential(vd_body / (self.body_n * self.vt)) - 1.0)
        id_drain = s * id_ch + (-i_body if s > 0 else i_body)
        currents = {"G": 0.0, "D": id_drain, "S": -id_drain}
        self._record(voltages, currents, dt, {"current_A": round(abs(id_drain), 6), "voltage_V": round(vd - vs, 6),
                                             "vgs_V": round(vg - vs, 6), "vds_V": round(vd - vs, 6)})
        self._check_limits(abs(vd - vs), abs(id_drain))
        if abs(vg - vs) > self.params.get("vgs_max", 20.0):
            self.warn("overvoltage", f"Puerta-fuente a {abs(vg - vs):.3g} V; aguanta {self.params['vgs_max']:g} V.", "error")
            if self.breaks:
                self.break_now("tensión de puerta")

    def next_event(self) -> float | None:
        return None


# --- Tiristores, optoacoplador y relé --------------------------------------------------------------

class Scr(Device):
    def _setup(self) -> None:
        p = self.params
        self.von, self.ron, self.vt_on, self.it = p["von"], p["ron"], p["vt"], p["it"]
        self.ih, self.igt, self.vgt, self.ton = p["ih"], p["igt"], p["vgt"], p["ton"]
        self.vt = vt(self.temperature)
        self.on = False
        self._on_at: float | None = None
        self._next_event_at: float | None = None
        self._current = 0.0

    def next_event(self) -> float | None:
        return self._next_event_at

    def advance(self, time: float) -> None:
        if self._next_event_at is not None and time >= self._next_event_at - 1e-15:
            self.on = True
            self.changed = True
            self._on_at = None
            self._next_event_at = None

    def _on_current(self, v: float) -> tuple[float, float]:
        i, g = _smooth_current(v, self.von, self.ron, 0.05)
        return i, g

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            if self.failure == "short":
                sys.add_g(self.n("A"), self.n("K"), 1e3)
            return
        a, k, g = self.n("A"), self.n("K"), self.n("G")
        vak = self.v(voltages, "A") - self.v(voltages, "K")
        vgk = self.v(voltages, "G") - self.v(voltages, "K")
        # puerta: unión suave que conduce hacia K
        ig, gg = _smooth_current(vgk, self.vgt, 50.0, 0.05)
        sys.add_terms([g, k], [ig, -ig], [[gg, -gg], [-gg, gg]], [vgk, 0.0])
        if self.on:
            i, gc = self._on_current(vak)
            sys.add_terms([a, k], [i, -i], [[gc, -gc], [-gc, gc]], [vak, 0.0])
        else:
            sys.add_g(a, k, 1e-9)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._record(voltages, {"A": 0.0, "K": 0.0, "G": 0.0}, dt, {"current_A": 0.0, "voltage_V": round(self.v(voltages, "A") - self.v(voltages, "K"), 6), "on": self.on})
            return
        vak = self.v(voltages, "A") - self.v(voltages, "K")
        vgk = self.v(voltages, "G") - self.v(voltages, "K")
        if self.on:
            i, _ = self._on_current(vak)
            if i < self.ih and vak < self.von + 0.2:
                self.on = False
                self.changed = True  # El paso siguiente empieza de nuevo: la tensión salta
        else:
            i = vak * 1e-9
        ig, _ = _smooth_current(vgk, self.vgt, 50.0, 0.05)
        self._current = i if self.on else i
        self._record(voltages, {"A": i, "K": -i, "G": ig}, dt, {"current_A": round(i if self.on else i, 6),
                                                                 "voltage_V": round(vak, 6), "on": self.on})
        self._check_limits(abs(vak), max(abs(i), abs(ig)))
        if not self.on and vgk > self.vgt and ig > self.igt and vak > 0.2 and self._next_event_at is None:
            self._next_event_at = time + self.ton

    def advance_state(self, time: float) -> None:
        self.advance(time)


class Triac(Device):
    def _setup(self) -> None:
        p = self.params
        self.von, self.ron, self.vt_on, self.it = p["von"], p["ron"], p["vt"], p["it"]
        self.ih, self.igt, self.vgt, self.ton = p["ih"], p["igt"], p["vgt"], p["ton"]
        self.vt = vt(self.temperature)
        self.on = False
        self._next_event_at: float | None = None

    def next_event(self) -> float | None:
        return self._next_event_at

    def advance(self, time: float) -> None:
        if self._next_event_at is not None and time >= self._next_event_at - 1e-15:
            self.on = True
            self.changed = True
            self._next_event_at = None

    def _symmetric(self, v: float) -> tuple[float, float]:
        i1, g1 = _smooth_current(v, self.von, self.ron, 0.05)
        i2, g2 = _smooth_current(-v, self.von, self.ron, 0.05)
        return i1 - i2, g1 + g2

    def _gate(self, v: float) -> tuple[float, float]:
        """La puerta conduce hacia MT1 en los dos sentidos."""
        i1, g1 = _smooth_current(v, self.vgt, 50.0, 0.05)
        i2, g2 = _smooth_current(-v, self.vgt, 50.0, 0.05)
        return i1 - i2, g1 + g2

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            if self.failure == "short":
                sys.add_g(self.n("MT1"), self.n("MT2"), 1e3)
            return
        m1, m2, g = self.n("MT1"), self.n("MT2"), self.n("G")
        v12 = self.v(voltages, "MT2") - self.v(voltages, "MT1")
        vg1 = self.v(voltages, "G") - self.v(voltages, "MT1")
        ig, gg = self._gate(vg1)
        sys.add_terms([g, m1], [ig, -ig], [[gg, -gg], [-gg, gg]], [vg1, 0.0])
        if self.on:
            i, gc = self._symmetric(v12)
            sys.add_terms([m1, m2], [-i, i], [[gc, -gc], [-gc, gc]], [0.0, v12])
        else:
            sys.add_g(m1, m2, 1e-9)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._record(voltages, {"MT1": 0.0, "MT2": 0.0, "G": 0.0}, dt, {"current_A": 0.0, "voltage_V": 0.0, "on": self.on})
            return
        v12 = self.v(voltages, "MT2") - self.v(voltages, "MT1")
        if self.on:
            i, _ = self._symmetric(v12)
            if abs(i) < self.ih and abs(v12) < self.von + 0.2:
                self.on = False
                self.changed = True  # El paso siguiente empieza de nuevo: la tensión salta
        else:
            i = v12 * 1e-9
        vg1 = self.v(voltages, "G") - self.v(voltages, "MT1")
        ig, _ = self._gate(vg1)
        if not self.on and self._next_event_at is None and abs(vg1) > self.vgt and abs(ig) > self.igt and abs(v12) > 0.5:
            self._next_event_at = time + self.ton
        self._record(voltages, {"MT1": -i, "MT2": i, "G": ig}, dt, {"current_A": round(i, 6), "voltage_V": round(v12, 6), "on": self.on})
        self._check_limits(abs(v12), max(abs(i), abs(ig)))


class Optocoupler(Device):
    def _setup(self) -> None:
        self.needs_prev = True
        p = self.params
        self.vt, self.n_led, self.isat_led = p["vt"], p["n"], p["isat"]
        self.g_leak, self.bv, self.ibv, self.n_bv = p["g_leak"], p["bv"], p["ibv"], p["n_bv"]
        self.cj, self.tt = p["cj"], p["tt"]
        self.ctr, self.hfe = p["ctr"], p["hfe"]
        self.vce_sat = p["vce_sat"]
        self._q_prev = 0.0
        self._vcrit = self.n_led * self.vt * math.log(self.n_led * self.vt / (math.sqrt(2.0) * max(self.isat_led, 1e-30)))
        self._base_i = 0.0
        self._vbe_b = 0.0
        self._vbc_b = 0.0
        self._bjt_is = 1e-14

    def _led_current(self, v: float) -> tuple[float, float]:
        x = v / (self.n_led * self.vt)
        ex = _clip_exponential(x)
        i_f = self.isat_led * (ex - 1.0)
        g_f = self.isat_led * ex / (self.n_led * self.vt)
        i = i_f + self.g_leak * v
        g = g_f + self.g_leak
        if v < -0.5 * self.bv:
            eb = _clip_exponential((-v - self.bv) / (self.n_bv * self.vt))
            i -= self.ibv * eb
            g += self.ibv * eb / (self.n_bv * self.vt)
        return i, g

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        # LED
        va, vk = self.v(voltages, "A"), self.v(voltages, "K")
        vled = va - vk
        pv = self._vprev.get("A", 0.0) - self._vprev.get("K", 0.0)
        if hasattr(self, "_viter"):
            pv_i = self._viter.get("A", 0.0) - self._viter.get("K", 0.0)
        else:
            pv_i = pv
        vled_e = pnjlim(vled, pv_i, self.n_led * self.vt, self._vcrit)
        self._viter["A"], self._viter["K"] = vled_e, 0.0
        i_led, g_led = self._led_current(vled_e)
        if self.cj > 0:
            g_c = self.cj / dt
            i_led += g_c * (vled_e - pv)
            g_led += g_c
        sys.add_terms([self.n("A"), self.n("K")], [i_led, -i_led], [[g_led, -g_led], [-g_led, g_led]], [vled_e, 0.0])
        # fototransistor: corriente de base inyectada = ctr * i_led / hfe
        if i_led > 0:
            ib = i_led * self.ctr / self.hfe
        else:
            ib = 0.0
        vc, ve = self.v(voltages, "C"), self.v(voltages, "E")
        vb = self.v(voltages, "B")
        vbe, vbc = vb - ve, vb - vc
        pvbe = self._vprev.get("B", 0.0) - self._vprev.get("E", 0.0)
        pvbc = self._vprev.get("B", 0.0) - self._vprev.get("C", 0.0)
        if hasattr(self, "_viter"):
            ivbe = self._viter.get("B", 0.0) - self._viter.get("E", 0.0)
            ivbc = self._viter.get("B", 0.0) - self._viter.get("C", 0.0)
        else:
            ivbe, ivbc = pvbe, pvbc
        vbe_e = pnjlim(vbe, ivbe, self.vt, self._vcrit)
        vbc_e = pnjlim(vbc, ivbc, self.vt, self._vcrit)
        self.limiting = abs(vbe_e - vbe) > 1e-9 or abs(vbc_e - vbc) > 1e-9 or abs(vled_e - vled) > 1e-9
        self._viter["B"], self._viter["C"], self._viter["E"] = 0.0, -vbc_e, -vbe_e
        vt_n = self.vt
        ef, er = _clip_exponential(vbe_e / vt_n), _clip_exponential(vbc_e / vt_n)
        i_f = self._bjt_is * (ef - 1.0)
        i_r = self._bjt_is * (er - 1.0)
        gf, gr = self._bjt_is * ef / vt_n, self._bjt_is * er / vt_n
        af = self.hfe / (self.hfe + 1.0)
        ic = af * i_f - i_r
        ib_bjt = (1.0 - af) * i_f + i_r
        ie = -(ic + ib_bjt)
        dic_be, dic_bc = af * gf, -gr
        dib_be, dib_bc = (1.0 - af) * gf, gr
        jac = [
            [dib_be + dib_bc + 1e-9, -dib_bc, -dib_be],
            [dic_be + dic_bc, -dic_bc, -dic_be],
            [-(dib_be + dic_be + dib_bc + dic_bc), dib_bc + dic_bc, dib_be + dic_be],
        ]
        bnode = self.n("B")
        sys.add_terms([bnode, self.n("C"), self.n("E")], [ib_bjt, ic, ie], jac, [0.0, -vbc_e, -vbe_e])
        if ib > 0:
            sys.add_i(self.n("E"), bnode, ib)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._record(voltages, {"A": 0.0, "K": 0.0, "C": 0.0, "E": 0.0}, dt, {"current_A": 0.0, "voltage_V": 0.0, "ctr_effective": 0.0})
            return
        vled = self.v(voltages, "A") - self.v(voltages, "K")
        i_led, _ = self._led_current(vled)
        vb, vc, ve = self.v(voltages, "B"), self.v(voltages, "C"), self.v(voltages, "E")
        vbe, vbc = vb - ve, vb - vc
        vt_n = self.vt
        ef, er = _clip_exponential(vbe / vt_n), _clip_exponential(vbc / vt_n)
        i_f = self._bjt_is * (ef - 1.0)
        i_r = self._bjt_is * (er - 1.0)
        af = self.hfe / (self.hfe + 1.0)
        ic = af * i_f - i_r
        ic_total = ic
        currents = {"A": i_led, "K": -i_led, "C": ic_total, "E": -ic_total}
        self._record(voltages, currents, dt,
                     {"current_A": round(i_led, 6), "collector_A": round(ic_total, 6), "voltage_V": round(vc - ve, 6),
                      "led_A": round(i_led, 6), "ctr_effective": round(max(ic_total, 0.0) / max(i_led, 1e-12), 3)})
        self._check_limits(vled, max(abs(i_led), abs(ic_total)))
        if vc - ve > self.params.get("vceo", 80.0):
            self.warn("overvoltage", f"Fototransistor a {vc - ve:.3g} V; aguanta {self.params['vceo']:g} V.", "error")
            if self.breaks:
                self.break_now("tensión colector-emisor")


class Relay(Device):
    def _setup(self) -> None:
        p = self.params
        self.coil_ohms, self.coil_l = p["coil_ohms"], p["coil_henries"]
        self.pull_v, self.release_v = p["pull_v"], p["release_v"]
        self.pull_t, self.release_t = p["pull"], p["release"]
        self.contact_ohms, self.isolation = p["contact_ohms"], p["isolation_ohms"]
        self.energized = False
        self.coil_i = 0.0
        self._since: float | None = None
        self._next_event_at: float | None = None
        self._coil_v = 0.0

    def next_event(self) -> float | None:
        return self._next_event_at

    def advance(self, time: float) -> None:
        if self._next_event_at is not None and time >= self._next_event_at - 1e-15:
            self.energized = not self.energized
            self.changed = True
            self._since = None
            self._next_event_at = None

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        # bobina como inductor con DCR
        coil_l, coil_r = self.coil_l, self.coil_ohms
        if coil_l <= 0:
            sys.add_g(self.n("COIL1"), self.n("COIL2"), 1.0 / coil_r)
        else:
            g = dt / (coil_l + coil_r * dt)
            i0 = self.coil_i * coil_l / (coil_l + coil_r * dt)
            sys.add_g(self.n("COIL1"), self.n("COIL2"), g)
            sys.add_i(self.n("COIL1"), self.n("COIL2"), i0)
        # contactos (COM-NO cerrado cuando está atraído, COM-NC en reposo)
        com = self.n("COM")
        if self.energized:
            sys.add_g(com, self.n("NO"), 1.0 / self.contact_ohms)
            sys.add_g(com, self.n("NC"), 1.0 / self.isolation)
        else:
            sys.add_g(com, self.n("NO"), 1.0 / self.isolation)
            sys.add_g(com, self.n("NC"), 1.0 / self.contact_ohms)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._record(voltages, {"COIL1": 0.0, "COIL2": 0.0, "COM": 0.0, "NO": 0.0, "NC": 0.0}, dt,
                         {"current_A": 0.0, "voltage_V": 0.0, "energized": self.energized})
            return
        v_coil = self.v(voltages, "COIL1") - self.v(voltages, "COIL2")
        if self.coil_l <= 0:
            i = v_coil / self.coil_ohms
        else:
            i = (dt * v_coil + self.coil_l * self.coil_i) / (self.coil_l + self.coil_ohms * dt)
        self.coil_i = i
        self._coil_v = v_coil
        # retardo de atracción/suelta; una bobina al revés no atrae
        if not self.energized and v_coil >= self.pull_v:
            if self._since is None:
                self._since = time
                self._next_event_at = time + self.pull_t
        elif self.energized and abs(v_coil) <= self.release_v:
            if self._since is None:
                self._since = time
                self._next_event_at = time + self.release_t
        else:
            self._since = None
            self._next_event_at = None
        # corrientes de contactos
        vcom, vno, vnc = self.v(voltages, "COM"), self.v(voltages, "NO"), self.v(voltages, "NC")
        if self.energized:
            i_no = (vcom - vno) / self.contact_ohms
            i_nc = (vcom - vnc) / self.isolation
        else:
            i_no = (vcom - vno) / self.isolation
            i_nc = (vcom - vnc) / self.contact_ohms
        currents = {"COIL1": i, "COIL2": -i, "COM": i_no + i_nc, "NO": -i_no, "NC": -i_nc}
        self._record(voltages, currents, dt, {"current_A": round(i, 6), "voltage_V": round(v_coil, 6), "energized": self.energized,
                                             "contact_V": round(vcom - (vno if self.energized else vnc), 6)})
        self._check_limits(abs(v_coil), abs(i), extra_voltage=abs(vcom - vno))
        if self.temp_c > self.tmax_c and self.breaks:
            self.break_now("temperatura")


# --- Operacional, comparador y regulador ----------------------------------------------------------

def _output_stage(vcc: float, gnd: float, out: float, state: int, *, vdrop_high: float, vdrop_low: float,
                  rout: float, ilim: float, iq: float, enabled: bool = True, open_collector: bool = False) -> tuple[list[float], list[list[float]]]:
    """Etapa de salida digital: devuelve corrientes [VCC, GND, OUT] y su jacobiano."""
    if not enabled:
        iq_p = iq if vcc - gnd > 0 else 0.0
        return [iq_p, -iq_p, 0.0], [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
    if state:
        target = vcc - vdrop_high
        dtarget_dvcc, dtarget_dgnd = 1.0, 0.0
    else:
        target = gnd + vdrop_low
        dtarget_dvcc, dtarget_dgnd = 0.0, 1.0
    if open_collector and state:
        # colector abierto: solo baja; arriba queda suelto
        return [iq if vcc - gnd > 0 else 0.0, -(iq if vcc - gnd > 0 else 0.0), 0.0], [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
    x = (out - target) / rout
    i_out = max(min(x, ilim), -ilim)
    inside = abs(x) < ilim
    # Al límite de corriente no vale pendiente 0: con un nudo sin carga Newton salta a miles de millones de voltios y vuelve.
    # La secante hacia el valor de reposo da la misma corriente y siempre acerca.
    g = 1.0 / rout if inside else ilim / abs(out - target)
    dout_dout = g
    dout_dvcc = -g * dtarget_dvcc if state else 0.0
    dout_dgnd = -g * dtarget_dgnd if not state else 0.0
    if i_out < 0:
        d_vcc_out, d_vcc_vcc, d_vcc_gnd = -dout_dout, -dout_dvcc, -dout_dgnd
        d_gnd_out = d_gnd_vcc = d_gnd_gnd = 0.0
    elif i_out > 0:
        d_gnd_out, d_gnd_vcc, d_gnd_gnd = -dout_dout, -dout_dvcc, -dout_dgnd
        d_vcc_out = d_vcc_vcc = d_vcc_gnd = 0.0
    else:
        d_vcc_out = d_vcc_vcc = d_vcc_gnd = d_gnd_out = d_gnd_vcc = d_gnd_gnd = 0.0
    iq_on = iq if vcc - gnd > 0 else 0.0
    i_vcc = iq_on + max(-i_out, 0.0)
    i_gnd = -iq_on - max(i_out, 0.0)
    currents = [i_vcc, i_gnd, i_out]
    jac = [
        [d_vcc_vcc, d_vcc_gnd, d_vcc_out],
        [d_gnd_vcc, d_gnd_gnd, d_gnd_out],
        [dout_dvcc, dout_dgnd, dout_dout],
    ]
    return currents, jac


class Opamp(Device):
    def _setup(self) -> None:
        p = self.params
        self.gain, self.slew, self.voh_drop, self.vol_margin = p["gain"], p["slew"], p["voh_drop"], p["vol_margin"]
        self.ilim, self.rout, self.iq, self.offset, self.ibias = p["ilim"], p["rout"], p["iq"], p["offset"], p["ibias"]
        self.v_int = 0.0
        self._target = 0.0

    def _drive(self, voltages: np.ndarray, dt: float) -> tuple[float, list[float]]:
        vp = self.v(voltages, "IN+")
        vm = self.v(voltages, "IN-")
        vplus = self.v(voltages, "V+")
        vminus = self.v(voltages, "V-")
        desired = self.offset + self.gain * (vp - vm)
        if self.linear_pass:
            return desired, [self.gain, -self.gain, 0.0, 0.0]
        low = vminus + self.vol_margin
        high = max(vplus - self.voh_drop, low)
        ddes = [self.gain, -self.gain, 0.0, 0.0]  # d/d[IN+, IN-, V+, V-]
        if desired < low:
            target = low
            dtarget = [0.0, 0.0, 0.0, 1.0]
        elif desired > high:
            target = high
            dtarget = [0.0, 0.0, 1.0, 0.0]
        else:
            target = desired
            dtarget = ddes
        lim = self.slew * max(dt, 0.0)
        if target < self.v_int - lim:
            drive = self.v_int - lim
            ddrive = [0.0, 0.0, 0.0, 0.0]
        elif target > self.v_int + lim:
            drive = self.v_int + lim
            ddrive = [0.0, 0.0, 0.0, 0.0]
        else:
            drive = target
            ddrive = dtarget
        return drive, ddrive

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        drive, ddrive = self._drive(voltages, dt)
        self._target = drive
        vout = self.v(voltages, "OUT")
        vplus, vminus = self.v(voltages, "V+"), self.v(voltages, "V-")
        x = (vout - drive) / self.rout
        if self.linear_pass:
            i_out = max(min(x, 1e6), -1e6)
            g = 1.0 / self.rout
        else:
            i_out = max(min(x, self.ilim), -self.ilim)
            g = 1.0 / self.rout if abs(x) < self.ilim else 0.0
        # dI_out/d[IN+, IN-, V+, V-, OUT]
        d_i = [0.0] * 5
        for k in range(4):
            d_i[k] = -g * ddrive[k]
        d_i[4] = g
        if i_out < 0:
            d_plus = [-x for x in d_i]
            d_minus = [0.0] * 5
        elif i_out > 0:
            d_minus = [-x for x in d_i]
            d_plus = [0.0] * 5
        else:
            d_plus = [0.0] * 5
            d_minus = [0.0] * 5
        # corrientes de entrada: ibias entra por cada entrada y sale por V-
        i_inp = self.ibias
        i_inm = self.ibias
        iq = self.iq if vplus - vminus > 0 else 0.0
        currents = [i_inp, i_inm, iq + max(-i_out, 0.0) + 0.0, -iq - max(i_out, 0.0) - 2.0 * self.ibias, i_out]
        # la corriente de entrada sale por V-: se resta 2*ibias de la corriente que entra por V-.
        jac = [[0.0] * 5 for _ in range(5)]
        for k in range(5):
            jac[2][k] = d_plus[k]
            jac[3][k] = d_minus[k]
            jac[4][k] = d_i[k]
        vref = [self.v(voltages, p) for p in ("IN+", "IN-", "V+", "V-", "OUT")]
        sys.add_terms([self.n(p) for p in ("IN+", "IN-", "V+", "V-", "OUT")], currents, jac, vref)
        # el jacobiano de las entradas y alimentación no constante ya está en las filas 2 y 3; las filas 0 y 1 son 0.

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._record(voltages, {"IN+": 0.0, "IN-": 0.0, "V+": 0.0, "V-": 0.0, "OUT": 0.0}, dt,
                         {"current_A": 0.0, "voltage_V": round(self.v(voltages, "OUT") - self.v(voltages, "V-"), 6), "saturated": False})
            return
        drive, _ = self._drive(voltages, dt)
        self.v_int = drive
        vout = self.v(voltages, "OUT")
        vp, vm, vplus, vminus = self.v(voltages, "IN+"), self.v(voltages, "IN-"), self.v(voltages, "V+"), self.v(voltages, "V-")
        i_out = max(min((vout - drive) / self.rout, self.ilim), -self.ilim)
        iq = self.iq if vplus - vminus > 0 else 0.0
        currents = {"IN+": self.ibias, "IN-": self.ibias, "V+": iq + max(-i_out, 0.0),
                    "V-": -iq - max(i_out, 0.0) - 2.0 * self.ibias, "OUT": i_out}
        self._record(voltages, currents, dt, {"current_A": round(i_out, 6), "voltage_V": round(vout - vminus, 6),
                                             "output_V": round(vout, 6), "saturated": bool(abs(drive - (vout - 0.0)) > 1e-3 and abs(drive - vout) > 1e-3)})
        self._check_limits(abs(vplus - vminus), abs(i_out), extra_voltage=abs(vp - vm))

    def next_event(self) -> float | None:
        return None


class Comparator(Device):
    def _setup(self) -> None:
        p = self.params
        self.gain, self.offset, self.hyst, self.tpd = p["gain"], p["offset"], p["hysteresis"], p["tpd"]
        self.voh_drop, self.vol_margin, self.ilim, self.rout = p["voh_drop"], p["vol_margin"], p["ilim"], p["rout"]
        self.iq, self.ibias, self.open_collector = p["iq"], p["ibias"], p["open_collector"]
        self.state = 0
        self._pending: list[tuple[float, int]] = []
        self._last_clock = 0

    def next_event(self) -> float | None:
        return min((t for t, _ in self._pending), default=None)

    def advance(self, time: float) -> None:
        due = [x for x in self._pending if x[0] <= time + 1e-15]
        if due:
            self._pending = [x for x in self._pending if x[0] > time + 1e-15]
            self.state = due[-1][1]
            self.changed = True

    def _logic(self, voltages: np.ndarray) -> int:
        diff = self.v(voltages, "IN+") - self.v(voltages, "IN-") + self.offset
        if diff > self.hyst / 2:
            return 1
        if diff < -self.hyst / 2:
            return 0
        return self.state

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        vcc, gnd, out = self.v(voltages, "V+"), self.v(voltages, "V-"), self.v(voltages, "OUT")
        i, jac = _output_stage(vcc, gnd, out, self.state, vdrop_high=self.voh_drop, vdrop_low=self.vol_margin,
                               rout=self.rout, ilim=self.ilim, iq=self.iq, open_collector=self.open_collector)
        # entradas: ibias entra por las dos y sale por V-
        currents = [self.ibias, self.ibias, i[0], i[1] - 2 * self.ibias, i[2]]
        j3 = [[0.0] * 5 for _ in range(5)]
        # filas V+, V-, OUT mapeadas a jac de la etapa
        for r in range(3):
            for c in range(3):
                j3[2 + r][2 + c] = jac[r][c]
        vref = [self.v(voltages, p) for p in ("IN+", "IN-", "V+", "V-", "OUT")]
        sys.add_terms([self.n(p) for p in ("IN+", "IN-", "V+", "V-", "OUT")], currents, j3, vref)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._record(voltages, {"IN+": 0.0, "IN-": 0.0, "V+": 0.0, "V-": 0.0, "OUT": 0.0}, dt,
                         {"current_A": 0.0, "voltage_V": 0.0, "state": self.state})
            return
        want = self._logic(voltages)
        if want != self.state:
            if not self._pending:
                if self.tpd > 0:
                    self._pending.append((time + self.tpd * (1.0 + 1e-5 * (self.serial % 97)), want))
                else:
                    self.state = want
        elif self._pending:
            self._pending.clear()
        vcc, gnd, out = self.v(voltages, "V+"), self.v(voltages, "V-"), self.v(voltages, "OUT")
        i, _ = _output_stage(vcc, gnd, out, self.state, vdrop_high=self.voh_drop, vdrop_low=self.vol_margin,
                             rout=self.rout, ilim=self.ilim, iq=self.iq, open_collector=self.open_collector)
        currents = {"IN+": self.ibias, "IN-": self.ibias, "V+": i[0], "V-": i[1] - 2 * self.ibias, "OUT": i[2]}
        self._record(voltages, currents, dt, {"current_A": round(i[2], 6), "voltage_V": round(out - gnd, 6), "state": self.state})
        self._check_limits(abs(vcc - gnd), max(abs(i[2]), abs(self.ibias)), extra_voltage=abs(self.v(voltages, "IN+") - self.v(voltages, "IN-")))


class Regulator(Device):
    def _setup(self) -> None:
        p = self.params
        self.vout, self.dropout, self.imax, self.iq = p["vout"], p["dropout"], p["imax"], p["iq"]
        self.rout, self.thermal_c = p["rout"], p["thermal_c"]
        self.shutdown = False

    def _target(self, vin: float, vout: float, vgnd: float) -> tuple[float, list[float]]:
        eff = vin - vgnd
        if self.shutdown or eff <= 0:
            target = vgnd
            return target, [0.0, 0.0, 1.0]
        if eff < self.vout + self.dropout:
            # zona de caída: sigue a la entrada menos la caída
            return vin - self.dropout, [1.0, 0.0, 0.0]
        return vgnd + self.vout, [0.0, 0.0, 1.0]

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            if self.failure == "short":
                sys.add_g(self.n("IN"), self.n("OUT"), 1e3)
            return
        vin, vout, vgnd = self.v(voltages, "IN"), self.v(voltages, "OUT"), self.v(voltages, "GND")
        target, dtarget = self._target(vin, vout, vgnd)
        x = (target - vout) / self.rout
        i_load = max(min(x, self.imax), 0.0)
        inside = 0.0 < x < self.imax
        g = 1.0 / self.rout if inside else 0.0
        # dI_load/d[IN, OUT, GND]
        d_load = [g * dtarget[0], -g, g * dtarget[2]]
        # corrientes en los terminales [IN, OUT, GND]
        currents = [self.iq + i_load, -i_load, -self.iq]
        jac = [
            [d_load[0], d_load[1], d_load[2]],
            [-d_load[0], -d_load[1], -d_load[2]],
            [0.0, 0.0, 0.0],
        ]
        sys.add_terms([self.n("IN"), self.n("OUT"), self.n("GND")], currents, jac, [vin, vout, vgnd])

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            v = self.v(voltages, "IN") - self.v(voltages, "OUT")
            i = v * 1e3 if self.failure == "short" else 0.0
            self._record(voltages, {"IN": i, "OUT": -i, "GND": 0.0}, dt, {"current_A": round(i, 6), "voltage_V": round(self.v(voltages, "OUT") - self.v(voltages, "GND"), 6)})
            return
        vin, vout, vgnd = self.v(voltages, "IN"), self.v(voltages, "OUT"), self.v(voltages, "GND")
        target, _ = self._target(vin, vout, vgnd)
        i_load = max(min((target - vout) / self.rout, self.imax), 0.0)
        currents = {"IN": self.iq + i_load, "OUT": -i_load, "GND": -self.iq}
        self._record(voltages, currents, dt, {"current_A": round(i_load, 6), "voltage_V": round(vout - vgnd, 6), "input_V": round(vin - vgnd, 6)})
        self._check_limits(vin - vgnd, max(i_load, self.iq), extra_voltage=vout - vgnd)
        if self.temp_c >= self.thermal_c:
            self.shutdown = True
            self.warn("thermal_shutdown", f"El regulador se apaga por temperatura ({self.temp_c:.3g} °C).", "warning")
        elif self.shutdown and self.temp_c < self.thermal_c - 10:
            self.shutdown = False


# --- Puertas y lógica ------------------------------------------------------------------------------

class Gate(Device):
    """Puertas NOT, AND, OR, NAND, NOR y XOR con salida real: umbral, retardo y corriente límite."""

    def _setup(self) -> None:
        p = self.params
        self.op = self.kind
        self.vth_ratio, self.hyst_ratio, self.tpd = p["vth_ratio"], p["hyst_ratio"], p["tpd"]
        self.ilim, self.rout, self.vdrop_high, self.vdrop_low = p["ilim"], p["rout"], p["vdrop_high"], p["vdrop_low"]
        self.iq = p["iq"]
        self.state = 0
        self._inputs = [0] * len(self._input_names())
        self._pending: list[tuple[float, int]] = []

    def _func(self, bits: list[int]) -> int:
        if self.kind == "not":
            return 1 - bits[0]
        if self.kind == "and":
            return bits[0] & bits[1]
        if self.kind == "or":
            return bits[0] | bits[1]
        if self.kind == "nand":
            return 1 - (bits[0] & bits[1])
        if self.kind == "nor":
            return 1 - (bits[0] | bits[1])
        if self.kind == "xor":
            return bits[0] ^ bits[1]
        return 0

    def _input_names(self) -> tuple[str, ...]:
        return ("A",) if self.kind == "not" else ("A", "B")

    def _read_bits(self, voltages: np.ndarray) -> list[int]:
        vcc, gnd = self.v(voltages, "VCC"), self.v(voltages, "GND")
        span = max(vcc - gnd, 0.0)
        bits = []
        for k, name in enumerate(self._input_names()):
            vin = self.v(voltages, name) - gnd
            if span <= 0.2:
                bits.append(self._inputs[k])
            elif vin > span * (self.vth_ratio + self.hyst_ratio / 2):
                bits.append(1)
            elif vin < span * (self.vth_ratio - self.hyst_ratio / 2):
                bits.append(0)
            else:
                bits.append(self._inputs[k])
        return bits

    def next_event(self) -> float | None:
        return min((t for t, _ in self._pending), default=None)

    def advance(self, time: float) -> None:
        due = [x for x in self._pending if x[0] <= time + 1e-15]
        if due:
            self._pending = [x for x in self._pending if x[0] > time + 1e-15]
            self.state = due[-1][1]
            self.changed = True

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        vcc, gnd, out = self.v(voltages, "VCC"), self.v(voltages, "GND"), self.v(voltages, "Y")
        i, jac = _output_stage(vcc, gnd, out, self.state, vdrop_high=self.vdrop_high, vdrop_low=self.vdrop_low,
                               rout=self.rout, ilim=self.ilim, iq=self.iq)
        pins = ["VCC", "GND", "Y"]
        currents = [i[0], i[1], i[2]]
        sys.add_terms([self.n(x) for x in pins], currents, jac, [vcc, gnd, out])

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._record(voltages, {"VCC": 0.0, "GND": 0.0, "Y": 0.0, "A": 0.0, "B": 0.0}, dt,
                         {"current_A": 0.0, "voltage_V": 0.0, "state": self.state})
            return
        vcc, gnd = self.v(voltages, "VCC"), self.v(voltages, "GND")
        self._inputs = self._read_bits(voltages)
        want = self._func(self._inputs)
        if want != self.state:
            if not self._pending:
                if self.tpd > 0:
                    self._pending.append((time + self.tpd * (1.0 + 1e-5 * (self.serial % 97)), want))
                else:
                    self.state = want
        elif self._pending:
            self._pending.clear()
        i, _ = _output_stage(vcc, gnd, self.v(voltages, "Y"), self.state, vdrop_high=self.vdrop_high, vdrop_low=self.vdrop_low,
                             rout=self.rout, ilim=self.ilim, iq=self.iq)
        currents = {"VCC": i[0], "GND": i[1], "Y": i[2], "A": 0.0}
        if "B" in self.pins:
            currents["B"] = 0.0
        self._record(voltages, currents, dt, {"current_A": round(i[2], 6), "voltage_V": round(self.v(voltages, "Y") - gnd, 6),
                                             "state": self.state, "inputs": list(self._inputs)})
        self._check_limits(abs(vcc - gnd), abs(i[2]))


class Dff(Device):
    def _setup(self) -> None:
        p = self.params
        self.vth_ratio, self.hyst_ratio, self.tpd = p["vth_ratio"], p["hyst_ratio"], p["tpd"]
        self.ilim, self.rout, self.vdrop_high, self.vdrop_low, self.iq = p["ilim"], p["rout"], p["vdrop_high"], p["vdrop_low"], p["iq"]
        self.q, self.qn = 0, 1
        self._clk = 0
        self._d = 0
        self._pending: list[tuple[float, int, int]] = []

    def next_event(self) -> float | None:
        return min((t for t, _, _ in self._pending), default=None)

    def advance(self, time: float) -> None:
        due = [x for x in self._pending if x[0] <= time + 1e-15]
        if due:
            self._pending = [x for x in self._pending if x[0] > time + 1e-15]
            _, self.q, self.qn = due[-1]
            self.changed = True

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        vcc, gnd = self.v(voltages, "VCC"), self.v(voltages, "GND")
        pins = ["VCC", "GND", "Q", "QN"]
        currents = [0.0, 0.0, 0.0, 0.0]
        jac = [[0.0] * 4 for _ in range(4)]
        for out, state in (("Q", self.q), ("QN", self.qn)):
            vout = self.v(voltages, out)
            i, j3 = _output_stage(vcc, gnd, vout, state, vdrop_high=self.vdrop_high, vdrop_low=self.vdrop_low,
                                  rout=self.rout, ilim=self.ilim, iq=0.0)
            # j3 es [VCC, GND, OUT]; se suma a las filas 0,1,2/3
            oi = pins.index(out)
            currents[0] += i[0]
            currents[1] += i[1]
            currents[oi] += i[2]
            for r, rr in ((0, 0), (1, 1), (2, oi)):
                for c, cc in ((0, 0), (1, 1), (2, oi)):
                    jac[rr][cc] += j3[r][c]
        iq = self.iq if vcc - gnd > 0 else 0.0
        currents[0] += iq
        currents[1] -= iq
        vref = [vcc, gnd, self.v(voltages, "Q"), self.v(voltages, "QN")]
        sys.add_terms([self.n(x) for x in pins], currents, jac, vref)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._record(voltages, {p: 0.0 for p in self.pins}, dt, {"current_A": 0.0, "voltage_V": 0.0, "q": self.q, "qn": self.qn})
            return
        vcc, gnd = self.v(voltages, "VCC"), self.v(voltages, "GND")
        span = max(vcc - gnd, 0.0)
        thr = gnd + span * self.vth_ratio
        clk = 1 if self.v(voltages, "CLK") > thr else 0
        d = 1 if self.v(voltages, "D") > thr else 0
        self._d = d
        if clk and not self._clk:
            if self.tpd > 0:
                self._pending.append((time + self.tpd, d, 1 - d))
            else:
                self.q, self.qn = d, 1 - d
        self._clk = clk
        currents = {"VCC": 0.0, "GND": 0.0, "Q": 0.0, "QN": 0.0, "D": 0.0, "CLK": 0.0}
        for out, state in (("Q", self.q), ("QN", self.qn)):
            i, _ = _output_stage(vcc, gnd, self.v(voltages, out), state, vdrop_high=self.vdrop_high, vdrop_low=self.vdrop_low,
                                 rout=self.rout, ilim=self.ilim, iq=0.0)
            currents["VCC"] += i[0]
            currents["GND"] += i[1]
            currents[out] += i[2]
        iq = self.iq if vcc - gnd > 0 else 0.0
        currents["VCC"] += iq
        currents["GND"] -= iq
        self._record(voltages, currents, dt, {"current_A": round(max(abs(currents["Q"]), abs(currents["QN"])), 6),
                                             "voltage_V": round(self.v(voltages, "Q") - gnd, 6), "q": self.q, "qn": self.qn})


class Shift595(Device):
    def _setup(self) -> None:
        p = self.params
        self.vth_ratio, self.hyst_ratio, self.tpd = p["vth_ratio"], p["hyst_ratio"], p["tpd"]
        self.ilim, self.rout, self.vdrop_high, self.vdrop_low, self.iq = p["ilim"], p["rout"], p["vdrop_high"], p["vdrop_low"], p["iq"]
        self.shift = 0
        self.latch = 0
        self._srclk = 0
        self._rclk = 0
        self._mr = 1
        self._ops: list[tuple[float, str, int]] = []

    def next_event(self) -> float | None:
        return min((t for t, _, _ in self._ops), default=None)

    def advance(self, time: float) -> None:
        due = [x for x in self._ops if x[0] <= time + 1e-15]
        if due:
            self._ops = [x for x in self._ops if x[0] > time + 1e-15]
            for _, op, val in due:
                if op == "reset":
                    self.shift = 0
                elif op == "shift":
                    self.shift = ((self.shift << 1) | (val & 1)) & 0xFF
                elif op == "latch":
                    self.latch = self.shift
                elif op == "latch_set":
                    self.latch = val & 0xFF
            self.changed = True

    def _outputs(self) -> dict[str, int]:
        out = {f"Q{c}": (self.latch >> i) & 1 for i, c in enumerate("ABCDEFGH")}
        out["Q7S"] = (self.shift >> 7) & 1
        return out

    def stamp(self, sys: Any, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            return
        vcc, gnd = self.v(voltages, "VCC"), self.v(voltages, "GND")
        oe = self.v(voltages, "OE") <= gnd + max(vcc - gnd, 0.0) * self.vth_ratio  # activo bajo
        pins = ["VCC", "GND", *[f"Q{c}" for c in "ABCDEFGH"], "Q7S"]
        currents = [0.0] * len(pins)
        jac = [[0.0] * len(pins) for _ in range(len(pins))]
        for idx, (name, state) in enumerate(((f"Q{c}", (self.latch >> i) & 1) for i, c in enumerate("ABCDEFGH")), start=2):
            vout = self.v(voltages, name)
            enabled = oe
            i, j3 = _output_stage(vcc, gnd, vout, state, vdrop_high=self.vdrop_high, vdrop_low=self.vdrop_low,
                                  rout=self.rout, ilim=self.ilim, iq=0.0, enabled=enabled)
            currents[0] += i[0]
            currents[1] += i[1]
            currents[idx] += i[2]
            for r, rr in ((0, 0), (1, 1), (2, idx)):
                for c, cc in ((0, 0), (1, 1), (2, idx)):
                    jac[rr][cc] += j3[r][c]
        # Q7S siempre sale del registro de desplazamiento
        i, j3 = _output_stage(vcc, gnd, self.v(voltages, "Q7S"), (self.shift >> 7) & 1, vdrop_high=self.vdrop_high,
                              vdrop_low=self.vdrop_low, rout=self.rout, ilim=self.ilim, iq=0.0)
        idx = len(pins) - 1
        currents[0] += i[0]
        currents[1] += i[1]
        currents[idx] += i[2]
        for r, rr in ((0, 0), (1, 1), (2, idx)):
            for c, cc in ((0, 0), (1, 1), (2, idx)):
                jac[rr][cc] += j3[r][c]
        iq = self.iq if vcc - gnd > 0 else 0.0
        currents[0] += iq
        currents[1] -= iq
        vref = [vcc, gnd, *[self.v(voltages, x) for x in pins[2:]]]
        sys.add_terms([self.n(x) for x in pins], currents, jac, vref)

    def commit(self, voltages: np.ndarray, dt: float, time: float) -> None:
        if self.broken:
            self._record(voltages, {p: 0.0 for p in self.pins}, dt, {"current_A": 0.0, "voltage_V": 0.0, "shift": self.shift, "latch": self.latch})
            return
        vcc, gnd = self.v(voltages, "VCC"), self.v(voltages, "GND")
        span = max(vcc - gnd, 0.0)
        thr = gnd + span * self.vth_ratio
        def bit(pin: str) -> int:
            return 1 if self.v(voltages, pin) > thr else 0
        ser, srclk, rclk, mr, oe = bit("SER"), bit("SRCLK"), bit("RCLK"), bit("MR"), bit("OE")
        # MR activo bajo: si baja, borra el registro de desplazamiento
        if self._mr and not mr:
            if self.tpd > 0:
                self._ops.append((time + self.tpd, "reset", 0))
            else:
                self.shift = 0
        if srclk and not self._srclk:
            if self.tpd > 0:
                self._ops.append((time + self.tpd, "shift", ser))
            else:
                self.shift = ((self.shift << 1) | ser) & 0xFF
        if rclk and not self._rclk:
            if self.tpd > 0:
                # se guarda el registro tal como estaba en el flanco
                self._ops.append((time + self.tpd, "latch_set", self.shift))
            else:
                self.latch = self.shift
        self._srclk, self._rclk, self._mr = srclk, rclk, mr
        pins = ["VCC", "GND", *[f"Q{c}" for c in "ABCDEFGH"], "Q7S"]
        currents = {p: 0.0 for p in pins}
        currents.update({p: 0.0 for p in ("SER", "SRCLK", "RCLK", "OE", "MR")})
        for name, state in ((f"Q{c}", (self.latch >> i) & 1) for i, c in enumerate("ABCDEFGH")):
            i, _ = _output_stage(vcc, gnd, self.v(voltages, name), state, vdrop_high=self.vdrop_high, vdrop_low=self.vdrop_low,
                                 rout=self.rout, ilim=self.ilim, iq=0.0, enabled=not oe)
            currents["VCC"] += i[0]
            currents["GND"] += i[1]
            currents[name] += i[2]
        i, _ = _output_stage(vcc, gnd, self.v(voltages, "Q7S"), (self.shift >> 7) & 1, vdrop_high=self.vdrop_high,
                             vdrop_low=self.vdrop_low, rout=self.rout, ilim=self.ilim, iq=0.0)
        currents["VCC"] += i[0]
        currents["GND"] += i[1]
        currents["Q7S"] += i[2]
        iq = self.iq if vcc - gnd > 0 else 0.0
        currents["VCC"] += iq
        currents["GND"] -= iq
        self._record(voltages, currents, dt, {"current_A": round(max(abs(currents[f"Q{c}"]) for c in "ABCDEFGH"), 6),
                                             "voltage_V": round(self.v(voltages, "QA") - gnd, 6), "shift": self.shift,
                                             "latch": self.latch, "outputs": self._outputs()})


# --- Fábrica ---------------------------------------------------------------------------------------

_CLASSES: dict[str, type[Device]] = {
    "resistor": Resistor, "capacitor": Capacitor, "inductor": Inductor, "potentiometer": Potentiometer,
    "switch": Switch, "fuse": Fuse, "diode": Diode, "schottky": Diode, "zener": Diode, "led": Led,
    "npn": Bjt, "pnp": Bjt, "nmos": Mosfet, "pmos": Mosfet, "scr": Scr, "triac": Triac,
    "optocoupler": Optocoupler, "relay": Relay, "opamp": Opamp, "comparator": Comparator,
    "regulator": Regulator, "not": Gate, "and": Gate, "or": Gate, "nand": Gate, "nor": Gate, "xor": Gate,
    "dff": Dff, "hc595": Shift595,
}


def make(kind: str, props: dict[str, Any] | None = None, *, ambient_c: float = DEFAULT_AMBIENT, breaks: bool = False) -> Device:
    """Crea una pieza suelta con sus cifras convertidas y su estado térmico."""
    k = kind_of(kind)
    return _CLASSES[k](k, props, ambient_c=ambient_c, breaks=breaks)
