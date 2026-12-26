"""Genera texturas para ESP32-P4-Function-EV-Board v1.5.2:
- pcb_top.rgba (1024x861): máscara negra mate y serigrafía de J1, DSI, CSI, RST, BOOT, ON/OFF, USB y ETH.
- shield.rgba (512x512): grabado láser sobre el módulo ESP32-C6-MINI-1.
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
    bg = (22, 24, 28, 255)      # negra mate
    silk = (232, 235, 238, 255)
    trace = (38, 42, 50, 255)
    img = Image.new("RGBA", (CW, CH), bg)
    d = ImageDraw.Draw(img)

    # Pistas decorativas desde el P4 (centro-izquierda) hacia J1, C6, DSI/CSI y USB
    for off in [-5, -2.5, 0, 2.5, 5]:
        d.line([mm_to_px(-20.5 + off, 5.0), mm_to_px(-15.0 + off, 29.0)], fill=trace, width=4)
        d.line([mm_to_px(-13.0, 5.0 + off), mm_to_px(24.0, 5.0 + off)], fill=trace, width=4)
        d.line([mm_to_px(-20.5 + off, -2.0), mm_to_px(-15.0 + off, -26.0)], fill=trace, width=4)

    f_lbl = font("arialbd.ttf", 1.8)
    f_pin = font("arialbd.ttf", 1.1)
    f_sm = font("arialbd.ttf", 1.0)

    # J1 arriba a la izquierda + marco
    jx0, jy0 = mm_to_px(-36.9, 36.1)
    jx1, jy1 = mm_to_px(13.9, 30.9)
    d.rectangle([jx0, jy0, jx1, jy1], outline=silk, width=3)
    draw_rotated_text(img, -11.5, 28.8, "J1", f_lbl, silk, 0)
    draw_rotated_text(img, -35.63, 29.2, "1", f_pin, silk, 0)
    draw_rotated_text(img, 12.63, 29.2, "40", f_pin, silk, 0)

    # Izquierda: MIPI-DSI y MIPI-CSI en vertical
    draw_rotated_text(img, -33.2, 14.5, "DISPLAY", f_pin, silk, 90)
    draw_rotated_text(img, -33.2, -2.5, "CAMERA", f_pin, silk, 90)

    # Centro-izquierda: ESP32-P4 y versión de placa
    draw_rotated_text(img, -20.5, -3.5, "ESP32-P4", font("arialbd.ttf", 1.7), (218, 222, 228, 255), 0)
    draw_rotated_text(img, 8.0, -8.5, "V1.5.2", f_sm, (185, 190, 198, 255), 0)

    # Centro: RST y BOOT en columna + texto de placa
    draw_rotated_text(img, 1.0, 22.0, "RST", f_pin, silk, 0)
    draw_rotated_text(img, 1.0, -2.5, "BOOT", f_pin, silk, 0)
    draw_rotated_text(img, 7.0, 24.5, "MIC", f_sm, silk, 0)

    # Derecha: SPK y PROG_C6
    draw_rotated_text(img, 39.2, 13.8, "SPK", f_pin, silk, 0)
    draw_rotated_text(img, 22.8, 22.5, "PROG_C6", f_sm, silk, 0)

    # Interruptor ON/OFF
    draw_rotated_text(img, -15.0, -14.8, "OFF", f_pin, silk, 0)
    draw_rotated_text(img, -9.0, -14.8, "ON", f_pin, silk, 0)

    # Etiquetas de los 5 puertos inferiores (de izquierda a derecha)
    draw_rotated_text(img, -32.0, -21.0, "HOST", f_sm, silk, 0)
    draw_rotated_text(img, -17.0, -28.0, "USB HS", f_sm, silk, 0)
    draw_rotated_text(img, -2.5, -28.0, "JTAG", f_sm, silk, 0)
    draw_rotated_text(img, 12.0, -28.0, "USB FS", f_sm, silk, 0)
    draw_rotated_text(img, 32.0, -15.8, "ETH", f_lbl, silk, 0)

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    (OUT_DIR / "pcb_top.rgba").write_bytes(out.tobytes())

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
    print("OK textures:", W, H, "shield:", sw, sh)


if __name__ == "__main__":
    main()
