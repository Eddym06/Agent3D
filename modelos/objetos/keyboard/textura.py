"""Genera teclas.rgba (1024x512) y layout.json para el teclado TKL de 87 teclas en español.
Dibuja con Pillow al doble de resolución (2048x1024) usando Segoe UI y reduce con Lanczos.
"""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent
W, H = 1024, 512
SS = 2  # supersampling 2x
CW, CH = W * SS, H * SS

# Cotas exactas en mm (alineadas con ficha.json: 358 x 132 mm)
BODY_W = 358.0
BODY_D = 132.0
PITCH = 19.05  # paso MX estándar
NAV_GAP = 4.6
F_GAP = 5.4
KEY_GAP = 1.6  # hueco real entre bases de teclas vecinas

# Ancho total del conjunto de teclas: 15*19.05 + 4.6 + 3*19.05 = 347.5 mm
TOTAL_KW = 15.0 * PITCH + NAV_GAP + 3.0 * PITCH
TOTAL_KD = 6.0 * PITCH + F_GAP  # 119.7 mm
ORIGIN_X = -TOTAL_KW / 2.0  # -173.75
TOP_Y = TOTAL_KD / 2.0  # +59.85 (fila superior en +Y)

# Definición exacta de las 87 teclas en 6 filas (todo en unidades u)
# row: 0=F, 1=Num, 2=QWERTY, 3=ASDF+Ñ, 4=ZXCV, 5=Mods+Espacio
def build_keys():
    keys = []
    # Cada fila tiene bloques: [(x_offset_u, gap_mm, [teclas...])]
    def add_row(row_idx, y_top, specs, profile):
        for x_base_mm, items in specs:
            cx = x_base_mm
            for item in items:
                w_u = item[0]
                lbl = item[1]
                sub = item[2] if len(item) > 2 else ""
                kind = item[3] if len(item) > 3 else "alpha"
                w_mm = w_u * PITCH
                keys.append({
                    "row": row_idx,
                    "profile": profile,
                    "x0": round(cx + KEY_GAP / 2, 3),
                    "x1": round(cx + w_mm - KEY_GAP / 2, 3),
                    "y0": round(y_top - PITCH + KEY_GAP / 2, 3),
                    "y1": round(y_top - KEY_GAP / 2, 3),
                    "lbl": lbl,
                    "sub": sub,
                    "kind": kind,
                })
                cx += w_mm

    nav_x = ORIGIN_X + 15.0 * PITCH + NAV_GAP

    # Fila 0: F-row (13 + 3 = 16 teclas)
    y0 = TOP_Y
    # Distribución con separaciones clásicas entre Esc, F1-F4, F5-F8, F9-F12
    f_specs = [
        (ORIGIN_X, [(1.0, "Esc", "", "accent")]),
        (ORIGIN_X + 2.0 * PITCH, [
            (1.0, "F1", "", "mod"), (1.0, "F2", "", "mod"),
            (1.0, "F3", "", "mod"), (1.0, "F4", "", "mod"),
        ]),
        (ORIGIN_X + 6.5 * PITCH, [
            (1.0, "F5", "", "alpha"), (1.0, "F6", "", "alpha"),
            (1.0, "F7", "", "alpha"), (1.0, "F8", "", "alpha"),
        ]),
        (ORIGIN_X + 11.0 * PITCH, [
            (1.0, "F9", "", "mod"), (1.0, "F10", "", "mod"),
            (1.0, "F11", "", "mod"), (1.0, "F12", "", "mod"),
        ]),
        (nav_x, [
            (1.0, "Impr", "", "mod"), (1.0, "Bloq", "", "mod"), (1.0, "Pausa", "", "mod"),
        ]),
    ]
    add_row(0, y0, f_specs, "R1")

    # Fila 1: Números (14 + 3 = 17 teclas)
    y1 = y0 - PITCH - F_GAP
    add_row(1, y1, [
        (ORIGIN_X, [
            (1.0, "º", "ª", "alpha"),
            (1.0, "1", "!", "alpha"), (1.0, "2", '"', "alpha"), (1.0, "3", "·", "alpha"),
            (1.0, "4", "$", "alpha"), (1.0, "5", "%", "alpha"), (1.0, "6", "&", "alpha"),
            (1.0, "7", "/", "alpha"), (1.0, "8", "(", "alpha"), (1.0, "9", ")", "alpha"),
            (1.0, "0", "=", "alpha"), (1.0, "'", "?", "alpha"), (1.0, "¡", "¿", "alpha"),
            (2.0, "Retro", "", "mod"),
        ]),
        (nav_x, [
            (1.0, "Ins", "", "mod"), (1.0, "Ini", "", "mod"), (1.0, "ReP", "", "mod"),
        ]),
    ], "R1")

    # Fila 2: QWERTY (14 + 3 = 17 teclas)
    y2 = y1 - PITCH
    add_row(2, y2, [
        (ORIGIN_X, [
            (1.5, "Tab", "", "mod"),
            (1.0, "Q", "", "alpha"), (1.0, "W", "", "alpha"), (1.0, "E", "", "alpha"),
            (1.0, "R", "", "alpha"), (1.0, "T", "", "alpha"), (1.0, "Y", "", "alpha"),
            (1.0, "U", "", "alpha"), (1.0, "I", "", "alpha"), (1.0, "O", "", "alpha"),
            (1.0, "P", "", "alpha"), (1.0, "`", "^", "alpha"), (1.0, "+", "*", "alpha"),
            (1.5, "Ç", "", "mod"),
        ]),
        (nav_x, [
            (1.0, "Supr", "", "mod"), (1.0, "Fin", "", "mod"), (1.0, "AvP", "", "mod"),
        ]),
    ], "R2")

    # Fila 3: ASDF + Ñ (13 teclas)
    y3 = y2 - PITCH
    add_row(3, y3, [
        (ORIGIN_X, [
            (1.75, "Bloq", "", "mod"),
            (1.0, "A", "", "alpha"), (1.0, "S", "", "alpha"), (1.0, "D", "", "alpha"),
            (1.0, "F", "", "alpha"), (1.0, "G", "", "alpha"), (1.0, "H", "", "alpha"),
            (1.0, "J", "", "alpha"), (1.0, "K", "", "alpha"), (1.0, "L", "", "alpha"),
            (1.0, "Ñ", "", "alpha"), (1.0, "´", "¨", "alpha"),
            (2.25, "Intro", "", "mod"),
        ]),
    ], "R3")

    # Fila 4: ZXCV + flecha arriba (12 + 1 = 13 teclas)
    y4 = y3 - PITCH
    add_row(4, y4, [
        (ORIGIN_X, [
            (2.25, "May", "", "mod"),
            (1.0, "Z", "", "alpha"), (1.0, "X", "", "alpha"), (1.0, "C", "", "alpha"),
            (1.0, "V", "", "alpha"), (1.0, "B", "", "alpha"), (1.0, "N", "", "alpha"),
            (1.0, "M", "", "alpha"), (1.0, ",", ";", "alpha"), (1.0, ".", ":", "alpha"),
            (1.0, "-", "_", "alpha"),
            (2.75, "May", "", "mod"),
        ]),
        (nav_x + PITCH, [
            (1.0, "↑", "", "mod"),
        ]),
    ], "R4")

    # Fila 5: Modificadores + Espacio + Flechas (8 + 3 = 11 teclas)
    y5 = y4 - PITCH
    add_row(5, y5, [
        (ORIGIN_X, [
            (1.25, "Ctrl", "", "mod"), (1.25, "Super", "", "mod"), (1.25, "Alt", "", "mod"),
            (6.25, "", "", "alpha"),  # Barra espaciadora limpia
            (1.25, "AltGr", "", "mod"), (1.25, "Super", "", "mod"),
            (1.25, "Fn", "", "mod"), (1.25, "Ctrl", "", "mod"),
        ]),
        (nav_x, [
            (1.0, "←", "", "mod"), (1.0, "↓", "", "mod"), (1.0, "→", "", "mod"),
        ]),
    ], "R4")

    return keys

