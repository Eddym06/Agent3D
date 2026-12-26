"""Genera texturas para ESP32-P4-WIFI6:
- pcb_top.rgba (1024x675): máscara azul profundo y serigrafía blanca.
- shield.rgba (512x512): grabado láser sobre el módulo ESP32-C6-MINI-1.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent
BOARD_W = 85.0
BOARD_H = 56.0
W = 1024
H = int(round(W * BOARD_H / BOARD_W))  # 675
PX_PER_MM = W / BOARD_W
SS = 2
CW, CH = W * SS, H * SS


def mm_to_px(x_mm, y_mm):
    u = (x_mm + BOARD_W / 2.0) / BOARD_W
    v = (BOARD_H / 2.0 - y_mm) / BOARD_H
    return (u * CW, v * CH)


def font(name, size_mm):
    return ImageFont.truetype(f"C:/Windows/Fonts/{name}", max(10, int(size_mm * PX_PER_MM * SS)))


def draw_rotated_text(base_img, x_mm, y_mm, text, fnt, color, angle_deg=0):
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
    base_img.alpha_composite(layer, (int(px - lw / 2), int(py - lh / 2)))


def main():
    bg = (12, 62, 115, 255)  # azul profundo mate
    silk = (232, 236, 240, 255)
    trace = (28, 92, 156, 255)
    img = Image.new("RGBA", (CW, CH), bg)
    d = ImageDraw.Draw(img)

    for off in [-6, -3, 0, 3, 6]:
        d.line([mm_to_px(-8 + off, 0), mm_to_px(-8 + off, 18)], fill=trace, width=4)
        d.line([mm_to_px(0, off), mm_to_px(16, off)], fill=trace, width=4)
        d.line([mm_to_px(-8 + off, -8), mm_to_px(-8 + off, -20)], fill=trace, width=4)

    f_lbl = font("arialbd.ttf", 1.7)
    f_pin = font("arialbd.ttf", 1.05)

    draw_rotated_text(img, 0.0, 17.5, "40-PIN GPIO", f_lbl, silk, 0)
    draw_rotated_text(img, -24.13, 26.6, "1", f_pin, silk, 0)
    draw_rotated_text(img, 24.13, 26.6, "40", f_pin, silk, 0)

    draw_rotated_text(img, -8.0, -9.2, "ESP32-P4", font("arialbd.ttf", 2.0), (222, 226, 232, 255), 0)
    draw_rotated_text(img, 18.0, 13.0, "WIFI 6 / BT 5", f_pin, silk, 0)
    draw_rotated_text(img, 35.5, 7.6, "SPK", f_pin, silk, 0)
    draw_rotated_text(img, -16.0, -17.5, "UART", f_pin, silk, 0)
    draw_rotated_text(img, 2.0, -17.5, "OTG", f_pin, silk, 0)
    draw_rotated_text(img, -30.5, -14.5, "MIPI-DSI", f_pin, silk, 0)
    draw_rotated_text(img, 28.5, -14.5, "MIPI-CSI", f_pin, silk, 0)
    draw_rotated_text(img, -31.5, 11.5, "TF", f_pin, silk, 0)
    draw_rotated_text(img, 12.0, -13.0, "RST", f_pin, silk, 0)
    draw_rotated_text(img, 19.0, -13.0, "BOOT", f_pin, silk, 0)

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    (OUT_DIR / "pcb_top.rgba").write_bytes(out.tobytes())

    sw, sh = 512, 512
    simg = Image.new("RGBA", (sw, sh), (196, 201, 208, 255))
    sd = ImageDraw.Draw(simg)
    sd.rectangle([16, 16, sw - 16, sh - 16], outline=(168, 174, 182, 255), width=4)
    laser = (62, 68, 76, 255)
    sd.text((sw / 2, 155), "ESP32-C6", font=ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 56), fill=laser, anchor="mm")
    sd.text((sw / 2, 225), "MINI-1", font=ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 44), fill=laser, anchor="mm")
    sd.line([(72, 270), (sw - 72, 270)], fill=laser, width=3)
    sd.text((sw / 2, 335), "Wi-Fi 6  •  BT5", font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 32), fill=laser, anchor="mm")
    (OUT_DIR / "shield.rgba").write_bytes(simg.tobytes())
    print("OK textures:", W, H, "shield:", sw, sh)


if __name__ == "__main__":
    main()
