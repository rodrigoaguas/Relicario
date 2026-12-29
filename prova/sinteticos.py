"""Imagens sintéticas das provas. Nenhuma foto real é lida."""
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def cena(semente: int, tamanho: tuple[int, int], deslocamento: int = 0) -> Image.Image:
    """Degradê, formas e textura fina. A mesma semente com outro deslocamento é outra tentativa."""
    rng = np.random.default_rng(semente)
    l, a = tamanho
    cores = rng.integers(30, 226, (3, 4, 3), dtype=np.uint8)
    im = Image.fromarray(cores).resize(tamanho, Image.Resampling.BICUBIC)
    d = ImageDraw.Draw(im)
    for _ in range(14):
        x, y, r = rng.integers(0, l) + deslocamento, rng.integers(0, a), rng.integers(l // 40, l // 9)
        cor = tuple(int(c) for c in rng.integers(0, 256, 3))
        forma = d.ellipse if rng.random() < 0.5 else d.rectangle
        forma([x - r, y - r, x + r, y + r], fill=cor)
    ruido = rng.integers(-14, 15, (a, l, 1), dtype=np.int16)
    return Image.fromarray(np.clip(np.asarray(im, dtype=np.int16) + ruido, 0, 255).astype(np.uint8))


def fotos_12mp(pasta: Path, quantidade: int = 16) -> list[Path]:
    """Fotos JPEG de 12 MP, em tentativas de 4. A última de cada cena é vertical pelo EXIF."""
    pasta.mkdir(parents=True, exist_ok=True)
    fonte, caminhos = ImageFont.load_default(260), []
    for i in range(quantidade):
        p = pasta / f"SINTETICA_{i + 1:02d}.jpg"
        caminhos.append(p)
        if p.exists():
            continue
        vertical = i % 4 == 3
        im = cena(100 + i // 4, (3000, 4000) if vertical else (4000, 3000), 60 * (i % 4))
        d = ImageDraw.Draw(im)
        d.text((160, 120), f"Cena {i // 4 + 1}, foto {i % 4 + 1}", font=fonte, fill="white",
               stroke_width=12, stroke_fill="black")
        for k in range(40):  # linhas finas, para conferir a nitidez no zoom
            d.line([1500 + 8 * k, 1400, 1500 + 8 * k, 1700], fill="white", width=1 + k % 4)
        exif = im.getexif()
        if vertical:
            im = im.transpose(Image.Transpose.ROTATE_90)
            exif[0x0112] = 6
        exif.get_ifd(0x8769)[0x9003] = (datetime(2026, 7, 1, 10) + timedelta(minutes=20 * (i // 4), seconds=5 * i)
                                        ).strftime("%Y:%m:%d %H:%M:%S")
        im.save(p, quality=93, exif=exif)
    return caminhos
