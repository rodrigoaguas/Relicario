"""Refaz as capturas de tela do README com imagens desenhadas aqui. Nenhuma foto é usada, e nada vai para a Lixeira.

Abre o programa de verdade, com os dados em uma pasta temporária. Precisa do Windows e da instalação pronta.
Uso: python -m prova.capturas
"""
import math
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

DESTINO = Path(__file__).resolve().parent.parent / "docs" / "imagens"
L, A = 1600, 1200
INICIO = datetime(2026, 1, 17, 16, 40)


# ---- desenhos ----

def ceu(*cores) -> Image.Image:
    """Degradê vertical entre as cores."""
    y = np.linspace(0, len(cores) - 1, A)
    canais = [np.interp(y, range(len(cores)), [c[k] for c in cores]) for k in range(3)]
    return Image.fromarray(np.repeat(np.stack(canais, axis=1)[:, None], L, axis=1).astype(np.uint8))


def brilho(im: Image.Image, x, y, raio, cor, forca=0.6) -> Image.Image:
    yy, xx = np.mgrid[0:A, 0:L]
    m = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * raio ** 2))[:, :, None] * forca
    return Image.fromarray((np.asarray(im) * (1 - m) + np.array(cor) * m).astype(np.uint8))


def serra(d, base, altura, cor, semente, dx=0):
    r = np.random.default_rng(semente)
    fases, x = r.uniform(0, 6.28, 5), np.arange(-20, L + 40, 10)
    y = sum(np.sin((x + dx) * f / 1000 + p) / k for k, (f, p) in enumerate(zip((2.1, 4.7, 9.5, 19, 37), fases), 1))
    d.polygon([(-20, A), *zip(x.tolist(), (base - altura * (y + 1.2) / 2.4).tolist()), (L + 40, A)], fill=cor)


def palmeira(d, x, y, altura, cor, lado=1):
    topo = (x + lado * altura * 0.18, y - altura)
    for k in range(240):
        t = k / 239
        cx, r = x + (topo[0] - x) * t ** 1.8, altura * (0.028 - 0.012 * t)
        d.ellipse([cx - r, y - altura * t - r, cx + r, y - altura * t + r], fill=cor)
    for ang in (-170, -145, -110, -70, -35, -10, 15):
        pontos = []
        for k in range(13):
            t = k / 12
            px = topo[0] + math.cos(math.radians(ang)) * altura * 0.42 * t
            py = topo[1] + math.sin(math.radians(ang)) * altura * 0.42 * t + altura * 0.30 * t * t
            pontos.append((px, py, altura * 0.035 * math.sin(math.pi * min(1, t + 0.12))))
        d.polygon([(px, py - g) for px, py, g in pontos] + [(px, py + g) for px, py, g in reversed(pontos)], fill=cor)


def por_do_sol(dx=0):
    im = brilho(ceu((46, 42, 98), (176, 76, 118), (250, 146, 92), (255, 206, 128), (255, 206, 128), (255, 206, 128)), 900 + dx, 640, 260, (255, 236, 170))
    d = ImageDraw.Draw(im)
    d.ellipse([815 + dx, 555, 985 + dx, 725], fill=(255, 244, 200))
    im.paste(ceu((120, 60, 110), (216, 110, 100), (60, 40, 92)).resize((L, 420)), (0, 690))
    d, r = ImageDraw.Draw(im), np.random.default_rng(3)
    for _ in range(150):
        y = r.integers(700, 1040)
        x, w = 900 + dx + r.normal(0, 30 + (y - 690) * 0.55), r.integers(20, 110)
        d.rounded_rectangle([x - w, y, x + w, y + 5], 3, fill=(255, 214, 150))
    d.ellipse([-500, 1000, L + 500, 1700], fill=(44, 28, 58))
    palmeira(d, 240 + dx, 1120, 760, (30, 18, 44))
    palmeira(d, 90 + dx, 1160, 560, (30, 18, 44), -0.6)
    return im


