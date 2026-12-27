"""Genera brazo.forge. Cero de las juntas: brazo vertical, antebrazo horizontal hacia +X, garra hacia abajo."""
import math, sys
L1, L2 = 110, 115
Hs = 92; Hz = Hs + L1; W = L2
AL = '#c9ced6'; TPU = '#e07b39'; BLK = '#23262b'; STL = '#8d939c'
def n(v): return f"{round(v, 3):g}"
def box(name, x0, x1, y0, y1, z0, z1, op='add', extra=''):
    return f"{name} = {op} box [{n(x1-x0)}, {n(y1-y0)}, {n(z1-z0)}] mm{extra} at [{n((x0+x1)/2)}, {n((y0+y1)/2)}, {n(z0)}] mm"
def cyl(name, d, h, at, way='z', op='add'):
    pts = at if isinstance(at[0], (list, tuple)) else None
    a = '[' + ', '.join('[' + ', '.join(n(v) for v in p) + ']' for p in pts) + ']' if pts else '[' + ', '.join(n(v) for v in at) + ']'
    return f"{name} = {op} cylinder d {n(d)} mm h {n(h)} mm at {a} mm dir {way}"
def slot(name, length, width, h, at, way):
    return f"{name} = cut slot length {n(length)} mm width {n(width)} mm h {n(h)} mm at [{', '.join(n(v) for v in at)}] mm dir {way}"
pieces = []; fixed = []
def piece(pid, title, lines, parent=None, color=AL, mat='aluminum', buy=False, grams=None):
    head = ([] if not buy else ['supply buy']) + [f'color "{color}"', f'material {mat}'] + ([f'weighs {n(grams)} g'] if grams else [])
    pieces.append(f'  piece {pid} "{title}" {{\n' + ''.join(f'    {l}\n' for l in head + lines) + '  }\n')
    if parent: fixed.append((parent, pid))

# ---------------- base ----------------
floor_holes = [[x, y, -1] for x in (-92, 92) for y in (-62, 62)]
piece('suelo', 'Base, placa inferior', [box('p', -100, 100, -70, 70, 0, 5, extra=' r 10 mm'),
    cyl('mesa', 5.5, 7, floor_holes, op='cut'),
    cyl('columnas', 4.3, 7, [[x, y, -1] for x in (-30, 30) for y in (-52, 52)], op='cut'),
    cyl('separadores', 2.6, 7, [[x, y, -1] for x, y in ((-85.6, 26.4), (-85.6, 49.6), (-38.6, 26.4), (-38.6, 49.6))], op='cut')])
for i, (x, y) in enumerate([(-30, -52), (-30, 52), (30, -52), (30, 52)]):
    piece(f'columna{i}', 'Columna M4 8 x 43', [cyl('c', 9, 43, (x, y, 5)), cyl('r', 3.3, 45, (x, y, 4), op='cut')], 'suelo', STL, buy=True)
piece('techo', 'Base, placa del giro', [box('p', -48, 52, -59, 59, 48, 54, extra=' r 10 mm'),
    cyl('asiento', 65.1, 2.2, (0, 0, 51.8), op='cut'), cyl('casquillos', 7, 4.01, [[x, y, 44] for x in (-14.6, 34.9) for y in (-5, 5)]),
    box('servo', -10.55, 30.85, -10.3, 10.3, 47, 55, op='cut'),
    cyl('tornillos', 3.3, 11, [[x, y, 43] for x in (-14.6, 34.9) for y in (-5, 5)], op='cut'),
    cyl('columnas', 4.3, 8, [[x, y, 47] for x in (-30, 30) for y in (-52, 52)], op='cut'),
    cyl('cables', 12, 8, [[-38, 0, 47], [42, 25, 47]], op='cut')], 'columna0')
zf = 51.45  # cara de salida del servo de base
piece('servo_base', 'Servo DS3225 (base)', [box('caja', -10.2, 30.5, -9.85, 9.85, zf-36.6, zf),
    box('orejas', -16.6, 36.9, -9.5, 9.5, zf-10, zf-7.45),
    cyl('torreta', 14.8, 2.4, (0, 0, zf)), cyl('estria', 5.9, 2.2, (0, 0, zf+2.4)),
    cyl('pasos', 4.3, 4, [[x, y, zf-11] for x in (-14.6, 34.9) for y in (-5, 5)], op='cut')], 'techo', BLK, 'abs', True, 60)
