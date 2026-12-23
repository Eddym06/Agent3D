from build123d import *

PARAMS = {"largo": 60, "ancho": 40, "alto": 8, "agujero": 6}

def build(largo, ancho, alto, agujero):
    base = Box(largo, ancho, alto)
    for x in (-largo/2 + 10, largo/2 - 10):
        base -= Pos(x, 0, 0) * Cylinder(agujero/2, alto)
    return base
