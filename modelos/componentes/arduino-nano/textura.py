"""Genera pcb_top.rgba (1024x410) y chip.rgba (256x256) para el Arduino Nano.
Sin marcas, sin logotipos ni nombres comerciales. Solo serigrafía funcional."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
PCB_W, PCB_H = 45.0, 18.0


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/DejaVuSans-Bold.ttf" if bold else "C:/Windows/Fonts/DejaVuSans.ttf",
    ]
    for c in candidates:
        p = Path(c)
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def build_pcb_top() -> None:
    # Dibujamos al doble de resolución (2048x820) y bajamos con Lanczos a 1024x410
    S = 2
    W, H = 1024 * S, 410 * S
    base_col = (10, 88, 102, 255)      # #0a5866
    trace_col = (22, 116, 133, 255)    # #167485
    silk_col = (232, 235, 238, 255)    # blanco roto
    copper_pad = (205, 198, 175, 255)

    img = Image.new("RGBA", (W, H), base_col)
    d = ImageDraw.Draw(img)

    def px(xmm: float) -> float:
        return (xmm + PCB_W / 2.0) / PCB_W * W

    def py(ymm: float) -> float:
        return (PCB_H / 2.0 - ymm) / PCB_H * H

    # Pistas decorativas bajo máscara
    traces = [
        [(-10.16, 6.2), (-10.16, 4.6), (-3.5, 4.6), (-1.5, 2.5)],
        [(-15.24, 6.2), (-15.24, 4.0), (-8.0, 4.0)],
        [(-7.62, 6.2), (-5.5, 4.2), (-1.0, 4.2), (1.0, 2.4)],
        [(-5.08, 6.2), (-3.5, 4.6), (1.8, 4.6)],
        [(-2.54, 6.2), (-1.0, 4.4), (2.2, 4.4), (2.2, 2.2)],
        [(0.0, 6.2), (0.0, 4.8), (3.0, 4.8), (3.0, 2.0)],
        [(2.54, 6.2), (2.54, 3.8), (4.2, 2.5)],
        [(5.08, 6.2), (5.08, 3.5), (5.08, 2.2)],
        [(7.62, 6.2), (7.62, 3.8), (6.0, 2.2)],
        [(10.16, 6.2), (10.16, 4.2), (6.8, 1.5)],
        [(12.70, 6.2), (12.70, 4.8), (7.5, 4.8)],
        [(17.78, 6.2), (17.78, 4.2), (12.0, 4.2)],
        [(-17.78, -6.2), (-17.78, -4.5), (-11.0, -4.5)],
        [(-15.24, -6.2), (-15.24, -3.8), (-10.0, -3.8)],
        [(-7.62, -6.2), (-7.62, -4.2), (-1.5, -4.2), (0.0, -2.5)],
        [(-5.08, -6.2), (-5.08, -4.5), (1.0, -4.5), (2.0, -2.6)],
        [(-2.54, -6.2), (-2.54, -3.8), (3.0, -3.8)],
        [(0.0, -6.2), (0.0, -4.0), (4.0, -4.0)],
        [(2.54, -6.2), (2.54, -3.5), (4.8, -2.0)],
        [(5.08, -6.2), (5.08, -3.2), (5.2, -1.8)],
        [(7.62, -6.2), (7.62, -3.8), (6.2, -2.2)],
        [(10.16, -6.2), (10.16, -4.2), (7.5, -1.6)],
        [(12.70, -6.2), (12.70, -4.5), (8.2, -4.5)],
        [(15.24, -6.2), (15.24, -4.0), (10.0, -4.0)],
        [(17.78, -6.2), (17.78, -3.6), (11.5, -3.6)],
    ]
    for path in traces:
        pts = [(px(x), py(y)) for x, y in path]
        d.line(pts, fill=trace_col, width=max(2, round(0.18 * W / PCB_W)), joint="curve")

    # Marco sutil junto a filas de pines
    d.line([(px(-19.0), py(6.35)), (px(19.0), py(6.35))], fill=silk_col, width=2)
    d.line([(px(-19.0), py(-6.35)), (px(19.0), py(-6.35))], fill=silk_col, width=2)

    # Anillos de referencia de las 2 filas de pads (se ven alrededor del menisco)
    for i in range(15):
        x = (i - 7) * 2.54
        for y in (7.62, -7.62):
            rx = 0.90 * W / PCB_W
            ry = 0.90 * H / PCB_H
            d.ellipse((px(x) - rx, py(y) - ry, px(x) + rx, py(y) + ry), outline=copper_pad, width=3)

    # Rótulos de pines (girados 90° o en horizontal según espacio: en la Nano real van
    # en horizontal pegados al interior de cada pin o rotados 90° para leerse bien)
    font_pin = load_font(30, bold=True)
    font_sm = load_font(24, bold=True)
    font_led = load_font(22, bold=True)

    top_labels = [
        "D12", "D11", "D10", "D9", "D8", "D7", "D6", "D5",
        "D4", "D3", "D2", "GND", "RST", "RX0", "TX1",
    ]
    bot_labels = [
        "D13", "3V3", "REF", "A0", "A1", "A2", "A3", "A4",
        "A5", "A6", "A7", "5V", "RST", "GND", "VIN",
    ]

    def draw_rotated_text(text: str, cx: float, cy: float, angle: int, font) -> None:
        bbox = d.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad = 6
        tmp = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        td.text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=silk_col)
        rot = tmp.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)
        img.alpha_composite(rot, (round(cx - rot.width / 2), round(cy - rot.height / 2)))

    # Colocamos rótulos verticales (rotados 90°) junto a cada pin, dentro de la placa
    for i, lbl in enumerate(top_labels):
        x = (i - 7) * 2.54
        draw_rotated_text(lbl, px(x), py(5.32), 90, font_pin)

    for i, lbl in enumerate(bot_labels):
        x = (i - 7) * 2.54
        draw_rotated_text(lbl, px(x), py(-5.32), 90, font_pin)

    # Rótulos de los 4 LEDs cerca del extremo derecho/izquierdo del pulsador RESET
    d.text((px(-12.7), py(1.35)), "TX", font=font_led, fill=silk_col, anchor="mm")
    d.text((px(-12.7), py(-0.25)), "RX", font=font_led, fill=silk_col, anchor="mm")
    d.text((px(-12.7), py(-1.85)), "PWR", font=font_led, fill=silk_col, anchor="mm")
    d.text((px(-9.0), py(1.35)), "L", font=font_led, fill=silk_col, anchor="mm")

    # Rótulo ICSP (junto a cabecera 2x3 en +X)
    draw_rotated_text("ICSP", px(15.8), py(0.0), 90, font_sm)

    # Pequeño punto pin 1 de ICSP y ATmega328P
    d.ellipse((px(17.1) - 5, py(-2.7) - 5, px(17.1) + 5, py(-2.7) + 5), fill=silk_col)
    # Rótulo RESET bajo el pulsador
    d.text((px(10.7), py(-2.75)), "RST", font=font_led, fill=silk_col, anchor="mm")

    out_img = img.resize((1024, 410), Image.Resampling.LANCZOS)
    (OUT / "pcb_top.rgba").write_bytes(out_img.tobytes())
    print("pcb_top.rgba:", out_img.size, len(out_img.tobytes()), "bytes")


def build_chip_tex() -> None:
    S = 2
    W, H = 256 * S, 256 * S
    img = Image.new("RGBA", (W, H), (36, 40, 47, 255))
    d = ImageDraw.Draw(img)

    # Punto indicador de pin 1 (esquina superior izquierda)
    d.ellipse((46, 46, 98, 98), fill=(195, 200, 208, 255))

    f1 = load_font(56, bold=True)
    f2 = load_font(42, bold=True)
    f3 = load_font(34, bold=False)
    col = (205, 210, 216, 255)

    d.text((W / 2, H * 0.40), "ATMEGA", font=f1, fill=col, anchor="mm")
    d.text((W / 2, H * 0.56), "328P-AU", font=f2, fill=col, anchor="mm")
    d.text((W / 2, H * 0.72), "16 MHz", font=f3, fill=(160, 166, 174, 255), anchor="mm")

    out_img = img.resize((256, 256), Image.Resampling.LANCZOS)
    (OUT / "chip.rgba").write_bytes(out_img.tobytes())
    print("chip.rgba:", out_img.size, len(out_img.tobytes()), "bytes")


if __name__ == "__main__":
    build_pcb_top()
    build_chip_tex()
