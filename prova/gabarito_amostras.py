"""Telas para julgar uma amostra de rostos e de nitidez. Precisam do gabarito dos grupos já feito.

Só leem a pasta. Cada resposta é salva na hora, e nunca aparece o que o programa decidiu.
Uso: python -m prova.gabarito_amostras rostos|nitidez PASTA
"""
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from prova.amostras import Respostas, amostra_de_pares, amostra_de_rostos
from prova.avaliacao import Gabarito, Preparada, preparar
from prova.gabarito import _rotulo, abrir
from relicario.calculo.composicao import principais
from relicario.tela import estilo
from relicario.tela.foto import Exibicao, Foto
from relicario.tela.imagens import Imagens, tamanho_ajustado

COR = {"rosto": estilo.FICA, "fundo": estilo.ALERTA, "nao": estilo.SAI}
RAIO = 0.012  # do marcador de rosto perdido, em proporção do lado maior

AJUDA_ROSTOS = (
    f"<b style='color:{COR['rosto']}'>Verde</b>: rosto de quem está na foto. "
    f"<b style='color:{COR['fundo']}'>Laranja</b>: desconhecido ao fundo. <b style='color:{COR['nao']}'>Vermelho</b>: não é rosto.<br>"
    "Tudo começa verde. <b>Clique</b> na caixa: vermelho &nbsp; <b>botão direito</b> na caixa: laranja &nbsp; "
    "repetir o clique volta ao verde<br><b>Clique fora das caixas</b>, no meio de um rosto sem caixa: marca um rosto perdido; clicar nele de novo tira<br>"
    "<b>Enter</b> confirma e avança &nbsp; <b>← →</b> andar &nbsp; <b>Fim</b> próxima sem resposta &nbsp; <b>O</b> abrir o arquivo")
REGRA_ROSTOS = ("Conta como rosto se dá para ver o rosto, mesmo de perfil, de óculos ou desfocado. De costas não conta. Marque como perdido só "
                "quem está na foto, e não desconhecidos ao fundo. Fotos, estátuas e desenhos de rostos não são rosto, nem caixa que pega só um pedaço dele. "
                "Duas caixas no mesmo rosto: deixe as duas verdes.")
AJUDA_NITIDEZ = (
    "Qual está mais nítida? &nbsp; <b>1</b> a da esquerda, muito &nbsp; <b>2</b> a da esquerda, um pouco &nbsp; <b>3</b> iguais &nbsp; "
    "<b>4</b> a da direita, um pouco &nbsp; <b>5</b> a da direita, muito &nbsp; <b>0</b> não dá para dizer<br>"
    "<b>Espaço</b> liga e desliga o zoom &nbsp; <b>arrastar</b> move as duas &nbsp; <b>Ctrl+arrastar</b> move só uma &nbsp; "
    "<b>← →</b> andar &nbsp; <b>Fim</b> próxima sem resposta")
REGRA_NITIDEZ = ("Julgue só a nitidez, com o zoom: os rostos de quem está na foto ou, sem pessoas, o assunto principal. "
                 "Expressão, luz e enquadramento não contam.")


class _Amostra(QWidget):
    """O que as duas telas têm em comum: a sequência, as respostas e as teclas de andar."""

    def __init__(self, p: Preparada, pasta: Path, nome: str, itens: list):
        super().__init__()
        self.p, self.pasta, self.itens, self.k = p, pasta, itens, 0
        self.arquivo = {i.id: i.arquivo for i in p.itens}
        self.imagens = Imagens(lambda tipo, id_: pasta / self.arquivo[id_] if tipo == "original" else p.miniatura(tipo, id_))
        self.respostas = Respostas(p.destino, nome)
        self.titulo = _rotulo(tamanho=12)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def chave(self, k: int) -> str:
        raise NotImplementedError

    def atualizar(self):
        raise NotImplementedError

    def _resumo(self) -> str:
        feitas = sum(self.chave(k) in self.respostas.dadas for k in range(len(self.itens)))
        fim = " · TUDO RESPONDIDO" if feitas == len(self.itens) else ""
        return f"{self.k + 1} de {len(self.itens)} · {feitas} respondidas{fim}"

    def ir(self, k: int):
        self.k = min(max(0, k), len(self.itens) - 1)
        self.atualizar()

    def proxima_sem_resposta(self):
        self.ir(next((k for k in range(len(self.itens)) if self.chave(k) not in self.respostas.dadas), len(self.itens) - 1))

    def keyPressEvent(self, e):
        if not self.itens:
            return
        if e.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.ir(self.k + (1 if e.key() == Qt.Key.Key_Right else -1))
        elif e.key() == Qt.Key.Key_End:
            self.proxima_sem_resposta()
        elif not e.isAutoRepeat():
            self.tecla(e.key())


