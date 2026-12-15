"""Gera assets/icon.ico (quadrado arredondado terracota com seta de download)."""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "assets" / "icon.ico"
S = 1024


def draw() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((40, 40, S - 40, S - 40), radius=230, fill=(217, 119, 87, 255))
    w = 78
    white = (255, 255, 255, 255)
    # haste e ponta da seta
    d.line((S / 2, 230, S / 2, 600), fill=white, width=w)
    d.line((S / 2 - 175, 440, S / 2 + 4, 620), fill=white, width=w)
    d.line((S / 2 + 175, 440, S / 2 - 4, 620), fill=white, width=w)
    for x, y in ((S / 2, 230), (S / 2 - 175, 440), (S / 2 + 175, 440), (S / 2, 612)):
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=white)
    # bandeja
    d.line((260, 700, 260, 760), fill=white, width=w)
    d.line((S - 260, 700, S - 260, 760), fill=white, width=w)
    d.line((260, 790, S - 260, 790), fill=white, width=w)
    for x, y in ((260, 700), (S - 260, 700), (260, 790), (S - 260, 790)):
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=white)
    return img


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    draw().save(OUT, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ícone salvo em", OUT)
