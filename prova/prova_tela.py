"""Prova da tela no Windows, com 16 fotos de 12 MP e um vídeo HEVC, todos sintéticos.

Uso: python -m prova.prova_tela           abre a janela para avaliação
     python -m prova.prova_tela --medir-fotos   percorre as fotos sozinha e grava os tempos
     python -m prova.prova_tela --medir-video   toca o vídeo inteiro e confere os quadros
"""
import json
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import (QEventLoop, QObject, QPointF, QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer,
                            QUrl, Signal, Slot)
from PySide6.QtGui import QColor, QFont, QImage, QImageReader, QPainter, QPalette, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer, QVideoFrame
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from prova.sinteticos import fotos_12mp
from relicario.caminhos import pasta_dados

# Cores e medidas da prova, em um só lugar
FUNDO, PAINEL, TEXTO, SUAVE = "#1b1b1b", "#242424", "#f0f0f0", "#a0a0a0"
FICA, SAI, DESTAQUE = "#6ccb5f", "#ff7b72", "#4cc2ff"
LADO_REDUZIDA, LADO_MINI = 1600, 240
ICONE_FICA, ICONE_SAI = "\ue73e", "\ue711"  # Segoe Fluent Icons, a fonte de ícones do Windows 11

ATALHOS = [("← →", "Foto anterior ou seguinte"), ("↑ ↓", "Grupo anterior ou seguinte"),
           ("1 a 9", "Ir direto à foto"), ("P", "Fica"), ("X", "Sai"), ("U", "Tirar a marca"),
           ("C", "Comparar com a seguinte"), ("Z", "Zoom em 100%; arraste para mover"),
           ("Espaço", "Tocar ou pausar o vídeo"), ("?", "Mostrar ou esconder esta lista")]
SO_RECONHECIDAS = {Qt.Key.Key_F: "F", Qt.Key.Key_A: "A", Qt.Key.Key_V: "V", Qt.Key.Key_T: "T",
                   Qt.Key.Key_S: "S", Qt.Key.Key_J: "J", Qt.Key.Key_R: "R", Qt.Key.Key_I: "I",
                   Qt.Key.Key_Return: "Enter", Qt.Key.Key_Enter: "Enter"}


def ler_imagem(caminho: Path, lado: int | None = None) -> QImage:
    leitor = QImageReader(str(caminho))
    leitor.setAutoTransform(True)  # orientação do EXIF
    if lado:
        leitor.setScaledSize(leitor.size().scaled(lado, lado, Qt.AspectRatioMode.KeepAspectRatio))
    im = leitor.read()
    if im.isNull():
        raise RuntimeError(f"{caminho.name}: {leitor.errorString()}")
    return im.convertToFormat(QImage.Format.Format_RGB32)


class Avisos(QObject):
    pronta = Signal(object, QImage)


class Leitura(QRunnable):
    def __init__(self, avisos: Avisos, chave, caminho: Path):
        super().__init__()
        self.avisos, self.chave, self.caminho = avisos, chave, caminho

    def run(self):
        self.avisos.pronta.emit(self.chave, ler_imagem(self.caminho))


class Imagens(QObject):
    """Lê fora da tela e guarda poucas imagens. Chave: (tipo, índice da foto)."""
    chegou = Signal(object)

    def __init__(self, fotos: list[Path], reduzidas: list[Path]):
        super().__init__()
        self.caminhos = {"original": fotos, "reduzida": reduzidas}
        self.memoria: dict = {}
        self.pedidas: set = set()
        self.avisos = Avisos()
        self.avisos.pronta.connect(self._guardar)

    def pegar(self, tipo: str, i: int) -> QImage | None:
        chave = (tipo, i)
        if chave in self.memoria:
            self.memoria[chave] = self.memoria.pop(chave)  # usada por último
            return self.memoria[chave]
        if chave not in self.pedidas:
            self.pedidas.add(chave)
            QThreadPool.globalInstance().start(Leitura(self.avisos, chave, self.caminhos[tipo][i]))
        return None

    def _guardar(self, chave, im: QImage):
        self.pedidas.discard(chave)
        self.memoria[chave] = im
        for tipo, limite in (("original", 2), ("reduzida", 12)):
            do_tipo = [c for c in self.memoria if c[0] == tipo]
            for c in do_tipo[:-limite]:
                del self.memoria[c]
        self.chegou.emit(chave)


