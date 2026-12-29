"""Janela do programa: abrir a pasta, acompanhar a análise e revisar."""
import sys
from html import escape
from pathlib import Path

from PySide6.QtCore import QLockFile, QSettings, Qt, QThread, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QFileDialog, QLabel, QMainWindow, QProgressBar, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from relicario import efetivacao
from relicario.caminhos import pasta_dados
from relicario.leva import analise
from relicario.leva.banco import Banco
from relicario.leva.inventario import Partes, partes
from relicario.revisao import Revisao
from relicario.tela import estilo
from relicario.tela.estilo import Botao
from relicario.tela.resumo import TelaResumo
from relicario.tela.revisao import TelaRevisao
from relicario.tela.textos import espaco, quantos


class Cancelada(Exception):
    pass


class Analise(QThread):
    """A análise roda fora da tela, que nunca trava."""
    andamento = Signal(str, int, int)
    pronta = Signal(object)
    falhou = Signal(str)
    na_nuvem = Signal(object)  # PrecisaBaixar
    dividida = Signal(object)  # Partes

    def __init__(self, pasta: Path, baixar: set[str], soltas: bool | None):
        """soltas: só o que está fora das subpastas. Nulo: a pessoa ainda não disse."""
        super().__init__()
        self.pasta, self.baixar, self.soltas, self.cancelar, self.aviso = pasta, baixar, soltas, False, ""

    def run(self):
        def avisar(etapa, feitas, total):
            if self.cancelar:
                raise Cancelada
            self.andamento.emit(etapa, feitas, total)
        try:
            if self.soltas is None:
                p = partes(self.pasta, lambda: avisar("Abrindo a pasta", 0, 0))
                if p.soltos and p.dentro:
                    return self.dividida.emit(p)
                self.soltas = False
            self.aviso = efetivacao.verificar_interrompidos(self.pasta, analise.pasta_leva(self.pasta, self.soltas))
            resultado = analise.analisar(self.pasta, avisar, baixar=self.baixar, soltas=self.soltas)
        except Cancelada:
            self.falhou.emit("")
        except analise.PrecisaBaixar as e:
            self.na_nuvem.emit(e)
        except Exception as e:  # qualquer falha volta à tela inicial, com o motivo
            self.falhou.emit(f"Não foi possível analisar esta pasta: {e}")
        else:
            self.pronta.emit(resultado)


class Envio(QThread):
    andamento = Signal(int, int)
    terminou = Signal(object)

    def __init__(self, pasta: Path, pasta_leva: Path, descartes: list):
        super().__init__()
        self.pasta, self.pasta_leva, self.descartes, self.cancelar = pasta, pasta_leva, descartes, False

    def run(self):
        try:
            r = efetivacao.efetivar(self.pasta, self.pasta_leva, self.descartes, self.andamento.emit, lambda: self.cancelar)
        except Exception as e:
            r = efetivacao.Resultado(alerta=f"O envio parou. Reabra a pasta para conferir. Detalhe: {e}")
        self.terminou.emit(r)


def _coluna(*widgets) -> QWidget:
    tela = QWidget()
    l = QVBoxLayout(tela)
    l.setSpacing(16)
    l.addStretch(2)
    for w in widgets:
        l.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
    l.addStretch(3)
    return tela


def _atalhos(tela: QWidget, acoes: dict):
    for tecla, acao in acoes.items():
        atalho = QShortcut(QKeySequence(tecla), tela, acao)
        atalho.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        atalho.setAutoRepeat(False)