def lago(dx=0):
    im = ceu((98, 168, 224), (170, 212, 238), (232, 240, 238), (232, 240, 238))
    d = ImageDraw.Draw(im)
    for x, y, e in ((300, 170, 1.0), (1180, 250, 0.8), (760, 110, 0.6)):
        for ox, oy, r in ((-90, 10, 46), (-30, -18, 64), (45, -6, 54), (105, 14, 38)):
            d.ellipse([x + dx / 2 + (ox - r) * e, y + (oy - r) * e, x + dx / 2 + (ox + r) * e, y + (oy + r) * e], fill=(250, 252, 252))
    serra(d, 700, 400, (138, 164, 190), 5, dx)
    serra(d, 730, 260, (92, 128, 142), 8, dx * 1.3)
    serra(d, 750, 120, (52, 98, 88), 11, dx * 1.6)
    reflexo = im.crop((0, 300, L, 750)).transpose(Image.Transpose.FLIP_TOP_BOTTOM).filter(ImageFilter.GaussianBlur(5))
    im.paste(Image.blend(reflexo, Image.new("RGB", reflexo.size, (70, 130, 160)), 0.35), (0, 750))
    d = ImageDraw.Draw(im)
    for k in range(9):
        x, h = 60 + k * 190 + dx * 2 + (k * 53) % 70, 250 + (k * 97) % 130
        for n in range(4):
            w, y = h * (0.12 + 0.07 * n), 1220 - h + n * h * 0.2
            d.polygon([(x, y - h * 0.12), (x - w, y + h * 0.26), (x + w, y + h * 0.26)], fill=(26, 66, 58))
    return im


def pessoa(d, x, y, t, pele, cabelo, roupa, longo=False, sorriso=1.0, olhos=True):
    """x, y: centro do rosto; t: raio."""
    d.rounded_rectangle([x - 1.75 * t, y + 1.35 * t, x + 1.75 * t, y + 7 * t], int(0.9 * t), fill=roupa)
    if longo:
        d.rounded_rectangle([x - 1.22 * t, y - 0.9 * t, x + 1.22 * t, y + 1.9 * t], int(t), fill=cabelo)
    d.rounded_rectangle([x - 0.36 * t, y + 0.7 * t, x + 0.36 * t, y + 1.7 * t], int(0.3 * t), fill=tuple(int(c * 0.86) for c in pele))
    d.ellipse([x - 1.12 * t, y - 1.28 * t, x + 1.12 * t, y + 0.7 * t], fill=cabelo)
    d.ellipse([x - 0.95 * t, y - t, x + 0.95 * t, y + 1.12 * t], fill=pele)
    d.pieslice([x - 1.05 * t, y - 1.25 * t, x + 1.05 * t, y + 0.35 * t], 185, 355, fill=cabelo)
    for lado in (-1, 1):
        ox = x + lado * 0.38 * t
        if olhos:
            d.ellipse([ox - 0.1 * t, y - 0.06 * t, ox + 0.1 * t, y + 0.18 * t], fill=(40, 30, 30))
        else:
            d.arc([ox - 0.15 * t, y - 0.06 * t, ox + 0.15 * t, y + 0.16 * t], 10, 170, fill=(40, 30, 30), width=max(2, int(0.06 * t)))
        d.ellipse([x + lado * 0.6 * t - 0.16 * t, y + 0.28 * t, x + lado * 0.6 * t + 0.16 * t, y + 0.5 * t], fill=tuple(int(a * 0.8 + b * 0.2) for a, b in zip(pele, (240, 90, 90))))
    d.chord([x - 0.42 * t, y + (0.58 - 0.38 * sorriso) * t, x + 0.42 * t, y + (0.58 + 0.24 * sorriso) * t], 8, 172, fill=(150, 44, 54))


