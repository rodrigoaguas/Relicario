"""Tela da revisão: mostra as unidades e passa os comandos às regras de relicario.revisao."""
import sqlite3
from html import escape
from pathlib import Path

from PySide6.QtCore import QPointF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from relicario.efetivacao import na_nuvem
from relicario.leva.leitura import miniaturas
from relicario.revisao import Contagem, Recusa, Revisao, Unidade
from relicario.tela import estilo
from relicario.tela.estilo import Botao
from relicario.tela.faixa import Faixa
from relicario.tela.foto import Exibicao, Foto
from relicario.tela.imagens import Imagens
from relicario.tela.textos import Cartao, espaco, quantos, tempo, velocidade
from relicario.tela.video import Tocador

ATALHOS = [("← →", "Item anterior ou seguinte"), ("↑ ↓", "Grupo ou trecho anterior ou seguinte"),
           ("1 a 9", "Ir direto ao item"), ("P", "Fica"), ("X", "Sai"), ("U", "Tirar a marca"),
           ("F", "Fica só este, o resto do grupo sai (só em grupos)"), ("A", "Ficam todos"),
           ("V", "Ver todos ou só os escolhidos (só em grupos)"), ("C", "Comparar lado a lado"),
           ("Z", "Zoom nas fotos, sincronizado na comparação; arraste para mover"),
           ("Rodinha", "Aproximar ou afastar a foto no ponto apontado"), ("T", "Mostrar ou esconder os indicadores técnicos"),
           ("Espaço", "Tocar ou pausar o vídeo; clique na barra para ir a outro ponto"),
           ("L", "Mudar a velocidade do vídeo: 1x, 1,25x, 1,5x ou 2x"), ("Enter", "Concluir e ir ao próximo pendente"), ("Ctrl + Z", "Desfazer"),
           ("S", "Dividir o grupo a partir deste item"), ("J", "Juntar com o grupo seguinte"), ("R", "Tirar este item do grupo"),
           ("I", "Incluir no grupo a avulsa do mesmo tipo, de horário mais próximo"), ("E", "Aplicar decisões: conferir o que sai e enviar à Lixeira"), ("?", "Mostrar os atalhos")]
COMPARADAS = 4
NADA_A_APLICAR = "Nada a aplicar ainda: nada do que foi concluído sai"


def resumo(c: Contagem) -> str:
    return f"{quantos(c.ficam, 'fica', 'ficam')}, {quantos(c.saem, 'sai', 'saem')}"