class Foto(QWidget):
    """Uma foto ajustada à área ou em 100%, com o centro em coordenadas de 0 a 1."""
    movida = Signal(QPointF)
    pintada = Signal(object)

    def __init__(self, imagens: Imagens):
        super().__init__()
        self.imagens, self.indice, self.zoom = imagens, None, False
        self.centro, self.arraste, self.ajustada = QPointF(0.5, 0.5), None, (None, None)
        imagens.chegou.connect(lambda chave: self.update() if chave[1] == self.indice else None)

    def mostrar(self, indice: int, zoom: bool, centro: QPointF):
        self.indice, self.zoom, self.centro = indice, zoom, centro
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(FUNDO))
        original = self.imagens.pegar("original", self.indice) if self.zoom else None
        im = original or self.imagens.pegar("reduzida", self.indice)
        if im is None:
            return
        dpr = self.devicePixelRatioF()
        if self.zoom:
            t = self._tamanho_original()
            canto = QPointF(self.width() / 2 - self.centro.x() * t.width() / dpr,
                            self.height() / 2 - self.centro.y() * t.height() / dpr)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, original is None)
            p.drawImage(QRectF(canto, t / dpr), im)
        else:
            area = self.size() * dpr
            if self.ajustada[0] != (self.indice, area):
                self.ajustada = ((self.indice, area), im.scaled(
                    area, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            pronta = self.ajustada[1]
            t = pronta.size() / dpr
            p.drawImage(QRectF((self.width() - t.width()) / 2, (self.height() - t.height()) / 2,
                               t.width(), t.height()), pronta)
        p.end()
        self.pintada.emit(("original" if original else "reduzida", self.indice))

    def _tamanho_original(self) -> QSize:
        im = self.imagens.pegar("reduzida", self.indice)
        return QSize(3000, 4000) if im is not None and im.height() > im.width() else QSize(4000, 3000)

    def mousePressEvent(self, e):
        self.arraste = e.position() if self.zoom else None

    def mouseMoveEvent(self, e):
        if self.arraste is None:
            return
        d, t = (e.position() - self.arraste) * self.devicePixelRatioF(), self._tamanho_original()
        self.arraste = e.position()
        self.movida.emit(QPointF(min(1, max(0, self.centro.x() - d.x() / t.width())),
                                 min(1, max(0, self.centro.y() - d.y() / t.height()))))

    def mouseReleaseEvent(self, _):
        self.arraste = None


class Faixa(QWidget):
    escolhida = Signal(int)
    LADO, VAO = 92, 10

    def __init__(self, minis: list[QImage]):
        super().__init__()
        self.minis, self.itens, self.atual, self.marcas = minis, [], 0, {}
        self.setFixedHeight(self.LADO + 28)

    def mostrar(self, itens: list[int], atual: int, marcas: dict):
        self.itens, self.atual, self.marcas = itens, atual, marcas
        self.update()

    def _area(self, k: int) -> QRectF:
        largura = len(self.itens) * (self.LADO + self.VAO) - self.VAO
        return QRectF((self.width() - largura) / 2 + k * (self.LADO + self.VAO), 14, self.LADO, self.LADO)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(PAINEL))
        for k, i in enumerate(self.itens):
            a, im, marca = self._area(k), self.minis[i], self.marcas.get(i)
            lado = min(im.width(), im.height())
            p.setOpacity(0.45 if marca == "sai" else 1)
            p.drawImage(a, im, QRectF((im.width() - lado) / 2, (im.height() - lado) / 2, lado, lado))
            p.setOpacity(1)
            if k == self.atual:
                p.setPen(QPen(QColor(DESTAQUE), 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(a.adjusted(-3, -3, 3, 3), 5, 5)
            if marca:
                bola = QRectF(a.right() - 26, a.bottom() - 26, 22, 22)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(FICA if marca == "fica" else SAI))
                p.drawEllipse(bola)
                p.setPen(QColor(FUNDO))
                p.setFont(QFont("Segoe Fluent Icons", 9))
                p.drawText(bola, Qt.AlignmentFlag.AlignCenter, ICONE_FICA if marca == "fica" else ICONE_SAI)

    def mousePressEvent(self, e):
        for k in range(len(self.itens)):
            if self._area(k).contains(e.position()):
                self.escolhida.emit(k)


class Janela(QMainWindow):
    def __init__(self, fotos: list[Path], reduzidas: list[Path], minis: list[QImage], video: Path):
        super().__init__()
        self.setWindowTitle("Relicário: prova da tela")
        self.imagens = Imagens(fotos, reduzidas)
        self.grupos = [list(range(i, min(i + 4, len(fotos)))) for i in range(0, len(fotos), 4)]
        self.grupo = self.pos = 0
        self.marcas: dict[int, str] = {}
        self.desfazer: list[tuple] = []
        self.zoom, self.comparar, self.centro = False, False, QPointF(0.5, 0.5)

        self.topo, self.recado = QLabel(), QLabel("Pressione ? para ver os atalhos")
        self.topo.setStyleSheet(f"color:{TEXTO}; font-size:15px; font-weight:600")
        self.recado.setStyleSheet(f"color:{SUAVE}; font-size:13px")
        barra = QWidget()
        lb = QHBoxLayout(barra)
        lb.setContentsMargins(20, 10, 20, 10)
        lb.addWidget(self.topo)
        lb.addStretch()
        lb.addWidget(self.recado)

        self.vistas = [Foto(self.imagens), Foto(self.imagens)]
        par = QWidget()
        lp = QHBoxLayout(par)
        lp.setContentsMargins(0, 0, 0, 0)
        lp.setSpacing(6)
        for v in self.vistas:
            lp.addWidget(v)
            v.movida.connect(self._mover)
        self.tela_video = QVideoWidget()
        self.centro_da_tela = QStackedWidget()
        self.centro_da_tela.addWidget(par)
        self.centro_da_tela.addWidget(self.tela_video)

        self.som, self.player = QAudioOutput(), QMediaPlayer()
        self.player.setAudioOutput(self.som)
        self.player.setVideoOutput(self.tela_video)
        self.player.setSource(QUrl.fromLocalFile(str(video)))
        self.player.errorOccurred.connect(lambda _, texto: self.recado.setText(f"Erro no vídeo: {texto}"))

        self.faixa = Faixa(minis)
        self.faixa.escolhida.connect(self._ir_para)
        corpo = QWidget()
        lc = QVBoxLayout(corpo)
        lc.setContentsMargins(0, 0, 0, 0)
        lc.setSpacing(0)
        lc.addWidget(barra)
        lc.addWidget(self.centro_da_tela, 1)
        lc.addWidget(self.faixa)
        self.setCentralWidget(corpo)
        self.ajuda = QLabel("<table cellspacing=9>" + "".join(
            f"<tr><td><b>{t}</b></td><td>{d}</td></tr>" for t, d in ATALHOS) + "</table>", corpo)
        self.ajuda.setStyleSheet(f"background:{PAINEL}; color:{TEXTO}; border:1px solid #444;"
                                 "border-radius:8px; padding:14px; font-size:14px")
        self.ajuda.hide()
        self._atualizar()

    @property
    def no_video(self) -> bool:
        return self.grupo == len(self.grupos)

    def _atualizar(self):
        self.centro_da_tela.setCurrentIndex(1 if self.no_video else 0)
        self.faixa.setVisible(not self.no_video)
        if self.no_video:
            self.topo.setText("Vídeo HEVC")
            return
        self.player.pause()
        itens = self.grupos[self.grupo]
        ao_lado = itens[(self.pos + 1) % len(itens)]
        self.vistas[0].mostrar(itens[self.pos], self.zoom, self.centro)
        self.vistas[1].setVisible(self.comparar)
        if self.comparar:
            self.vistas[1].mostrar(ao_lado, self.zoom, self.centro)
        self.topo.setText(f"Grupo {self.grupo + 1} de {len(self.grupos)}   ·   Foto {self.pos + 1} de {len(itens)}")
        self.faixa.mostrar(itens, self.pos, self.marcas)
        for d in (1, -1, 2):  # vizinhas já carregadas
            self.imagens.pegar("reduzida", (itens[self.pos] + d) % sum(map(len, self.grupos)))

    def _mover(self, centro: QPointF):
        self.centro = centro
        self._atualizar()

    def _ir_para(self, k: int):
        if not self.no_video and k < len(self.grupos[self.grupo]):
            self.pos = k
            self._atualizar()

    def _marcar(self, marca: str | None):
        if self.no_video:
            return
        i = self.grupos[self.grupo][self.pos]
        self.desfazer.append((self.grupo, self.pos, i, self.marcas.get(i)))
        self.marcas[i] = marca
        self._ir_para((self.pos + 1) % len(self.grupos[self.grupo]))

    def _desfazer(self):
        if self.desfazer:
            self.grupo, self.pos, i, antes = self.desfazer.pop()
            self.marcas[i] = antes
            self._atualizar()

    def keyPressEvent(self, e):
        t, ctrl = e.key(), bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier)
        nome = None
        if ctrl:
            if t == Qt.Key.Key_Z:
                nome = "Ctrl + Z: desfazer"
                self._desfazer()
        elif t in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            nome = "←" if t == Qt.Key.Key_Left else "→"
            if not self.no_video:
                self._ir_para((self.pos + (1 if nome == "→" else -1)) % len(self.grupos[self.grupo]))
        elif t in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            nome = "↑" if t == Qt.Key.Key_Up else "↓"
            self.grupo = (self.grupo + (1 if nome == "↓" else -1)) % (len(self.grupos) + 1)
            self.pos = 0
            self._atualizar()
        elif Qt.Key.Key_1 <= t <= Qt.Key.Key_9:
            nome = str(t - Qt.Key.Key_0)
            self._ir_para(t - Qt.Key.Key_1)
        elif t in (Qt.Key.Key_P, Qt.Key.Key_X, Qt.Key.Key_U):
            nome, marca = {Qt.Key.Key_P: ("P: fica", "fica"), Qt.Key.Key_X: ("X: sai", "sai"),
                           Qt.Key.Key_U: ("U: sem marca", None)}[t]
            self._marcar(marca)
        elif t == Qt.Key.Key_C:
            nome, self.comparar = "C: comparar", not self.comparar
            self._atualizar()
        elif t == Qt.Key.Key_Z:
            nome, self.zoom = "Z: zoom", not self.zoom
            self._atualizar()
        elif t == Qt.Key.Key_Space:
            nome = "Espaço: tocar ou pausar"
            if self.no_video:
                self.player.pause() if self.player.isPlaying() else self.player.play()
        elif e.text() == "?":
            nome = "?"
            self.ajuda.adjustSize()
            self.ajuda.move((self.width() - self.ajuda.width()) // 2, 90)
            self.ajuda.setVisible(not self.ajuda.isVisible())
            self.ajuda.raise_()
        elif t in SO_RECONHECIDAS:
            nome = f"{SO_RECONHECIDAS[t]}: reconhecida, sem ação nesta prova"
        if nome:
            self.recado.setText(nome)
        else:
            super().keyPressEvent(e)


def preparar(pasta: Path):
    fotos, reduzidas = fotos_12mp(pasta / "fotos"), []
    (pasta / "reduzidas").mkdir(exist_ok=True)
    for f in fotos:
        r = pasta / "reduzidas" / f.name
        if not r.exists():
            ler_imagem(f, LADO_REDUZIDA).save(str(r), "JPEG", 90)
        reduzidas.append(r)
    video = pasta / "sintetico_hevc.mp4"
    if not video.exists():
        subprocess.run([sys.executable, "-m", "prova.video_hevc", str(video)], check=True)
    return fotos, reduzidas, [ler_imagem(r, LADO_MINI) for r in reduzidas], video


def esperar(ms: int):
    """Laço de eventos comum. O QTest.qWait segura o interpretador e trava com o som do vídeo."""
    laco = QEventLoop()
    QTimer.singleShot(ms, laco.quit)
    laco.exec()


def medir_fotos(app: QApplication, janela: Janela, saida: Path):
    from PySide6.QtTest import QTest
    esperar(1500)
    r: dict = {"tela": f"{janela.width()}x{janela.height()}, escala {janela.devicePixelRatioF():.2f}"}
    vista = janela.vistas[0]
    fim, pausas = {}, []
    vista.pintada.connect(lambda chave: fim.setdefault(chave, time.perf_counter()))
    ultimo = [time.perf_counter()]
    relogio = QTimer(janela, interval=5)

    def tique():
        agora = time.perf_counter()
        pausas.append(agora - ultimo[0])
        ultimo[0] = agora
    relogio.timeout.connect(tique)

    def apertar(tecla, tipo="reduzida", limite=5.0) -> float:
        """Da tecla até a foto certa terminar de ser desenhada, em ms."""
        fim.clear()
        t = time.perf_counter()
        QTest.keyClick(janela, tecla)
        chave = (tipo, janela.grupos[janela.grupo][janela.pos])
        while chave not in fim and time.perf_counter() - t < limite:
            app.processEvents()
        if chave not in fim:
            raise RuntimeError(f"{chave} não apareceu em {limite} s")
        return (fim[chave] - t) * 1000

    def percorrer(espera_ms) -> dict:
        tempos = []
        for _ in range(3 * len(janela.grupos)):
            for _ in range(3):
                tempos.append(apertar(Qt.Key.Key_Right))
                esperar(espera_ms)
            janela.grupo = (janela.grupo + 1) % len(janela.grupos)
            janela.pos = 0
            tempos.append(apertar(Qt.Key.Key_1))
            esperar(espera_ms)
        tempos.sort()
        return {"trocas": len(tempos), "mediana_ms": round(tempos[len(tempos) // 2], 1),
                "p95_ms": round(tempos[int(len(tempos) * 0.95)], 1), "maior_ms": round(tempos[-1], 1)}

    ultimo[0] = time.perf_counter()
    relogio.start()
    r["troca_em_ritmo_normal"] = percorrer(300)
    r["troca_com_tecla_segurada"] = percorrer(30)
    zooms = []
    for _ in range(4):
        zooms.append(apertar(Qt.Key.Key_Z, "original"))
        esperar(200)
        apertar(Qt.Key.Key_Z)
        QTest.keyClick(janela, Qt.Key.Key_Down)
        esperar(500)
        if janela.no_video:
            QTest.keyClick(janela, Qt.Key.Key_Down)
            esperar(500)
    r["zoom_ate_o_original_ms"] = [round(z) for z in zooms]
    relogio.stop()
    r["maior_pausa_da_tela_ms"] = round(max(pausas) * 1000)

    janela.grupo = janela.pos = 0
    QTest.keyClick(janela, Qt.Key.Key_P)
    QTest.keyClick(janela, Qt.Key.Key_X)
    esperar(300)
    janela.grab().save(str(saida / "tela_foto.png"))
    QTest.keyClick(janela, Qt.Key.Key_C)
    QTest.keyClick(janela, Qt.Key.Key_Z)
    esperar(2000)
    janela._mover(QPointF(0.42, 0.52))
    assert janela.vistas[0].centro == janela.vistas[1].centro and janela.vistas[1].zoom
    esperar(300)
    janela.grab().save(str(saida / "tela_comparacao_zoom.png"))

    gravar(saida / "tela_fotos.json", r)


class Quadros(QObject):
    """Conta quadros na linha de execução da tela. Um callback Python ligado direto ao sinal
    roda na linha do vídeo e trava o programa ao pausar ou terminar."""

    def __init__(self, janela: Janela):
        super().__init__(janela)
        self.inicios: list[int] = []
        janela.tela_video.videoSink().videoFrameChanged.connect(self.anotar, Qt.ConnectionType.QueuedConnection)

    @Slot(QVideoFrame)
    def anotar(self, quadro: QVideoFrame):
        if quadro.isValid():
            self.inicios.append(quadro.startTime())


def medir_video(janela: Janela, saida: Path):
    from PySide6.QtTest import QTest
    esperar(1000)
    janela.som.setVolume(0.1)
    player, quadros = janela.player, Quadros(janela)
    QTest.keyClick(janela, Qt.Key.Key_Up)  # do primeiro grupo, volta para o vídeo
    assert janela.no_video
    for _ in range(5):  # tocar, pausar, sair e voltar
        QTest.keyClick(janela, Qt.Key.Key_Space)
        esperar(250)
        assert player.isPlaying(), player.errorString()
        QTest.keyClick(janela, Qt.Key.Key_Space)
        QTest.keyClick(janela, Qt.Key.Key_Down)
        assert not player.isPlaying()
        QTest.keyClick(janela, Qt.Key.Key_Up)
    player.setPosition(0)
    esperar(300)
    quadros.inicios.clear()
    t, foto_feita = time.perf_counter(), False
    QTest.keyClick(janela, Qt.Key.Key_Space)
    while player.mediaStatus() != QMediaPlayer.MediaStatus.EndOfMedia and time.perf_counter() - t < 15:
        esperar(20)
        if player.position() > 2000 and not foto_feita:
            foto_feita = janela.tela_video.videoSink().videoFrame().toImage().save(str(saida / "tela_video.png"))
    gravar(saida / "tela_video.json", {
        "codec": player.metaData().stringValue(QMediaMetaData.Key.VideoCodec),
        "duracao_s": player.duration() / 1000, "levou_s": round(time.perf_counter() - t, 1),
        "chegou_ao_fim": player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia,
        "quadros_distintos": len(set(quadros.inicios)), "com_som": player.hasAudio(), "erro": player.errorString()})


def gravar(destino: Path, r: dict):
    texto = json.dumps(r, ensure_ascii=False, indent=1)
    destino.write_text(texto, encoding="utf-8")
    print(texto, flush=True)


def main():
    app = QApplication(sys.argv[:1])
    app.setStyle("windows11")
    app.setFont(QFont("Segoe UI", 10))
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    paleta = app.palette()
    paleta.setColor(QPalette.ColorRole.Window, QColor(FUNDO))
    app.setPalette(paleta)
    pasta = pasta_dados() / "prova"
    pasta.mkdir(parents=True, exist_ok=True)
    print("Preparando os arquivos sintéticos (demora só na primeira vez)", flush=True)
    janela = Janela(*preparar(pasta))
    janela.resize(1280, 800)
    janela.showMaximized()
    if "--medir-fotos" in sys.argv:
        medir_fotos(app, janela, pasta)
    elif "--medir-video" in sys.argv:
        medir_video(janela, pasta)
    else:
        app.exec()


if __name__ == "__main__":
    main()