def amigos(dx=0, sorriso=1.0, olhos=True, quantos=3):
    im = ceu((88, 178, 230), (176, 222, 242), (226, 242, 244), (226, 242, 244))
    d = ImageDraw.Draw(im)
    serra(d, 640, 190, (108, 158, 150), 21, dx)
    im.paste(ceu((34, 132, 168), (96, 192, 200)).resize((L, 260)), (0, 630))
    d = ImageDraw.Draw(im)
    for k in range(26):
        x, y = (k * 211 + dx) % L, 650 + (k * 37) % 210
        d.rounded_rectangle([x, y, x + 90, y + 5], 2, fill=(196, 232, 236))
    d.ellipse([-600, 850, L + 600, 1900], fill=(240, 214, 164))
    d.polygon([(1180 + dx, 520), (1560 + dx, 520), (1370 + dx, 330)], fill=(232, 88, 80))
    d.polygon([(1307 + dx, 520), (1433 + dx, 520), (1370 + dx, 330)], fill=(252, 240, 226))
    d.rectangle([1364 + dx, 515, 1376 + dx, 1010], fill=(250, 246, 238))
    pessoa(d, 480 + dx, 600, 118, (236, 188, 150), (92, 52, 30), (236, 120, 92), True, sorriso)
    pessoa(d, 800 + dx, 545, 124, (142, 94, 64), (30, 24, 26), (54, 110, 170), False, sorriso, olhos)
    if quantos > 2:
        pessoa(d, 1120 + dx, 615, 114, (250, 212, 178), (196, 134, 62), (92, 160, 116), True, sorriso)
    return im


def cidade():
    im = brilho(ceu((14, 18, 48), (36, 40, 92), (120, 84, 130)), 1240, 230, 130, (240, 236, 214), 0.35)
    d, r = ImageDraw.Draw(im), np.random.default_rng(2)
    d.ellipse([1180, 170, 1300, 290], fill=(246, 242, 222))
    for tom, base in (((44, 46, 88), 620), ((22, 24, 52), 760)):
        x = -20
        while x < L:
            w, topo = int(r.integers(90, 190)), base - int(r.integers(0, 330))
            d.rectangle([x, topo, x + w, A], fill=tom)
            for jx in range(x + 14, x + w - 18, 30):
                for jy in range(topo + 20, A, 44):
                    if r.random() < 0.42:
                        d.rectangle([jx, jy, jx + 13, jy + 20], fill=(252, 212, 128))
            x += w + int(r.integers(0, 16))
    return im


def baloes():
    im = brilho(ceu((120, 190, 232), (204, 228, 236), (252, 226, 190)), 300, 900, 320, (255, 240, 200))
    d = ImageDraw.Draw(im)
    serra(d, 1130, 220, (150, 176, 140), 31)
    serra(d, 1200, 160, (96, 138, 98), 33)
    for x, y, t, c in ((520, 420, 190, (228, 84, 78)), (1120, 300, 130, (246, 184, 70)), (1330, 640, 90, (84, 140, 196))):
        d.polygon([(x - 0.72 * t, y + 0.7 * t), (x + 0.72 * t, y + 0.7 * t), (x + 0.2 * t, y + 1.45 * t), (x - 0.2 * t, y + 1.45 * t)], fill=c)
        d.ellipse([x - t, y - t, x + t, y + t], fill=c)
        d.ellipse([x - 0.45 * t, y - t, x + 0.45 * t, y + t], fill=(252, 240, 222))
        d.rounded_rectangle([x - 0.2 * t, y + 1.62 * t, x + 0.2 * t, y + 1.95 * t], 6, fill=(120, 78, 48))
    return im


def flores():
    im = ceu((150, 206, 238), (222, 238, 240), (120, 172, 96), (70, 128, 66))
    d, r = ImageDraw.Draw(im), np.random.default_rng(9)
    for y in sorted(r.integers(560, 1200, 260).tolist()):
        x, t = int(r.integers(0, L)), 6 + (y - 540) / 16
        cor = ((240, 98, 120), (252, 196, 84), (250, 246, 240), (176, 120, 206))[int(r.integers(4))]
        d.line([x, y, x, y + 3 * t], fill=(46, 104, 52), width=max(2, int(t / 6)))
        for k in range(6):
            px, py = x + math.cos(k * 1.047) * t * 0.7, y + math.sin(k * 1.047) * t * 0.7
            d.ellipse([px - t / 2, py - t / 2, px + t / 2, py + t / 2], fill=cor)
        d.ellipse([x - t / 3, y - t / 3, x + t / 3, y + t / 3], fill=(150, 90, 40))
    return im