piece('rod_base', 'Rodamiento 6810-2RS 50x65x7', [cyl('a', 65, 7, (0, 0, 52)), cyl('i', 50, 9, (0, 0, 51), op='cut')], 'techo', STL, 'steel', True, 52)
# electrónica en el suelo de la base
def board(pid, title, cx, cy, sx, sy, h, grams, color='#1f5f4a', extra=()):
    piece(pid, title, [box('p', cx-sx/2, cx+sx/2, cy-sy/2, cy+sy/2, 9, 10.6), box('c', cx-sx/2+2, cx+sx/2-2, cy-sy/2+2, cy+sy/2-2, 10.6, 9+h),
        cyl('sep', 4, 4, [[cx+a*(sx/2-2.2), cy+b*(sy/2-2.2), 5] for a in (-1, 1) for b in (-1, 1)])], 'suelo', color, 'abs', True, grams)
board('esp32', 'ESP32 DevKit V1', -62, 38, 51.5, 28, 6, 10.5)
board('buck6', 'Reductor 6 V 15 A (Pololu D24V150F6)', -62, -36, 43.2, 31.8, 11, 19)
board('reg5', 'Reductor 5 V 0,5 A (Pololu D24V5F5)', -8, -38, 12.7, 10.2, 4, 0.6)
piece('condensador', 'Condensador 2200 uF 16 V', [cyl('c', 13, 26, (58, -30, 5))], 'suelo', '#2b3a67', 'abs', True, 5)
piece('fusible', 'Portafusible con fusible de 10 A', [box('p', 44, 76, 24, 36, 5, 19)], 'suelo', BLK, 'abs', True, 12)
piece('jack', 'Entrada de 12 V (jack 5,5 x 2,1)', [box('p', -100, -86, -6, 6, 5, 17)], 'suelo', BLK, 'abs', True, 6)

# ---------------- torreta ----------------
piece('torreta', 'Torreta, plato de giro', [box('p', -28, 48, -56, 56, 60.55, 66.55, extra=' r 8 mm'),
    cyl('espiga', 49.9, 7.6, (0, 0, 53)), cyl('hueco', 26, 7.55, (0, 0, 53), op='cut'),
    cyl('centro', 7, 8, (0, 0, 60), op='cut'),
    cyl('disco', 3.4, 8, [[7, 0, 59.5], [-7, 0, 59.5], [0, 7, 59.5], [0, -7, 59.5]], op='cut'),
    cyl('cabezas', 6, 3.5, [[7, 0, 63.5], [-7, 0, 63.5], [0, 7, 63.5], [0, -7, 63.5]], op='cut'),
    cyl('lados', 3.4, 8, [[x, y, 59.5] for x in (-18, 38) for y in (-49.55, 49.55)], op='cut'),
    cyl('cables', 10, 8, [[24, 32, 59.5], [24, -32, 59.5]], op='cut')])
def horn(pid, title, parent, face, way, holes=True):
    """Disco 25T: su cara de apoyo queda a 9,1 mm de la cara de salida del servo."""
    x, y, z = face; s = 1 if way[0] != '-' else -1; ax = 'xyz'.index(way[-1])
    def at(u, a=0, b=0):
        p = [x, y, z]; p[ax] += s*u; o = [i for i in range(3) if i != ax]; p[o[0]] += a; p[o[1]] += b; return p
    piece(pid, title, [cyl('cubo', 9, 2, at(4.6), way), cyl('plato', 20, 2.5, at(6.6), way), cyl('estria', 6, 2.1, at(4.5), way, 'cut'),
        cyl('roscas', 2.6, 6, [at(4, 7), at(4, -7), at(4, 0, 7), at(4, 0, -7)], way, 'cut')], parent, STL, buy=True, grams=2.5)