def main():
    keys = build_keys()
    assert len(keys) == 87, f"Esperaba 87 teclas, tengo {len(keys)}"

    # Mapeo UV sobre el área de teclas con pequeño margen
    uv_x0, uv_x1 = -TOTAL_KW / 2.0 - 2.0, TOTAL_KW / 2.0 + 2.0
    uv_y0, uv_y1 = -TOTAL_KD / 2.0 - 2.0, TOTAL_KD / 2.0 + 2.0

    def xy_to_px(x, y):
        u = (x - uv_x0) / (uv_x1 - uv_x0)
        # +Y arriba en la textura (py=0) para leerse al derecho desde -Y con flipY=false
        v = (uv_y1 - y) / (uv_y1 - uv_y0)
        return u * CW, v * CH

    # Colores sobrios y cálidos de estudio de diseño
    PAL = {
        "alpha": (232, 228, 220, 255),  # marfil cálido mate
        "mod": (144, 150, 158, 255),    # gris pizarra suave (buen contraste dos tonos)
        "accent": (196, 94, 62, 255),   # terracota sobrio (Esc)
    }
    TXT = {
        "alpha": (34, 38, 44, 255),
        "mod": (28, 31, 36, 255),
        "accent": (248, 245, 240, 255),
    }

    img = Image.new("RGBA", (CW, CH), (210, 208, 202, 255))
    draw = ImageDraw.Draw(img)

    font_main = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 28 * SS)
    font_sub = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 17 * SS)
    font_mod = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 17 * SS)
    font_small = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 14 * SS)
    font_arrow = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 24 * SS)

    for k in keys:
        px0, py0 = xy_to_px(k["x0"], k["y1"])
        px1, py1 = xy_to_px(k["x1"], k["y0"])
        cx, cy = (px0 + px1) / 2.0, (py0 + py1) / 2.0
        col = PAL[k["kind"]]
        tcol = TXT[k["kind"]]

        # Relleno sólido completo de la celda (incluye márgenes para faldones sin estiramiento)
        pad = 2 * SS
        draw.rectangle([px0 - pad, py0 - pad, px1 + pad, py1 + pad], fill=col)

        # Sutil sombreado central de la cara cóncava para dar volumen real
        in_x0, in_y0 = px0 + 9 * SS, py0 + 7 * SS
        in_x1, in_y1 = px1 - 9 * SS, py1 - 11 * SS
        if in_x1 > in_x0 and in_y1 > in_y0:
            shade = (
                max(0, col[0] - 8),
                max(0, col[1] - 8),
                max(0, col[2] - 8),
                255,
            )
            draw.rounded_rectangle([in_x0, in_y0, in_x1, in_y1], radius=8 * SS, fill=shade)

        lbl = k["lbl"]
        sub = k["sub"]
        if not lbl:
            continue

        if lbl in ("↑", "↓", "←", "→"):
            draw.text((cx, cy - 2 * SS), lbl, font=font_arrow, fill=tcol, anchor="mm")
        elif sub:
            draw.text((cx - 12 * SS, cy - 11 * SS), sub, font=font_sub, fill=tcol, anchor="mm")
            draw.text((cx - 8 * SS, cy + 9 * SS), lbl, font=font_sub, fill=tcol, anchor="mm")
        elif len(lbl) == 1:
            draw.text((cx, cy - 2 * SS), lbl, font=font_main, fill=tcol, anchor="mm")
        elif len(lbl) <= 3:
            draw.text((cx, cy - 1 * SS), lbl, font=font_mod, fill=tcol, anchor="mm")
        else:
            draw.text((cx, cy - 1 * SS), lbl, font=font_small, fill=tcol, anchor="mm")

        # Rayita táctil sutil en F y J
        if lbl in ("F", "J"):
            draw.rectangle([cx - 12 * SS, py1 - 18 * SS, cx + 12 * SS, py1 - 15 * SS], fill=(95, 98, 102, 255))

    out_img = img.resize((W, H), Image.Resampling.LANCZOS)
    (OUT_DIR / "teclas.rgba").write_bytes(out_img.tobytes())

    layout = {
        "width": W,
        "height": H,
        "uvBounds": [uv_x0, uv_y0, uv_x1, uv_y1],
        "keys": keys,
    }
    (OUT_DIR / "layout.json").write_text(json.dumps(layout, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Generados teclas.rgba ({W}x{H}) y layout.json ({len(keys)} teclas)")

if __name__ == "__main__":
    main()