class Marcador(QWidget):
    def __init__(self, imagens: Imagens):
        super().__init__()
        self.imagens, self.id, self.caixas, self.tipos, self.perdidos = imagens, None, [], [], []
        imagens.chegou.connect(lambda chave: self.update() if chave[1] == self.id else None)

    def mostrar(self, id_: str, caixas: list, tipos: list, perdidos: list):
        self.id, self.caixas, self.tipos, self.perdidos = id_, caixas, tipos, perdidos
        self.update()

    def _area(self) -> QRectF | None:
        im = self.imagens.pegar("grande", self.id) if self.id else None
        if im is None or im.isNull():
            return None
        t = tamanho_ajustado(im.size(), self.size())
        return QRectF((self.width() - t.width()) / 2, (self.height() - t.height()) / 2, t.width(), t.height())

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(estilo.PAINEL))
        if (a := self._area()) is None:
            return
        p.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
        p.drawImage(a, self.imagens.pegar("grande", self.id))
        for (x, y, w, h), tipo in zip(self.caixas, self.tipos):
            p.setPen(QPen(QColor(COR[tipo]), 2.5))
            p.drawRect(QRectF(a.x() + x * a.width(), a.y() + y * a.height(), w * a.width(), h * a.height()))
        r = RAIO * max(a.width(), a.height())
        for x, y in self.perdidos:
            meio = QPointF(a.x() + x * a.width(), a.y() + y * a.height())
            p.setPen(QPen(QColor(estilo.SOBRE_COR), 2))
            p.setBrush(QColor(COR["rosto"]))
            p.drawEllipse(meio, r, r)

    def mousePressEvent(self, e):
        a = self._area()
        if a is None or not a.contains(e.position()):
            return
        x, y = (e.position().x() - a.x()) / a.width(), (e.position().y() - a.y()) / a.height()
        direito = e.button() == Qt.MouseButton.RightButton
        razao = a.width() / a.height()
        perto = [m for m in self.perdidos if ((m[0] - x) * max(1, razao)) ** 2 + ((m[1] - y) * max(1, 1 / razao)) ** 2 < (2 * RAIO * max(razao, 1 / razao)) ** 2]
        dentro = [k for k, (cx, cy, w, h) in enumerate(self.caixas) if cx <= x <= cx + w and cy <= y <= cy + h]
        if perto:
            self.perdidos.remove(perto[0])
        elif dentro:
            k = min(dentro, key=lambda k: self.caixas[k][2] * self.caixas[k][3])  # a menor, se houver uma dentro da outra
            novo = "fundo" if direito else "nao"
            self.tipos[k] = "rosto" if self.tipos[k] == novo else novo
        elif not direito:
            self.perdidos.append([x, y])
        self.update()


class TelaRostos(_Amostra):
    def __init__(self, p: Preparada, amostra: list[dict], pasta: Path):
        super().__init__(p, pasta, "rostos", amostra)
        self.marcador = Marcador(self.imagens)
        l = QVBoxLayout(self)
        l.addWidget(self.titulo)
        l.addWidget(self.marcador, 1)
        l.addWidget(_rotulo(AJUDA_ROSTOS))
        l.addWidget(_rotulo(REGRA_ROSTOS, estilo.SUAVE))
        self.proxima_sem_resposta()

    def chave(self, k):
        return self.itens[k]["id"]

    def atualizar(self):
        if not self.itens:
            return self.titulo.setText("O gabarito dos grupos ainda não tem fotos.")
        foto = self.itens[self.k]
        r = self.respostas.dadas.get(foto["id"], {"tipos": ["rosto"] * len(foto["rostos"]), "perdidos": []})
        self.titulo.setText(f"Rostos · {self._resumo()} · caixas nesta foto: {len(foto['rostos'])}"
                            + (" · já respondida" if foto["id"] in self.respostas.dadas else ""))
        self.marcador.mostrar(foto["id"], [c["caixa"] for c in foto["rostos"]], list(r["tipos"]), [list(m) for m in r["perdidos"]])
        for f in self.itens[self.k + 1:self.k + 3]:
            self.imagens.pegar("grande", f["id"])

    def tecla(self, t):
        if t in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.respostas.dar(self.chave(self.k), {"tipos": self.marcador.tipos, "perdidos": self.marcador.perdidos})
            self.ir(self.k + 1)
        elif t == Qt.Key.Key_O:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.pasta / self.arquivo[self.chave(self.k)])))


