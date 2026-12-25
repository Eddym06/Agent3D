"""Genera pantalla.rgba (1024x576, 16:9) para el monitor de 27 pulgadas encendido.
Muestra una interfaz original de diseño 3D sobria y nítida en español, dibujada al doble
de resolución (2048x1152) con Pillow + Segoe UI y reducida con Lanczos.
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent
W, H = 1024, 576
SS = 2
CW, CH = W * SS, H * SS

def f(name, size):
    return ImageFont.truetype(f"C:/Windows/Fonts/{name}", int(size * SS))

def draw_iso_mechanical_part(img, draw, cx, cy, scale):
    """Dibuja una brida mecánica escalonada bien sombreada con proyección isométrica."""
    def proj(x, y, z):
        # Isométrica limpia con ligera elevación
        u = (x - y) * 0.866
        v = (x + y) * 0.42 - z * 0.92
        return (cx + u * scale, cy + v * scale)

    # Rejilla de suelo sutil
    for i in range(-6, 7):
        col = (68, 76, 90, 255) if i == 0 else (42, 48, 58, 255)
        w = 2 if i == 0 else 1
        draw.line([proj(i * 22, -132, -2), proj(i * 22, 132, -2)], fill=col, width=w * SS)
        draw.line([proj(-132, i * 22, -2), proj(132, i * 22, -2)], fill=col, width=w * SS)

    # Ejes X (rojo suave), Y (verde suave), Z (azul suave)
    draw.line([proj(0, 0, -1), proj(78, 0, -1)], fill=(214, 98, 86, 255), width=2 * SS)
    draw.line([proj(0, 0, -1), proj(0, 78, -1)], fill=(104, 184, 128, 255), width=2 * SS)
    draw.line([proj(0, 0, -1), proj(0, 0, 78)], fill=(96, 152, 224, 255), width=2 * SS)

    # Sombra suave bajo la pieza
    sh_pts = [proj(math.cos(a) * 86, math.sin(a) * 86, -1.5) for a in [i * math.tau / 48 for i in range(48)]]
    draw.polygon(sh_pts, fill=(18, 21, 26, 255))

    def draw_cyl(r_out, z0, z1, top_col, side_dark, side_light, segs=64):
        # Cara lateral (banda sombreada por ángulo hacia luz [-0.6, -0.4, 0.7])
        for i in range(segs):
            a0 = i * math.tau / segs
            a1 = (i + 1) * math.tau / segs
            am = (a0 + a1) * 0.5
            # Solo caras frontales en la proyección (nx+ny > 0 aprox.)
            if math.cos(am) + math.sin(am) < -0.15:
                continue
            p0 = proj(math.cos(a0) * r_out, math.sin(a0) * r_out, z0)
            p1 = proj(math.cos(a1) * r_out, math.sin(a1) * r_out, z0)
            p2 = proj(math.cos(a1) * r_out, math.sin(a1) * r_out, z1)
            p3 = proj(math.cos(a0) * r_out, math.sin(a0) * r_out, z1)
            nx, ny = math.cos(am), math.sin(am)
            dot = max(0.0, min(1.0, (nx * -0.5 + ny * 0.85) * 0.55 + 0.45))
            c = tuple(int(side_dark[k] + (side_light[k] - side_dark[k]) * dot) for k in range(3)) + (255,)
            draw.polygon([p0, p1, p2, p3], fill=c)

        # Tapa superior
        top_pts = [proj(math.cos(i * math.tau / segs) * r_out, math.sin(i * math.tau / segs) * r_out, z1) for i in range(segs)]
        draw.polygon(top_pts, fill=top_col)
        draw.line(top_pts + [top_pts[0]], fill=(210, 218, 230, 255), width=SS)

    def draw_hole(r, z, rim_col, hole_col, segs=40):
        pts = [proj(math.cos(i * math.tau / segs) * r, math.sin(i * math.tau / segs) * r, z) for i in range(segs)]
        draw.polygon(pts, fill=hole_col)
        draw.line(pts + [pts[0]], fill=rim_col, width=SS)

    # 1. Brida base (aluminio anodizado plata-azulado)
    draw_cyl(78, 0, 18, (186, 194, 204, 255), (86, 94, 108), (176, 184, 196))

    # 6 tornillos / taladros perimetrales con avellanado
    for i in range(6):
        a = i * math.tau / 6 + 0.25
        bx, by = math.cos(a) * 61, math.sin(a) * 61
        c_pts = [proj(bx + math.cos(t) * 9.5, by + math.sin(t) * 9.5, 18.2) for t in [j * math.tau / 20 for j in range(20)]]
        draw.polygon(c_pts, fill=(116, 124, 136, 255))
        draw.line(c_pts + [c_pts[0]], fill=(220, 226, 235, 255), width=SS)
        h_pts = [proj(bx + math.cos(t) * 5.2, by + math.sin(t) * 5.2, 18.3) for t in [j * math.tau / 16 for j in range(16)]]
        draw.polygon(h_pts, fill=(38, 43, 52, 255))

    # 2. Cuello intermedio escalonado
    draw_cyl(46, 18, 42, (202, 210, 220, 255), (92, 102, 118), (188, 198, 212))

    # 3. Anillo de acento ámbar-terracota (retenedor / junta)
    draw_cyl(40, 42, 49, (214, 122, 82, 255), (124, 62, 40), (222, 132, 92))

    # 4. Casquillo superior mecanizado
    draw_cyl(36, 49, 68, (214, 220, 228, 255), (104, 114, 128), (206, 214, 224))

    # 5. Alojamiento central profundo con bisel interior
    draw_hole(23, 68.2, (238, 242, 248, 255), (92, 100, 112, 255))
    draw_hole(18.5, 67.5, (64, 70, 82, 255), (30, 34, 42, 255))

    # Línea de cota limpia en el visor (frente a la pieza, sin ocultarse tras la brida)
    draw.line([proj(-78, 108, 0), proj(78, 108, 0)], fill=(96, 152, 224, 255), width=SS)
    draw.text(proj(0, 124, 0), "Ø 156 mm", font=f("segoeuib.ttf", 12), fill=(168, 204, 244, 255), anchor="mm")

def main():
    img = Image.new("RGBA", (CW, CH), (26, 29, 35, 255))
    draw = ImageDraw.Draw(img)

    # Barra superior
    BAR_H = 38 * SS
    draw.rectangle([0, 0, CW, BAR_H], fill=(33, 37, 44, 255))
    draw.line([0, BAR_H, CW, BAR_H], fill=(52, 58, 68, 255), width=SS)

    # Punto de acento naranja + título genérico
    draw.ellipse([16 * SS, 13 * SS, 28 * SS, 25 * SS], fill=(212, 108, 68, 255))
    draw.text((38 * SS, BAR_H // 2), "Taller 3D", font=f("segoeuib.ttf", 14), fill=(234, 238, 244, 255), anchor="lm")

    # Menús cortos
    mx = 132 * SS
    for label in ("Archivo", "Editar", "Sólido", "Vista", "Exportar"):
        draw.text((mx, BAR_H // 2), label, font=f("segoeui.ttf", 12), fill=(172, 180, 192, 255), anchor="lm")
        mx += 68 * SS

    # Botón Guardar / Vista previa
    draw.rounded_rectangle([CW - 122 * SS, 8 * SS, CW - 14 * SS, BAR_H - 8 * SS], radius=5 * SS, fill=(64, 118, 186, 255))
    draw.text((CW - 68 * SS, BAR_H // 2), "Exportar STL", font=f("segoeuib.ttf", 11), fill=(244, 248, 252, 255), anchor="mm")

    # Panel izquierdo: Árbol de piezas
    LW = 208 * SS
    SB_H = 26 * SS
    draw.rectangle([0, BAR_H, LW, CH - SB_H], fill=(31, 35, 42, 255))
    draw.line([LW, BAR_H, LW, CH - SB_H], fill=(50, 56, 66, 255), width=SS)
    draw.text((16 * SS, BAR_H + 22 * SS), "ÁRBOL DE PIEZAS", font=f("segoeuib.ttf", 10), fill=(138, 146, 160, 255), anchor="lm")

    tree_items = [
        ("Brida_v3", 0, False, (212, 108, 68, 255)),
        ("Base Ø156", 1, False, (128, 168, 214, 255)),
        ("Cuerpo escalonado", 1, True, (212, 108, 68, 255)),
        ("Anillo junta", 1, False, (218, 144, 96, 255)),
        ("Casquillo sup.", 1, False, (128, 168, 214, 255)),
        ("Taladros (×6)", 1, False, (148, 158, 174, 255)),
        ("Eje de referencia", 1, False, (118, 180, 140, 255)),
        ("Material: Al-6061", 0, False, (138, 146, 160, 255)),
    ]
    ty = BAR_H + 50 * SS
    for label, indent, selected, dot_col in tree_items:
        if selected:
            draw.rounded_rectangle([8 * SS, ty - 14 * SS, LW - 8 * SS, ty + 14 * SS], radius=5 * SS, fill=(48, 62, 82, 255))
        ix = (18 + indent * 16) * SS
        draw.ellipse([ix, ty - 4 * SS, ix + 8 * SS, ty + 4 * SS], fill=dot_col)
        tc = (242, 246, 250, 255) if selected else (190, 198, 210, 255)
        draw.text((ix + 16 * SS, ty), label, font=f("segoeui.ttf", 12), fill=tc, anchor="lm")
        ty += 34 * SS

    # Panel derecho: Propiedades
    RW = 228 * SS
    RX = CW - RW
    draw.rectangle([RX, BAR_H, CW, CH - SB_H], fill=(31, 35, 42, 255))
    draw.line([RX, BAR_H, RX, CH - SB_H], fill=(50, 56, 66, 255), width=SS)
    draw.text((RX + 16 * SS, BAR_H + 22 * SS), "PROPIEDADES", font=f("segoeuib.ttf", 10), fill=(138, 146, 160, 255), anchor="lm")

    props = [
        ("Pieza", "Cuerpo escalonado"),
        ("Material", "Aluminio 6061"),
        ("Diámetro", "92,0 mm"),
        ("Altura", "68,0 mm"),
        ("Taladro", "Ø 37,0 mm"),
        ("Tolerancia", "±0,05 mm"),
        ("Masa est.", "0,48 kg"),
    ]
    py = BAR_H + 54 * SS
    for k, v in props:
        draw.text((RX + 16 * SS, py), k, font=f("segoeui.ttf", 11), fill=(140, 148, 162, 255), anchor="lm")
        draw.rounded_rectangle([RX + 96 * SS, py - 12 * SS, CW - 14 * SS, py + 12 * SS], radius=4 * SS, fill=(40, 45, 54, 255))
        draw.text((RX + 104 * SS, py), v, font=f("segoeuib.ttf", 11), fill=(224, 230, 238, 255), anchor="lm")
        py += 38 * SS

    # Etiqueta de estado
    draw.rounded_rectangle([RX + 16 * SS, py + 12 * SS, CW - 14 * SS, py + 44 * SS], radius=5 * SS, fill=(38, 62, 50, 255))
    draw.text((RX + (RW // 2), py + 28 * SS), "Geometría válida", font=f("segoeuib.ttf", 11), fill=(124, 214, 158, 255), anchor="mm")

    # Área central: Visor 3D con pieza mecánica bien sombreada
    vx0, vx1 = LW + SS, RX - SS
    draw.rectangle([vx0, BAR_H + SS, vx1, CH - SB_H], fill=(24, 28, 34, 255))
    draw.text((vx0 + 16 * SS, BAR_H + 22 * SS), "Perspectiva · Sombreado", font=f("segoeui.ttf", 11), fill=(138, 148, 164, 255), anchor="lm")

    draw_iso_mechanical_part(img, draw, (vx0 + vx1) / 2, (BAR_H + CH - SB_H) / 2 + 46 * SS, 2.0 * SS)

    # Barra inferior de estado
    draw.rectangle([0, CH - SB_H, CW, CH], fill=(22, 25, 30, 255))
    draw.line([0, CH - SB_H, CW, CH - SB_H], fill=(48, 54, 64, 255), width=SS)
    draw.text((16 * SS, CH - SB_H // 2), "Unidades: mm   ·   Malla: 12 480 triángulos   ·   Origen: (0, 0, 0)", font=f("segoeui.ttf", 10), fill=(138, 148, 162, 255), anchor="lm")
    draw.text((CW - 16 * SS, CH - SB_H // 2), "Listo", font=f("segoeuib.ttf", 10), fill=(124, 214, 158, 255), anchor="rm")

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    (OUT_DIR / "pantalla.rgba").write_bytes(out.tobytes())
    print(f"Generado pantalla.rgba ({W}x{H})")

if __name__ == "__main__":
    main()
