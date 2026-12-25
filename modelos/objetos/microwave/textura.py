# objetos/microwave/textura.py
# Genera texturas nítidas (dibujadas al doble y reducidas con LANCZOS) para el microondas:
# - panel.rgba (320x800): etiquetas en español del panel de control derecho (sin marcas)
# - hora.rgba (256x96): reloj digital encendido "10:24" (material "hora")
# - trama.rgba (256x256): malla fina oscura de la puerta del microondas

import os
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = os.path.dirname(os.path.abspath(__file__))

FONT_CANDIDATES_BOLD = [
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\calibrib.ttf",
]
FONT_CANDIDATES_REG = [
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
]


def load_font(candidates, size):
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def build_hora():
    W, H = 256, 96
    SW, SH = W * 2, H * 2
    img = Image.new("RGBA", (SW, SH), (12, 16, 18, 255))
    d = ImageDraw.Draw(img)

    # Ligero bisel interior oscuro de la ventana del reloj
    d.rounded_rectangle([6, 6, SW - 7, SH - 7], radius=14, fill=(10, 14, 16, 255), outline=(28, 34, 38, 255), width=4)

    # Reloj digital limpio "10:24" en tono blanco cálido/cian suave tipo LED real
    font_dig = load_font(FONT_CANDIDATES_BOLD, 128)
    text = "10:24"
    bbox = d.textbbox((0, 0), text, font=font_dig)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (SW - tw) // 2 - bbox[0]
    ty = (SH - th) // 2 - bbox[1] - 4

    # Halo sutil detrás de los dígitos
    d.text((tx, ty), text, font=font_dig, fill=(110, 210, 195, 255))
    d.text((tx, ty), text, font=font_dig, fill=(210, 250, 244, 255))

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    out.save(os.path.join(OUT_DIR, "hora.png"))
    with open(os.path.join(OUT_DIR, "hora.rgba"), "wb") as f:
        f.write(out.tobytes())


def build_panel():
    # Panel frontal derecho: 100 x 260 mm -> proporción 1:2.6 => 320 x 832 px
    W, H = 320, 832
    SW, SH = W * 2, H * 2
    img = Image.new("RGBA", (SW, SH), (36, 39, 44, 255))
    d = ImageDraw.Draw(img)

    # Sutil marco del panel táctil/botonería
    d.rounded_rectangle([18, 18, SW - 19, SH - 19], radius=22, fill=(32, 35, 40, 255), outline=(58, 63, 70, 255), width=3)

    # Hueco superior del reloj (decorativo alrededor de la malla "hora")
    d.rounded_rectangle([68, 72, SW - 68, 224], radius=16, fill=(16, 19, 22, 255), outline=(66, 72, 80, 255), width=3)

    # Botones superiores con textos cortos en español (fila 2x2)
    f_btn = load_font(FONT_CANDIDATES_REG, 30)
    f_btn_b = load_font(FONT_CANDIDATES_BOLD, 30)
    f_sub = load_font(FONT_CANDIDATES_REG, 22)

    def draw_centered(box, label, font, color=(224, 227, 232, 255)):
        bx0, by0, bx1, by1 = box
        bb = d.textbbox((0, 0), label, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        d.text(((bx0 + bx1 - tw) // 2 - bb[0], (by0 + by1 - th) // 2 - bb[1]), label, font=font, fill=color)

    btn_rows = [
        (292, 392, "Potencia", "Descongelar"),
        (430, 530, "Grill", "Reloj"),
    ]
    for y0, y1, left_lbl, right_lbl in btn_rows:
        bL = (52, y0, 306, y1)
        bR = (334, y0, 588, y1)
        d.rounded_rectangle(bL, radius=14, fill=(46, 50, 56, 255), outline=(78, 84, 92, 255), width=3)
        d.rounded_rectangle(bR, radius=14, fill=(46, 50, 56, 255), outline=(78, 84, 92, 255), width=3)
        draw_centered(bL, left_lbl, f_btn)
        draw_centered(bR, right_lbl, f_btn)

    # Escala discreta alrededor del mando giratorio (centro en SW/2, y=820)
    cx, cy = SW // 2, 820
    d.text((cx - 72, 608), "Tiempo / Peso", font=f_sub, fill=(168, 174, 182, 255))
    import math
    for i in range(12):
        a = math.radians(i * 30 - 90)
        r0 = 132
        r1 = 152 if i % 3 == 0 else 144
        x0, y0 = cx + math.cos(a) * r0, cy + math.sin(a) * r0
        x1, y1 = cx + math.cos(a) * r1, cy + math.sin(a) * r1
        w = 4 if i % 3 == 0 else 2
        d.line([(x0, y0), (x1, y1)], fill=(156, 162, 170, 255), width=w)

    # Dos botones inferiores principales: Parar y Inicio (+30s)
    bStop = (52, 1080, 306, 1200)
    bStart = (334, 1080, 588, 1200)
    d.rounded_rectangle(bStop, radius=16, fill=(52, 56, 62, 255), outline=(92, 98, 106, 255), width=3)
    d.rounded_rectangle(bStart, radius=16, fill=(64, 72, 70, 255), outline=(120, 142, 134, 255), width=4)
    draw_centered(bStop, "Parar", f_btn_b, (226, 228, 232, 255))
    draw_centered(bStart, "Inicio", f_btn_b, (238, 246, 242, 255))

    # Etiqueta discreta del pulsador de apertura abajo
    bOpen = (92, 1290, 548, 1412)
    d.rounded_rectangle(bOpen, radius=20, fill=(44, 48, 54, 255), outline=(82, 88, 96, 255), width=3)
    draw_centered(bOpen, "Abrir", f_btn_b, (214, 218, 224, 255))

    # Nota pequeña de modo bajo el botón Inicio
    draw_centered((334, 1206, 588, 1244), "+30 s", f_sub, (172, 180, 178, 255))

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    out.save(os.path.join(OUT_DIR, "panel.png"))
    with open(os.path.join(OUT_DIR, "panel.rgba"), "wb") as f:
        f.write(out.tobytes())


def build_trama():
    W, H = 256, 256
    img = Image.new("RGBA", (W, H), (36, 40, 46, 255))
    d = ImageDraw.Draw(img)

    # Trama metálica fina en tresbolillo (agujeros circulares oscuros sobre retícula grafito visible)
    step = 16
    for row, y in enumerate(range(0, H, step // 2)):
        off = (step // 2) if (row % 2 == 1) else 0
        for x in range(0, W, step):
            cx = (x + off) % W
            cy = y
            d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=(6, 7, 10, 255), outline=(52, 57, 65, 255), width=1)

    with open(os.path.join(OUT_DIR, "trama.rgba"), "wb") as f:
        f.write(img.tobytes())


if __name__ == "__main__":
    build_hora()
    build_panel()
    build_trama()
    print("Texturas de microwave generadas.")