horn('disco_base', 'Disco 25T (base)', 'torreta', (0, 0, zf), 'z')
# lado del servo de hombro: servo eje -Y, cuerpo hacia +X
yh = 44.6
piece('lado_a', 'Torreta, placa del servo', [box('p', -24, 44, 47.05, 52.05, 66.55, 108),
    box('servo', -10.55, 30.85, 46, 53, Hs-10.3, Hs+10.3, op='cut'),
    cyl('tornillos', 3.3, 8, [[x, 46, Hs+k] for x in (-14.6, 34.9) for k in (-5, 5)], 'y', 'cut'),
    cyl('pie', 2.5, 9, [[-18, 49.55, 65.5], [38, 49.55, 65.5]], op='cut')], 'torreta')
piece('lado_b', 'Torreta, placa del apoyo', [box('p', -24, 44, -52.05, -47.05, 66.55, 108),
    cyl('boss', 9, 11.55, (0, -47.05, Hs), 'y'), cyl('espiga', 4.95, 4.5, (0, -35.5, Hs), 'y'),
    slot('alivio', 24, 14, 8, (22, -53, Hs), 'y'),
    cyl('pie', 2.5, 9, [[-18, -49.55, 65.5], [38, -49.55, 65.5]], op='cut')], 'torreta')
piece('servo_hombro', 'Servo DS3235 (hombro)', [box('caja', -10.2, 30.5, yh, yh+36.6, Hs-9.85, Hs+9.85),
    box('orejas', -16.6, 36.9, yh+7.45, yh+10, Hs-9.5, Hs+9.5),
    cyl('torreta', 14.8, 2.4, (0, yh, Hs), '-y'), cyl('estria', 5.9, 2.2, (0, yh-2.4, Hs), '-y'),
    cyl('pasos', 4.3, 5, [[x, yh+6, Hs+k] for x in (-14.6, 34.9) for k in (-5, 5)], 'y', 'cut')], 'lado_a', BLK, 'abs', True, 65)
# ---------------- brazo (hombro a codo, vertical) ----------------
horn('disco_hombro', 'Disco 25T (hombro)', 'brazo_a', (0, yh, Hs), '-y')
def upper(y0, extra):
    return [box('alma', -18, 18, y0, y0+5, Hs, Hz), cyl('pie', 36, 5, (0, y0, Hs), 'y'), cyl('codo', 36, 5, (0, y0, Hz), 'y')] + extra
piece('brazo_a', 'Brazo, placa A', upper(30.5, [
    cyl('disco', 3.4, 7, [[7, 29.5, Hs], [-7, 29.5, Hs], [0, 29.5, Hs+7], [0, 29.5, Hs-7]], 'y', 'cut'),
    cyl('cabezas', 6, 2.5, [[7, 30.5, Hs], [-7, 30.5, Hs], [0, 30.5, Hs+7], [0, 30.5, Hs-7]], 'y', 'cut'),
    box('servo', -10.3, 10.3, 29, 37, Hz-30.85, Hz+10.55, op='cut'),
    cyl('tornillos', 3.3, 7, [[k, 29.5, z] for k in (-5, 5) for z in (Hz+14.6, Hz-34.9)], 'y', 'cut'),
    cyl('barra', 3.4, 7, [[-11, 29.5, Hs+35], [11, 29.5, Hs+35]], 'y', 'cut'),
    slot('alivio_int', 18, 7, 2.5, (13, 30.5, Hs+58), 'y'), slot('alivio_int2', 18, 7, 2.5, (-13, 30.5, Hs+58), 'y')]))
piece('brazo_b', 'Brazo, placa B', upper(-35.5, [
    cyl('rodamiento', 10.05, 4, (0, -34.5, Hs), 'y', 'cut'), cyl('labio', 7, 2, (0, -36, Hs), 'y', 'cut'),
    cyl('boss', 9, 11.55, (0, -30.5, Hz), 'y'), cyl('espiga', 4.95, 4.5, (0, -18.95, Hz), 'y'),
    cyl('barra', 3.4, 7, [[-11, -36.5, Hs+35], [11, -36.5, Hs+35]], 'y', 'cut'),
    slot('alivio_int', 24, 12, 2.5, (0, -33, Hs+95), 'y')]))
