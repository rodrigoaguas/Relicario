"""Faixa de miniaturas da unidade: posição, marcas e itens ainda não vistos."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from relicario.revisao import Item
from relicario.tela import estilo
from relicario.tela.imagens import Imagens

PASSO = estilo.LADO_MINI + estilo.VAO_MINI


class Faixa(QWidget):
    escolhida = Signal(int)

    def __init__(self, imagens: Imagens):
        super().__init__()
        self.imagens, self.itens, self.atual = imagens, [], 0
        self.numeros: list[int] = []
        self.duracoes: list[str] = []
        self.setFixedHeight(estilo.LADO_MINI + 28)
        imagens.chegou.connect(self._chegou)

    def _chegou(self, chave):
        if chave[0] == "mini":
            self.update()

    def mostrar(self, itens: list[Item], numeros: list[int], atual: int, duracoes: list[str]):
        """duracoes: dos vídeos; nas fotos, vazio."""
        self.itens, self.numeros, self.atual, self.duracoes = itens, numeros, atual, duracoes
        self.update()

    def area(self, k: int) -> QRectF:
        """Centralizada quando cabe; senão, acompanha o item atual."""
        total = len(self.itens) * PASSO - estilo.VAO_MINI
        if total <= self.width() - 28:
            x0 = (self.width() - total) / 2
        else:
            x0 = self.width() / 2 - (self.atual * PASSO + estilo.LADO_MINI / 2)
            x0 = max(self.width() - 14 - total, min(14, x0))
        return QRectF(x0 + k * PASSO, 14, estilo.LADO_MINI, estilo.LADO_MINI)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(estilo.PAINEL))
        for k, item in enumerate(self.itens):
            a = self.area(k)
            if a.right() < 0 or a.left() > self.width():
                continue
            self._miniatura(p, a, item)
            if k == self.atual:
                p.setPen(QPen(QColor(estilo.DESTAQUE), 3))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(a.adjusted(-3, -3, 3, 3), 5, 5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#c0101010"))
            p.drawRoundedRect(QRectF(a.x() + 4, a.y() + 4, 24, 18), 4, 4)
            p.setPen(QColor(estilo.TEXTO))
            p.setFont(QFont(estilo.FONTE, 8))
            p.drawText(QRectF(a.x() + 4, a.y() + 4, 24, 18), Qt.AlignmentFlag.AlignCenter, str(self.numeros[k]))
            if self.duracoes[k]:
                selo = QRectF(a.x() + 4, a.bottom() - 22, 10 + p.fontMetrics().horizontalAdvance(self.duracoes[k]), 18)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#c0101010"))
                p.drawRoundedRect(selo, 4, 4)
                p.setPen(QColor(estilo.TEXTO))
                p.drawText(selo, Qt.AlignmentFlag.AlignCenter, self.duracoes[k])
            if not item.visto:
                p.setPen(QPen(QColor(estilo.PAINEL), 2))
                p.setBrush(QColor(estilo.DESTAQUE))
                p.drawEllipse(QRectF(a.right() - 17, a.y() + 5, 12, 12))
            if item.marca:
                bola = QRectF(a.right() - 26, a.bottom() - 26, 22, 22)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(estilo.FICA if item.marca == "fica" else estilo.SAI))
                p.drawEllipse(bola)
                p.setPen(QColor(estilo.SOBRE_COR))
                p.setFont(QFont(estilo.FONTE_ICONES, 9))
                p.drawText(bola, Qt.AlignmentFlag.AlignCenter, estilo.ICONE_FICA if item.marca == "fica" else estilo.ICONE_SAI)

    def _miniatura(self, p: QPainter, a: QRectF, item: Item):
        im = self.imagens.pegar("mini", item.id)
        if im is None or im.isNull():
            p.fillRect(a, QColor(estilo.REALCE))
            return
        lado = min(im.width(), im.height())
        p.setOpacity(0.45 if item.marca == "sai" else 1)
        p.drawImage(a, im, QRectF((im.width() - lado) / 2, (im.height() - lado) / 2, lado, lado))
        p.setOpacity(1)

    def mousePressEvent(self, e):
        for k in range(len(self.itens)):
            if self.area(k).contains(e.position()):
                return self.escolhida.emit(k)
