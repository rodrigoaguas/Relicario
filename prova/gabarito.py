"""Tela para montar, às cegas, os grupos que servem de gabarito. Nunca mostra o que o programa propôs.

Não envia nada à Lixeira e só lê a pasta. As decisões são salvas na hora: dá para parar e continuar depois.
Uso: python -m prova.gabarito PASTA
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from PySide6.QtCore import QLockFile, QPointF, QRectF, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PySide6.QtWidgets import QApplication, QGridLayout, QLabel, QSizePolicy, QStackedLayout, QVBoxLayout, QWidget

from prova.avaliacao import Gabarito, Item, Preparada, preparar
from relicario.leva import video
from relicario.tela import estilo
from relicario.tela.imagens import Imagens, tamanho_ajustado

RECENTES, PARECIDOS, PARECIDO_MIN = 5, 3, 0.8
LINHAS = 6  # grupos por página na conferência
REGRA = ("Mesmo grupo: tentativas de fazer a mesma foto, das quais você escolheria uma ou algumas. Expressão, olhos, foco, luz e "
         "pequenas mudanças de pose não separam. Mudou quem está na foto, o enquadramento ou a intenção: é outro grupo.")
TECLAS = ("<b>J</b> mesmo grupo da esquerda &nbsp; <b>N</b> grupo novo &nbsp; <b>1 a 8</b> outro grupo &nbsp; <b>D</b> dúvida &nbsp; "
          "<b>← →</b> andar &nbsp; <b>Fim</b> próxima sem decisão &nbsp; <b>O</b> abrir o arquivo &nbsp; <b>Ctrl+Z</b> desfazer &nbsp; "
          "<b>V</b> conferir<br>Para corrigir: <b>S</b> separa daqui em diante &nbsp; <b>Ctrl+J</b> ou <b>Ctrl+1 a 8</b> leva o grupo inteiro")


def quadros_dos_videos(p: Preparada, pasta: Path, avisar):
    """Uma imagem por vídeo, com o começo, o meio e o fim lado a lado."""
    (p.destino / "quadros").mkdir(exist_ok=True)
    faltam = [i for i in p.itens if i.tipo == "video" and not _quadros(p, i.id).exists()]

    def fazer(i: Item):
        caminho = pasta / i.arquivo
        qs = [Image.fromarray(q) for q in video.quadros(caminho, video.ler_dados(caminho)["duracao"])[0]]
        for q in qs:
            q.thumbnail((640, 640))
        im = Image.new("RGB", (sum(q.width for q in qs) + 8 * (len(qs) - 1), max(q.height for q in qs)))
        x = 0
        for q in qs:
            im.paste(q, (x, 0))
            x += q.width + 8
        parcial = _quadros(p, i.id).with_suffix(".parcial")
        im.save(parcial, "JPEG", quality=88)
        parcial.replace(_quadros(p, i.id))
    with ThreadPoolExecutor(3) as fila:
        for n, _ in enumerate(fila.map(fazer, faltam), 1):
            avisar("Preparando os vídeos", n, len(faltam))


def _quadros(p: Preparada, id_: str) -> Path:
    return p.destino / "quadros" / f"{id_}.jpg"


def assinaturas(p: Preparada) -> np.ndarray:
    """Imagem reduzida a 16x16. Só acha cópias e fotos quase iguais, sem usar os modelos que serão avaliados."""
    linhas = []
    for i in p.itens:
        with Image.open(p.miniatura("mini", i.id)) as im:
            im.draft("L", (32, 32))
            a = np.asarray(im.convert("L").resize((16, 16)), np.float32).ravel()
        a = a - a.mean()
        linhas.append(a / (np.linalg.norm(a) or 1))
    return np.stack(linhas) if linhas else np.zeros((0, 256), np.float32)


class Interrompida(Exception):
    pass


def preparar_tudo(pasta: Path, avisar) -> tuple[Preparada, np.ndarray]:
    p = preparar(pasta, avisar)
    quadros_dos_videos(p, pasta, avisar)
    avisar("Abrindo", 0, 0)
    return p, assinaturas(p)


class Preparo(QThread):
    andamento = Signal(str, int, int)
    pronta = Signal(object)
    falhou = Signal(str)

    def __init__(self, pasta: Path, fazer):
        super().__init__()
        self.pasta, self.fazer, self.cancelar = pasta, fazer, False

    def _avisar(self, *a):
        if self.cancelar:
            raise Interrompida
        self.andamento.emit(*a)

    def run(self):
        try:
            self.pronta.emit(self.fazer(self.pasta, self._avisar))
        except Interrompida:
            pass
        except Exception as e:
            self.falhou.emit(f"Não foi possível preparar a pasta: {e}")


class Fita(QWidget):
    """Uma ou mais imagens lado a lado. Encolhem para caber todas."""
    clicada = Signal(str)

    def __init__(self, imagens: Imagens, tipo="mini"):
        super().__init__()
        self.imagens, self.tipo, self.ids, self.legendas, self.cor, self.atual = imagens, tipo, [], [], "", None
        imagens.chegou.connect(lambda chave: self.update() if chave[1] in self.ids else None)

    def mostrar(self, ids: list[str], legendas: list[str] = (), cor="", atual: str | None = None):
        self.ids, self.legendas, self.cor, self.atual = ids, list(legendas), cor, atual
        self.update()

    def _celulas(self) -> list[QRectF]:
        if self.tipo != "mini":
            return [QRectF(self.rect())]
        lado = min(self.height() * 1.25, self.width() / max(1, len(self.ids)))
        return [QRectF(k * lado, 0, lado, self.height()) for k in range(len(self.ids))]

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(estilo.PAINEL))
        dpr = self.devicePixelRatioF()
        for k, (id_, r) in enumerate(zip(self.ids, self._celulas())):
            texto = self.legendas[k] if k < len(self.legendas) else ""
            area = r.adjusted(4, 4, -4, -26 if texto else -4)
            im = self.imagens.pegar(self.tipo, id_)
            if im is None and self.tipo != "mini":
                im = self.imagens.pegar("mini", id_)
            if im is not None and im.isNull():
                p.setPen(QColor(estilo.ALERTA))
                p.drawText(area, Qt.AlignmentFlag.AlignCenter, "Não abriu")
            elif im is not None:
                t = tamanho_ajustado(im.size(), (area.size() * dpr).toSize())
                im = im.scaled(t, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
                im.setDevicePixelRatio(dpr)
                w, h = t.width() / dpr, t.height() / dpr
                canto = QPointF(area.center().x() - w / 2, area.center().y() - h / 2)
                p.drawImage(canto, im)
                if id_ == self.atual or self.cor:
                    p.setPen(QPen(QColor(estilo.DESTAQUE if id_ == self.atual else self.cor), 3))
                    p.drawRect(QRectF(canto.x(), canto.y(), w, h))
            if texto:
                p.setPen(QColor(estilo.TEXTO))
                p.drawText(QRectF(r.x(), r.bottom() - 24, r.width(), 22), Qt.AlignmentFlag.AlignCenter, texto)

    def mousePressEvent(self, e):
        for id_, r in zip(self.ids, self._celulas()):
            if r.contains(e.position()):
                return self.clicada.emit(id_)


def _rotulo(texto="", cor=estilo.TEXTO, tamanho=10) -> QLabel:
    r = QLabel(texto)
    r.setWordWrap(True)
    r.setStyleSheet(f"color: {cor}; font-size: {tamanho}pt")
    r.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
    return r


def intervalo(a: Item, b: Item) -> str:
    if not a.hora or not b.hora:
        return "sem data para comparar"
    s = abs((b.hora - a.hora).total_seconds())
    tempo = (f"{s:.0f} s" if s < 120 else f"{s / 60:.0f} min" if s < 7200 else f"{s / 3600:.0f} h" if s < 172800
             else f"{s / 86400:.0f} dias")
    return tempo + (" depois" if a.aparelho == b.aparelho else " de diferença, em outro aparelho")


class Tela(QWidget):
    def __init__(self, p: Preparada, assinatura: np.ndarray, pasta: Path):
        super().__init__()
        self.p, self.pasta, self.itens = p, pasta, p.itens
        self.g = Gabarito(p.destino)
        self.indice = {i.id: k for k, i in enumerate(p.itens)}
        self.iguais = assinatura @ assinatura.T
        self.imagens = Imagens(lambda tipo, id_: _quadros(p, id_) if tipo == "grande" and self.itens[self.indice[id_]].tipo == "video"
                               else p.miniatura(tipo, id_))
        self.k, self.pagina, self.candidatos, self.ref = 0, 0, [], None

        self.titulo, self.lt, self.rt = _rotulo(tamanho=12), _rotulo(cor=estilo.SUAVE), _rotulo(cor=estilo.DESTAQUE)
        self.esquerda, self.direita = Fita(self.imagens, "grande"), Fita(self.imagens, "grande")
        self.grupo_ref, self.grupo_atual, self.outros = Fita(self.imagens), Fita(self.imagens), Fita(self.imagens)
        self.le, self.ld = _rotulo(cor=estilo.SUAVE), _rotulo(cor=estilo.SUAVE)
        rotular = QWidget()
        l = QGridLayout(rotular)
        l.setSpacing(6)
        for linha, (a, b) in enumerate(((self.lt, self.rt), (self.esquerda, self.direita), (self.le, self.ld),
                                        (self.grupo_ref, self.grupo_atual))):
            l.addWidget(a, linha, 0)
            l.addWidget(b, linha, 1)
        l.addWidget(_rotulo("Outros grupos: os mais recentes e, no fim, os que têm uma imagem quase igual", estilo.SUAVE), 4, 0, 1, 2)
        l.addWidget(self.outros, 5, 0, 1, 2)
        l.addWidget(_rotulo(TECLAS), 6, 0, 1, 2)
        l.addWidget(_rotulo(REGRA, estilo.SUAVE), 7, 0, 1, 2)
        l.setRowStretch(1, 1)
        for f in (self.grupo_ref, self.grupo_atual):
            f.setFixedHeight(84)
        self.outros.setFixedHeight(124)

        conferir = QWidget()
        lc = QVBoxLayout(conferir)
        self.fitas = [(_rotulo(cor=estilo.SUAVE), Fita(self.imagens)) for _ in range(LINHAS)]
        for r, f in self.fitas:
            lc.addWidget(r)
            lc.addWidget(f, 1)
            f.clicada.connect(self._abrir)
        lc.addWidget(_rotulo("<b>← →</b> página &nbsp; <b>clique</b> abre a imagem para corrigir &nbsp; <b>V</b> volta"))
        for f in (self.grupo_ref, self.grupo_atual, self.outros):
            f.clicada.connect(self._abrir)

        self.telas = QStackedLayout()
        self.telas.addWidget(rotular)
        self.telas.addWidget(conferir)
        fora = QVBoxLayout(self)
        fora.addWidget(self.titulo)
        fora.addLayout(self.telas, 1)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._proxima_sem_decisao()

    # ---- o que mostrar ----

    def _anteriores(self) -> list[Item]:
        """Os já decididos do mesmo tipo, do mais perto para o mais longe."""
        x = self.itens[self.k]
        return [i for i in reversed(self.itens[:self.k]) if i.tipo == x.tipo and i.id in self.g.grupo]

    def _escolher_candidatos(self):
        x, antes = self.itens[self.k], self._anteriores()
        self.ref = next((i for i in antes if i.aparelho == x.aparelho), antes[0] if antes else None)
        usados = {self.g.grupo[self.ref.id]} if self.ref else set()
        self.candidatos = []  # (grupo, item que o representa)

        def acrescentar(itens, limite):
            for i in itens:
                if len(self.candidatos) >= limite:
                    break
                if (g := self.g.grupo[i.id]) not in usados:
                    usados.add(g)
                    self.candidatos.append((g, i.id))
        acrescentar(antes, RECENTES)
        notas = self.iguais[self.k]
        parecidos = [self.itens[j] for j in np.argsort(-notas) if notas[j] >= PARECIDO_MIN and j != self.k
                     and self.itens[j].tipo == x.tipo and self.itens[j].id in self.g.grupo]
        acrescentar(parecidos, len(self.candidatos) + PARECIDOS)

    def atualizar(self):
        n, feitos = len(self.itens), len(self.g.grupo)
        if not n:
            return self.titulo.setText("Não há fotos nem vídeos analisáveis nesta pasta.")
        resumo = f"{feitos} de {n} decididos ({100 * feitos // n}%) · {len(self.g.duvidas)} em dúvida"
        if self.telas.currentIndex():
            return self._atualizar_conferencia(resumo)
        self._escolher_candidatos()
        x, grupo = self.itens[self.k], self.g.grupo
        nome = "Foto" if x.tipo == "foto" else "Vídeo (começo, meio e fim)"
        self.titulo.setText(f"{nome} · {self.k + 1} de {n} na sequência · {resumo}"
                            + (" · TUDO DECIDIDO: aperte V para conferir" if feitos == n else ""))
        quando = f"{x.hora:%d/%m/%Y %H:%M:%S}" if x.hora else "sem data"
        self.rt.setText(f"ATUAL · {quando}" + (f" · {intervalo(self.ref, x)}" if self.ref else "")
                        + (" · EM DÚVIDA" if x.id in self.g.duvidas else ""))
        self.direita.mostrar([x.id], cor=estilo.ALERTA if x.id in self.g.duvidas else estilo.DESTAQUE)
        self.lt.setText("ANTERIOR (J junta com ela)" if self.ref else "Ainda não há anterior: aperte N")
        self.esquerda.mostrar([self.ref.id] if self.ref else [])
        do_ref = self.g.membros(grupo[self.ref.id]) if self.ref else []
        self.le.setText(f"Grupo dela: {len(do_ref)}" if do_ref else "")
        self.grupo_ref.mostrar(self._em_ordem(do_ref), atual=self.ref and self.ref.id)
        do_atual = self.g.membros(grupo[x.id]) if x.id in grupo else []
        self.ld.setText("Ainda sem decisão" if not do_atual else "Decidida: sozinha, por enquanto" if len(do_atual) == 1
                        else f"Decidida: em um grupo de {len(do_atual)}")
        self.grupo_atual.mostrar(self._em_ordem(do_atual), atual=x.id)
        self.outros.mostrar([f for _, f in self.candidatos],
                            [f"{k} · grupo de {len(self.g.membros(g))}" for k, (g, _) in enumerate(self.candidatos, 1)])
        for i in self.itens[self.k + 1:self.k + 4]:
            self.imagens.pegar("grande", i.id)

    def _em_ordem(self, ids: list[str]) -> list[str]:
        return sorted(ids, key=self.indice.get)

    def _linhas(self) -> list[tuple[str, list[str]]]:
        """Os grupos e, entre eles, as avulsas seguidas."""
        grupos = {}
        for i in self.itens:
            if i.id in self.g.grupo:
                grupos.setdefault(self.g.grupo[i.id], []).append(i.id)
        linhas = []
        for ids in grupos.values():
            if len(ids) > 1:
                linhas.append(("grupo", ids))
            elif linhas and linhas[-1][0] == "avulsas" and len(linhas[-1][1]) < 10:
                linhas[-1][1].extend(ids)
            else:
                linhas.append(("avulsas", list(ids)))
        return linhas

    def _atualizar_conferencia(self, resumo: str):
        linhas = self._linhas()
        paginas = max(1, -(-len(linhas) // LINHAS))
        self.pagina = min(max(0, self.pagina), paginas - 1)
        self.titulo.setText(f"Conferência · página {self.pagina + 1} de {paginas} · {resumo}")
        da_pagina = linhas[self.pagina * LINHAS:(self.pagina + 1) * LINHAS]
        for k, (r, f) in enumerate(self.fitas):
            tipo, ids = da_pagina[k] if k < len(da_pagina) else ("", [])
            r.setText(f"Grupo de {len(ids)}" if tipo == "grupo" else f"Avulsas: {len(ids)}, cada uma sozinha" if ids else "")
            f.mostrar(ids, ["dúvida" if i in self.g.duvidas else "" for i in ids] if self.g.duvidas & set(ids) else [])

    # ---- ações ----

    def _abrir(self, id_: str):
        self.k = self.indice[id_]
        self.telas.setCurrentIndex(0)
        self.atualizar()

    def _proxima_sem_decisao(self):
        self.k = next((k for k, i in enumerate(self.itens) if i.id not in self.g.grupo), max(0, len(self.itens) - 1))
        self.atualizar()

    def _andar(self, passo: int):
        self.k = min(max(0, self.k + passo), len(self.itens) - 1)
        self.atualizar()

    def _por(self, g: int | None, inteiro: bool):
        x = self.itens[self.k].id
        if inteiro and x in self.g.grupo:
            self.g.por(self.g.membros(self.g.grupo[x]), g)
        else:
            self.g.por([x], g)
        self._andar(1)

    def _separar(self):
        x = self.itens[self.k].id
        if x in self.g.grupo:
            self.g.por([f for f in self.g.membros(self.g.grupo[x]) if self.indice[f] >= self.k])
            self.atualizar()

    def keyPressEvent(self, e):
        t, K, ctrl = e.key(), Qt.Key, bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier)
        if not self.itens:
            return super().keyPressEvent(e)
        decidir = t in (K.Key_J, K.Key_N, K.Key_S, K.Key_D) or K.Key_1 <= t <= K.Key_8
        if e.isAutoRepeat() and decidir:
            return  # segurar a tecla não decide várias
        if t == K.Key_V:
            if not self.telas.currentIndex():  # começa no grupo do item à vista
                g = self.g.grupo.get(self.itens[self.k].id)
                self.pagina = next((n // LINHAS for n, (_, ids) in enumerate(self._linhas()) if g == self.g.grupo[ids[0]]), 0)
            self.telas.setCurrentIndex(1 - self.telas.currentIndex())
            self.atualizar()
        elif t == K.Key_Z and ctrl:
            if self.g.desfazer():
                self.atualizar()
        elif self.telas.currentIndex():
            if t in (K.Key_Left, K.Key_Right):
                self.pagina += 1 if t == K.Key_Right else -1
                self.atualizar()
        elif t in (K.Key_Left, K.Key_Right):
            self._andar(1 if t == K.Key_Right else -1)
        elif t == K.Key_End:
            self._proxima_sem_decisao()
        elif t == K.Key_J:
            if self.ref:
                self._por(self.g.grupo[self.ref.id], ctrl)
        elif t == K.Key_N:
            self._por(None, False)
        elif K.Key_1 <= t <= K.Key_8:
            if t - K.Key_1 < len(self.candidatos):
                self._por(self.candidatos[t - K.Key_1][0], ctrl)
        elif t == K.Key_S:
            self._separar()
        elif t == K.Key_D:
            self.g.duvidar(self.itens[self.k].id)
            self.atualizar()
        elif t == K.Key_O:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.pasta / self.itens[self.k].arquivo)))
        else:
            super().keyPressEvent(e)


class Janela(QWidget):
    """Prepara fora da tela e depois mostra a que for criada."""

    def __init__(self, pasta: Path, titulo: str, fazer, criar):
        """fazer(pasta, avisar) devolve (Preparada, o resto); criar(Preparada, o resto, pasta), a tela."""
        super().__init__()
        self.setWindowTitle(titulo)
        self.criar = criar
        self.aviso, self.tela, self.l = _rotulo("Abrindo a pasta", tamanho=12), None, QVBoxLayout(self)
        self.aviso.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.l.addWidget(self.aviso)
        self.preparo = Preparo(pasta, fazer)
        self.preparo.andamento.connect(lambda etapa, a, b: self.aviso.setText(f"{etapa}: {a} de {b}" if b else etapa))
        self.preparo.falhou.connect(self.aviso.setText)
        self.preparo.pronta.connect(self._pronta)
        self.preparo.start()

    def _pronta(self, resultado):
        p, resto = resultado
        self.trava = QLockFile(str(p.destino / "gabarito.trava"))
        self.trava.setStaleLockTime(0)
        if not self.trava.tryLock(0):
            return self.aviso.setText("Este gabarito já está aberto em outra janela.")
        self.aviso.hide()
        self.tela = self.criar(p, resto, self.preparo.pasta)
        self.l.addWidget(self.tela)
        self.tela.setFocus()

    def closeEvent(self, e):
        self.preparo.cancelar = True
        self.preparo.wait()
        if self.tela:
            self.tela.imagens.encerrar()
        super().closeEvent(e)


def abrir(pasta: str, titulo: str, fazer, criar):
    app = QApplication(sys.argv[:1])
    estilo.aplicar(app)
    janela = Janela(Path(pasta).resolve(), titulo, fazer, criar)
    janela.showMaximized()
    sys.exit(app.exec())


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    abrir(sys.argv[1], "Gabarito dos grupos", preparar_tudo, Tela)


if __name__ == "__main__":
    main()
