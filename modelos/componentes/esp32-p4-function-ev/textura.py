"""Genera texturas para ESP32-P4-Function-EV-Board:
- pcb_top.rgba (1024x861): máscara carbón mate y serigrafía de J1 y conectores.
- shield.rgba (512x512): grabado láser sobre el módulo auxiliar ESP32-C6-MINI-1.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent
BOARD_W = 88.0
BOARD_H = 74.0
W = 1024
H = int(round(W * BOARD_H / BOARD_W))  # 861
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
    bg = (32, 36, 44, 255)
    silk = (232, 235, 238, 255)
    trace = (52, 60, 74, 255)
    img = Image.new("RGBA", (CW, CH), bg)
    d = ImageDraw.Draw(img)

    # Pistas decorativas del bus desde el P4 hacia J1, C6 y MIPI
    for off in [-6, -3, 0, 3, 6]:
        d.line([mm_to_px(-4 + off, 2), mm_to_px(-4 + off, 25)], fill=trace, width=4)
        d.line([mm_to_px(6, off), mm_to_px(24, off)], fill=trace, width=4)
        d.line([mm_to_px(-4 + off, -8), mm_to_px(-4 + off, -26)], fill=trace, width=4)

    f_lbl = font("arialbd.ttf", 1.8)
    f_pin = font("arialbd.ttf", 1.1)

    draw_rotated_text(img, 0.0, 25.0, "J1  (40-PIN GPIO)", f_lbl, silk, 0)
    draw_rotated_text(img, -24.13, 34.4, "1", f_pin, silk, 0)
    draw_rotated_text(img, 24.13, 34.4, "40", f_pin, silk, 0)

    draw_rotated_text(img, -3.5, -9.8, "ESP32-P4", font("arialbd.ttf", 2.2), (218, 222, 228, 255), 0)
    draw_rotated_text(img, -20.5, -18.0, "ETH", f_lbl, silk, 90)
    draw_rotated_text(img, -27.5, 6.0, "USB", f_lbl, silk, 90)
    draw_rotated_text(img, -12.0, -24.5, "UART", f_pin, silk, 0)
    draw_rotated_text(img, 4.0, -24.5, "OTG", f_pin, silk, 0)
    draw_rotated_text(img, 20.0, -23.2, "MIPI-DSI", f_pin, silk, 0)
    draw_rotated_text(img, 32.0, -10.0, "CSI", f_pin, silk, 90)
    draw_rotated_text(img, 33.5, -20.5, "AUDIO", f_pin, silk, 0)
    draw_rotated_text(img, -25.0, 19.5, "TF", f_pin, silk, 0)
    draw_rotated_text(img, 14.0, -14.0, "RST", f_pin, silk, 0)
    draw_rotated_text(img, 22.0, -14.0, "BOOT", f_pin, silk, 0)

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
