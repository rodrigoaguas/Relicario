"""Gera uma leva sintética: nenhuma foto real. Sempre as mesmas imagens, datas e nomes.
Uso: python -m testes.leva_sintetica PASTA"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

INICIO = datetime(2026, 7, 1, 9, 0, 0)
TAMANHO = (1600, 1200)


def fundo(semente: int, tamanho=TAMANHO, desloca=0, escala=1.0) -> Image.Image:
    """Degradê com muitas formas. O mesmo fundo pode ser visto deslocado ou de mais perto."""
    rng = np.random.default_rng(semente)
    l, a = 2400, 2400
    im = Image.fromarray(rng.integers(40, 216, (4, 4, 3), dtype=np.uint8)).resize((l, a), Image.Resampling.BICUBIC)
    d = ImageDraw.Draw(im)
    for _ in range(170):
        x, y, r = rng.integers(0, l), rng.integers(0, a), rng.integers(12, 110)
        cor = tuple(int(c) for c in rng.integers(0, 256, 3))
        (d.ellipse if rng.random() < 0.5 else d.rectangle)([x - r, y - r, x + r, y + r], fill=cor)
    w, h = tamanho[0] / escala, tamanho[1] / escala
    x0, y0 = (l - w) / 2 + desloca, (a - h) / 2
    return im.resize(tamanho, Image.Resampling.BICUBIC, box=(x0, y0, x0 + w, y0 + h))


def rosto(im: Image.Image, cx: int, cy: int, lado: int, pele, cabelo, roupa, vira=0.0):
    """Rosto e tronco desenhados, com sombra suave: o bastante para os detectores."""
    s, n = 4, lado / 100
    tela = Image.new("RGBA", (int(300 * n) * s // 2, int(440 * n) * s // 2), (0, 0, 0, 0))
    d, k = ImageDraw.Draw(tela), n * s / 2
    X, Y = 150, 110

    def elipse(x, y, rx, ry, cor):
        d.ellipse([(x - rx) * k, (y - ry) * k, (x + rx) * k, (y + ry) * k], fill=cor)

    def tom(c, f):
        return tuple(int(min(255, max(0, v * f))) for v in c)

    d.rounded_rectangle([60 * k, 185 * k, 240 * k, 460 * k], 50 * k, fill=roupa)
    d.rectangle([(X - 20) * k, 150 * k, (X + 20) * k, 200 * k], fill=tom(pele, 0.8))
    elipse(X, Y - 14, 58, 70, cabelo)
    elipse(X, Y, 48, 64, pele)
    v = 14 * vira
    for lx in (-1, 1):
        ox = X + lx * 19 + v
        elipse(ox, Y - 8, 11, 8, tom(pele, 0.82))
        elipse(ox, Y - 8, 9, 5, (245, 245, 245))
        elipse(ox, Y - 8, 4.6, 4.8, (60, 40, 25))
        elipse(ox, Y - 8, 2.2, 2.2, (10, 10, 10))
        d.line([(ox - 11) * k, (Y - 21) * k, (ox + 11) * k, (Y - 22) * k], fill=tom(cabelo, 0.8), width=int(4 * k))
    d.polygon([((X + v - 3) * k, (Y - 4) * k), ((X + v + 3) * k, (Y - 4) * k), ((X + v + 9) * k, (Y + 17) * k),
               ((X + v - 9) * k, (Y + 17) * k)], fill=tom(pele, 0.9))
    elipse(X + v - 5, Y + 17, 2.6, 1.8, tom(pele, 0.5))
    elipse(X + v + 5, Y + 17, 2.6, 1.8, tom(pele, 0.5))
    elipse(X + v, Y + 35, 17, 6, (175, 70, 75))
    d.line([(X + v - 16) * k, (Y + 35) * k, (X + v + 16) * k, (Y + 35) * k], fill=(110, 35, 40), width=int(1.6 * k))
    tela = tela.filter(ImageFilter.GaussianBlur(1.1 * k)).resize((int(300 * n), int(440 * n)), Image.Resampling.LANCZOS)
    im.paste(tela, (int(cx - 150 * n), int(cy - 110 * n)), tela)


ANA = dict(pele=(232, 190, 160), cabelo=(60, 35, 20), roupa=(200, 40, 50))
BETO = dict(pele=(150, 105, 75), cabelo=(20, 18, 18), roupa=(40, 90, 190))


def gerar(pasta: Path):
    (pasta / "Praia à tarde").mkdir(parents=True)

    def salvar(nome, im, quando=None, aparelho="Celular A", gps=(-22.90, -43.17), subseg=None, zoom=None,
               orientacao=None, **opcoes):
        exif = im.getexif()
        if aparelho:
            exif[0x010F], exif[0x0110] = "Sintetica", aparelho
        if orientacao == 6:
            im = im.transpose(Image.Transpose.ROTATE_90)
            exif[0x0112] = 6
        x = exif.get_ifd(0x8769)
        if quando:
            x[0x9003] = quando.strftime("%Y:%m:%d %H:%M:%S")
        if subseg:
            x[0x9291] = subseg
        x[0xA405] = 26
        if zoom:
            x[0xA404] = zoom
        if gps:
            g = exif.get_ifd(0x8825)
            for ref, val, (neg, pos), v in ((1, 2, "SN", gps[0]), (3, 4, "WE", gps[1])):
                g[ref], v = neg if v < 0 else pos, abs(v)
                g[val] = (float(int(v)), float(int(v * 60 % 60)), round(v * 3600 % 60, 2))
        im.save(pasta / nome, exif=exif, **({"quality": 92} | opcoes if nome.endswith("jpg") else {}))

    def aos(minutos, segundos=0):
        return INICIO + timedelta(minutes=minutos, seconds=segundos)

    # Paisagens: tentativas seguidas, com pequenos deslocamentos
    for i in range(4):
        salvar(f"IMG_{101 + i}.jpg", fundo(1, desloca=12 * i), aos(0, 4 * i))
    # Mesmo lugar, segundos depois: outra direção
    for i in range(3):
        salvar(f"IMG_{111 + i}.jpg", fundo(2, desloca=10 * i), aos(1, 5 * i))
    # Aproximação com zoom, depois volta à composição aberta
    for i, (e, z) in enumerate(((1.0, None), (1.0, None), (2.2, 2.2), (2.2, 2.2), (1.0, None))):
        salvar(f"IMG_{121 + i}.jpg", fundo(3, desloca=8 * i, escala=e), aos(20, 9 * i), zoom=z)
    # Retrato de uma pessoa; na terceira, a cabeça vira
    for i in range(5):
        im = fundo(4, desloca=5 * i)
        rosto(im, 800 + 6 * i, 520, 260, vira=1.6 if i == 2 else 0.0, **ANA)
        salvar(f"IMG_{131 + i}.jpg", im, aos(45, 3 * i))
    # Mesmo fundo, outra pessoa; depois as duas
    for i in range(3):
        im = fundo(4, desloca=5 * i)
        rosto(im, 800 + 6 * i, 520, 260, **BETO)
        salvar(f"IMG_{141 + i}.jpg", im, aos(45, 30 + 3 * i))
    for i in range(3):
        im = fundo(4, desloca=5 * i)
        rosto(im, 540, 520, 230, **ANA)
        rosto(im, 1060, 520, 230, **BETO)
        salvar(f"IMG_{151 + i}.jpg", im, aos(46, 10 + 3 * i))
    # Outro celular na mesma cena, e com foto vertical pelo EXIF
    for i in range(2):
        im = fundo(4, desloca=20 + 5 * i)
        rosto(im, 560, 520, 230, **ANA)
        rosto(im, 1080, 520, 230, **BETO)
        salvar(f"Praia à tarde/B_{1 + i}.jpg", im, aos(46, 12 + 4 * i), aparelho="Celular B")
    for i in range(3):
        salvar(f"Praia à tarde/B_{11 + i}.jpg", fundo(5, (1200, 1600), 9 * i), aos(60, 3 * i), aparelho="Celular B",
               orientacao=6)
    salvar("Praia à tarde/B_14.jpg", fundo(5, desloca=20), aos(60, 14), aparelho="Celular B")
    # Rajada no mesmo segundo, só com a fração para dar a ordem
    for i in range(3):
        salvar(f"IMG_{161 + i}.jpg", fundo(6, desloca=6 * i), aos(80), subseg=f"{2 + 3 * i}00")
    # Cenas iguais em lugares distantes, e uma sem GPS no meio
    salvar("IMG_171.jpg", fundo(7), aos(100))
    salvar("IMG_172.jpg", fundo(7, desloca=5), aos(100, 5), gps=None)
    salvar("IMG_173.jpg", fundo(7, desloca=10), aos(100, 10), gps=(-23.55, -46.63))
    # Avulsas, com pausas longas
    for i in range(6):
        salvar(f"IMG_{181 + i}.jpg", fundo(20 + i, (2000, 1500)), aos(130 + 25 * i))
    # Borrada, escura e reduzida, no mesmo grupo
    base = fundo(8)
    salvar("IMG_191.jpg", base, aos(300))
    salvar("IMG_192.jpg", base.filter(ImageFilter.GaussianBlur(4)), aos(300, 3))
    salvar("IMG_193.jpg", base.point(lambda v: v // 6), aos(300, 6))
    salvar("IMG_194.jpg", base.resize((800, 600), Image.Resampling.LANCZOS), aos(300, 9))
    # Sem hora confiável: uma cópia, uma sem par e uma captura de tela
    salvar("IMG-20260701-WA0001.jpg", fundo(1).resize((1024, 768), Image.Resampling.LANCZOS), aparelho=None, gps=None)
    salvar("copia_sem_data.jpg", fundo(30), aparelho=None, gps=None)
    salvar("Screenshot_1.png", fundo(31, (720, 1600)), aparelho=None, gps=None)
    # O que não é analisado
    inteira = (pasta / "IMG_101.jpg").read_bytes()
    (pasta / "cortada.jpg").write_bytes(inteira[:len(inteira) // 3])
    (pasta / "vazia.jpg").write_bytes(b"")
    (pasta / "foto.heic").write_bytes(b"\x00\x00\x00\x18ftypheic" + bytes(200))
    (pasta / "video.mp4").write_bytes(b"\x00\x00\x00\x18ftypisom" + bytes(200))
    (pasta / "leia-me.txt").write_text("não é foto", encoding="utf-8")


if __name__ == "__main__":
    gerar(Path(sys.argv[1]))
