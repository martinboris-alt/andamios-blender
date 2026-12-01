"""Genera el icono de la app (andamios_app/resources/andamios.png/.ico/.svg-less).

    python tools/make_icon.py

Dibujo sencillo: dos postes, travesaños, una cruz y una plataforma sobre un
fondo redondeado. Se dibuja a 1024 px y se reduce (antialias).
"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "andamios_app", "resources")

S = 1024
BG = (24, 58, 94, 255)        # azul oscuro
POLE = (245, 247, 250, 255)   # blanco
LEDGER = (246, 173, 36, 255)  # naranja (como los rodapiés)
BRACE = (120, 190, 240, 255)  # azul claro
DECK = (246, 173, 36, 255)


def draw(size=S):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    k = size / 1024
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=int(200 * k), fill=BG)
    w = int(54 * k)
    xl, xr = int(270 * k), int(754 * k)
    top, bot = int(170 * k), int(860 * k)
    levels = [int(y * k) for y in (420, 650)]
    # cruz (detrás)
    d.line([(xl, bot - int(10 * k)), (xr, levels[1])], fill=BRACE, width=int(40 * k))
    d.line([(xl, levels[1]), (xr, levels[0])], fill=BRACE, width=int(40 * k))
    # travesaños y plataformas
    for y in levels:
        d.rectangle([xl, y - int(22 * k), xr, y + int(22 * k)], fill=LEDGER)
    d.rectangle([xl, top + int(70 * k), xr, top + int(95 * k)], fill=LEDGER)  # barandilla
    # postes
    for x in (xl, xr):
        d.rounded_rectangle([x - w // 2, top, x + w // 2, bot], radius=w // 2, fill=POLE)
    # placas base
    for x in (xl, xr):
        d.rectangle([x - int(80 * k), bot, x + int(80 * k), bot + int(30 * k)], fill=POLE)
    return im


def main():
    os.makedirs(OUT, exist_ok=True)
    big = draw()
    png = big.resize((256, 256), Image.LANCZOS)
    png.save(os.path.join(OUT, "andamios.png"))
    big.resize((512, 512), Image.LANCZOS).save(os.path.join(OUT, "andamios_512.png"))
    big.save(os.path.join(OUT, "andamios.ico"),
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icono en", OUT)


if __name__ == "__main__":
    main()