class TelaRevisao(QWidget):
    trocar_pasta = Signal()
    pedir_resumo = Signal()

    def __init__(self, revisao: Revisao, pasta: Path, pasta_miniaturas: Path, preferencias: QSettings,
                 fora: dict[str, str]):
        """fora: {arquivo: motivo} dos itens que não entram na revisão."""
        super().__init__()
        self.r, self.preferencias, self.fora = revisao, preferencias, fora

        def caminho(tipo, id_):
            grande, mini = miniaturas(pasta_miniaturas, id_)
            return {"original": pasta / revisao.itens[id_].arquivo, "grande": grande, "mini": mini}[tipo]
        self.imagens = Imagens(caminho)
        self.so_escolhidas = self.comparar = self.zoom = False
        self.centro, self.aproximacao = QPointF(0.5, 0.5), 1.0  # a aproximação só vale com o zoom ligado
        self.com_indicadores = preferencias.value("indicadores", True, bool)
        self.avanco = preferencias.value("avanco_automatico", True, bool)
        self.unidade, self.pos = revisao.inicio()
        self.gravada = None  # última posição salva
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._montar()
        self.atualizar()

    # ---- montagem ----

    def _montar(self):
        self.posicao, self.descricao, self.estado, self.progresso = QLabel(), QLabel(), QLabel(), QLabel()
        self.posicao.setStyleSheet("font-size:18px; font-weight:600")
        self.progresso.setStyleSheet(f"color:{estilo.SUAVE}")
        self.descricao.setMinimumWidth(1)  # em janela estreita, só ela é cortada; o resto da barra cabe
        topo = QHBoxLayout()
        topo.setContentsMargins(14, 8, 14, 8)
        topo.setSpacing(4)
        for texto, dica, acao in (("←", "Item anterior", lambda: self.ir(-1)), ("→", "Item seguinte", lambda: self.ir(1)),
                                  ("↑", "Grupo ou trecho anterior", lambda: self.ir_unidade(-1)),
                                  ("↓", "Grupo ou trecho seguinte", lambda: self.ir_unidade(1))):
            b = Botao(texto)
            b.setToolTip(dica)
            b.clicked.connect(acao)
            topo.addWidget(b)
        topo.addSpacing(10)
        topo.addWidget(self.posicao)
        topo.addSpacing(14)
        topo.addWidget(self.descricao)
        topo.addSpacing(10)
        topo.addWidget(self.estado)
        topo.addStretch()
        if self.fora:
            b = Botao(f"{len(self.fora)} fora da revisão")
            b.clicked.connect(self.mostrar_fora)
            topo.addWidget(b)
            topo.addSpacing(8)
        topo.addWidget(self.progresso)
        topo.addSpacing(8)
        self.aplicar = Botao("Aplicar decisões…", "E")
        self.aplicar.clicked.connect(self.abrir_conferencia)
        topo.addWidget(self.aplicar)
        topo.addSpacing(24)
        b = Botao("Abrir outra pasta")
        b.clicked.connect(self.trocar_pasta)
        topo.addWidget(b)

        self.vistas = [Foto(self.imagens) for _ in range(COMPARADAS)]
        self.palco = QWidget()
        lp = QHBoxLayout(self.palco)
        lp.setContentsMargins(0, 0, 0, 0)
        lp.setSpacing(6)
        for v in self.vistas:
            v.hide()
            lp.addWidget(v)
            v.movida.connect(self._mover)
            v.aproximada.connect(self._aproximar)
            v.clicada.connect(self._clicar)
            v.pintada.connect(self._visto, Qt.ConnectionType.QueuedConnection)

        self.tocador = Tocador(self.palco)
        self.tocador.falhou.connect(self.avisar)
        for v in self.vistas:
            v.posicionada.connect(self.tocador.posicionar)
            v.velocidade_clicada.connect(self.mudar_velocidade)

        self.faixa = Faixa(self.imagens)
        self.faixa.escolhida.connect(self.ir_para)
        meio = QHBoxLayout()
        meio.setSpacing(0)
        meio.addWidget(self.palco, 1)
        meio.addWidget(self._painel())
        l = QVBoxLayout(self)
        l.setContentsMargins(0, 0, 0, 0)
        l.setSpacing(0)
        l.addLayout(topo)
        l.addLayout(meio, 1)
        l.addWidget(self.faixa)

        self.cartao = Cartao(self)
        self.cartao.aberto.connect(self.tocador.parar)  # nada aparece por cima do vídeo
        self.cartao.nao.clicked.connect(self._fechar_cartao)
        self.cartao.sim.clicked.connect(lambda: self.concluir(confirmado=True))
        self.recado = QLabel(self.palco)
        self.recado.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.recado.setStyleSheet(f"background:{estilo.PAINEL}; border:1px solid {estilo.BORDA};"
                                  "border-radius:6px; padding:8px 16px; font-size:15px")
        self.recado.hide()
        self._relogio = QTimer(self, singleShot=True, interval=1800)
        self._relogio.timeout.connect(self.recado.hide)

    def _painel(self) -> QWidget:
        painel = QWidget()
        painel.setFixedWidth(estilo.LARGURA_PAINEL)
        painel.setObjectName("painel")
        painel.setStyleSheet(f"#painel {{background:{estilo.PAINEL}}}")
        l = QVBoxLayout(painel)
        l.setContentsMargins(10, 10, 10, 6)
        l.setSpacing(0)
        self.contagem = QLabel()
        self.contagem.setTextFormat(Qt.TextFormat.RichText)
        self.contagem.setContentsMargins(12, 0, 0, 8)
        self.contagem.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.contagem.setFixedHeight(66)
        l.addWidget(self.contagem)
        self.botoes: dict[str, Botao] = {}
        self.acoes = {"E": self.abrir_conferencia, "L": self.mudar_velocidade}
        for bloco in ((("Concluir", "Enter", self.concluir),),
                      (("Fica", "P", lambda: self.marcar("fica")), ("Sai", "X", lambda: self.marcar("sai")),
                       ("Tirar a marca", "U", lambda: self.marcar(None)), ("Fica só este", "F", self.fica_so_este),
                       ("Ficam todos", "A", self.ficam_todos), ("Desfazer", "Ctrl+Z", self.desfazer)),
                      (("Só escolhidas", "V", self.alternar_escolhidas), ("Comparar", "C", self.alternar_comparacao),
                       ("Zoom", "Z", self.alternar_zoom), ("Indicadores", "T", self.alternar_indicadores)),
                      (("Dividir aqui", "S", self.dividir), ("Juntar com o seguinte", "J", self.juntar),
                       ("Tirar do grupo", "R", self.tirar), ("Incluir avulsa próxima", "I", self.incluir))):
            for texto, tecla, acao in bloco:
                b = Botao(texto, tecla, principal=tecla == "Enter", alternavel=tecla in "VCZT")
                b.clicked.connect(lambda _=False, acao=acao: (self._fechar_cartao(), acao()))
                self.botoes[tecla], self.acoes[tecla] = b, acao
                l.addWidget(b)
            l.addSpacing(6)
        l.addStretch()
        self.botao_avanco = Botao("Avanço automático", alternavel=True)
        self.botao_avanco.setToolTip("Depois de P, X ou U, vai ao item seguinte")
        self.botao_avanco.clicked.connect(self.alternar_avanco)
        ajuda = Botao("Atalhos", "?")
        ajuda.clicked.connect(self.mostrar_ajuda)
        l.addWidget(self.botao_avanco)
        l.addWidget(ajuda)
        return painel

    # ---- o que está à vista ----

    @property
    def u(self) -> Unidade:
        return self.r.unidades[self.unidade]

    @property
    def lista(self) -> list[str]:
        """Os itens pelos quais se navega: todos ou só os escolhidos."""
        if self.so_escolhidas:
            return [f for f in self.u.itens if self.r.itens[f].marca == "fica"]
        return list(self.u.itens)

    @property
    def atual(self) -> str:
        return self.lista[self.pos]

    def _comparadas(self) -> list[str]:
        """Só escolhidas: a página de até 4 com a atual. Senão, a atual e a seguinte."""
        lista = self.lista
        if not self.comparar or len(lista) < 2:
            return [self.atual]
        if self.so_escolhidas:
            inicio = self.pos // COMPARADAS * COMPARADAS
            return lista[inicio:inicio + COMPARADAS]
        return [self.atual, lista[(self.pos + 1) % len(lista)]]

    def _duracao(self, f: str) -> float | None:
        return self.r.medidas[f]["duracao"] if self.r.itens[f].tipo == "video" else None

    def atualizar(self):
        u, lista, itens = self.u, self.lista, self.r.itens
        em_grupo, concluida = u.grupo is not None, self.r.concluida(u)
        mostradas = self._comparadas()
        ind = self.r.indicadores(u) if self.com_indicadores else {}
        tamanhos = {f: QSize(self.r.medidas[f]["largura"], self.r.medidas[f]["altura"]) for f in mostradas}
        lado = max((max(t.width(), t.height()) for f, t in tamanhos.items() if self._duracao(f) is None), default=0)
        for k, v in enumerate(self.vistas):
            v.setVisible(k < len(mostradas))
            if k < len(mostradas):
                f = mostradas[k]
                hora = f"  ·  {itens[f].hora:%H:%M:%S}" if itens[f].hora else ""
                duracao = self._duracao(f)
                video = "" if duracao is None else f"  ·  vídeo de {tempo(duracao)}"
                v.mostrar(Exibicao(f, tamanhos[f], f"{u.itens.index(f) + 1}{hora}{video}", itens[f].marca, self._indicadores(ind.get(f)),
                                   len(mostradas) > 1 and f == self.atual, self.zoom and duracao is None, lado, duracao), self.centro, self.aproximacao)
        if self.tocador.id and (self.tocador.id != self.atual or self.tocador.foto is not self._foto_atual()):
            self.tocador.parar()
        self.faixa.mostrar([itens[f] for f in lista], [u.itens.index(f) + 1 for f in lista], self.pos,
                          [tempo(self._duracao(f)) if itens[f].tipo == "video" else "" for f in lista])

        self.posicao.setText(f"{self.pos + 1} de {len(lista)}")
        partes = ["Grupo" if em_grupo else "Avulsas", u.titulo]
        if u.cena:
            partes.append(f"mesma cena, grupo {u.cena[0]} de {u.cena[1]}")
        if self.so_escolhidas:
            partes.append(f"<b style='color:{estilo.DESTAQUE}'>Só escolhidas: {len(lista)} de {len(u.itens)}</b>")
        self.descricao.setText("  ·  ".join(partes))
        pronto = concluida if em_grupo else itens[self.atual].concluido
        self.estado.setText(("Concluído" if em_grupo else "Concluída") if pronto else "Pendente")
        self.estado.setStyleSheet(f"color:{estilo.FICA if pronto else estilo.SUAVE}")
        feitas, total, liberar = self.r.progresso()
        saem, tudo = len(self.r.descartes()), feitas == total
        self.progresso.setText(f"{feitas} de {total} concluídos  ·  {quantos(saem, 'sai', 'saem')}, {espaco(liberar)}")
        # Um só botão azul: Concluir enquanto há pendentes, Aplicar decisões quando tudo está concluído
        self.aplicar.setEnabled(bool(saem) or tudo)
        self.aplicar.enfatizar("cheio" if saem and tudo else "contorno")
        self.aplicar.setToolTip("Conferir o que sai antes de enviar à Lixeira" if self.aplicar.isEnabled() else NADA_A_APLICAR)
        self.botoes["Enter"].enfatizar("" if tudo else "cheio")

        c = self.r.contar(u)
        detalhe = []
        if c.sem_marca:
            detalhe.append(f"{c.sem_marca} sem marca: {'sai' if c.sem_marca == 1 else 'saem'} ao concluir")
        if c.nao_vistos:
            detalhe.append(f"<span style='color:{estilo.ALERTA}'>{quantos(c.nao_vistos, 'ainda não visto', 'ainda não vistos')}</span>")
        self.contagem.setText(f"<span style='font-size:17px; font-weight:600'>{resumo(c)}</span><br>"
                              f"<span style='color:{estilo.SUAVE}; font-size:12px'>{'<br>'.join(detalhe)}</span>")
        for tecla in "FVSJRI":
            self.botoes[tecla].setEnabled(em_grupo)
        self.botoes["Z"].setEnabled(self._duracao(self.atual) is None)
        for tecla, ligado in (("V", self.so_escolhidas), ("C", self.comparar), ("Z", self.zoom), ("T", self.com_indicadores)):
            self.botoes[tecla].setChecked(ligado)
        self.botao_avanco.setChecked(self.avanco)
        self._adiantar(lista)

    @staticmethod
    def _indicadores(i: dict | None) -> tuple[tuple[str, str], ...]:
        if not i:
            return ()
        nitidez = "●" * i["nitidez"] + "○" * (3 - i["nitidez"]) if i["nitidez"] else ""
        return tuple((t, cor) for t, cor in ((nitidez, estilo.TEXTO), (i["luz"], estilo.ALERTA),
                                             (i["resolucao"], estilo.SUAVE)) if t)

    def _adiantar(self, lista: list[str]):
        """Vizinhas já carregadas, para a troca parecer instantânea."""
        proximas = [lista[(self.pos + d) % len(lista)] for d in (1, -1, 2)]
        proximas += [self.r.unidades[k].itens[0] for k in (self.unidade + 1, self.unidade - 1) if 0 <= k < len(self.r.unidades)]
        pendente = self.r.proxima_pendente(self.unidade)
        if pendente:
            proximas.append(self.r.unidades[pendente[0]].itens[pendente[1]])
        for f in proximas:
            self.imagens.pegar("grande", f)

    def _visto(self, chave):
        """Só conta como visto o que chegou a ser desenhado."""
        f = chave[1]
        if f not in self._comparadas():
            return
        novo = not self.r.itens[f].visto
        if novo or (f == self.atual and self.gravada != f):
            if self._agir(lambda: self.r.ver([f], self.atual)):
                self.gravada = self.atual
                if novo:
                    self.atualizar()

    def _foto_atual(self) -> Foto:
        return self.vistas[self._comparadas().index(self.atual)]

    def avisar(self, texto: str):
        self.recado.setText(texto)
        self.recado.adjustSize()
        self.recado.move((self.palco.width() - self.recado.width()) // 2, 4 if self.tocador.id else 56)  # nunca sob o vídeo
        self.recado.show()
        self.recado.raise_()
        self._relogio.start()

    # ---- navegação ----

    def _ajustar(self, unidade: int, pos: int):
        if unidade != self.unidade:
            self.so_escolhidas = self.comparar = self.zoom = False
            self.centro = QPointF(0.5, 0.5)
        self.unidade, self.pos = unidade, pos
        self._fechar_cartao()  # a confirmação só vale para o que estava à vista quando ela abriu
        self.atualizar()

    def ir_para(self, pos: int):
        if pos < len(self.lista):
            self._ajustar(self.unidade, pos)

    def ir(self, passo: int):
        n = len(self.lista)
        if n < 2:
            return
        novo = self.pos + passo
        if not 0 <= novo < n:
            self.avisar("Voltou à primeira" if novo >= n else "Voltou à última")
        self._ajustar(self.unidade, novo % n)

    def ir_unidade(self, passo: int):
        if 0 <= self.unidade + passo < len(self.r.unidades):
            self._ajustar(self.unidade + passo, 0)
        else:
            self.avisar("Início da linha do tempo" if passo < 0 else "Fim da linha do tempo")

    def ir_ao_item(self, id_: str):
        self.so_escolhidas = False
        self._ajustar(*self.r.localizar(id_))

    def _mover(self, centro: QPointF):
        self.centro = centro
        for v in self.vistas:
            v.centro = centro
            v.update()

    def _aproximar(self, aproximacao: float, centro: QPointF):
        self.zoom, self.aproximacao, self.centro = aproximacao > 0, aproximacao or 1.0, centro
        self.atualizar()

    def _clicar(self, id_: str):
        if id_ == self.atual and self._duracao(id_) is not None:
            self.tocar()
        elif id_ in self.lista:
            self.ir_para(self.lista.index(id_))

    # ---- comandos ----

    def _agir(self, acao) -> bool:
        """Falso quando a ação não valeu; nesse caso, nada mudou."""
        try:
            acao()
        except Recusa as e:
            self.avisar(str(e))
            return False
        except sqlite3.Error as e:
            self.cartao.abrir(f"<h3>Não foi possível salvar</h3>A última ação não valeu, e nada mudou.<br>Detalhe: {escape(str(e))}")
            return False
        return True

    def marcar(self, marca: str | None):
        if not self._agir(lambda: self.r.marcar(self.atual, marca)):
            return
        if self.so_escolhidas:
            self._depois_de_tirar_das_escolhidas()
        elif self.avanco and len(self.lista) > 1:
            self.ir(1)
        else:
            self.atualizar()

    def _depois_de_tirar_das_escolhidas(self):
        n = len(self.lista)
        if n == 0:
            self.so_escolhidas = False
            self.avisar("Nenhuma escolhida: a tela voltou a mostrar todas")
        self.pos = min(self.pos, max(0, n - 1))
        self.atualizar()

    def fica_so_este(self):
        if self._agir(lambda: self.r.fica_so_este(self.atual)):
            if self.so_escolhidas:
                self.pos = 0
            self.avisar("Fica só este; o resto do grupo sai")
            self.atualizar()

    def ficam_todos(self):
        f = self.atual
        if self._agir(lambda: self.r.ficam_todos(f)):
            self.pos = self.lista.index(f)
            self.atualizar()

    def abrir_conferencia(self):
        if self.aplicar.isEnabled():
            self.pedir_resumo.emit()
        else:
            self.avisar(NADA_A_APLICAR)

    def concluir(self, confirmado=False):
        c, u = self.r.contar(self.u), self.u
        if self.r.concluida(u) and self.r.proxima_pendente(self.unidade) is None:
            return self.pedir_resumo.emit()
        if c.pede_confirmacao and not self.r.concluida(u) and not confirmado:
            linhas = []
            if c.nada_fica:
                quem = ("o grupo inteiro sai" if u.grupo is not None else "a avulsa sai" if c.saem == 1 and not c.ficam
                        else "todas as avulsas pendentes do trecho saem" if c.ficam else "todas as avulsas do trecho saem")
                linhas.append(f"<b>Nada fica:</b> {quem}.")
            if c.nao_vistos:
                linhas.append(quantos(c.nao_vistos, "item ainda não foi visto.", "itens ainda não foram vistos."))
            return self.cartao.abrir(f"<h3>{resumo(c)}</h3>" + "<br>".join(linhas) + f"<br><br><span style='color:{estilo.SUAVE}'>"
                                     "Nenhum arquivo é apagado agora.</span>", "Concluir assim mesmo")
        self._fechar_cartao()
        if not self._agir(lambda: self.r.concluir(u.itens[0], confirmado)):
            return
        proxima = self.r.proxima_pendente(self.unidade)
        if proxima:
            self._ajustar(*proxima)
            self.avisar(resumo(c))
        else:
            self.atualizar()
            self.pedir_resumo.emit()

    def desfazer(self):
        feito = []
        if self._agir(lambda: feito.extend(self.r.desfazer())):
            self.ir_ao_item(feito[1])
            self.avisar(f"Desfeito: {feito[0]}")

    def dividir(self):
        f = self.atual
        if self._agir(lambda: self.r.dividir(f)):
            self.ir_ao_item(f)
            self.avisar("Grupo dividido a partir deste item")

    def juntar(self):
        f = self.atual
        if self._agir(lambda: self.r.juntar(f)):
            self.ir_ao_item(f)
            self.avisar("Juntado com o grupo seguinte")

    def tirar(self):
        f, grupo = self.atual, self.u.grupo
        pos = self.u.itens.index(f)
        if self._agir(lambda: self.r.tirar(f)):
            continua = next((v for v in self.r.unidades if v.grupo == grupo), None) if grupo is not None else None
            if continua:
                self.ir_ao_item(continua.itens[min(pos, len(continua.itens) - 1)])
            else:
                self.ir_ao_item(f)
            self.avisar("Item tirado do grupo: virou avulsa")

    def incluir(self):
        incluida = []
        if self._agir(lambda: incluida.append(self.r.incluir_proxima(self.atual))):
            self.ir_ao_item(incluida[0])
            self.avisar(f"Avulsa incluída: {self.r.itens[incluida[0]].hora:%d/%m %H:%M:%S}")

    def alternar_escolhidas(self):
        if self.u.grupo is None:
            return self.avisar("V vale só em grupos")
        f = self.atual
        self.so_escolhidas = not self.so_escolhidas
        if not self.lista:
            self.so_escolhidas = False
            self.avisar("Nenhuma escolhida neste grupo")
        self.pos = self.lista.index(f) if f in self.lista else 0
        self.atualizar()

    def alternar_comparacao(self):
        self.comparar = not self.comparar and len(self.lista) > 1
        if len(self.lista) < 2:
            self.avisar("Não há outro item para comparar")
        self.atualizar()

    def tocar(self):
        if self._duracao(self.atual) is None:
            return self.avisar("Este item não é um vídeo")
        caminho = self.imagens.caminhos("original", self.atual)
        if self.tocador.id != self.atual and na_nuvem([caminho]):
            return self.avisar("Este vídeo está só na nuvem. Para tocar, baixe-o pelo OneDrive")
        self.tocador.alternar(self._foto_atual(), caminho)

    def mudar_velocidade(self):
        if self._duracao(self.atual) is None:
            return self.avisar("Este item não é um vídeo")
        self.tocador.mudar_velocidade()
        self.avisar(f"Velocidade: {velocidade(self.tocador.velocidade)}")

    def alternar_zoom(self):
        if self._duracao(self.atual) is not None:
            return self.avisar("O zoom vale só para fotos")
        self.zoom, self.aproximacao, self.centro = not self.zoom, 1.0, QPointF(0.5, 0.5)
        self.atualizar()

    def alternar_indicadores(self):
        self.com_indicadores = not self.com_indicadores
        self.preferencias.setValue("indicadores", self.com_indicadores)
        self.atualizar()

    def alternar_avanco(self):
        self.avanco = not self.avanco
        self.preferencias.setValue("avanco_automatico", self.avanco)
        self.atualizar()

    def mostrar_ajuda(self):
        self.cartao.abrir("<table cellspacing=6>" + "".join(
            f"<tr><td><b>{t}</b>&nbsp;&nbsp;</td><td>{d}</td></tr>" for t, d in ATALHOS) + "</table>")

    def mostrar_fora(self):
        linhas = [f"{escape(a)}: <span style='color:{estilo.SUAVE}'>{escape(m)}</span>" for a, m in self.fora.items()]
        resto = f"<br>e mais {len(linhas) - 20}" if len(linhas) > 20 else ""
        self.cartao.abrir("<h3>Fora da revisão</h3>Estes itens nunca são descartados.<br><br>" + "<br>".join(linhas[:20]) + resto)

    def _fechar_cartao(self):
        self.cartao.hide()

    # ---- teclado ----

    def keyPressEvent(self, e):
        t, K = e.key(), Qt.Key
        modificadores = e.modifiers() & ~(Qt.KeyboardModifier.KeypadModifier | Qt.KeyboardModifier.ShiftModifier)
        setas = {K.Key_Left: lambda: self.ir(-1), K.Key_Right: lambda: self.ir(1),
                 K.Key_Up: lambda: self.ir_unidade(-1), K.Key_Down: lambda: self.ir_unidade(1)}
        if e.isAutoRepeat() and t not in setas:  # segurar Enter não pode concluir várias unidades
            return
        aberto, confirmando = self.cartao.isVisible(), self.cartao.isVisible() and bool(self.cartao.sim.text())
        if t == K.Key_Escape:
            return self._fechar_cartao()
        if t in (K.Key_Return, K.Key_Enter) and not modificadores:
            if aberto and not confirmando:
                return self._fechar_cartao()
            return self.concluir(confirmado=confirmando)
        if modificadores:
            if modificadores == Qt.KeyboardModifier.ControlModifier and t == K.Key_Z:
                self._fechar_cartao()
                return self.desfazer()
            return super().keyPressEvent(e)
        if e.text() == "?":
            return self._fechar_cartao() if aberto else self.mostrar_ajuda()
        letra = chr(t) if K.Key_A <= t <= K.Key_Z else ""
        if t in setas:
            acao = setas[t]
        elif K.Key_1 <= t <= K.Key_9:
            acao = lambda: self.ir_para(t - K.Key_1)
        elif letra in self.acoes:  # mesmo com o botão desligado: nos trechos, explica por que não vale
            acao = self.acoes[letra]
        elif t == K.Key_Space:
            acao = self.tocar
        else:
            return super().keyPressEvent(e)
        self._fechar_cartao()
        acao()

    def hideEvent(self, e):
        self.tocador.parar()  # o arquivo não pode estar aberto na hora do envio
        super().hideEvent(e)

    def encerrar(self):
        self.tocador.parar()
        self.imagens.encerrar()
