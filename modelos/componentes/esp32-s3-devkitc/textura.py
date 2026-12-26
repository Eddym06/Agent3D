"""Genera texturas para ESP32-S3-DevKitC-1 (44 pines, doble USB-C):
- pcb_top.rgba (1024x415): máscara negra carbón mate y serigrafía de los 44 pines.
- shield.rgba (512x512): grabado láser sobre el blindaje del ESP32-S3-WROOM-1.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent

BOARD_W = 62.74
BOARD_H = 25.40
W = 1024
H = int(round(W * BOARD_H / BOARD_W))  # 415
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
    tw = max(4, tmp[2] - tmp[0] + 18)
    th = max(4, tmp[3] - tmp[1] + 18)
    layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((tw / 2, th / 2), text, font=fnt, fill=color, anchor="mm")
    if angle_deg != 0:
        layer = layer.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)
    px, py = mm_to_px(x_mm, y_mm)
    lw, lh = layer.size
    ox, oy = int(px - lw / 2), int(py - lh / 2)
    base_img.alpha_composite(layer, (ox, oy))


def draw_trace(draw, pts_mm, width_mm=0.22, color=(50, 58, 70, 255)):
    pts = [mm_to_px(x, y) for x, y in pts_mm]
    w_px = max(2, int(width_mm * PX_PER_MM * SS))
    draw.line(pts, fill=color, width=w_px, joint="curve")


def main():
    bg = (32, 36, 43, 255)
    silk = (232, 235, 238, 255)
    trace = (50, 58, 70, 255)

    img = Image.new("RGBA", (CW, CH), bg)
    d = ImageDraw.Draw(img)

    for i in range(22):
        px = 24.13 - i * 2.54
        draw_trace(d, [(px, 11.43), (px, 8.8)], 0.22, trace)
        draw_trace(d, [(px, -11.43), (px, -8.8)], 0.22, trace)

    f_pin = font("arialbd.ttf", 0.96)
    f_sm = font("arialbd.ttf", 0.9)

    j1 = ["3V3", "3V3", "RST", "4", "5", "6", "7", "15", "16", "17", "18", "8", "3", "46", "9", "10", "11", "12", "13", "14", "5V", "GND"]
    j3 = ["GND", "TX", "RX", "1", "2", "42", "41", "40", "39", "38", "37", "36", "35", "0", "45", "48", "47", "21", "20", "19", "GND", "GND"]

    for i, lbl in enumerate(j1):
        px = 24.13 - i * 2.54
        draw_rotated_text(img, px, 9.75, lbl, f_pin, silk, angle_deg=90)
    for i, lbl in enumerate(j3):
        px = 24.13 - i * 2.54
        draw_rotated_text(img, px, -9.75, lbl, f_pin, silk, angle_deg=90)

    draw_rotated_text(img, -23.0, 4.75, "USB", f_sm, silk, angle_deg=90)
    draw_rotated_text(img, -23.0, -4.75, "COM", f_sm, silk, angle_deg=90)
    draw_rotated_text(img, -15.6, 4.4, "RGB", f_sm, silk, angle_deg=90)
    draw_rotated_text(img, -19.2, 0.0, "RST / BOOT", f_sm, (195, 200, 208, 255), angle_deg=90)
    draw_rotated_text(img, -0.5, 0.0, "", f_sm, silk, angle_deg=90)
    draw_rotated_text(img, -23.0, 0.0, "S3", font("arialbd.ttf", 1.1), (210, 214, 220, 255), angle_deg=90)

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    (OUT_DIR / "pcb_top.rgba").write_bytes(out.tobytes())

    sw, sh = 512, 512
    simg = Image.new("RGBA", (sw, sh), (196, 201, 208, 255))
    sd = ImageDraw.Draw(simg)
    sd.rectangle([16, 16, sw - 16, sh - 16], outline=(168, 174, 182, 255), width=4)
    laser = (64, 70, 78, 255)
    sd.text((sw / 2, 150), "ESP32-S3", font=ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 58), fill=laser, anchor="mm")
    sd.text((sw / 2, 220), "WROOM-1", font=ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 44), fill=laser, anchor="mm")
    sd.line([(72, 265), (sw - 72, 265)], fill=laser, width=3)
    sd.text((sw / 2, 325), "2.4 GHz  •  BT5 LE", font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30), fill=laser, anchor="mm")
    sd.text((sw / 2, 385), "N8R8  •  3.3V", font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 26), fill=laser, anchor="mm")
    (OUT_DIR / "shield.rgba").write_bytes(simg.tobytes())
    print("OK textures:", W, H, "shield:", sw, sh)


if __name__ == "__main__":
    main()