def gerar(pasta: Path):
    pasta.mkdir(parents=True)

    def salvar(nome, im, minutos, segundos=0, desfoque=0.0):
        im = im.filter(ImageFilter.GaussianBlur(max(0.8, desfoque)))  # o mínimo só suaviza os traços
        exif = im.getexif()
        exif[0x010F], exif[0x0110] = "Exemplo", "Celular"
        exif.get_ifd(0x8769)[0x9003] = (INICIO + timedelta(minutes=minutos, seconds=segundos)).strftime("%Y:%m:%d %H:%M:%S")
        im.save(pasta / f"{nome}.jpg", quality=93, exif=exif)
    for k, (s, olhos, desfoque) in enumerate(((0.7, True, 0), (1.0, True, 0), (1.0, False, 0), (0.9, True, 5), (0.5, True, 2))):
        salvar(f"amigos_{k}", amigos(6 * k, s, olhos), 0, 4 * k, desfoque)
    salvar("flores", flores(), 24)
    salvar("baloes", baloes(), 41)
    for k in range(4):
        salvar(f"lago_{k}", lago(10 * k), 70, 5 * k, 3 if k == 2 else 0)
    for k in range(4):
        salvar(f"sol_{k}", por_do_sol(-12 * k), 118, 6 * k, 4 if k == 1 else 0)
    salvar("cidade", cidade(), 190)


# ---- capturas ----

def main():
    if sys.platform != "win32":
        sys.exit("As capturas são feitas no Windows, onde o programa roda.")
    from relicario.caminhos import pasta_dados
    reais = pasta_dados()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t).resolve()
        shutil.copytree(reais / "modelos", t / "Relicario" / "modelos")
        if (reais / "prova").exists():
            shutil.copytree(reais / "prova", t / "Relicario" / "prova")  # sem o selo, a conferência mostra o envio bloqueado
        os.environ["LOCALAPPDATA"] = str(t)  # nada se mistura às revisões de verdade
        gerar(t / "Férias de janeiro")
        capturar(t / "Férias de janeiro")


def capturar(pasta: Path):
    from PySide6.QtCore import QEventLoop, Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from relicario.tela import estilo
    from relicario.tela.app import Janela
    K = Qt.Key

    def esperar(ms):
        laco = QEventLoop()
        QTimer.singleShot(ms, laco.quit)
        laco.exec()
    app = QApplication.instance() or QApplication(sys.argv[:1])
    estilo.aplicar(app)
    j = Janela()
    j.resize(1360, 850)
    j.show()
    j.abrir(pasta)
    while j.revisao is None and j.analise is not None:
        esperar(50)
    if j.revisao is None:
        sys.exit(j.erro.text())
    t = j.revisao
    DESTINO.mkdir(parents=True, exist_ok=True)

    def item(nome):
        return next(i.id for i in t.r.itens.values() if i.arquivo == f"{nome}.jpg")

    def teclar(*teclas):
        for tecla in teclas:
            QTest.keyClick(t, tecla)

    def retrato(nome, altura=1.0):
        esperar(900)
        im = j.grab().toImage()
        im.copy(0, 0, im.width(), round(im.height() * altura)).save(str(DESTINO / f"{nome}.png"))
    esperar(1000)
    for u in t.r.unidades:  # vê tudo antes de decidir, como uma pessoa faria
        for f in u.itens:
            t.ir_ao_item(f)
            esperar(150)
    t.ir_ao_item(item("amigos_0"))
    teclar(K.Key_X, K.Key_P, K.Key_X, K.Key_X)
    t.ir_ao_item(item("amigos_1"))
    retrato("grupo")
    t.ir_ao_item(item("amigos_2"))
    teclar(K.Key_C, K.Key_Z)
    retrato("comparacao")
    teclar(K.Key_Z, K.Key_C)
    for unidade, fica in (("amigos_0", "amigos_1"), ("lago_0", "lago_3"), ("sol_0", "sol_2")):
        t.ir_ao_item(item(fica))
        teclar(K.Key_F)
        esperar(200)
        teclar(K.Key_Return)
        esperar(200)
    for nome, tecla in (("flores", K.Key_P), ("baloes", K.Key_X), ("cidade", K.Key_P)):
        t.ir_ao_item(item(nome))
        teclar(tecla)
    for nome in ("flores", "cidade"):  # a última conclusão abre a conferência
        t.ir_ao_item(item(nome))
        teclar(K.Key_Return)
        esperar(200)
    if j.resumo is None:
        sys.exit("A conferência não abriu: as capturas estão incompletas.")
    retrato("conferencia", 0.64)  # o resto da tela está vazio
    j.close()


if __name__ == "__main__":
    main()
