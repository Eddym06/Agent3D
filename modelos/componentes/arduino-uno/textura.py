"""Genera las texturas de alta nitidez para el Arduino Uno R3:
- pcb_top.rgba (1372x1068, 20 px/mm): máscara azul-verdosa profunda, pistas de cobre
  sutiles bajo la máscara y serigrafía blanca nítida de todos los pines y grupos.
- chip.rgba (512x128): grabado láser nítido del ATMEGA328P sobre el encapsulado DIP-28.

Sin la palabra Arduino, sin logotipos y sin nombres comerciales.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent

# Dimensiones exactas de la placa en mm (origen en el centro)
# Máx 1024 px en GLTFExporter sin aviso ni redimensionado automático
BOARD_W = 68.6
BOARD_H = 53.4
W = 1024
H = int(round(W * BOARD_H / BOARD_W))  # 797
PX_PER_MM = W / BOARD_W
SS = 2  # dibuja al doble y reduce con Lanczos para antialiasing nítido
CW, CH = W * SS, H * SS


def mm_to_px(x_mm, y_mm):
    """Convierte (x, y) en mm (centro 0,0, +Y arriba) a píxeles de imagen (+Y abajo)."""
    u = (x_mm + BOARD_W / 2.0) / BOARD_W
    v = (BOARD_H / 2.0 - y_mm) / BOARD_H
    return (u * CW, v * CH)


def font(name, size_mm):
    return ImageFont.truetype(f"C:/Windows/Fonts/{name}", max(10, int(size_mm * PX_PER_MM * SS)))


def draw_rotated_text(base_img, x_mm, y_mm, text, fnt, color, angle_deg=0, anchor="mm"):
    """Dibuja texto rotado con nitidez sobre base_img usando un lienzo temporal."""
    tmp_box = ImageDraw.Draw(base_img).textbbox((0, 0), text, font=fnt, anchor="mm")
    tw = max(4, tmp_box[2] - tmp_box[0] + 24)
    th = max(4, tmp_box[3] - tmp_box[1] + 24)
    layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((tw / 2, th / 2), text, font=fnt, fill=color, anchor="mm")
    if angle_deg != 0:
        layer = layer.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)
    px, py = mm_to_px(x_mm, y_mm)
    lw, lh = layer.size
    if anchor == "lm":
        ox, oy = int(px), int(py - lh / 2)
    elif anchor == "rm":
        ox, oy = int(px - lw), int(py - lh / 2)
    elif anchor == "mt":
        ox, oy = int(px - lw / 2), int(py)
    elif anchor == "mb":
        ox, oy = int(px - lw / 2), int(py - lh)
    else:
        ox, oy = int(px - lw / 2), int(py - lh / 2)
    base_img.alpha_composite(layer, (ox, oy))


def draw_trace(draw, pts_mm, width_mm=0.32, color=(20, 114, 128, 255)):
    pts = [mm_to_px(x, y) for x, y in pts_mm]
    w_px = max(2, int(width_mm * PX_PER_MM * SS))
    draw.line(pts, fill=color, width=w_px, joint="curve")
    r = w_px / 2.0
    for px, py in (pts[0], pts[-1]):
        draw.ellipse([px - r, py - r, px + r, py + r], fill=color)


def draw_rect_outline_mm(draw, cx, cy, w, h, color, width_mm=0.2):
    x0, y0 = mm_to_px(cx - w / 2, cy + h / 2)
    x1, y1 = mm_to_px(cx + w / 2, cy - h / 2)
    draw.rectangle([x0, y0, x1, y1], outline=color, width=max(1, int(width_mm * PX_PER_MM * SS)))


def draw_line_mm(draw, x0, y0, x1, y1, color, width_mm=0.2):
    p0 = mm_to_px(x0, y0)
    p1 = mm_to_px(x1, y1)
    draw.line([p0, p1], fill=color, width=max(1, int(width_mm * PX_PER_MM * SS)))


def generate_pcb_top():
    # Azul verdoso profundo estilo placa de desarrollo clásica (no verde brillante ni cian chillón)
    pcb_base = (10, 88, 102, 255)
    trace_col = (18, 112, 126, 255)
    trace_hi = (24, 126, 140, 255)
    silk = (232, 236, 238, 255)
    silk_soft = (214, 222, 224, 255)

    img = Image.new("RGBA", (CW, CH), pcb_base)
    draw = ImageDraw.Draw(img)

    # Plano de tierra sutilmente más claro en zonas de relleno para dar realismo de PCB
    # (deja márgenes finos alrededor de los bordes)
    draw_trace(draw, [(-23.0, 12.0), (-19.0, 12.0), (-16.0, 9.0), (-10.0, 9.0)], 0.35, trace_col)
    draw_trace(draw, [(-23.0, 9.5), (-18.5, 9.5), (-15.5, 6.5), (-10.0, 6.5)], 0.30, trace_col)

    # Pistas desde la tira DIGITAL hacia el centro / ATMEGA328P
    digital_xs = [-15.5, -13.0, -10.4, -7.9, -5.3, -2.8, -0.3, 2.3, 4.8, 7.4, 11.4, 14.0, 16.5, 19.0, 21.6, 24.1, 26.7, 29.2]
    for i, dx in enumerate(digital_xs):
        jog = 15.0 - (i % 5) * 1.1
        bend_x = dx - 1.2 if dx > 6 else dx + 1.0
        draw_trace(draw, [(dx, 24.1), (dx, jog), (bend_x, jog - 2.4), (bend_x, 3.0)], 0.28, trace_col if i % 2 == 0 else trace_hi)

    # Pistas desde ANALOG IN y POWER hacia el zócalo DIP-28
    for i, ax in enumerate([16.5, 19.0, 21.6, 24.1, 26.7, 29.2]):
        mid_y = -19.2 + (i % 3) * 1.0
        draw_trace(draw, [(ax, -24.1), (ax, mid_y), (ax - 1.8, mid_y + 1.8), (ax - 1.8, -14.0)], 0.28, trace_col)

    for i, px in enumerate([-3.8, -1.3, 1.3, 3.8, 6.3, 8.9, 11.4]):
        draw_trace(draw, [(px, -24.1), (px, -19.0), (px + 0.8, -16.8)], 0.30, trace_hi if i in (2, 3) else trace_col)

    # Pistas horizontales del bus cerca del regulador y los condensadores
    for k in range(5):
        y = -10.0 + k * 2.2
        draw_trace(draw, [(-21.0, y), (-14.0, y), (-11.0, y + 2.0), (-5.0, y + 2.0)], 0.32, trace_col)

    # Pistas del ATmega16U2 hacia TX/RX/L
    for k, ly in enumerate([5.4, 8.4, 11.8]):
        draw_trace(draw, [(-16.0, 1.5 + k * 1.2), (-11.5, 1.5 + k * 1.2), (-9.0, ly), (-7.8, ly)], 0.26, trace_hi)

    # ------------------------------------------------------------------
    # Serigrafía funcional (sin la palabra Arduino, logotipos ni marcas)
    # ------------------------------------------------------------------
    f_pin = font("consolab.ttf", 1.55)
    f_pin_sm = font("consolab.ttf", 1.35)
    f_group = font("segoeuib.ttf", 1.85)
    f_led = font("segoeuib.ttf", 1.55)
    f_icsp = font("segoeuib.ttf", 1.35)

    # 1. Pines DIGITAL (y = 24.1) — nombres rotados alineados sobre cada boca
    digital_labels = [
        (-15.5, "SCL"),
        (-13.0, "SDA"),
        (-10.4, "AREF"),
        (-7.9, "GND"),
        (-5.3, "13"),
        (-2.8, "12"),
        (-0.3, "~11"),
        (2.3, "~10"),
        (4.8, "~9"),
        (7.4, "8"),
        (11.4, "7"),
        (14.0, "~6"),
        (16.5, "~5"),
        (19.0, "4"),
        (21.6, "~3"),
        (24.1, "2"),
        (26.7, "1"),
        (29.2, "0"),
    ]
    for x, lbl in digital_labels:
        draw_rotated_text(img, x, 20.1, lbl, f_pin_sm if len(lbl) >= 3 else f_pin, silk, angle_deg=90, anchor="mm")

    # Corchete y rótulo DIGITAL (PWM ~)
    draw_line_mm(draw, -6.2, 17.5, 30.0, 17.5, silk_soft, 0.16)
    draw_line_mm(draw, -6.2, 17.5, -6.2, 18.2, silk_soft, 0.16)
    draw_line_mm(draw, 30.0, 17.5, 30.0, 18.2, silk_soft, 0.16)
    draw_rotated_text(img, 11.9, 15.8, "DIGITAL (PWM ~)", f_group, silk, angle_deg=0, anchor="mm")

    # Marcas TX / RX pequeñas junto a pines 1 y 0
    draw_rotated_text(img, 26.7, 18.0, "TX", font("consolab.ttf", 0.95), silk_soft, angle_deg=0)
    draw_rotated_text(img, 29.2, 18.0, "RX", font("consolab.ttf", 0.95), silk_soft, angle_deg=0)

    # 2. Pines POWER (y = -24.1)
    power_labels = [
        (-3.8, "IOREF"),
        (-1.3, "RESET"),
        (1.3, "3.3V"),
        (3.8, "5V"),
        (6.3, "GND"),
        (8.9, "GND"),
        (11.4, "VIN"),
    ]
    for x, lbl in power_labels:
        draw_rotated_text(img, x, -19.8, lbl, f_pin_sm, silk, angle_deg=90, anchor="mm")

    draw_line_mm(draw, -4.8, -17.3, 12.4, -17.3, silk_soft, 0.16)
    draw_line_mm(draw, -4.8, -17.3, -4.8, -18.0, silk_soft, 0.16)
    draw_line_mm(draw, 12.4, -17.3, 12.4, -18.0, silk_soft, 0.16)
    draw_rotated_text(img, 3.8, -15.8, "POWER", f_group, silk, angle_deg=0, anchor="mm")

    # 3. Pines ANALOG IN (y = -24.1)
    for i, ax in enumerate([16.5, 19.0, 21.6, 24.1, 26.7, 29.2]):
        draw_rotated_text(img, ax, -20.2, f"A{i}", f_pin, silk, angle_deg=90, anchor="mm")

    draw_line_mm(draw, 15.5, -17.3, 30.2, -17.3, silk_soft, 0.16)
    draw_line_mm(draw, 15.5, -17.3, 15.5, -18.0, silk_soft, 0.16)
    draw_line_mm(draw, 30.2, -17.3, 30.2, -18.0, silk_soft, 0.16)
    draw_rotated_text(img, 22.8, -15.8, "ANALOG IN", f_group, silk, angle_deg=0, anchor="mm")

    # 4. Rótulo RESET junto al pulsador superior izquierdo
    draw_rotated_text(img, -29.6, 18.6, "RESET", font("segoeuib.ttf", 1.55), silk, angle_deg=0, anchor="mm")

    # 5. Rótulos de los 4 LED: L, TX, RX (izquierda-centro) y ON (derecha-arriba)
    draw_rotated_text(img, -3.2, 11.4, "L", f_led, silk, angle_deg=0, anchor="lm")
    draw_rotated_text(img, -3.2, 8.2, "TX", f_led, silk, angle_deg=0, anchor="lm")
    draw_rotated_text(img, -3.2, 5.0, "RX", f_led, silk, angle_deg=0, anchor="lm")
    draw_rotated_text(img, 24.9, 11.0, "ON", font("segoeuib.ttf", 1.75), silk, angle_deg=0, anchor="lm")

    # 6. Rótulos ICSP junto a los dos conectores 2x3
    draw_rotated_text(img, -12.6, 11.2, "ICSP", f_icsp, silk, angle_deg=0, anchor="mm")
    draw_rotated_text(img, 26.8, -1.8, "ICSP", f_icsp, silk, angle_deg=90, anchor="mm")

    # 7. Marco sutil del zócalo DIP-28 y marca de orientación de pin 1
    draw_rect_outline_mm(draw, 11.8, -9.8, 36.2, 10.6, silk_soft, 0.18)
    draw_rotated_text(img, -7.2, -14.2, "1", font("consolab.ttf", 1.25), silk, angle_deg=0, anchor="mm")

    # 8. Etiqueta funcional limpia en el área central (sin marcas ni nombre comercial)
    draw_rotated_text(img, 9.8, 6.2, "R3 · 5V · 16 MHz", font("segoeuib.ttf", 2.15), silk_soft, angle_deg=0, anchor="mm")
    draw_line_mm(draw, -0.5, 4.0, 20.0, 4.0, silk_soft, 0.16)
    draw_rotated_text(img, 9.8, 2.2, "MICROCONTROLADOR 8 BIT", font("consolab.ttf", 1.15), silk_soft, angle_deg=0, anchor="mm")

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    (OUT_DIR / "pcb_top.rgba").write_bytes(out.tobytes())
    print(f"Generado pcb_top.rgba ({W}x{H})")


def generate_chip_label():
    cw, ch = 512, 128
    # Epoxi oscuro mate con sutil variación (no negro absoluto)
    img = Image.new("RGBA", (cw, ch), (36, 40, 46, 255))
    draw = ImageDraw.Draw(img)

    # Muesca / marca circular de pin 1 en el extremo izquierdo (-X)
    draw.ellipse([20, 46, 56, 82], fill=(28, 31, 36, 255), outline=(66, 72, 80, 255), width=2)
    draw.ellipse([66, 24, 80, 38], fill=(158, 164, 170, 255))

    f_main = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 44)
    f_sub = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 22)
    draw.text((284, 52), "ATMEGA328P", font=f_main, fill=(198, 202, 208, 255), anchor="mm")
    draw.text((284, 96), "28P  ·  16 MHz  ·  5V", font=f_sub, fill=(142, 148, 156, 255), anchor="mm")

    (OUT_DIR / "chip.rgba").write_bytes(img.tobytes())
    print(f"Generado chip.rgba ({cw}x{ch})")


if __name__ == "__main__":
    generate_pcb_top()
    generate_chip_label()
