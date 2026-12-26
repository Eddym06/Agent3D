"""Genera textura pcb_top.rgba (512x409) para ESP32-C3 SuperMini."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent
BOARD_W = 22.52
BOARD_H = 18.0
W = 512
H = int(round(W * BOARD_H / BOARD_W))  # 409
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
    tw = max(4, tmp[2] - tmp[0] + 16)
    th = max(4, tmp[3] - tmp[1] + 16)
    layer = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((tw / 2, th / 2), text, font=fnt, fill=color, anchor="mm")
    if angle_deg != 0:
        layer = layer.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)
    px, py = mm_to_px(x_mm, y_mm)
    lw, lh = layer.size
    base_img.alpha_composite(layer, (int(px - lw / 2), int(py - lh / 2)))


def main():
    bg = (30, 34, 42, 255)
    silk = (232, 235, 238, 255)
    trace = (52, 58, 70, 255)
    img = Image.new("RGBA", (CW, CH), bg)
    d = ImageDraw.Draw(img)

    for i in range(8):
        px = -8.89 + i * 2.54
        p0, p1 = mm_to_px(px, 7.62), mm_to_px(px, 5.2)
        d.line([p0, p1], fill=trace, width=4)
        p0, p1 = mm_to_px(px, -7.62), mm_to_px(px, -5.2)
        d.line([p0, p1], fill=trace, width=4)

    f_pin = font("arialbd.ttf", 0.88)
    f_sm = font("arialbd.ttf", 0.78)
    top_l = ["5V", "G", "3.3", "4", "3", "2", "1", "0"]
    bot_l = ["5", "6", "7", "8", "9", "10", "20", "21"]
    for i, lbl in enumerate(top_l):
        draw_rotated_text(img, -8.89 + i * 2.54, 5.85, lbl, f_pin, silk, 90)
    for i, lbl in enumerate(bot_l):
        y_lbl = -6.28 if lbl == "10" else -5.85
        f_use = font("arialbd.ttf", 0.72) if lbl == "10" else f_pin
        draw_rotated_text(img, -8.89 + i * 2.54, y_lbl, lbl, f_use, silk, 90)

    draw_rotated_text(img, -3.2, 2.3, "R", f_sm, silk, 0)
    draw_rotated_text(img, -3.2, -2.3, "B", f_sm, silk, 0)
    draw_rotated_text(img, 7.6, 0.0, "C3", font("arialbd.ttf", 1.1), (208, 212, 220, 255), 90)

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    (OUT_DIR / "pcb_top.rgba").write_bytes(out.tobytes())
    print("OK texture:", W, H)


if __name__ == "__main__":
    main()
