"""Genera texturas para ESP32-CAM:
- pcb_top.rgba (768x512): cara frontal (microSD, cámara OV2640, flash, serigrafía).
- shield.rgba (512x512): grabado láser sobre el blindaje ESP32-S en la cara trasera.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent
BOARD_W = 40.5
BOARD_H = 27.0
W = 768
H = int(round(W * BOARD_H / BOARD_W))  # 512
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
    bg = (30, 33, 40, 255)
    silk = (232, 235, 238, 255)
    trace = (52, 58, 70, 255)
    img = Image.new("RGBA", (CW, CH), bg)
    d = ImageDraw.Draw(img)

    pin_x0 = -16.75
    for i in range(8):
        px = pin_x0 + i * 2.54
        d.line([mm_to_px(px, 11.43), mm_to_px(px, 8.5)], fill=trace, width=4)
        d.line([mm_to_px(px, -11.43), mm_to_px(px, -8.5)], fill=trace, width=4)

    f_pin = font("arialbd.ttf", 0.96)
    f_sm = font("arialbd.ttf", 0.88)
    top_l = ["5V", "GND", "IO12", "IO13", "IO15", "IO14", "IO2", "IO4"]
    bot_l = ["3V3", "IO16", "IO0", "GND", "VCC", "U0R", "U0T", "GND"]
    for i, lbl in enumerate(top_l):
        draw_rotated_text(img, pin_x0 + i * 2.54, 9.25, lbl, f_pin, silk, 90)
    for i, lbl in enumerate(bot_l):
        draw_rotated_text(img, pin_x0 + i * 2.54, -9.25, lbl, f_pin, silk, 90)

    draw_rotated_text(img, 11.4, -9.2, "FLASH", f_sm, silk, 0)
    draw_rotated_text(img, 3.6, 6.0, "OV2640", f_sm, (205, 210, 218, 255), 0)
    draw_rotated_text(img, -19.0, -9.2, "TF", f_sm, (205, 210, 218, 255), 90)

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    (OUT_DIR / "pcb_top.rgba").write_bytes(out.tobytes())

    sw, sh = 512, 512
    simg = Image.new("RGBA", (sw, sh), (196, 201, 208, 255))
    sd = ImageDraw.Draw(simg)
    sd.rectangle([16, 16, sw - 16, sh - 16], outline=(168, 174, 182, 255), width=4)
    laser = (64, 70, 78, 255)
    sd.text((sw / 2, 165), "ESP32-S", font=ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 62), fill=laser, anchor="mm")
    sd.line([(72, 225), (sw - 72, 225)], fill=laser, width=3)
    sd.text((sw / 2, 290), "2.4 GHz  •  BT/BLE", font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 32), fill=laser, anchor="mm")
    sd.text((sw / 2, 355), "3.3V   CAM MODULE", font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 26), fill=laser, anchor="mm")
    (OUT_DIR / "shield.rgba").write_bytes(simg.tobytes())
    print("OK textures:", W, H, "shield:", sw, sh)


if __name__ == "__main__":
    main()