piece('barra_brazo', 'Travesaño del brazo', [box('b', -15, 15, -30.5, 30.5, Hs+30, Hs+40),
    cyl('roscas_a', 2.5, 9, [[-11, 22, Hs+35], [11, 22, Hs+35]], 'y', 'cut'), cyl('roscas_b', 2.5, 9, [[-11, -31, Hs+35], [11, -31, Hs+35]], 'y', 'cut'),
    box('hueco', -5, 5, -20, 20, Hs+29, Hs+41, op='cut', extra=' r 3 mm')], 'brazo_a')
piece('rod_hombro', 'Rodamiento MR105ZZ (hombro)', [cyl('a', 10, 4, (0, -34.5, Hs), 'y'), cyl('i', 5, 6, (0, -35.5, Hs), 'y', 'cut')], 'brazo_b', STL, 'steel', True, 1.3)
# ---------------- codo ----------------
ye = 28.05
piece('servo_codo', 'Servo DS3225 (codo)', [box('caja', -9.85, 9.85, ye, ye+36.6, Hz-30.5, Hz+10.2),
    box('orejas', -9.5, 9.5, ye+7.45, ye+10, Hz-36.9, Hz+16.6),
    cyl('torreta', 14.8, 2.4, (0, ye, Hz), '-y'), cyl('estria', 5.9, 2.2, (0, ye-2.4, Hz), '-y'),
    cyl('pasos', 4.3, 5, [[k, ye+6, z] for k in (-5, 5) for z in (Hz+14.6, Hz-34.9)], 'y', 'cut')], 'brazo_a', BLK, 'abs', True, 60)
horn('disco_codo', 'Disco 25T (codo)', 'antebrazo_a', (0, ye, Hz), '-y')
def fore(y0, extra):
    return [box('alma', 0, W, y0, y0+5, Hz-17, Hz+17), cyl('pie', 34, 5, (0, y0, Hz), 'y'), cyl('punta', 34, 5, (W, y0, Hz), 'y')] + extra
piece('antebrazo_a', 'Antebrazo, placa A', fore(13.95, [
    cyl('disco', 3.4, 7, [[7, 13, Hz], [-7, 13, Hz], [0, 13, Hz+7], [0, 13, Hz-7]], 'y', 'cut'),
    cyl('cabezas', 6, 2.5, [[7, 13.95, Hz], [-7, 13.95, Hz], [0, 13.95, Hz+7], [0, 13.95, Hz-7]], 'y', 'cut'),
    box('servo', W-30.85, W+10.55, 12, 20, Hz-10.3, Hz+10.3, op='cut'),
    cyl('tornillos', 3.3, 7, [[x, 13, Hz+k] for x in (W-34.9, W+14.6) for k in (-5, 5)], 'y', 'cut'),
    cyl('barra', 3.4, 7, [[44, 13, Hz+10.5], [44, 13, Hz-10.5]], 'y', 'cut'),
    slot('alivio_int', 40, 7, 2.5, (50, 13.95, Hz+11.5), 'y')]))
piece('antebrazo_b', 'Antebrazo, placa B', fore(-18.95, [
    cyl('rodamiento', 10.05, 4, (0, -17.95, Hz), 'y', 'cut'), cyl('labio', 7, 2, (0, -19.5, Hz), 'y', 'cut'),
    cyl('boss', 9, 11.35, (W, -13.95, Hz), 'y'), cyl('espiga', 4.95, 3.9, (W, -2.6, Hz), 'y'),
    cyl('barra', 3.4, 7, [[44, -20, Hz+10.5], [44, -20, Hz-10.5]], 'y', 'cut'),
    slot('alivio', 44, 14, 7, (52, -20, Hz), 'y')]))
piece('barra_ante', 'Travesaño del antebrazo', [box('b', 38, 50, -13.95, 13.95, Hz-13, Hz+13),
    cyl('roscas_a', 2.5, 8, [[44, 6, Hz+10.5], [44, 6, Hz-10.5]], 'y', 'cut'), cyl('roscas_b', 2.5, 8, [[44, -14, Hz+10.5], [44, -14, Hz-10.5]], 'y', 'cut'),
    slot('paso', 8, 7, 30, (44, -15, Hz), 'y')], 'antebrazo_a')
