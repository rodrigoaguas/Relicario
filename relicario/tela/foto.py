"""Uma foto na tela, ajustada à área ou em zoom, ou a miniatura de um vídeo."""
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, QSizeF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from relicario.tela import estilo
from relicario.tela.imagens import Imagens, tamanho_ajustado
from relicario.tela.textos import tempo, velocidade

MARGEM_VIDEO = 48  # em cima, a legenda; embaixo, o andamento: nada pode ficar sobre o vídeo que toca
PASSO_RODA = 1.25  # quanto cada passo da rodinha aproxima ou afasta
APROXIMACAO_MAXIMA = 2.0  # o dobro do zoom da tecla Z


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
    aproximada = Signal(float, QPointF)  # nova aproximação (0 volta à foto inteira) e novo centro
    clicada = Signal(str)
    posicionada = Signal(float)  # ponto do vídeo escolhido na barra, de 0 a 1
    velocidade_clicada = Signal()
    pintada = Signal(object)   # (tipo da imagem, id), quando a foto certa aparece

    def __init__(self, imagens: Imagens):
        super().__init__()
        self.imagens, self.e, self.centro = imagens, None, QPointF(0.5, 0.5)
        self.aproximacao = 1.0  # vezes o zoom da tecla Z
        self._ajustada = (None, None)
        self.andamento = None  # (posição, duração, tocando, velocidade), com o vídeo aberto
        self._barra = self._velocidade = QRectF()  # onde foram desenhadas
        self._aperto = self._arraste = None
        self._na_barra = False  # arrastando a posição do vídeo
        self.setMinimumSize(160, 160)
        imagens.chegou.connect(self._chegou)

    def mostrar(self, e: Exibicao, centro: QPointF, aproximacao: float = 1.0):
        self.e, self.centro, self.aproximacao = e, centro, aproximacao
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

    def _lados(self) -> tuple[float, float]:
        """Lado maior da foto, em pixels do monitor: ajustada à área e no zoom da tecla Z.
        O zoom é 100% da maior foto comparada e nunca menos que o dobro da ajustada."""
        t = tamanho_ajustado(self.e.tamanho, self.size() * self.devicePixelRatioF())
        ajustada = max(t.width(), t.height())
        return ajustada, max(self.e.lado, 2 * ajustada)

    def _tamanho_no_zoom(self) -> QSizeF:
        """Em pixels do monitor. Nunca menor que a ajustada."""
        ajustada, zoom = self._lados()
        lado = max(ajustada, zoom * self.aproximacao)
        return QSizeF(self.e.tamanho).scaled(lado, lado, Qt.AspectRatioMode.KeepAspectRatio)

    def _precisa_do_original(self) -> bool:
        """Na aproximação leve da rodinha, a versão reduzida basta: evita abrir o arquivo inteiro à toa."""
        if not self.e.zoom or self.aproximacao >= 1:
            return self.e.zoom
        reduzida = self.imagens.pegar("grande", self.e.id)
        return reduzida is not None and self._tamanho_no_zoom().width() > reduzida.width()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(estilo.FUNDO))
        if self.e is None:
            return
        original = self.imagens.pegar("original", self.e.id) if self._precisa_do_original() else None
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
            estilo.icone(p, QRectF(meio.x() - 34, meio.y() - 34, 68, 68), estilo.ICONE_TOCAR, 20, estilo.TEXTO)
            return
        posicao, total, tocando, rapidez = self.andamento
        texto = f"{tempo(posicao)} de {tempo(total)}" + ("" if tocando else "  ·  em pausa")
        y = self.height() - 38
        x = 30 + estilo.etiqueta(p, 12, y, [(texto, estilo.TEXTO)])
        partes = [(velocidade(rapidez), estilo.TEXTO if rapidez == 1 else estilo.DESTAQUE), ("L", estilo.SUAVE)]
        lado = estilo.largura_etiqueta(p, partes)
        self._velocidade = QRectF(self.width() - 12 - lado, y, lado, 28)
        estilo.etiqueta(p, self._velocidade.x(), y, partes, estilo.REALCE)
        self._barra = QRectF(x, y + 12, max(0, self._velocidade.x() - 18 - x), 4)
        feito = self._barra.width() * min(1, posicao / total) if total else 0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(estilo.BORDA))
        p.drawRoundedRect(self._barra, 2, 2)
        p.setBrush(QColor(estilo.DESTAQUE))
        p.drawRoundedRect(QRectF(x, y + 12, feito, 4), 2, 2)
        p.drawEllipse(QPointF(x + feito, y + 14), 7, 7)

    def _posicionar(self, x: float):
        if self.andamento and self._barra.width():
            self.posicionada.emit(min(1, max(0, (x - self._barra.x()) / self._barra.width())))

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if self.andamento and self._velocidade.contains(e.position()):
            self.velocidade_clicada.emit()
        elif self.andamento and self._barra.adjusted(-9, -14, 9, 20).contains(e.position()):  # a barra é fina: vale também em volta
            self._na_barra = True
            self._posicionar(e.position().x())
        else:
            self._aperto = self._arraste = e.position()

    def mouseMoveEvent(self, e):
        if self._na_barra:
            return self._posicionar(e.position().x())
        if self._arraste is None or not self.e.zoom:
            return
        d, t = (e.position() - self._arraste) * self.devicePixelRatioF(), self._tamanho_no_zoom()
        self._arraste = e.position()
        self.movida.emit(QPointF(min(1, max(0, self.centro.x() - d.x() / t.width())),
                                 min(1, max(0, self.centro.y() - d.y() / t.height()))))

    def wheelEvent(self, e):
        """Aproxima ou afasta mantendo sob o ponteiro o mesmo ponto da foto."""
        passos = e.angleDelta().y() / 120
        if not passos or self.e is None or self.e.duracao is not None:
            return
        ajustada, zoom = self._lados()
        antes = self._tamanho_no_zoom() if self.e.zoom else self.area_ajustada().size() * self.devicePixelRatioF()
        atual = max(self.aproximacao, ajustada / zoom) if self.e.zoom else ajustada / zoom
        nova = min(APROXIMACAO_MAXIMA, atual * PASSO_RODA ** passos)
        if nova <= ajustada / zoom * 1.001:
            if self.e.zoom:
                self.aproximada.emit(0, QPointF(0.5, 0.5))
            return
        depois = QSizeF(self.e.tamanho).scaled(zoom * nova, zoom * nova, Qt.AspectRatioMode.KeepAspectRatio)
        ponteiro = (e.position() - QPointF(self.width() / 2, self.height() / 2)) * self.devicePixelRatioF()
        area, centro = QSizeF(self.size()) * self.devicePixelRatioF(), self.centro if self.e.zoom else QPointF(0.5, 0.5)

        def eixo(c, p, t0, t1, a):
            # Ao afastar, a foto volta ao meio aos poucos, sem deixar fundo vazio de um lado só.
            folga = 0.5 if passos > 0 else max(0, 0.5 - a / 2 / t1)
            return min(0.5 + folga, max(0.5 - folga, c + p / t0 - p / t1))

        self.aproximada.emit(nova, QPointF(eixo(centro.x(), ponteiro.x(), antes.width(), depois.width(), area.width()),
                                           eixo(centro.y(), ponteiro.y(), antes.height(), depois.height(), area.height())))

    def mouseReleaseEvent(self, e):
        parado = self._aperto is not None and (e.position() - self._aperto).manhattanLength() < 6
        self._aperto = self._arraste = None
        self._na_barra = False
        if parado and self.e:
            self.clicada.emit(self.e.id)