class TelaNitidez(_Amostra):
    def __init__(self, p: Preparada, amostra: list[list[str]], pasta: Path):
        super().__init__(p, pasta, "nitidez", amostra)
        self.zoom, self.centros = False, [QPointF(0.5, 0.5)] * 2
        self.fotos = [Foto(self.imagens), Foto(self.imagens)]
        lado_a_lado = QHBoxLayout()
        for k, f in enumerate(self.fotos):
            lado_a_lado.addWidget(f, 1)
            f.movida.connect(lambda centro, k=k: self._mover(k, centro))
        l = QVBoxLayout(self)
        l.addWidget(self.titulo)
        l.addLayout(lado_a_lado, 1)
        l.addWidget(_rotulo(AJUDA_NITIDEZ))
        l.addWidget(_rotulo(REGRA_NITIDEZ, estilo.SUAVE))
        self.so_uma = False
        self.proxima_sem_resposta()

    def chave(self, k):
        return "|".join(self.itens[k])

    def ir(self, k):
        if self.itens:
            self.k = min(max(0, k), len(self.itens) - 1)
            self.centros = [self._centro(f) for f in self.itens[self.k]]
        self.atualizar()

    def _centro(self, id_: str) -> QPointF:
        """O zoom começa no maior rosto. Sem rosto, no meio."""
        m = self.p.medidas[id_]
        if not (rostos := principais(m["rostos"])):
            return QPointF(0.5, 0.5)
        x, y, w, h = max(rostos, key=lambda c: c[2] * c[3])
        e = 1600 / max(m["largura"], m["altura"])
        return QPointF((x + w / 2) / (m["largura"] * e), (y + h / 2) / (m["altura"] * e))

    def _mover(self, k: int, centro: QPointF):
        passo, self.centros[k] = centro - self.centros[k], centro
        if not self.so_uma:
            c = self.centros[1 - k] + passo
            self.centros[1 - k] = QPointF(min(1, max(0, c.x())), min(1, max(0, c.y())))
        self.atualizar()

    def atualizar(self):
        if not self.itens:
            return self.titulo.setText("O gabarito dos grupos ainda não tem grupos de fotos.")
        par, dada = self.itens[self.k], self.respostas.dadas.get(self.chave(self.k), "falta")
        nomes = {-2: "esquerda, muito", -1: "esquerda, um pouco", 0: "iguais", 1: "direita, um pouco", 2: "direita, muito", None: "não dá para dizer"}
        self.titulo.setText(f"Nitidez · {self._resumo()}" + (f" · sua resposta: {nomes[dada]}" if dada != "falta" else ""))
        tamanhos = [QSize(self.p.medidas[f]["largura"], self.p.medidas[f]["altura"]) for f in par]
        lado = max(max(t.width(), t.height()) for t in tamanhos)
        for foto, id_, t, centro, nome in zip(self.fotos, par, tamanhos, self.centros, ("Esquerda", "Direita")):
            foto.mostrar(Exibicao(id_, t, nome, None, zoom=self.zoom, lado=lado), centro)
        for proximo in self.itens[self.k + 1:self.k + 2]:
            for id_ in proximo:
                self.imagens.pegar("grande", id_)
                if self.zoom:
                    self.imagens.pegar("original", id_)

    def keyPressEvent(self, e):
        self.so_uma = e.key() == Qt.Key.Key_Control or bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier)
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key.Key_Control:
            self.so_uma = False

    def tecla(self, t):
        K = Qt.Key
        if t == K.Key_Space:
            self.zoom = not self.zoom
            self.atualizar()
        elif t == K.Key_0 or K.Key_1 <= t <= K.Key_5:
            self.respostas.dar(self.chave(self.k), None if t == K.Key_0 else t - K.Key_3)
            self.ir(self.k + 1)


def _preparar_rostos(pasta, avisar):
    p = preparar(pasta, avisar)
    return p, amostra_de_rostos(p, Gabarito(p.destino), pasta, avisar)


def _preparar_nitidez(pasta, avisar):
    p = preparar(pasta, avisar)
    return p, amostra_de_pares(p, Gabarito(p.destino))


TELAS = {"rostos": ("Amostra de rostos", _preparar_rostos, TelaRostos),
         "nitidez": ("Amostra de nitidez", _preparar_nitidez, TelaNitidez)}


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in TELAS:
        sys.exit(__doc__)
    abrir(sys.argv[2], *TELAS[sys.argv[1]])


if __name__ == "__main__":
    main()
