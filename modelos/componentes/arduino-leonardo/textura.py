"""Genera pcb_top.rgba (896x696) y chip.rgba (256x256) para Arduino Leonardo.
Sin marcas, sin logotipos ni nombres comerciales. Solo serigrafía funcional."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
PCB_W, PCB_H = 68.6, 53.3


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
    W, H = 896 * S, 696 * S
    base_col = (10, 88, 102, 255)      # #0a5866
    trace_col = (22, 116, 133, 255)    # #167485
    silk_col = (232, 235, 238, 255)

    img = Image.new("RGBA", (W, H), base_col)
    d = ImageDraw.Draw(img)

    def px(xmm: float) -> float:
        return (xmm + PCB_W / 2.0) / PCB_W * W

    def py(ymm: float) -> float:
        return (PCB_H / 2.0 - ymm) / PCB_H * H

    # Pistas decorativas hacia ATMEGA32U4 (7.5, -1.5)
    top_xs = [-15.5, -13.0, -10.4, -7.9, -5.3, -2.8, -0.3, 2.3, 4.8, 7.4, 11.4, 14.0, 16.5, 19.0, 21.6, 24.1, 26.7, 29.2]
    for x in top_xs:
        d.line([(px(x), py(22.2)), (px(x), py(13.5)), (px(7.5 + (x - 7.5) * 0.35), py(5.5))], fill=trace_col, width=4)
    bot_xs = [-3.8, -1.3, 1.3, 3.8, 6.3, 8.9, 11.4, 16.5, 19.0, 21.6, 24.1, 26.7, 29.2]
    for x in bot_xs:
        d.line([(px(x), py(-22.2)), (px(x), py(-13.5)), (px(7.5 + (x - 7.5) * 0.35), py(-8.0))], fill=trace_col, width=4)

    # Líneas blancas de agrupación
    d.line([(px(-16.9), py(22.2)), (px(8.8), py(22.2))], fill=silk_col, width=3)
    d.line([(px(10.0), py(22.2)), (px(30.6), py(22.2))], fill=silk_col, width=3)
    d.line([(px(-7.8), py(-22.2)), (px(12.8), py(-22.2))], fill=silk_col, width=3)
    d.line([(px(15.1), py(-22.2)), (px(30.6), py(-22.2))], fill=silk_col, width=3)

    f_pin = load_font(26, bold=True)
    f_grp = load_font(28, bold=True)
    f_led = load_font(24, bold=True)

    def draw_rot(text: str, cx: float, cy: float, angle: int, font) -> None:
        bbox = d.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad = 6
        tmp = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        td.text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=silk_col)
        rot = tmp.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
        img.alpha_composite(rot, (round(cx - rot.width / 2), round(cy - rot.height / 2)))

    top_labels = [
        ("SCL", -15.5), ("SDA", -13.0), ("AREF", -10.4), ("GND", -7.9),
        ("~13", -5.3), ("12", -2.8), ("~11", -0.3), ("~10", 2.3), ("~9", 4.8), ("8", 7.4),
        ("7", 11.4), ("~6", 14.0), ("~5", 16.5), ("4", 19.0), ("~3", 21.6), ("2", 24.1),
        ("TX 1", 26.7), ("RX 0", 29.2),
    ]
    for lbl, x in top_labels:
        draw_rot(lbl, px(x), py(19.6), 90, f_pin)

    bot_labels = [
        ("IOREF", -3.8), ("RST", -1.3), ("3.3V", 1.3), ("5V", 3.8),
        ("GND", 6.3), ("GND", 8.9), ("VIN", 11.4),
        ("A0", 16.5), ("A1", 19.0), ("A2", 21.6), ("A3", 24.1), ("A4", 26.7), ("A5", 29.2),
    ]
    for lbl, x in bot_labels:
        draw_rot(lbl, px(x), py(-19.4), 90, f_pin)

    d.text((px(8.0), py(15.6)), "DIGITAL (PWM ~)", font=f_grp, fill=silk_col, anchor="mm")
    d.text((px(3.8), py(-15.4)), "POWER", font=f_grp, fill=silk_col, anchor="mm")
    d.text((px(22.8), py(-15.4)), "ANALOG IN", font=f_grp, fill=silk_col, anchor="mm")

    d.text((px(-28.4), py(2.35)), "L", font=f_led, fill=silk_col, anchor="mm")
    d.text((px(-28.4), py(-1.65)), "TX", font=f_led, fill=silk_col, anchor="mm")
    d.text((px(-28.4), py(-5.65)), "RX", font=f_led, fill=silk_col, anchor="mm")
    d.text((px(-28.4), py(-9.65)), "ON", font=f_led, fill=silk_col, anchor="mm")
    d.text((px(-24.8), py(21.8)), "RESET", font=f_led, fill=silk_col, anchor="mm")
    d.text((px(25.0), py(1.35)), "ICSP", font=f_led, fill=silk_col, anchor="mm")

    out_img = img.resize((896, 696), Image.Resampling.LANCZOS)
    (OUT / "pcb_top.rgba").write_bytes(out_img.tobytes())
    print("pcb_top.rgba:", out_img.size, len(out_img.tobytes()), "bytes")


def build_chip_tex() -> None:
    S = 2
    W, H = 256 * S, 256 * S
    img = Image.new("RGBA", (W, H), (36, 40, 47, 255))
    d = ImageDraw.Draw(img)
    d.ellipse((42, 42, 92, 92), fill=(195, 200, 208, 255))

    f1 = load_font(56, bold=True)
    f2 = load_font(48, bold=True)
    f3 = load_font(34, bold=False)
    col = (205, 210, 216, 255)

    d.text((W / 2, H * 0.40), "ATMEGA", font=f1, fill=col, anchor="mm")
    d.text((W / 2, H * 0.56), "32U4-AU", font=f2, fill=col, anchor="mm")
    d.text((W / 2, H * 0.72), "16 MHz", font=f3, fill=(160, 166, 174, 255), anchor="mm")

    out_img = img.resize((256, 256), Image.Resampling.LANCZOS)
    (OUT / "chip.rgba").write_bytes(out_img.tobytes())
    print("chip.rgba:", out_img.size, len(out_img.tobytes()), "bytes")


if __name__ == "__main__":
    build_pcb_top()
    build_chip_tex()
