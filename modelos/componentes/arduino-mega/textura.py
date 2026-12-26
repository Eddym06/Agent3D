"""Genera pcb_top.rgba (1024x538) y chip.rgba (256x256) para Arduino Mega 2560 R3.
Sin marcas, sin logotipos ni nombres comerciales. Solo serigrafía funcional."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
PCB_W, PCB_H = 101.52, 53.3


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
    ]
    for c in candidates:
        p = Path(c)
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def build_pcb_top() -> None:
    S = 2
    W, H = 1024 * S, 538 * S
    base_col = (10, 88, 102, 255)      # #0a5866
    trace_col = (22, 116, 133, 255)    # #167485
    silk_col = (232, 235, 238, 255)

    img = Image.new("RGBA", (W, H), base_col)
    d = ImageDraw.Draw(img)

    def px(xmm: float) -> float:
        return (xmm + PCB_W / 2.0) / PCB_W * W

    def py(ymm: float) -> float:
        return (PCB_H / 2.0 - ymm) / PCB_H * H

    # Pistas decorativas bajo máscara hacia el ATmega2560 (centro ~0.24, 2.0)
    for i in range(10):
        x = -31.96 + i * 2.54
        d.line([(px(x), py(22.5)), (px(x), py(16.0)), (px(min(x + 12, -1.2)), py(9.0))], fill=trace_col, width=4)
    for i in range(8):
        x = -5.04 + i * 2.54
        d.line([(px(x), py(22.5)), (px(x), py(13.0)), (px(x * 0.45 + 0.2), py(9.0))], fill=trace_col, width=4)
    for i in range(8):
        x = 17.82 + i * 2.54
        d.line([(px(x), py(22.5)), (px(x), py(15.0)), (px(min(max(x - 18, 1.5), 7.8)), py(9.0))], fill=trace_col, width=4)
    for i in range(16):
        x = (0.06 + i * 2.54) if i < 8 else (22.92 + (i - 8) * 2.54)
        d.line([(px(x), py(-22.5)), (px(x), py(-13.0)), (px(min(max((x - 10) * 0.35 + 0.2, -5.8), 6.2)), py(-5.0))], fill=trace_col, width=4)
    for row in range(18):
        y = 21.59 - row * 2.54
        d.line([(px(44.2), py(y)), (px(30.0), py(y)), (px(7.5), py(y * 0.28 + 2.0))], fill=trace_col, width=3)

    # Líneas blancas de agrupación de conectores
    d.line([(px(-33.4), py(22.3)), (px(-7.6), py(22.3))], fill=silk_col, width=3)
    d.line([(px(-6.5), py(22.3)), (px(14.1), py(22.3))], fill=silk_col, width=3)
    d.line([(px(16.4), py(22.3)), (px(37.0), py(22.3))], fill=silk_col, width=3)
    d.line([(px(-24.2), py(-22.3)), (px(-3.6), py(-22.3))], fill=silk_col, width=3)
    d.line([(px(-1.4), py(-22.3)), (px(19.2), py(-22.3))], fill=silk_col, width=3)
    d.line([(px(21.4), py(-22.3)), (px(42.1), py(-22.3))], fill=silk_col, width=3)
    d.line([(px(44.1), py(22.8)), (px(44.1), py(-22.8))], fill=silk_col, width=3)

    f_pin = load_font(20, bold=True)
    f_grp = load_font(22, bold=True)
    f_led = load_font(18, bold=True)

    def draw_rot(text: str, cx: float, cy: float, angle: int, font) -> None:
        bbox = d.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad = 6
        tmp = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        td.text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=silk_col)
        rot = tmp.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
        img.alpha_composite(rot, (round(cx - rot.width / 2), round(cy - rot.height / 2)))

    # Rótulos borde superior (+Y)
    top10 = ["SCL", "SDA", "AREF", "GND", "13", "12", "~11", "~10", "~9", "~8"]
    for i, lbl in enumerate(top10):
        draw_rot(lbl, px(-31.96 + i * 2.54), py(20.1), 90, f_pin)

    top8 = ["~7", "~6", "~5", "~4", "~3", "~2", "TX 1", "RX 0"]
    for i, lbl in enumerate(top8):
        draw_rot(lbl, px(-5.04 + i * 2.54), py(20.0), 90, f_pin)

    comm = ["14", "15", "16", "17", "18", "19", "20", "21"]
    for i, lbl in enumerate(comm):
        draw_rot(lbl, px(17.82 + i * 2.54), py(20.2), 90, f_pin)

    d.text((px(-9.2), py(16.6)), "PWM (~)", font=f_grp, fill=silk_col, anchor="mm")
    d.text((px(5.0), py(16.6)), "DIGITAL", font=f_grp, fill=silk_col, anchor="mm")
    d.text((px(26.7), py(16.6)), "COMMUNICATION", font=f_grp, fill=silk_col, anchor="mm")

    # Rótulos borde inferior (-Y)
    pwr = ["IOREF", "RST", "3.3V", "5V", "GND", "GND", "VIN"]
    for i, lbl in enumerate(pwr):
        draw_rot(lbl, px(-20.26 + i * 2.54), py(-19.5), 90, f_pin)
    for i in range(8):
        draw_rot(f"A{i}", px(0.06 + i * 2.54), py(-20.0), 90, f_pin)
    for i in range(8):
        draw_rot(f"A{8+i}", px(22.92 + i * 2.54), py(-20.0), 90, f_pin)

    d.text((px(-12.6), py(-16.0)), "POWER", font=f_grp, fill=silk_col, anchor="mm")
    d.text((px(24.5), py(-15.0)), "ANALOG IN", font=f_grp, fill=silk_col, anchor="mm")

    # Rótulos de la doble fila 2x18 en +X (dejando margen al agujero M3 inferior)
    d.text((px(43.2), py(21.59)), "5V", font=f_led, fill=silk_col, anchor="rm")
    for row in range(16):
        y = 19.05 - row * 2.54
        d_even = 22 + row * 2
        d_odd = 23 + row * 2
        d.text((px(43.6), py(y)), f"{d_even} {d_odd}", font=f_led, fill=silk_col, anchor="rm")
    d.text((px(43.2), py(-20.9)), "GND", font=f_led, fill=silk_col, anchor="rm")

    # Rótulos LEDs y otros (sin ser tapados por componentes)
    d.text((px(-23.0), py(11.6)), "L", font=f_led, fill=silk_col, anchor="mm")
    d.text((px(-23.0), py(8.6)), "TX", font=f_led, fill=silk_col, anchor="mm")
    d.text((px(-23.0), py(5.6)), "RX", font=f_led, fill=silk_col, anchor="mm")
    d.text((px(-23.0), py(-2.0)), "ON", font=f_led, fill=silk_col, anchor="mm")
    d.text((px(-45.5), py(19.1)), "RESET", font=f_led, fill=silk_col, anchor="mm")
    d.text((px(20.5), py(2.0)), "ICSP", font=f_led, fill=silk_col, anchor="mm")

    out_img = img.resize((896, 470), Image.Resampling.LANCZOS)
    (OUT / "pcb_top.rgba").write_bytes(out_img.tobytes())
    print("pcb_top.rgba:", out_img.size, len(out_img.tobytes()), "bytes")


def build_chip_tex() -> None:
    S = 2
    W, H = 256 * S, 256 * S
    img = Image.new("RGBA", (W, H), (36, 40, 47, 255))
    d = ImageDraw.Draw(img)

    # Muesca/punto pin 1
    d.ellipse((40, 40, 88, 88), fill=(195, 200, 208, 255))

    f1 = load_font(56, bold=True)
    f2 = load_font(44, bold=True)
    f3 = load_font(34, bold=False)
    col = (205, 210, 216, 255)

    d.text((W / 2, H * 0.39), "ATMEGA", font=f1, fill=col, anchor="mm")
    d.text((W / 2, H * 0.56), "2560-16AU", font=f2, fill=col, anchor="mm")
    d.text((W / 2, H * 0.72), "16 MHz", font=f3, fill=(160, 166, 174, 255), anchor="mm")

    out_img = img.resize((256, 256), Image.Resampling.LANCZOS)
    (OUT / "chip.rgba").write_bytes(out_img.tobytes())
    print("chip.rgba:", out_img.size, len(out_img.tobytes()), "bytes")


if __name__ == "__main__":
    build_pcb_top()
    build_chip_tex()
