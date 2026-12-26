"""Genera texturas para Waveshare ESP32-P4-WIFI6 (71.05 x 21.0 mm, negra):
- pcb_top.rgba (1024x303): máscara negra mate, pistas oscuras y serigrafía blanca.
- shield.rgba (512x512): grabado láser sobre el módulo ESP32-C6-MINI-1.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).parent
BOARD_W = 71.05
BOARD_H = 21.0
W = 1024
H = int(round(W * BOARD_H / BOARD_W))  # 303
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
    bg = (22, 24, 28, 255)      # negro mate real
    silk = (232, 235, 238, 255)
    trace = (40, 44, 52, 255)
    gold = (198, 160, 74, 255)
    img = Image.new("RGBA", (CW, CH), bg)
    d = ImageDraw.Draw(img)

    # Pistas finas decorativas bajo máscara
    for i in range(20):
        px = -31.005 + i * 2.54
        d.line([mm_to_px(px, 8.89), mm_to_px(px, 6.4)], fill=trace, width=3)
        d.line([mm_to_px(px, -8.89), mm_to_px(px, -6.4)], fill=trace, width=3)

    # Rótulos de los 40 pines en ambas orillas (legibles al mirar desde arriba)
    f_pin = font("arialbd.ttf", 0.72)
    f_sm = font("arialbd.ttf", 0.90)
    f_lbl = font("arialbd.ttf", 1.10)

    top_l = [
        "VBUS", "VSYS", "GND", "EN", "3V3", "20", "21", "GND", "22", "23",
        "RUN", "26", "GND", "27", "32", "33", "46", "GND", "47", "48",
    ]
    bot_l = [
        "52", "51", "GND", "31", "30", "29", "28", "GND", "50", "49",
        "5", "4", "GND", "3", "2", "SCL", "SDA", "GND", "24", "25",
    ]
    for i, lbl in enumerate(top_l):
        px = -31.005 + i * 2.54
        draw_rotated_text(img, px, 7.15, lbl, f_pin, silk, 90)
    for i, lbl in enumerate(bot_l):
        px = -31.005 + i * 2.54
        draw_rotated_text(img, px, -7.15, lbl, f_pin, silk, 90)

    # PWR, MIC, BOOT, RESET
    draw_rotated_text(img, -32.2, 5.2, "PWR", f_pin, silk, 0)
    draw_rotated_text(img, -28.0, -5.2, "MIC", f_sm, silk, 0)
    draw_rotated_text(img, -22.2, -3.5, "BOOT", f_pin, silk, 90)
    draw_rotated_text(img, -22.2, 3.5, "RESET", f_pin, silk, 90)

    # DISPLAY / CAMERA alrededor de los dos conectores FPC y la memoria
    draw_rotated_text(img, -9.0, 0.0, "DISPLAY", f_sm, silk, 90)
    draw_rotated_text(img, -1.2, 0.0, "CAMERA", f_sm, silk, 90)

    # Marco blanco de los 4 agujeros UART C6 (IO9 / GND / RXD / TXD)
    x0, y0 = mm_to_px(6.8, 5.2)
    x1, y1 = mm_to_px(10.8, -5.2)
    d.rectangle([x0, y0, x1, y1], outline=silk, width=3)
    for lbl, y_pos in [("IO9", -3.81), ("GND", -1.27), ("RXD", 1.27), ("TXD", 3.81)]:
        draw_rotated_text(img, 11.7, y_pos, lbl, f_pin, silk, 90)
        # Anillo dorado alrededor del pad
        cx, cy = mm_to_px(8.8, y_pos)
        rr = 0.72 * PX_PER_MM * SS
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=gold)

    # Etiquetas del conector blanco USB de 4 pines
    for lbl, y_pos in [("V", -2.4), ("D-", -0.8), ("D+", 0.8), ("G", 2.4)]:
        draw_rotated_text(img, 13.0, y_pos, lbl, f_pin, silk, 90)
    draw_rotated_text(img, 18.2, 0.0, "USB", f_lbl, silk, 90)

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    (OUT_DIR / "pcb_top.rgba").write_bytes(out.tobytes())

    # Etiqueta superior de la bobina 4R7 (128x128)
    iw, ih = 128, 128
    iimg = Image.new("RGBA", (iw, ih), (62, 65, 70, 255))
    idraw = ImageDraw.Draw(iimg)
    idraw.rectangle([4, 4, iw - 4, ih - 4], outline=(48, 50, 56, 255), width=3)
    idraw.text((iw / 2, ih / 2), "4R7", font=ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 44), fill=(215, 218, 222, 255), anchor="mm")
    (OUT_DIR / "inductor.rgba").write_bytes(iimg.tobytes())

    # Blindaje ESP32-C6-MINI-1
    sw, sh = 512, 512
    simg = Image.new("RGBA", (sw, sh), (196, 200, 206, 255))
    sd = ImageDraw.Draw(simg)
    sd.rectangle([16, 16, sw - 16, sh - 16], outline=(165, 170, 178, 255), width=4)
    laser = (68, 72, 78, 255)
    sd.text((sw / 2, 160), "ESP32-C6", font=ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 56), fill=laser, anchor="mm")
    sd.text((sw / 2, 230), "MINI-1", font=ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 44), fill=laser, anchor="mm")
    sd.line([(72, 275), (sw - 72, 275)], fill=laser, width=3)
    sd.text((sw / 2, 340), "Wi-Fi 6  •  BT 5", font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 32), fill=laser, anchor="mm")
    (OUT_DIR / "shield.rgba").write_bytes(simg.tobytes())
    print("OK textures:", W, H, "shield:", sw, sh, "inductor: 128 128")


if __name__ == "__main__":
    main()
