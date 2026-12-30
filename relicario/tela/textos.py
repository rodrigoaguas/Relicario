"""Textos e mensagens comuns às telas."""
import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from relicario.tela import estilo
from relicario.tela.estilo import Botao


LARGURA_TEXTO = 860
LIXEIRA = "Lixeira do Windows" if sys.platform == "win32" else "Lixeira do sistema"


def quantos(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def espaco(n: int) -> str:
    return (f"{n / 1e9:.2f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB").replace(".", ",")


def tempo(segundos: float) -> str:
    """0:07, 12:30 ou 1:02:03"""
    m, s = divmod(round(segundos), 60)
    return f"{m // 60}:{m % 60:02}:{s:02}" if m >= 60 else f"{m}:{s:02}"


def velocidade(v: float) -> str:
    """1x ou 1,25x"""
    return f"{v:g}x".replace(".", ",")


def fotos_e_videos(tipos: list[str]) -> str:
    videos = tipos.count("video")
    partes = [quantos(len(tipos) - videos, "foto", "fotos")] if len(tipos) > videos or not videos else []
    return " e ".join(partes + ([quantos(videos, "vídeo", "vídeos")] if videos else []))


class Cartao(QFrame):
    """Mensagem no centro da tela, com até dois botões."""
    aberto = Signal()

    def __init__(self, dono: QWidget):
        super().__init__(dono)
        self.setObjectName("cartao")
        self.setStyleSheet(f"#cartao {{background:{estilo.PAINEL}; border:1px solid {estilo.BORDA}; border-radius:8px}}")
        self.texto = QLabel()
        self.texto.setTextFormat(Qt.TextFormat.RichText)
        self.sim, self.nao = Botao("", "Enter", principal=True), Botao("Voltar", "Esc")
        botoes = QHBoxLayout()
        botoes.addWidget(self.sim)
        botoes.addWidget(self.nao)
        botoes.addStretch()
        l = QVBoxLayout(self)
        l.setContentsMargins(24, 20, 24, 20)
        l.setSpacing(16)
        l.addWidget(self.texto)
        l.addLayout(botoes)
        self.hide()

    def abrir(self, html: str, sim: str = ""):
        self.aberto.emit()
        self.texto.setText(html)
        self.texto.setWordWrap(False)
        self.texto.setFixedWidth(min(LARGURA_TEXTO, self.texto.sizeHint().width()))
        self.texto.setWordWrap(True)
        self.sim.setText(sim)
        self.sim.updateGeometry()
        self.sim.setVisible(bool(sim))
        self.layout().activate()
        self.adjustSize()
        self.move((self.parent().width() - self.width()) // 2, max(20, (self.parent().height() - self.height()) // 2))
        self.show()
        self.raise_()
