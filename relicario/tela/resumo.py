"""Conferência antes do envio e fim da revisão: quantos ficam, quantos saem, espaço e miniaturas do que sai."""
from html import escape

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QScrollArea, QVBoxLayout, QWidget

from relicario.revisao import Revisao
from relicario.tela import estilo
from relicario.tela.estilo import Botao
from relicario.tela.imagens import Imagens
from relicario.tela.textos import Cartao, espaco, fotos_e_videos, quantos, tempo

LADO, PASSO, TITULO = 132, 142, 40


class Grade(QWidget):
    """Miniaturas em seções, uma por dia. Só desenha, e só lê, o que está à vista."""
    escolhida = Signal(str)

    def __init__(self, secoes: list[tuple[str, list[str]]], legendas: dict[str, str], sozinhos: set[str],
                 imagens: Imagens):
        """sozinhos: os que levam a marca de que nada fica no lugar deles."""
        super().__init__()
        self.secoes, self.legendas, self.sozinhos, self.imagens = secoes, legendas, sozinhos, imagens
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Clique para voltar a este item na revisão")
        imagens.chegou.connect(self._chegou)

    def _chegou(self, chave):
        if chave[0] == "mini":
            self.update()

    def _colunas(self) -> int:
        return max(1, (self.width() - 20) // PASSO)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, largura: int) -> int:
        n = max(1, (largura - 20) // PASSO)
        return sum(TITULO + -(-len(ids) // n) * PASSO for _, ids in self.secoes) + 10

    def sizeHint(self) -> QSize:
        return QSize(800, self.heightForWidth(800))

    def resizeEvent(self, _):
        self.setMinimumHeight(self.heightForWidth(self.width()))

    def areas(self):
        """(título, None, área) e (None, id, área)."""
        n, y = self._colunas(), 0
        for titulo, ids in self.secoes:
            yield titulo, None, QRectF(20, y, self.width() - 40, TITULO)
            y += TITULO
            for k, f in enumerate(ids):
                yield None, f, QRectF(20 + k % n * PASSO, y + k // n * PASSO, LADO, LADO)
            y += -(-len(ids) // n) * PASSO

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
        visivel = QRectF(e.rect())
        for titulo, f, a in self.areas():
            if not a.intersects(visivel):
                continue
            p.setPen(QColor(estilo.TEXTO))
            if titulo:
                p.setFont(QFont(estilo.FONTE, 11, QFont.Weight.DemiBold))
                p.drawText(a, Qt.AlignmentFlag.AlignVCenter, titulo)
                continue
            im = self.imagens.pegar("mini", f)
            if im is None or im.isNull():
                p.fillRect(a, QColor(estilo.REALCE))
            else:
                lado = min(im.width(), im.height())
                p.drawImage(a, im, QRectF((im.width() - lado) / 2, (im.height() - lado) / 2, lado, lado))
            p.setFont(QFont(estilo.FONTE, 8))
            faixa = QRectF(a.x(), a.bottom() - 20, a.width(), 20)
            p.fillRect(faixa, QColor("#c0101010"))
            p.drawText(faixa.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, self.legendas[f])
            if f in self.sozinhos:
                p.setPen(QPen(QColor(estilo.FUNDO), 2))
                p.setBrush(QColor(estilo.ALERTA))
                p.drawEllipse(QRectF(a.right() - 17, a.y() + 5, 12, 12))

    def mouseReleaseEvent(self, e):
        for _, f, a in self.areas():
            if f and a.contains(e.position()):
                return self.escolhida.emit(f)


class TelaResumo(QWidget):
    voltar = Signal()
    abrir_item = Signal(str)
    confirmado = Signal()

    def __init__(self, revisao: Revisao, imagens: Imagens, impedimento: str | None, onedrive: bool,
                 distantes: tuple[int, int] = (0, 0)):
        """distantes: (quantos, bytes) dos descartes que estão só na nuvem."""
        super().__init__()
        self.descartes, self.enviando = revisao.descartes(), False
        self.pode = bool(self.descartes) and impedimento is None
        itens = revisao.itens
        saem, sozinhos = {d.id for d in self.descartes}, {d.id for d in self.descartes if not d.ficam}
        dias: dict[str, list[str]] = {}  # na ordem da revisão: um grupo que passa da meia-noite não se divide
        for u in revisao.unidades:
            if fs := [f for f in u.itens if f in saem]:
                dias.setdefault(u.titulo, []).extend(fs)
        feitas, total, liberar = revisao.progresso()
        n, ficam = len(self.descartes), revisao.ficam()
        self.o_que_sai = fotos_e_videos([itens[d.id].tipo for d in self.descartes])

        titulo = QLabel("Aplicar decisões" if feitas < total else "Revisão concluída" if n
                        else "Revisão concluída: tudo fica")
        titulo.setStyleSheet("font-size:24px; font-weight:600")
        detalhe = [f"<span style='font-size:17px'>{quantos(ficam, 'fica', 'ficam')}, {quantos(n, 'sai', 'saem')} ({espaco(liberar)}). "
                   "Nenhum arquivo desta lista foi alterado ainda.</span>" if n else "Não há nada a enviar à Lixeira."]
        if feitas < total:
            detalhe.append(f"{quantos(total - feitas, 'unidade ainda pendente', 'unidades ainda pendentes')}: "
                           "o que não foi concluído não entra aqui.")
        if n:
            detalhe.append("O espaço só é liberado quando você esvaziar a Lixeira do Windows.")
        alertas = [impedimento] if impedimento and n else []
        if onedrive and n:
            alertas.append("Esta pasta está no OneDrive: o que sair daqui some também na nuvem e para quem a compartilha. "
                           "Lá, o espaço só é liberado ao esvaziar também a lixeira do OneDrive, no site.")
        self.baixar = n and distantes[0]
        if self.baixar:
            alertas.append(f"{quantos(distantes[0], 'arquivo está', 'arquivos estão')} só na nuvem. O programa baixa antes "
                           f"({espaco(distantes[1])}), para que passem também pela Lixeira do Windows.")
        texto = QLabel("<br>".join(detalhe) + "".join(
            f"<br><span style='color:{estilo.ALERTA}'>{escape(a)}</span>" for a in alertas))
        texto.setTextFormat(Qt.TextFormat.RichText)
        texto.setWordWrap(True)

        self.enviar = Botao(f"Enviar {self.o_que_sai} à Lixeira", "Enter", principal=True)
        self.enviar.setEnabled(self.pode)
        self.enviar.setVisible(bool(n))
        self.enviar.clicked.connect(self.pedir)
        self.sair = Botao("Voltar à revisão", "Esc")
        self.sair.clicked.connect(self.voltar)
        self.andamento, self.barra = QLabel(), QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedWidth(260)
        self.barra.hide()
        botoes = QHBoxLayout()
        for w in (self.enviar, self.sair, self.barra, self.andamento):
            botoes.addWidget(w)
        botoes.addStretch()

        nota = QLabel(f"<span style='color:{estilo.ALERTA}'>●</span> Nada fica no lugar: avulsa ou grupo que sai inteiro "
                      f"({len(sozinhos)})")
        nota.setStyleSheet(f"color:{estilo.SUAVE}")
        nota.setVisible(bool(sozinhos))

        self.grade = Grade([(f"{dia}: {quantos(len(fs), 'sai', 'saem')}", fs) for dia, fs in dias.items()],
                           {f: (f"{itens[f].hora:%d/%m %H:%M:%S}" if itens[f].hora else "Sem data")
                            + (f"  ·  {tempo(revisao.medidas[f]['duracao'])}" if itens[f].tipo == "video" else "")
                            for f in saem},
                           sozinhos, imagens)
        self.grade.escolhida.connect(lambda f: None if self.enviando else self.abrir_item.emit(f))
        self.rolagem = QScrollArea()
        self.rolagem.setWidgetResizable(True)
        self.rolagem.setFrameShape(QScrollArea.Shape.NoFrame)
        self.rolagem.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rolagem.setWidget(self.grade)
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        cabeca = QVBoxLayout()
        cabeca.setContentsMargins(20, 18, 20, 10)
        cabeca.setSpacing(12)
        cabeca.addWidget(titulo)
        cabeca.addWidget(texto)
        cabeca.addLayout(botoes)
        cabeca.addWidget(nota)
        l.addLayout(cabeca)
        l.addWidget(self.rolagem, 1)
        self.cartao = Cartao(self)
        self.cartao.sim.clicked.connect(self._confirmar)
        self.cartao.nao.clicked.connect(self.cartao.hide)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def pedir(self):
        if self.pode and not self.enviando:
            self.cartao.abrir(f"<h3>Enviar {self.o_que_sai} à Lixeira?</h3>"
                              "Para desfazer, restaure pela Lixeira do Windows.", "Enviar à Lixeira")

    def _confirmar(self):
        if self.pode and not self.enviando:
            self.cartao.hide()
            self.enviando = True
            self.enviar.setEnabled(False)
            self.sair.setText("Parar")
            self.sair.updateGeometry()
            self.barra.setRange(0, 0)
            self.barra.show()
            self.andamento.setText("Baixando do OneDrive" if self.baixar else "Testando a lixeira")
            self.confirmado.emit()

    def avancar(self, feitos: int, total: int):
        self.barra.setRange(0, total)
        self.barra.setValue(feitos)
        self.andamento.setText(f"{feitos} de {total}")

    def keyPressEvent(self, e):
        K, barra = Qt.Key, self.rolagem.verticalScrollBar()
        rolar = {K.Key_Down: PASSO, K.Key_Up: -PASSO, K.Key_PageDown: self.rolagem.height() - PASSO,
                 K.Key_PageUp: PASSO - self.rolagem.height(), K.Key_Home: -barra.maximum(), K.Key_End: barra.maximum()}
        if e.key() in rolar:
            barra.setValue(barra.value() + rolar[e.key()])
        elif e.isAutoRepeat():  # segurar Enter não pode confirmar o envio
            return
        elif e.key() == K.Key_Escape:
            self.cartao.hide() if self.cartao.isVisible() else self.voltar.emit()
        elif e.key() in (K.Key_Return, K.Key_Enter):
            self._confirmar() if self.cartao.isVisible() else self.pedir()
        else:
            super().keyPressEvent(e)