piece('rod_codo', 'Rodamiento MR105ZZ (codo)', [cyl('a', 10, 4, (0, -17.95, Hz), 'y'), cyl('i', 5, 6, (0, -19, Hz), 'y', 'cut')], 'antebrazo_b', STL, 'steel', True, 1.3)
# ---------------- muñeca ----------------
yw = 11.5
piece('servo_muneca', 'Servo DS3225 (muñeca)', [box('caja', W-30.5, W+10.2, yw, yw+36.6, Hz-9.85, Hz+9.85),
    box('orejas', W-36.9, W+16.6, yw+7.45, yw+10, Hz-9.5, Hz+9.5),
    cyl('torreta', 14.8, 2.4, (W, yw, Hz), '-y'), cyl('estria', 5.9, 2.2, (W, yw-2.4, Hz), '-y'),
    cyl('pasos', 4.3, 5, [[x, yw+6, Hz+k] for x in (W-34.9, W+14.6) for k in (-5, 5)], 'y', 'cut')], 'antebrazo_a', BLK, 'abs', True, 60)
horn('disco_muneca', 'Disco 25T (muñeca)', 'muneca', (W, yw, Hz), '-y')
zr = Hz - 39  # cara de salida del servo de giro de muñeca, mira abajo
piece('muneca', 'Muñeca, horquilla', [box('oreja', W-12, W+12, -2.6, 2.4, Hz-14, Hz), cyl('redondo', 24, 5, (W, -2.6, Hz), 'y'),
    box('techo', W-16, W+27, -10.5, 10.5, Hz-16, Hz-12),
    box('pared_a', W-16, W-11.5, -10.5, 10.5, zr, Hz-15), box('pared_b', W+22.5, W+27, -10.5, 10.5, zr, Hz-15),
    box('repisa', W-12, W+23, -10.5, 10.5, zr, zr+4),
    box('ventana', W-6.3, W+17.1, -6.4, 6.4, zr-1, zr+5, op='cut'),
    cyl('tornillos', 1.7, 6, [[W-8.5, 0, zr-1], [W+19.3, 0, zr-1]], op='cut'),
    cyl('rodamiento', 10.05, 4, (W, -2.6, Hz), 'y', 'cut'),
    cyl('disco', 2.6, 8, [[W+7, -3, Hz], [W-7, -3, Hz], [W, -3, Hz+7], [W, -3, Hz-7]], 'y', 'cut')])
piece('rod_muneca', 'Rodamiento MR105ZZ (muñeca)', [cyl('a', 10, 4, (W, -2.6, Hz), 'y'), cyl('i', 5, 6, (W, -3.6, Hz), 'y', 'cut')], 'muneca', STL, 'steel', True, 1.3)
piece('servo_giro', 'Servo MG90S (giro de muñeca)', [box('caja', W-6, W+16.8, -6.1, 6.1, zr, zr+22.5),
    box('orejas', W-10.85, W+21.65, -6.1, 6.1, zr+4, zr+6.5),
    cyl('torreta', 11.8, 4, (W, 0, zr-4)), cyl('pasos', 2, 6, [[W-8.5, 0, zr+2], [W+19.3, 0, zr+2]], op='cut')], 'muneca', BLK, 'abs', True, 12.6)
ht = zr - 8.2  # cara de apoyo del brazo del servo de giro
piece('brazo_giro', 'Brazo de servo (giro de muñeca)', [cyl('cubo', 7, 4, (W, 0, zr-8.2)), box('pala', W-10, W+12, -2.5, 2.5, ht, ht+1.6)], 'garra_techo', '#e8e8e8', 'nylon', True, 0.8)
# ---------------- garra ----------------
top0, top1 = ht-4, ht
palm0 = top0 - 45.8; palm1 = palm0 + 6
za = palm1 + 17      # eje del servo de la garra
zp = palm0 - 12      # giro de las falanges
piece('garra_techo', 'Garra, placa superior', [box('p', W-20.5, W+18, -18, 18, top0, top1, extra=' r 4 mm'),
    cyl('paredes', 3.4, 6, [[x, y, top0-1] for x in (W-18.5, W+16) for y in (-13, 13)], op='cut'),
    cyl('pala', 1.7, 6, [[W+8, 0, top0-1], [W-7, 0, top0-1]], op='cut')])
