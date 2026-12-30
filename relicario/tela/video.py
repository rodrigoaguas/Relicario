"""Toca o vídeo por cima da miniatura dele. O arquivo só fica aberto enquanto toca ou está em pausa."""
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QWidget

from relicario.tela.foto import Foto

VELOCIDADES = (1.0, 1.25, 1.5, 2.0)


class Tocador(QObject):
    falhou = Signal(str)

    def __init__(self, palco: QWidget):
        super().__init__(palco)
        self.palco, self.foto, self.id = palco, None, None
        self.velocidade = VELOCIDADES[0]  # continua a mesma no vídeo seguinte
        self.player = self.quadro = self.som = None  # criados no primeiro uso: abrir o som demora

    def _criar(self):
        self.quadro = QVideoWidget(self.palco)
        self.quadro.hide()
        self.quadro.installEventFilter(self)
        self.som = QAudioOutput(self)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.som)
        self.player.setVideoOutput(self.quadro)
        self.player.setPlaybackRate(self.velocidade)
        self.player.positionChanged.connect(self._andou)
        self.player.playbackStateChanged.connect(self._andou)
        self.player.mediaStatusChanged.connect(self._mudou)
        self.player.errorOccurred.connect(self._errou)

    @property
    def tocando(self) -> bool:
        return self.id is not None and self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def alternar(self, foto: Foto, caminho: Path):
        """Toca ou pausa o vídeo que a foto mostra."""
        if self.id == foto.e.id:
            return self.player.pause() if self.tocando else self.player.play()
        self.parar()
        if self.player is None:
            self._criar()
        self.foto, self.id = foto, foto.e.id
        foto.installEventFilter(self)
        self.player.setSource(QUrl.fromLocalFile(str(caminho)))
        self.player.play()

    def posicionar(self, fracao: float):
        """Vai para um ponto do vídeo aberto, de 0 a 1. Em pausa, continua em pausa."""
        if self.id is not None:
            self.player.setPosition(round(fracao * self.player.duration()))

    def mudar_velocidade(self):
        """Passa à velocidade seguinte e, depois da última, volta à normal."""
        self.velocidade = VELOCIDADES[(VELOCIDADES.index(self.velocidade) + 1) % len(VELOCIDADES)]
        if self.player:
            self.player.setPlaybackRate(self.velocidade)
            self._andou()

    def parar(self):
        """Volta à miniatura e solta o arquivo."""
        if self.id is None:
            return
        foto, self.foto, self.id = self.foto, None, None
        foto.removeEventFilter(self)
        foto.andamento = None
        foto.update()
        self.quadro.hide()
        self.player.stop()
        self.player.setSource(QUrl())

    def _posicionar(self):
        area = self.foto.area_ajustada().toRect()
        self.quadro.setGeometry(area.translated(self.foto.mapTo(self.palco, area.topLeft()) - area.topLeft()))

    def _andou(self, *_):
        if self.id is None:
            return
        posicao, total = self.player.position(), self.player.duration()
        self.foto.andamento = (posicao / 1000, total / 1000, self.tocando, self.velocidade)
        self.foto.update()
        if posicao > 0 and self.quadro.isHidden():  # antes do primeiro quadro, continua a miniatura
            self._posicionar()
            self.quadro.show()
            self.quadro.raise_()

    def _mudou(self, estado):
        if estado == QMediaPlayer.MediaStatus.EndOfMedia:
            self.parar()

    def _errou(self, _, detalhe: str):
        if self.id is not None:
            self.parar()
            self.falhou.emit(f"Não foi possível tocar este vídeo: {detalhe}")

    def eventFilter(self, objeto, evento):
        if self.id is not None:
            if objeto is self.foto and evento.type() in (QEvent.Type.Resize, QEvent.Type.Move):
                self._posicionar()
            elif objeto is self.quadro and evento.type() == QEvent.Type.MouseButtonRelease:
                self.foto.clicada.emit(self.id)
                return True
        return False
