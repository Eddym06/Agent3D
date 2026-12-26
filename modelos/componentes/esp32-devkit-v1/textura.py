"""Genera texturas para ESP32 DevKit V1 (30 pines):
- pcb_top.rgba (1024x557): máscara negra mate, pistas sutiles y serigrafía de los 30 pines.
- shield.rgba (512x512): grabado láser sobre el blindaje metálico del módulo ESP-WROOM-32.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent

BOARD_W = 51.5
BOARD_H = 28.0
W = 1024
H = int(round(W * BOARD_H / BOARD_W))  # 557
PX_PER_MM = W / BOARD_W
SS = 2
CW, CH = W * SS, H * SS


def mm_to_px(x_mm, y_mm):
    u = (x_mm + BOARD_W / 2.0) / BOARD_W
    v = (BOARD_H / 2.0 - y_mm) / BOARD_H
    return (u * CW, v * CH)


def font(name, size_mm):
    return ImageFont.truetype(f"C:/Windows/Fonts/{name}", max(10, int(size_mm * PX_PER_MM * SS)))


def draw_rotated_text(base_img, x_mm, y_mm, text, fnt, color, angle_deg=0, anchor="mm"):
    tmp = ImageDraw.Draw(base_img).textbbox((0, 0), text, font=fnt, anchor="mm")
    tw = max(4, tmp[2] - tmp[0] + 20)
    th = max(4, tmp[3] - tmp[1] + 20)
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


def draw_trace(draw, pts_mm, width_mm=0.28, color=(42, 48, 56, 255)):
    pts = [mm_to_px(x, y) for x, y in pts_mm]
    w_px = max(2, int(width_mm * PX_PER_MM * SS))
    draw.line(pts, fill=color, width=w_px, joint="curve")
    r = w_px / 2.0
    for px, py in (pts[0], pts[-1]):
        draw.ellipse([px - r, py - r, px + r, py + r], fill=color)


def main():
    bg = (34, 38, 46, 255)  # máscara negra carbón mate
    silk = (232, 235, 238, 255)
    trace = (54, 62, 74, 255)

    img = Image.new("RGBA", (CW, CH), bg)
    d = ImageDraw.Draw(img)

    # Pistas sutiles hacia los pines
    for i in range(15):
        px = 14.78 - i * 2.54
        if px < 1.0:
            draw_trace(d, [(px, 12.7), (px, 9.8), (-10.0 + i * 0.5, 4.0)], 0.24, trace)
            draw_trace(d, [(px, -12.7), (px, -9.8), (-10.0 + i * 0.5, -4.0)], 0.24, trace)
        else:
            draw_trace(d, [(px, 12.7), (px, 9.2)], 0.24, trace)
            draw_trace(d, [(px, -12.7), (px, -9.2)], 0.24, trace)

    # Contorno del módulo WROOM-32 en serigrafía
    x0, y0 = mm_to_px(0.25, 9.0)
    x1, y1 = mm_to_px(25.75, -9.0)
    d.rectangle([x0, y0, x1, y1], outline=(160, 165, 172, 255), width=max(1, int(0.16 * PX_PER_MM * SS)))

    # Rótulos de los 30 pines (rotados 90° con margen limpio entre pads y módulo)
    f_pin = font("arialbd.ttf", 1.02)
    f_small = font("arialbd.ttf", 0.92)

    top_labels = ["EN", "VP", "VN", "D34", "D35", "D32", "D33", "D25", "D26", "D27", "D14", "D12", "D13", "GND", "VIN"]
    bot_labels = ["D23", "D22", "TX0", "RX0", "D21", "D19", "D18", "D5", "TX2", "RX2", "D4", "D2", "D15", "GND", "3V3"]

    for i, lbl in enumerate(top_labels):
        px = 14.78 - i * 2.54
        draw_rotated_text(img, px, 10.65, lbl, f_pin, silk, angle_deg=90, anchor="mm")

    for i, lbl in enumerate(bot_labels):
        px = 14.78 - i * 2.54
        draw_rotated_text(img, px, -10.65, lbl, f_pin, silk, angle_deg=90, anchor="mm")

    # Etiquetas funcionales en la zona USB / botones / LED (sin pisar pines)
    draw_rotated_text(img, -22.2, 4.45, "EN", f_small, silk, angle_deg=0)
    draw_rotated_text(img, -22.2, -4.45, "BOOT", f_small, silk, angle_deg=0)
    draw_rotated_text(img, -17.6, 7.0, "PWR", f_small, silk, angle_deg=0)
    draw_rotated_text(img, -17.6, -7.0, "IO2", f_small, silk, angle_deg=0)
    draw_rotated_text(img, -1.6, 0.0, "ESP32", font("arialbd.ttf", 1.35), (210, 214, 220, 255), angle_deg=90)

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    (OUT_DIR / "pcb_top.rgba").write_bytes(out.tobytes())

    # Blindaje metálico ESP-WROOM-32 (512x512)
    sw, sh = 512, 512
    simg = Image.new("RGBA", (sw, sh), (196, 201, 208, 255))
    sd = ImageDraw.Draw(simg)
    # Borde suave sutil
    sd.rectangle([16, 16, sw - 16, sh - 16], outline=(168, 174, 182, 255), width=4)
    # Texto grabado láser oscuro
    laser = (68, 74, 82, 255)
    f_big = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 48)
    f_med = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30)
    f_sm = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 24)
    sd.text((sw / 2, 155), "ESP-WROOM-32", font=f_big, fill=laser, anchor="mm")
    sd.line([(72, 210), (sw - 72, 210)], fill=laser, width=3)
    sd.text((sw / 2, 275), "2.4 GHz  •  BT/BLE", font=f_med, fill=laser, anchor="mm")
    sd.text((sw / 2, 345), "3.3V   4MB FLASH", font=f_sm, fill=laser, anchor="mm")
    (OUT_DIR / "shield.rgba").write_bytes(simg.tobytes())
    print("OK textures:", W, H, "shield:", sw, sh)


if __name__ == "__main__":
    main()