piece('garra_pared_a', 'Garra, pared del servo', [box('p', W-20.5, W-16.5, -18, 18, palm1, top0),
    box('ventana', W-22, W-15, -6.4, 6.4, za-6.3, za+17.1, op='cut'),
    cyl('tornillos', 1.7, 6, [[W-21.5, 0, za-8.5], [W-21.5, 0, za+19.3]], 'x', 'cut'),
    cyl('roscas', 2.5, 7, [[W-18.5, y, z] for y in (-13, 13) for z in (palm1-1, top0-6)], op='cut')], 'garra_techo')
piece('garra_pared_b', 'Garra, pared opuesta', [box('p', W+14, W+18, -18, 18, palm1, top0),
    box('alivio', W+13, W+19, -8, 8, palm1+8, top0-8, op='cut'),
    cyl('roscas', 2.5, 7, [[W+16, y, z] for y in (-13, 13) for z in (palm1-1, top0-6)], op='cut')], 'garra_techo')
lugs = []
for k, a in enumerate((60, 180, 300)):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    for j, (y0, y1) in enumerate(((-8.3, -5.3), (0.3, 3.3))):
        ym = (y0+y1)/2
        px, py = W + 32*c - ym*s, 32*s + ym*c
        lugs.append(f"oreja{k}{j} = add box [9, 3, {n(palm0-zp+5)}] mm at [{n(px)}, {n(py)}, {n(zp-4.5)}] mm turn {a} deg" if False else
                    f"oreja{k}{j} = add box [9, 3, {n(palm0-zp+4.5)}] mm turn {a} deg at [{n(px)}, {n(py)}, {n(zp-4.5)}] mm")
piece('palma', 'Garra, palma', [cyl('p', 80, 6, (W, 0, palm0))] + lugs + [cyl('paso', 6.6, 8, (W, 0, palm0-1), op='cut'),
    cyl('paredes', 3.4, 8, [[x, y, palm0-1] for x in (W-18.5, W+16) for y in (-13, 13)], op='cut'),
    cyl('aligerado', 14, 8, [[W+30, 0, palm0-1], [W-15, 26, palm0-1], [W-15, -26, palm0-1]], op='cut')], 'garra_pared_a')
piece('servo_garra', 'Servo MG90S (garra)', [box('caja', W-32.5, W-10, -6.1, 6.1, za-6, za+16.8),
    box('orejas', W-16.5, W-14, -6.1, 6.1, za-10.85, za+21.65),
    cyl('torreta', 11.8, 4, (W-10, 0, za), 'x'), cyl('pasos', 2, 6, [[W-18, 0, za-8.5], [W-18, 0, za+19.3]], 'x', 'cut')], 'garra_pared_a', BLK, 'abs', True, 12.6)
piece('manivela', 'Manivela de la garra', [cyl('cubo', 7, 4.2, (W-6, 0, za), 'x'), box('pala', W-3.4, W-1.8, -3, 10.5, za-2.5, za+2.5),
    cyl('muñon', 2, 3.6, (W-1.8, 8, za), 'x')], None, STL, 'steel', True, 1)
piece('embolo', 'Émbolo, plato superior y vástago', [cyl('plato', 44, 3, (W, 0, zp+2.4)), cyl('vastago', 6, za-6-zp-5.4+0.01, (W, 0, zp+5.4)),
    box('corredera', W-1.6, W+1.6, -3, 12.5, za-6, za+5), box('ranura', W-3, W+3, 4, 10.5, za-1.5, za+1.5, op='cut'),
    cyl('nucleo', 14, 4.8, (W, 0, zp-2.4))])
piece('plato_bajo', 'Émbolo, plato inferior', [cyl('plato', 44, 3, (W, 0, zp-5.4))], 'embolo')

