"""Cores, medidas e ícones da tela, em um só lugar (ADR 0006)."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QPainter, QPalette, QPen
from PySide6.QtWidgets import QAbstractButton, QApplication, QSizePolicy

FUNDO, PAINEL, REALCE, BORDA = "#1b1b1b", "#242424", "#333333", "#444444"
TEXTO, SUAVE, APAGADO = "#f0f0f0", "#a0a0a0", "#5c5c5c"
FICA, SAI, DESTAQUE, ALERTA = "#6ccb5f", "#ff7b72", "#4cc2ff", "#ffb74d"
SOBRE_COR = "#101010"  # texto e ícone sobre as cores acima
LARGURA_PAINEL, LADO_MINI, VAO_MINI = 232, 92, 10

FONTE, FONTE_ICONES = "Segoe UI", "Segoe Fluent Icons"  # as do Windows 11
ICONE_FICA, ICONE_SAI, ICONE_TOCAR = "\ue73e", "\ue711", "\ue768"
TRACOS = {  # os mesmos ícones onde a fonte não existe, como no Linux; de -1 a 1
    ICONE_FICA: [[(-0.8, 0.05), (-0.25, 0.6), (0.8, -0.5)]],
    ICONE_SAI: [[(-0.65, -0.65), (0.65, 0.65)], [(-0.65, 0.65), (0.65, -0.65)]],
    ICONE_TOCAR: [[(-0.5, -0.8), (0.8, 0), (-0.5, 0.8), (-0.5, -0.8)]],
}


def aplicar(app: QApplication):
    app.setStyle("windows11")
    app.setFont(QFont(FONTE, 10))
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    paleta = app.palette()
    paleta.setColor(QPalette.ColorRole.Window, QColor(FUNDO))
    paleta.setColor(QPalette.ColorRole.WindowText, QColor(TEXTO))
    app.setPalette(paleta)


def icone(p: QPainter, area: QRectF, qual: str, tamanho: int, cor: str):
    """No meio da área. tamanho: em pontos, como o das letras."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if QFontDatabase.hasFamily(FONTE_ICONES):
        p.setPen(QColor(cor))
        p.setFont(QFont(FONTE_ICONES, tamanho))
        p.drawText(area, Qt.AlignmentFlag.AlignCenter, qual)
    else:
        meio, raio = area.center(), tamanho * 0.6
        p.setPen(QPen(QColor(cor), max(1.4, tamanho * 0.13), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        for traco in TRACOS[qual]:
            p.drawPolyline([meio + QPointF(x, y) * raio for x, y in traco])
    p.restore()


def largura_etiqueta(p: QPainter, partes: list[tuple[str, str]], simbolo="") -> float:
    m = QFontMetricsF(p.font())
    return sum(m.horizontalAdvance(t) for t, _ in partes) + 12 * (len(partes) - 1) + 20 + (20 if simbolo else 0)


def etiqueta(p: QPainter, x: float, y: float, partes: list[tuple[str, str]], fundo="#c0101010", simbolo="") -> float:
    """Texto curto sobre a foto. partes: (texto, cor). Devolve a largura."""
    m = QFontMetricsF(p.font())
    larguras = [m.horizontalAdvance(t) for t, _ in partes]
    total = largura_etiqueta(p, partes, simbolo)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(fundo))
    p.drawRoundedRect(QRectF(x, y, total, 28), 6, 6)
    cursor = x + 10
    if simbolo:
        icone(p, QRectF(cursor, y, 16, 28), simbolo, 9, partes[0][1])
        cursor += 20
    for (texto, cor), largura in zip(partes, larguras):
        p.setPen(QColor(cor))
        p.drawText(QRectF(cursor, y, largura + 2, 28), Qt.AlignmentFlag.AlignVCenter, texto)
        cursor += largura + 12
    return total


class Botao(QAbstractButton):
    """Nome à esquerda e tecla à direita. Não recebe foco: o teclado é sempre da revisão."""

    def __init__(self, texto: str, tecla: str = "", principal=False, alternavel=False):
        super().__init__()
        self.setText(texto)
        self.tecla, self.altura = tecla, 38 if principal else 28
        self.enfase = "cheio" if principal else ""
        self.setCheckable(alternavel)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(f"{texto} ({tecla})" if tecla else texto)

    def enfatizar(self, enfase: str):
        """enfase: "cheio", "contorno" ou "". O tamanho não muda."""
        self.enfase = enfase
        self.update()

    def sizeHint(self) -> QSize:
        m = self.fontMetrics()
        largura = m.horizontalAdvance(self.text()) + 24 + (m.horizontalAdvance(self.tecla) + 24 if self.tecla else 0)
        return QSize(largura, self.altura)

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cheio = self.enfase == "cheio"
        ativo, sobre = self.isEnabled(), self.underMouse() and self.isEnabled()
        fundo = (DESTAQUE if ativo else REALCE) if cheio else REALCE if sobre or self.isChecked() else None
        if fundo:
            cor = QColor(fundo)
            p.setBrush(cor.lighter(112) if cheio and sobre else cor)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 1, 0, -1), 5, 5)
        if self.enfase == "contorno" and ativo:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QColor(DESTAQUE))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5), 5, 5)
        texto = APAGADO if not ativo else SOBRE_COR if cheio else DESTAQUE if self.isChecked() else TEXTO
        p.setPen(QColor(texto))
        dentro = QRectF(self.rect()).adjusted(12, 0, -12, 0)
        p.drawText(dentro, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        p.setPen(QColor(APAGADO if not ativo else SOBRE_COR if cheio else SUAVE))
        p.drawText(dentro, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self.tecla)
