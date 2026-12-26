"""Rótulo morado de la tapa (sin marcas): escribe etiqueta.rgba, 512 x 384."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, S = 512, 384, 2
img = Image.new("RGBA", (W * S, H * S), (92, 38, 128, 255))
d = ImageDraw.Draw(img)


def font(size):
    for name in ("C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size * S)
        except OSError:
            pass
    return ImageFont.load_default(size * S)


def text(y, value, size, fill=(245, 242, 250, 255)):
    d.text((W * S / 2, y * S), value, font=font(size), fill=fill, anchor="mm")


d.rectangle([14 * S, 14 * S, (W - 14) * S, (H - 14) * S], outline=(235, 228, 245, 255), width=6 * S)
text(75, "METAL GEAR", 58)
d.rectangle([30 * S, 128 * S, (W - 30) * S, 248 * S], fill=(20, 18, 24, 255))
text(190, "SERVO 25T", 74)
text(292, "11 kg·cm  6 V", 44)
text(342, "4.8 – 6.6 V", 38)
img.resize((W, H), Image.LANCZOS).save(Path(__file__).with_suffix(".png"))
Path(__file__).with_name("etiqueta.rgba").write_bytes(img.resize((W, H), Image.LANCZOS).tobytes())
Path(__file__).with_suffix(".png").unlink()