finger = f'''assembly dedo "Dedo de dos falanges" {{
  piece prox "Falange proximal" {{
    color "{AL}"
    material aluminum
    eje = add cylinder d 9 mm h 5 mm at [0, -5, 0] mm dir y
    alma = add box [8, 5, 40] mm at [0, -2.5, -40] mm
    codo = add cylinder d 9 mm h 5 mm at [0, -5, -40] mm dir y
    cola = add box [8, 5, 5] mm at [-4, -2.5, -2.5] mm
    vastago = add cylinder d 2 mm h 4.2 mm at [-7.9, -2.5, 0] mm dir -x
    rotula = add sphere 4.5 mm at [-12, -2.5, 0] mm
    pasador = cut cylinder d 3 mm h 7 mm at [0, -6, 0] mm dir y
    paso = cut cylinder d 3 mm h 7 mm at [0, -6, -40] mm dir y
  }}
  piece dist "Falange distal" {{
    color "{AL}"
    material aluminum
    codo = add cylinder d 9 mm h 5 mm at [0, 0.3, -40] mm dir y
    alma = add box [7, 5, 35] mm at [0, 2.8, -75] mm
    paso = cut cylinder d 3 mm h 7 mm at [0, -0.7, -40] mm dir y
  }}
  piece yema "Yema blanda de TPU" {{
    color "{TPU}"
    material tpu
    almohada = add box [3.5, 9, 26] mm at [-5.25, 2.8, -74] mm
  }}
  place prox at [0, 0, 0]
  place dist at [0, 0, 0]
  place yema at [0, 0, 0]
  joint pegada = fixed dist yema
  joint falange = revolute prox dist at [0, 0, -40] mm axis y limits -12.9 deg to 5.7 deg
}}
'''
uses = ''.join(f'  use d{k} = dedo\n' for k in range(3))
places = ''.join(f'  place {p.split()[1]} at [0, 0, 0]\n' for p in pieces)
for k, a in enumerate((60, 180, 300)):
    places += f'  place d{k} at [{n(W+32*math.cos(math.radians(a)))}, {n(32*math.sin(math.radians(a)))}, {n(zp)}] mm turn {a} deg\n'
joints = ''.join(f'  joint f_{b} = fixed {a} {b}\n' for a, b in fixed)
joints += f'''  joint base = revolute techo torreta at [0, 0, 56] mm axis z limits -90 deg to 90 deg
  joint hombro = revolute torreta brazo_a at [0, 35.5, {Hs}] mm axis y limits -30 deg to 75 deg
  joint ab_hombro = fixed brazo_a brazo_b
  joint codo = revolute brazo_a antebrazo_a at [0, 18.95, {Hz}] mm axis y limits -60 deg to 70 deg
  joint ab_ante = fixed antebrazo_a antebrazo_b
  joint muneca = revolute antebrazo_a muneca at [{W}, 2.4, {Hz}] mm axis y limits -90 deg to 40 deg
  joint giro = revolute muneca garra_techo at [{W}, 0, {n(ht)}] mm axis z limits -90 deg to 90 deg
  joint manivela = revolute garra_pared_a manivela at [{W}, 0, {n(za)}] mm axis x limits -38.6 deg to 17.1 deg
  joint embolo = slider palma embolo at [{W}, 0, {n(zp)}] mm axis z limits -5.4 mm to 2.4 mm
'''
for k in range(3):
    joints += f'  joint dedo{k} = revolute palma d{k}.prox on d{k}.prox.pasador.side limits -25.7 deg to 11.4 deg\n'
joints += '  couple c_manivela = rack manivela embolo radius 8 mm\n'
for k in range(3):
    joints += f'  couple c_dedo{k} = rack dedo{k} embolo radius 12 mm\n  couple c_falange{k} = ratio dedo{k} d{k}.falange 0.5\n'
rules = sys.argv[1] if len(sys.argv) > 1 else ''
open('brazo.forge', 'w', encoding='utf-8').write('forgedown 1\n// Brazo de escritorio en aluminio 6061, 5 ejes y garra de tres dedos. Borrador de diseño.\n// Cero de las juntas: brazo vertical, antebrazo hacia +X, garra hacia abajo.\n'
    + finger + 'assembly "Brazo metal" {\n  material aluminum\n' + ''.join(pieces) + uses + places + joints + rules + '}\n')
print('tips z', zp-75, 'zp', zp, 'za', za, 'ht', ht)
