"""Uma foto na tela, ajustada à área ou em zoom, ou a miniatura de um vídeo."""
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, QSizeF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from relicario.tela import estilo
from relicario.tela.imagens import Imagens, tamanho_ajustado
from relicario.tela.textos import tempo

MARGEM_VIDEO = 48  # em cima, a legenda; embaixo, o andamento: nada pode ficar sobre o vídeo que toca


@dataclass(frozen=True)
class Exibicao:
    id: str
    tamanho: QSize                       # da foto original
    legenda: str
    marca: str | None
    indicadores: tuple[tuple[str, str], ...] = ()  # (texto, cor)
    destaque: bool = False               # o item atual, na comparação
    zoom: bool = False
    lado: int = 0                        # lado maior no zoom, igual para todas as comparadas
    duracao: float | None = None         # só dos vídeos, em segundos


class Foto(QWidget):
    movida = Signal(QPointF)   # novo centro do zoom, de 0 a 1
    clicada = Signal(str)
    pintada = Signal(object)   # (tipo da imagem, id), quando a foto certa aparece

    def __init__(self, imagens: Imagens):
        super().__init__()
        self.imagens, self.e, self.centro = imagens, None, QPointF(0.5, 0.5)
        self._ajustada = (None, None)
        self.andamento = None  # (posição, duração, tocando), com o vídeo aberto
        self._aperto = self._arraste = None
        self.setMinimumSize(160, 160)
        imagens.chegou.connect(self._chegou)

    def mostrar(self, e: Exibicao, centro: QPointF):
        self.e, self.centro = e, centro
        self.setCursor(Qt.CursorShape.OpenHandCursor if e.zoom else Qt.CursorShape.ArrowCursor if e.duracao is None
                       else Qt.CursorShape.PointingHandCursor)
        self.update()

    def _chegou(self, chave):
        if self.e and chave[1] == self.e.id and chave[0] != "mini":
            self.update()

    def area_ajustada(self) -> QRectF:
        """Onde a imagem inteira aparece, sem zoom."""
        area = QRectF(self.rect())
        if self.e.duracao is not None:
            area.adjust(0, MARGEM_VIDEO, 0, -MARGEM_VIDEO)
        t = QSizeF(self.e.tamanho).scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF(area.center().x() - t.width() / 2, area.center().y() - t.height() / 2, t.width(), t.height())

    def _tamanho_no_zoom(self) -> QSizeF:
        """Em pixels do monitor: 100% da maior foto comparada e nunca menos que o dobro da ajustada."""
        ajustada = tamanho_ajustado(self.e.tamanho, self.size() * self.devicePixelRatioF())
        lado = max(self.e.lado, 2 * max(ajustada.width(), ajustada.height()))
        return QSizeF(self.e.tamanho).scaled(lado, lado, Qt.AspectRatioMode.KeepAspectRatio)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(estilo.FUNDO))
        if self.e is None:
            return
        original = self.imagens.pegar("original", self.e.id) if self.e.zoom else None
        sem_original = original is not None and original.isNull()
        if sem_original:
            original = None
        im = original or self.imagens.pegar("grande", self.e.id)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if im is None:
            return
        if im.isNull():
            p.setPen(QColor(estilo.SUAVE))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Não foi possível abrir este item")
        else:
            self._desenhar(p, im, original is not None)
        self._sobrepor(p, sem_original)
        p.end()
        if not im.isNull():
            self.pintada.emit(("original" if original else "grande", self.e.id))

    def _desenhar(self, p: QPainter, im, original: bool):
        dpr = self.devicePixelRatioF()
        if self.e.zoom:
            t = self._tamanho_no_zoom()
            canto = QPointF(self.width() / 2 - self.centro.x() * t.width() / dpr,
                            self.height() / 2 - self.centro.y() * t.height() / dpr)
            # Só a parte à vista é desenhada, e sem suavizar quando cada ponto da foto é um do monitor.
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, not original or t.toSize() != im.size())
            p.drawImage(QRectF(canto, t / dpr), im)
            return
        destino = self.area_ajustada()
        area = (destino.size() * dpr).toSize()
        if self._ajustada[0] != (self.e.id, area):
            self._ajustada = ((self.e.id, area), im.scaled(
                area, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        pronta = self._ajustada[1]
        t = QSizeF(pronta.size()) / dpr
        p.drawImage(QRectF(destino.center().x() - t.width() / 2, destino.center().y() - t.height() / 2, t.width(), t.height()), pronta)

    def _sobrepor(self, p: QPainter, sem_original: bool):
        largura = estilo.etiqueta(p, 12, 12, [(self.e.legenda, estilo.TEXTO)])
        if self.e.marca:
            fica = self.e.marca == "fica"
            estilo.etiqueta(p, 20 + largura, 12, [("Fica" if fica else "Sai", estilo.SOBRE_COR)],
                            estilo.FICA if fica else estilo.SAI, estilo.ICONE_FICA if fica else estilo.ICONE_SAI)
        if self.e.duracao is not None:
            self._sobre_o_video(p)
        partes = list(self.e.indicadores)
        if sem_original:
            partes.append(("Original indisponível: versão reduzida", estilo.ALERTA))
        if partes:
            estilo.etiqueta(p, 12, self.height() - 40, partes)
        if self.e.destaque:
            p.setPen(QPen(QColor(estilo.DESTAQUE), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5))

    def _sobre_o_video(self, p: QPainter):
        if self.andamento is None:
            meio = self.area_ajustada().center()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#c0101010"))
            p.drawEllipse(meio, 34, 34)
            fonte = p.font()
            p.setPen(QColor(estilo.TEXTO))
            p.setFont(QFont(estilo.FONTE_ICONES, 20))
            p.drawText(QRectF(meio.x() - 34, meio.y() - 34, 68, 68), Qt.AlignmentFlag.AlignCenter, estilo.ICONE_TOCAR)
            p.setFont(fonte)
            return
        posicao, total, tocando = self.andamento
        texto = f"{tempo(posicao)} de {tempo(total)}" + ("" if tocando else "  ·  em pausa")
        x, y = 24 + estilo.etiqueta(p, 12, self.height() - 38, [(texto, estilo.TEXTO)]), self.height() - 26
        largura = self.width() - x - 16
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(estilo.BORDA))
        p.drawRoundedRect(QRectF(x, y, largura, 4), 2, 2)
        p.setBrush(QColor(estilo.DESTAQUE))
        p.drawRoundedRect(QRectF(x, y, largura * min(1, posicao / total) if total else 0, 4), 2, 2)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._aperto = self._arraste = e.position()

    def mouseMoveEvent(self, e):
        if self._arraste is None or not self.e.zoom:
            return
        d, t = (e.position() - self._arraste) * self.devicePixelRatioF(), self._tamanho_no_zoom()
        self._arraste = e.position()
        self.movida.emit(QPointF(min(1, max(0, self.centro.x() - d.x() / t.width())),
                                 min(1, max(0, self.centro.y() - d.y() / t.height()))))

    def mouseReleaseEvent(self, e):
        parado = self._aperto is not None and (e.position() - self._aperto).manhattanLength() < 6
        self._aperto = self._arraste = None
        if parado and self.e:
            self.clicada.emit(self.e.id)