class Janela(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Relicário")
        self.setMinimumSize(1100, 760)
        self.preferencias = QSettings(str(pasta_dados() / "preferencias.ini"), QSettings.Format.IniFormat)
        self.analise = self.trava = self.banco = self.revisao = self.resumo = self.envio = None

        nome = QLabel("Relicário")
        nome.setStyleSheet("font-size:32px; font-weight:600")
        lema = QLabel("Do celular, só fica o que é memória.")
        lema.setStyleSheet(f"color:{estilo.SUAVE}; font-size:15px")
        self.abrir_pasta = QPushButton("Abrir pasta de fotos…")
        self.abrir_pasta.setMinimumSize(220, 40)
        self.abrir_pasta.clicked.connect(self.escolher)
        self.erro = QLabel()
        self.erro.setWordWrap(True)
        self.erro.setFixedWidth(640)
        self.erro.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.erro.setTextFormat(Qt.TextFormat.PlainText)
        self.erro.setStyleSheet(f"color:{estilo.ALERTA}")

        self.etapa = QLabel()
        self.etapa.setStyleSheet("font-size:18px")
        self.barra = QProgressBar()
        self.barra.setFixedWidth(420)
        self.barra.setTextVisible(False)
        self.nota = QLabel("O que já foi analisado fica guardado.")
        self.nota.setStyleSheet(f"color:{estilo.SUAVE}")
        self.interromper = QPushButton("Interromper")
        self.interromper.clicked.connect(self._cancelar)

        titulo = QLabel("Arquivos só na nuvem")
        titulo.setStyleSheet("font-size:24px; font-weight:600")
        self.explicacao = QLabel()
        self.explicacao.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.baixar = Botao("Baixar e continuar", "Enter", principal=True)
        self.baixar.clicked.connect(self._baixar)
        self.nao_baixar = Botao("Voltar", "Esc")
        self.nao_baixar.clicked.connect(lambda: self._voltar())

        titulo_partes = QLabel("O que revisar?")
        titulo_partes.setStyleSheet("font-size:24px; font-weight:600")
        self.sobre_partes = QLabel()
        self.sobre_partes.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.so_soltas, self.tudo = Botao("", "S", principal=True), Botao("", "T", principal=True)
        self.so_soltas.clicked.connect(lambda: self._escolher_parte(True))
        self.tudo.clicked.connect(lambda: self._escolher_parte(False))
        self.nenhuma = Botao("Voltar", "Esc")
        self.nenhuma.clicked.connect(lambda: self._voltar())

        self.telas = QStackedWidget()
        self.inicio = _coluna(nome, lema, self.abrir_pasta, self.erro)
        self.espera = _coluna(self.etapa, self.barra, self.nota, self.interromper)
        self.pergunta = _coluna(titulo, self.explicacao, self.baixar, self.nao_baixar)
        self.divisao = _coluna(titulo_partes, self.sobre_partes, self.so_soltas, self.tudo, self.nenhuma)
        K = Qt.Key
        _atalhos(self.pergunta, {K.Key_Return: self.baixar.click, K.Key_Enter: self.baixar.click, K.Key_Escape: self.nao_baixar.click})
        _atalhos(self.divisao, {K.Key_Return: lambda: self.sugerida.click(), K.Key_Enter: lambda: self.sugerida.click(),
                                K.Key_S: self.so_soltas.click, K.Key_T: self.tudo.click, K.Key_Escape: self.nenhuma.click})
        self.telas.addWidget(self.pergunta)
        self.telas.addWidget(self.divisao)
        self.telas.addWidget(self.inicio)
        self.telas.setCurrentWidget(self.inicio)
        self.telas.addWidget(self.espera)
        self.setCentralWidget(self.telas)

    def escolher(self):
        pasta = QFileDialog.getExistingDirectory(self, "Escolha a pasta de fotos")
        if pasta:
            self.abrir(Path(pasta))

    def abrir(self, pasta: Path):
        self._fechar_leva()
        self.erro.clear()
        try:
            pasta, destino = analise.conferir_pasta(pasta)
            destino.mkdir(parents=True, exist_ok=True)
        except (OSError, RuntimeError) as e:
            return self._voltar(f"Não foi possível abrir esta pasta: {e}")
        # A trava é da pasta: as duas revisões dela, a das soltas e a de tudo, não abrem ao mesmo tempo.
        self.trava = QLockFile(str(destino / "aberta.lock"))
        self.trava.setStaleLockTime(0)  # só vale enquanto o programa que a criou estiver aberto
        if not self.trava.tryLock(0):
            self.trava = None
            return self._voltar("Esta pasta já está aberta em outra janela do Relicário.")
        self.pasta, self.soltas = pasta, None
        self.setWindowTitle(f"{pasta.name}: Relicário")
        self._analisar(set())

    def _analisar(self, baixar: set[str]):
        """baixar: ids que a pessoa aceitou baixar do OneDrive."""
        self.interromper.setEnabled(True)
        self._andamento("Abrindo a pasta", 0, 0)
        self.telas.setCurrentWidget(self.espera)
        self.analise = Analise(self.pasta, baixar, self.soltas)
        self.analise.andamento.connect(self._andamento)
        self.analise.pronta.connect(self._revisar)
        self.analise.falhou.connect(self._voltar)
        self.analise.na_nuvem.connect(self._perguntar)
        self.analise.dividida.connect(self._perguntar_parte)
        self.analise.start()

    def _comecada(self, soltas: bool) -> bool:
        """Já houve alguma decisão nesta revisão da pasta."""
        caminho = analise.pasta_leva(self.pasta, soltas) / "relicario.db"
        if not caminho.exists():
            return False
        try:
            banco = Banco(caminho, self.pasta)
        except Exception:  # o motivo aparece ao abrir
            return False
        try:
            return banco.decidida()
        finally:
            banco.fechar()

    def _perguntar_parte(self, p: Partes):
        if self.analise is None or self.analise.cancelar:
            return self._voltar()
        soltas, tudo = self._comecada(True), self._comecada(False)
        nota = ("As duas revisões já foram começadas." if soltas and tudo else
                "Você já começou a revisar só as fotos soltas." if soltas else
                "Você já começou a revisar tudo, com as subpastas." if tudo else "Cada opção tem sua própria revisão.")
        self.sobre_partes.setText(
            f"{self.pasta.name} tem {quantos(p.soltos, 'foto ou vídeo solto', 'fotos e vídeos soltos')} e "
            f"{quantos(p.subpastas, 'subpasta', 'subpastas')} com mais {p.dentro}.\n"
            f"{nota} As decisões de uma não aparecem na outra.")
        self.so_soltas.setText(f"Só as fotos soltas: {p.soltos}")
        self.tudo.setText(f"Tudo, com as subpastas: {p.soltos + p.dentro}")
        self.sugerida = self.tudo if tudo and not soltas else self.so_soltas
        for botao, letra in ((self.so_soltas, "S"), (self.tudo, "T")):
            botao.tecla = "Enter" if botao is self.sugerida else letra
            botao.enfatizar("cheio" if botao is self.sugerida else "contorno")
            botao.updateGeometry()
            botao.setAccessibleName(f"{botao.text()} ({botao.tecla})")
        self._mostrar(self.divisao)

    def _escolher_parte(self, soltas: bool):
        self.analise.wait()
        self.soltas = soltas
        if soltas:
            self.setWindowTitle(f"{self.pasta.name} (só as fotos soltas): Relicário")
        self._analisar(set())

    def _perguntar(self, e: analise.PrecisaBaixar):
        if self.analise is None or self.analise.cancelar:
            return self._voltar()
        texto = (f"{quantos(len(e.ids), 'arquivo desta pasta está', 'arquivos desta pasta estão')} só no OneDrive.\n"
                 f"Para revisar, é preciso baixar {espaco(e.bytes)}. Há {espaco(e.livre)} livres neste computador.")
        self.explicacao.setText(texto + ("" if e.cabe else "\nNão há espaço suficiente: o programa sempre deixa 2 GB livres."))
        self.baixar.setVisible(e.cabe)
        self.baixar.setEnabled(e.cabe)  # o atalho também aciona botão escondido
        self.licenca, self.soltas = self.analise.baixar | e.ids, self.analise.soltas
        self._mostrar(self.pergunta)

    def _baixar(self):
        self.analise.wait()
        self._analisar(self.licenca)

    def _andamento(self, etapa: str, feitas: int, total: int):
        self.etapa.setText(f"{etapa}: {feitas} de {total}" if total else etapa)
        self.barra.setRange(0, total)  # sem total, a barra só indica que está trabalhando
        self.barra.setValue(feitas)

    def _cancelar(self):
        if self.analise:
            self.analise.cancelar = True
            self.interromper.setEnabled(False)
            self.etapa.setText("Interrompendo")

    def _voltar(self, erro: str = ""):
        self._fechar_leva()
        self.erro.setText(erro)
        self.setWindowTitle("Relicário")
        self.telas.setCurrentWidget(self.inicio)

    def _revisar(self, resultado: analise.Resultado):
        if self.analise is None or self.analise.cancelar:
            return self._voltar()
        fora = dict(resultado.motivos)
        fora |= {p: "pasta sem acesso" for p in resultado.inventario.pastas_sem_acesso}
        self.medidas, self.destino, self.fora = resultado.medidas, resultado.pasta_leva, fora
        aviso = self.analise.aviso
        try:
            self.banco = Banco(self.destino / "relicario.db", self.pasta)
        except Exception as e:
            return self._voltar(f"Não foi possível abrir a revisão: {e}")
        if aviso:
            self.banco.aviso_dado()
        self._mostrar_revisao(f"<h3>Atenção</h3>{escape(aviso)}" if aviso else "",
                              "Não há fotos nem vídeos para revisar nesta pasta." + "".join(
                                  f"\n{a}: {m}" for a, m in list(fora.items())[:10]) + (f"\n{aviso}" if aviso else ""))

    def _mostrar_revisao(self, mensagem: str, sem_fotos: str):
        try:
            regras = Revisao(self.banco, self.medidas)
        except Exception as e:
            return self._voltar(f"Não foi possível abrir a revisão: {e}")
        if not regras.unidades:
            return self._voltar(sem_fotos)
        self.revisao = TelaRevisao(regras, self.pasta, self.destino / "miniaturas", self.preferencias, self.fora)
        self.revisao.trocar_pasta.connect(self._outra_pasta)
        self.revisao.pedir_resumo.connect(self._abrir_resumo)
        self._mostrar(self.revisao)
        if mensagem:
            self.revisao.cartao.abrir(mensagem)

    def _mostrar(self, tela: QWidget):
        if self.telas.indexOf(tela) < 0:
            self.telas.addWidget(tela)
        self.telas.setCurrentWidget(tela)
        tela.setFocus()

    def _abrir_resumo(self):
        self._fechar_resumo()
        itens = [self.revisao.r.itens[d.id] for d in self.revisao.r.descartes()]
        distantes = set(efetivacao.na_nuvem([self.pasta / i.arquivo for i in itens]))
        tamanhos = [i.tamanho for i in itens if self.pasta / i.arquivo in distantes]
        self.resumo = TelaResumo(self.revisao.r, self.revisao.imagens, efetivacao.impedimento(),
                                 efetivacao.no_onedrive(self.pasta), (len(tamanhos), sum(tamanhos)))
        self.resumo.voltar.connect(self._sair_do_resumo)
        self.resumo.abrir_item.connect(self._abrir_item)
        self.resumo.confirmado.connect(self._enviar)
        self._mostrar(self.resumo)

    def _sair_do_resumo(self):
        if self.envio:  # termina o arquivo atual e para
            self.envio.cancelar = True
            self.resumo.andamento.setText("Parando")
            return
        self._mostrar(self.revisao)
        self._fechar_resumo()

    def _abrir_item(self, id_: str):
        self._sair_do_resumo()
        self.revisao.ir_ao_item(id_)

    def _enviar(self):
        self.envio = Envio(self.pasta, self.destino, self.resumo.descartes)
        self.envio.andamento.connect(self.resumo.avancar)
        self.envio.terminou.connect(self._enviado)
        self.envio.start()

    def _enviado(self, r: efetivacao.Resultado):
        if self.envio is None:  # a janela está fechando
            return
        self.envio.wait()
        self.envio = None
        partes = [f"{quantos(r.enviados, 'arquivo enviado', 'arquivos enviados')} à Lixeira, {espaco(r.bytes)}."]
        if r.interrompido:
            partes.append("O envio foi interrompido; o resto continua na pasta.")
        if r.alerta:
            partes.append(r.alerta)
        if r.mantidos:
            partes.append(f"{quantos(len(r.mantidos), 'arquivo continua', 'arquivos continuam')} na pasta:")
            partes += [f"{a}: {m}" for a, m in list(r.mantidos.items())[:15]]
            if len(r.mantidos) > 15:
                partes.append(f"e mais {len(r.mantidos) - 15}")
        self._fechar_telas()
        self.banco.aviso_dado()
        titulo = "O envio parou" if r.alerta else "Envio concluído"
        self._mostrar_revisao(f"<h3>{titulo}</h3>" + "<br>".join(map(escape, partes)),
                              "\n".join([*partes, "Não há mais nada para revisar nesta pasta."]))

    def _outra_pasta(self):
        self.revisao.tocador.parar()
        pasta = QFileDialog.getExistingDirectory(self, "Escolha a pasta de fotos")
        if pasta:
            self.abrir(Path(pasta))

    def _fechar_resumo(self):
        if self.resumo:
            self.telas.removeWidget(self.resumo)
            self.resumo.deleteLater()
            self.resumo = None

    def _fechar_telas(self):
        self._fechar_resumo()
        if self.revisao:
            self.revisao.encerrar()
            self.telas.removeWidget(self.revisao)
            self.revisao.deleteLater()
            self.revisao = None

    def _fechar_leva(self):
        if self.envio:
            self.envio.cancelar = True
            self.envio.wait()
            self.envio = None
        if self.analise:
            self.analise.cancelar = True
            self.analise.wait()
            self.analise = None
        self._fechar_telas()
        if self.banco:
            self.banco.fechar()
            self.banco = None
        if self.trava:
            self.trava.unlock()
            self.trava = None

    def closeEvent(self, e):
        self.hide()
        self._fechar_leva()
        super().closeEvent(e)


def main(pasta: Path | None = None) -> int:
    app = QApplication(sys.argv[:1])
    estilo.aplicar(app)
    janela = Janela()
    janela.resize(1280, 820)
    janela.showMaximized()
    if pasta:
        janela.abrir(pasta)
    return app.exec()
