"""A tela da revisão pelo teclado e pelo mouse, com imagens sintéticas pequenas e sem analisar nada.
Uso: python -m unittest testes.teste_tela"""
import os
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from relicario.leva.banco import Banco
from relicario.leva.inventario import Item
from relicario.leva.leitura import miniaturas
from relicario.revisao import Revisao
from relicario.tela import app as modulo_app
from relicario.tela import estilo
from relicario.tela.revisao import TelaRevisao

K = Qt.Key
app = QApplication.instance() or QApplication([])
estilo.aplicar(app)

# Um grupo de quatro, um trecho de duas, um grupo de duas e uma sem hora
HORAS = {"a1": "09:00:00", "a2": "09:00:05", "a3": "09:00:10", "a4": "09:00:15", "b1": "10:00:00", "b2": "10:30:00",
         "c1": "11:00:00", "c2": "11:00:05", "z": None}
GRUPOS = [["a1", "a2", "a3", "a4"], ["c1", "c2"]]


def montar(pasta: Path) -> tuple[Banco, dict]:
    itens, medidas = [], {}
    for sub in ("grande", "mini"):
        (pasta / "miniaturas" / sub).mkdir(parents=True)
    for k, (f, h) in enumerate(HORAS.items()):
        im = Image.new("RGB", (320, 240), (40 + 20 * k, 90, 200 - 20 * k))
        im.save(pasta / f"{f}.png")
        for m in miniaturas(pasta / "miniaturas", f):
            im.save(m, "JPEG")
        hora = f"2026-07-01T{h}" if h else None
        itens.append((Item(f, f"{f}.png", "foto", 10**6, 1, None), hora, None))
        medidas[f] = {"hora": datetime.fromisoformat(hora) if hora else None, "gps": None, "largura": 320, "altura": 240,
                      "cls": np.eye(9)[k], "patch": np.eye(9)[k],
                      "indicadores": {"mp": 1.0, "rostos": [], "area_nitida": 1.0 + 99 * (f == "a1"),
                                      "luz": {"media": 0.05, "estourado": 0.0, "escuro": 0.0}}}
    banco = Banco(pasta / "relicario.db", pasta)
    banco.gravar_analise(itens, GRUPOS)
    return banco, medidas


class Tela(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.pasta = Path(t.name)
        self.banco, self.medidas = montar(self.pasta)
        self.addCleanup(lambda: self.banco.fechar())
        self.preferencias = QSettings(str(self.pasta / "p.ini"), QSettings.Format.IniFormat)
        self.abrir()
        self.addCleanup(lambda: self.fechar())

    def abrir(self):
        self.r = Revisao(self.banco, self.medidas)
        self.t = TelaRevisao(self.r, self.pasta, self.pasta / "miniaturas", self.preferencias, {"x.heic": "HEIC"})
        self.t.resize(1200, 760)
        self.t.show()
        self.esperar(lambda: self.r.itens[self.t.atual].visto)

    def fechar(self):
        self.t.encerrar()
        self.t.close()

    def esperar(self, pronto, limite=5):
        fim = time.monotonic() + limite
        while not pronto() and time.monotonic() < fim:
            app.processEvents()
        self.assertTrue(pronto())

    def teclas(self, *teclas):
        for t in teclas:
            QTest.keyClick(self.t, t)

    def ver_unidade(self):
        for _ in self.t.u.itens:
            self.esperar(lambda: self.r.itens[self.t.atual].visto)
            self.teclas(K.Key_Right)

    def marcas(self, ids):
        return [self.r.itens[f].marca for f in ids.split()]

    def test_navegacao_circular_com_aviso(self):
        self.teclas(K.Key_Left)
        self.assertEqual((self.t.atual, self.t.recado.text()), ("a4", "Voltou à última"))
        self.teclas(K.Key_Right)
        self.assertEqual((self.t.atual, self.t.recado.text()), ("a1", "Voltou à primeira"))
        self.teclas(K.Key_3)
        self.assertEqual((self.t.atual, self.t.posicao.text()), ("a3", "3 de 4"))
        self.teclas(K.Key_9, K.Key_Down)
        self.assertEqual(self.t.atual, "b1")
        self.assertIn("Avulsas", self.t.descricao.text())
        self.teclas(K.Key_Up, K.Key_Up)
        self.assertEqual((self.t.atual, self.t.recado.text()), ("a1", "Início da linha do tempo"))

    def test_marcar_avanca_e_da_para_desligar(self):
        self.teclas(K.Key_P, K.Key_X)
        self.assertEqual((self.marcas("a1 a2"), self.t.atual), (["fica", "sai"], "a3"))
        self.t.botao_avanco.click()
        self.teclas(K.Key_P)
        self.assertEqual((self.marcas("a3"), self.t.atual), (["fica"], "a3"))
        self.teclas(K.Key_U)
        self.assertEqual(self.marcas("a3"), [None])
        self.assertFalse(QSettings(self.preferencias.fileName(), QSettings.Format.IniFormat).value("avanco_automatico", True, bool))

    def test_descricao_longa_nao_alarga_a_janela(self):
        largura = self.t.minimumSizeHint().width()
        self.t.descricao.setText("Grupo  ·  " * 40)
        app.processEvents()
        self.assertEqual(self.t.minimumSizeHint().width(), largura)

    def test_desfazer_volta_ao_item(self):
        self.teclas(K.Key_P, K.Key_Down)
        QTest.keyClick(self.t, K.Key_Z, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual((self.marcas("a1"), self.t.atual), ([None], "a1"))
        self.assertFalse(self.t.zoom)

    def test_enter_conclui_e_vai_ao_proximo_pendente(self):
        self.ver_unidade()
        self.teclas(K.Key_P, K.Key_Return)
        self.assertEqual((self.marcas("a1 a2 a3 a4"), self.t.atual), (["fica", "sai", "sai", "sai"], "b1"))
        self.assertEqual(self.t.progresso.text(), "1 de 4 concluídos  ·  3 saem, 3 MB")

    def test_nao_visto_ou_nada_fica_pede_o_segundo_enter(self):
        self.teclas(K.Key_P, K.Key_Return)
        self.assertTrue(self.t.cartao.isVisible())
        self.teclas(K.Key_Escape)
        self.assertFalse(self.r.itens["a1"].concluido)
        self.ver_unidade()
        self.teclas(K.Key_1, K.Key_X, K.Key_Return)
        self.assertIn("Nada fica", self.t.cartao.texto.text())
        self.teclas(K.Key_Right)  # qualquer outra tecla desiste de concluir
        self.assertFalse(self.t.cartao.isVisible() or self.r.itens["a1"].concluido)
        self.teclas(K.Key_Return, K.Key_Return)
        self.assertTrue(self.r.itens["a1"].concluido)

    def test_mudar_de_unidade_pelo_mouse_desiste_de_concluir(self):
        self.teclas(K.Key_P, K.Key_Return)
        self.assertTrue(self.t.cartao.isVisible())
        self.t.ir_unidade(1)  # o que os botões do topo fazem
        self.assertFalse(self.t.cartao.isVisible())
        self.teclas(K.Key_Return)  # abre a confirmação desta unidade, sem concluir
        self.assertEqual((self.r.progresso()[0], self.marcas("b1 b2")), (0, [None, None]))

    def test_tirar_dentro_das_escolhidas_segue_para_a_vizinha(self):
        self.teclas(K.Key_X, K.Key_X, K.Key_P, K.Key_P, K.Key_V, K.Key_R)
        self.assertEqual((self.t.u.itens, self.t.atual), (("a1", "a2", "a4"), "a4"))

    def test_segurar_enter_nao_conclui_em_serie(self):
        from PySide6.QtGui import QKeyEvent
        for _ in range(5):
            app.sendEvent(self.t, QKeyEvent(QKeyEvent.Type.KeyPress, K.Key_Return, Qt.KeyboardModifier.NoModifier, "\r", True))
        self.assertFalse(self.t.cartao.isVisible())
        self.assertEqual(self.r.progresso()[0], 0)

    def test_so_escolhidas_reduz_ate_voltar_a_todas(self):
        self.teclas(K.Key_V)
        self.assertEqual((self.t.so_escolhidas, self.t.recado.text()), (False, "Nenhuma escolhida neste grupo"))
        self.teclas(K.Key_P, K.Key_X, K.Key_P, K.Key_P, K.Key_V, K.Key_C)
        self.assertIn("Só escolhidas: 3 de 4", self.t.descricao.text())
        self.assertEqual([v.e.id for v in self.t.vistas if v.isVisible()], ["a1", "a3", "a4"])
        self.teclas(K.Key_X)
        self.assertEqual((self.t.lista, self.t.atual), (["a3", "a4"], "a3"))
        self.teclas(K.Key_U, K.Key_X)
        self.assertFalse(self.t.so_escolhidas)
        self.assertEqual(self.marcas("a1 a2 a3 a4"), ["sai", "sai", None, "sai"])

    def test_comparar_com_a_seguinte_e_zoom_sincronizado(self):
        self.teclas(K.Key_Down, K.Key_C, K.Key_Z)
        a, b = (v for v in self.t.vistas if v.isVisible())
        self.assertEqual((a.e.id, b.e.id, a.e.destaque, b.e.destaque), ("b1", "b2", True, False))
        app.processEvents()
        QTest.mousePress(b, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
        QTest.mouseMove(b, QPoint(60, 80))
        QTest.mouseRelease(b, Qt.MouseButton.LeftButton, pos=QPoint(60, 80))
        self.assertGreater(a.centro.x(), 0.5)
        self.assertEqual(a.centro, b.centro)
        self.assertEqual(self.t.atual, "b1")  # arrastar não troca o item
        QTest.mouseClick(b, Qt.MouseButton.LeftButton, pos=QPoint(100, 100))
        self.assertEqual(self.t.atual, "b2")

    def rodar(self, vista, ponto: QPointF, passos: float):
        app.processEvents()
        app.sendEvent(vista, QWheelEvent(ponto, vista.mapToGlobal(ponto), QPoint(), QPoint(0, round(120 * passos)),
                                         Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                         Qt.ScrollPhase.NoScrollPhase, False))

    @staticmethod
    def sob(vista, ponto: QPointF) -> tuple[float, float]:
        """Ponto da foto sob o ponteiro, de 0 a 1."""
        dpr = vista.devicePixelRatioF()
        t = vista._tamanho_no_zoom() if vista.e.zoom else vista.area_ajustada().size() * dpr
        d = (ponto - QPointF(vista.width() / 2, vista.height() / 2)) * dpr
        return vista.centro.x() + d.x() / t.width(), vista.centro.y() + d.y() / t.height()

    def test_rodinha_aproxima_no_ponto_apontado(self):
        v = self.t.vistas[0]
        area = v.area_ajustada()
        ponto = QPointF(area.x() + area.width() * 0.4, area.y() + area.height() * 0.3)
        antes = self.sob(v, ponto)
        larguras = [area.width() * v.devicePixelRatioF()]
        for _ in range(3):
            self.rodar(v, ponto, 1)
            larguras.append(v._tamanho_no_zoom().width())
        self.assertTrue(self.t.zoom and self.t.botoes["Z"].isChecked())
        self.assertEqual(larguras, sorted(set(larguras)))
        for a, b in zip(antes, self.sob(v, ponto)):
            self.assertAlmostEqual(a, b, places=2)
        self.rodar(v, ponto, 40)  # há um limite
        self.assertEqual(v.aproximacao, 2)
        self.rodar(v, ponto, -40)  # de volta à foto inteira
        self.assertEqual((self.t.zoom, self.t.centro), (False, QPointF(0.5, 0.5)))
        self.rodar(v, ponto, -1)
        self.assertFalse(self.t.zoom)

    def test_rodinha_no_canto_nao_mostra_fundo_vazio_ao_afastar(self):
        v = self.t.vistas[0]
        self.rodar(v, v.area_ajustada().topLeft(), 5)
        self.rodar(v, QPointF(v.width() - 1, v.height() - 1), -2)
        t = v._tamanho_no_zoom() / v.devicePixelRatioF()
        self.assertLessEqual(v.width() / 2 - v.centro.x() * t.width(), 0.5)
        self.assertLessEqual(v.height() / 2 - v.centro.y() * t.height(), 0.5)

    def test_rodinha_sincroniza_a_comparacao_e_z_volta_ao_padrao(self):
        self.teclas(K.Key_Down, K.Key_C)
        a, b = (v for v in self.t.vistas if v.isVisible())
        self.rodar(b, QPointF(b.width() / 2, b.height() / 2), 2)
        self.assertEqual((a.e.zoom, a.aproximacao, a.centro), (True, b.aproximacao, b.centro))
        self.assertNotEqual(a.aproximacao, 1)
        self.assertEqual(self.t.atual, "b1")
        self.teclas(K.Key_Z)
        self.assertFalse(a.e.zoom)
        self.teclas(K.Key_Z)
        self.assertEqual((a.e.zoom, a.aproximacao), (True, 1))

    def test_no_trecho_as_teclas_de_grupo_so_avisam(self):
        self.teclas(K.Key_Down)
        antes = [u.itens for u in self.r.unidades]
        for letra in "FVSJRI":
            with self.subTest(letra):
                self.t.recado.setText("")
                self.teclas(getattr(K, f"Key_{letra}"))
                self.assertEqual(self.t.recado.text(), f"{letra} vale só em grupos")
                self.assertFalse(self.t.botoes[letra].isEnabled())
        self.assertEqual([u.itens for u in self.r.unidades], antes)
        self.assertEqual(self.marcas("b1 b2"), [None, None])

    def test_mudar_grupos_pelo_teclado(self):
        self.teclas(K.Key_3, K.Key_S)
        self.assertEqual((self.t.u.itens, self.t.atual), (("a3", "a4"), "a3"))
        self.teclas(K.Key_J)
        self.assertEqual((self.t.u.itens, self.t.atual), (("a3", "a4", "c1", "c2"), "a3"))
        self.teclas(K.Key_R)  # continua no grupo
        self.assertEqual((self.t.u.itens, self.t.atual), (("a4", "c1", "c2"), "a4"))
        self.teclas(K.Key_I)  # a avulsa mais próxima é a que acabou de sair
        self.assertEqual((self.t.u.itens, self.t.atual), (("a3", "a4", "c1", "c2"), "a3"))
        self.teclas(K.Key_Up, K.Key_R)  # grupo de duas acaba
        self.assertIsNone(self.t.u.grupo)
        self.assertEqual(self.t.atual, "a1")

    def test_indicadores(self):
        textos = lambda: [t for t, _ in self.t.vistas[0].e.indicadores]
        self.assertEqual(textos(), ["●●●", "Escura"])
        self.teclas(K.Key_2)
        self.assertEqual(textos(), ["●○○", "Escura"])
        self.teclas(K.Key_Down)
        self.assertEqual(textos(), ["Escura"])
        self.teclas(K.Key_T)
        self.assertEqual(textos(), [])

    def test_retoma_do_mesmo_ponto(self):
        self.teclas(K.Key_Down, K.Key_P)
        self.esperar(lambda: self.banco.posicao() == "b2")
        self.fechar()
        self.banco.fechar()
        self.banco = Banco(self.pasta / "relicario.db", self.pasta)
        self.abrir()
        self.assertEqual((self.t.atual, self.marcas("b1 b2")), ("b2", ["fica", None]))

    def test_mouse_nos_botoes_e_na_faixa(self):
        QTest.mouseClick(self.t.faixa, Qt.MouseButton.LeftButton, pos=self.t.faixa.area(2).center().toPoint())
        self.assertEqual(self.t.atual, "a3")
        self.t.botoes["F"].click()
        self.assertEqual(self.marcas("a1 a2 a3 a4"), ["sai", "sai", "fica", "sai"])
        self.t.botoes["A"].click()
        self.assertEqual(self.marcas("a1 a2 a3 a4"), ["fica"] * 4)

    def test_foto_que_nao_abre_nao_trava(self):
        (self.pasta / "miniaturas" / "grande" / "b1.jpg").write_bytes(b"x")
        (self.pasta / "a1.png").unlink()
        self.teclas(K.Key_Z)
        self.esperar(lambda: ("original", "a1") in self.t.imagens.memoria)
        self.teclas(K.Key_Down)
        self.esperar(lambda: ("grande", "b1") in self.t.imagens.memoria)
        app.processEvents()
        self.assertFalse(self.r.itens["b1"].visto)
        self.teclas(K.Key_Right)
        self.assertEqual(self.t.atual, "b2")

    def test_falha_ao_salvar_avisa_e_nada_muda(self):
        with mock.patch.object(self.banco, "gravar_acao", side_effect=sqlite3.OperationalError("disk is full")):
            self.teclas(K.Key_P)
        self.assertIn("Não foi possível salvar", self.t.cartao.texto.text())
        self.assertEqual((self.marcas("a1"), self.t.atual), ([None], "a1"))

    def test_ajuda(self):
        QTest.keyClicks(self.t, "?")
        self.assertTrue(self.t.cartao.isVisible())
        self.teclas(K.Key_Return)  # só fecha
        self.assertFalse(self.t.cartao.isVisible())
        self.assertEqual(self.r.progresso()[0], 0)


class Programa(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = Path(t.name)
        modelos = [(modulo_app.analise, m, lambda: Path(__file__)) for m in ("modelo_visual", "modelo_yunet", "modelo_landmarker")]
        for modulo, nome, valor in (*modelos, (modulo_app, "pasta_dados", lambda: self.raiz / "dados"),
                                    (modulo_app.analise, "pasta_leva", lambda p, soltas=False: self.raiz / "dados" / (p.name + "_soltas" * soltas))):
            troca = mock.patch.object(modulo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)
        (self.raiz / "fotos").mkdir()

    def janela(self):
        j = modulo_app.Janela()
        j.show()
        self.addCleanup(j.close)
        return j

    def esperar_inicio(self, j):
        fim = time.monotonic() + 10
        while (j.analise or j.telas.currentWidget() is not j.inicio) and time.monotonic() < fim:
            app.processEvents()
        self.assertIs(j.telas.currentWidget(), j.inicio)

    def test_pasta_inexistente_e_falha_na_analise_voltam_ao_inicio(self):
        j = self.janela()
        j.abrir(self.raiz / "nada")
        self.assertIn("Não foi possível abrir", j.erro.text())
        with mock.patch.object(modulo_app.analise, "analisar", side_effect=RuntimeError("motivo")):
            j.abrir(self.raiz / "fotos")
            self.esperar_inicio(j)
        self.assertIn("motivo", j.erro.text())

    def test_a_mesma_pasta_nao_abre_duas_vezes(self):
        def demorada(pasta, avisar, baixar, soltas):
            while True:
                avisar("Analisando", 1, 2)
                time.sleep(0.01)
        with mock.patch.object(modulo_app.analise, "analisar", demorada):
            a, b = self.janela(), self.janela()
            a.abrir(self.raiz / "fotos")
            b.abrir(self.raiz / "fotos")
            self.assertIn("já está aberta", b.erro.text())
            a.interromper.click()
            self.esperar_inicio(a)
            self.assertEqual(a.erro.text(), "")
            b.abrir(self.raiz / "fotos")
            self.assertIsNotNone(b.analise)
            b.close()  # fechar durante a análise interrompe e espera
            self.assertIsNone(b.analise)

    def dividir(self, soltas=2, dentro=3):
        for nome in [f"{k}.jpg" for k in range(soltas)] + [f"festa/{k}.jpg" for k in range(dentro)]:
            p = self.raiz / "fotos" / nome
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(b"x")

    def abrir_anotando(self, *teclas):
        """Abre a pasta, aperta as teclas na pergunta e devolve o que foi pedido à análise."""
        pedidos = []

        def analisar(pasta, avisar, baixar, soltas):
            pedidos.append(soltas)
            if not baixar and "nuvem" in str(teclas):
                raise modulo_app.analise.PrecisaBaixar([mock.Mock(id="a", tamanho=1)], pasta)
            raise RuntimeError("fim")
        self.j = j = self.janela()
        j.activateWindow()
        with mock.patch.object(modulo_app.analise, "analisar", analisar):
            j.abrir(self.raiz / "fotos")
            for t in teclas:
                tela = j.pergunta if t == "nuvem" else j.divisao
                fim = time.monotonic() + 10
                while j.telas.currentWidget() is not tela and time.monotonic() < fim:
                    app.processEvents()
                self.assertIs(j.telas.currentWidget(), tela)
                self.texto = j.sobre_partes.text()
                QTest.keyClick(tela, K.Key_Return if t == "nuvem" else t)
            fim = time.monotonic() + 10
            while j.telas.currentWidget() is not j.inicio and time.monotonic() < fim:
                app.processEvents()
        self.assertIs(j.telas.currentWidget(), j.inicio)
        self.assertIsNone(j.trava)
        return pedidos

    def test_so_pergunta_quando_ha_soltas_e_subpastas(self):
        self.dividir(soltas=0)
        self.assertEqual(self.abrir_anotando(), [False])
        (self.raiz / "fotos" / "a.txt").write_bytes(b"x")
        self.assertEqual(self.abrir_anotando(), [False])
        self.dividir(soltas=1)
        self.assertEqual(self.abrir_anotando(K.Key_S), [True])

    def test_teclas_da_escolha(self):
        self.dividir()
        for tecla, pedido in ((K.Key_S, [True]), (K.Key_T, [False]), (K.Key_Return, [True]), (K.Key_Escape, [])):
            self.assertEqual(self.abrir_anotando(tecla), pedido)
        self.assertIn("fotos tem 2 fotos e vídeos soltos e 1 subpasta com mais 3", self.texto)
        self.assertEqual(self.j.tudo.text(), "Tudo, com as subpastas: 5")

    def test_a_escolha_vale_depois_de_baixar_da_nuvem(self):
        self.dividir()
        self.assertEqual(self.abrir_anotando(K.Key_S, "nuvem"), [True, True])
        self.assertEqual(self.abrir_anotando(K.Key_T, "nuvem"), [False, False])

    def test_destaca_a_revisao_ja_comecada(self):
        self.dividir()
        for nome, aviso, pedido in (("fotos", "começou a revisar tudo", [False]), ("fotos_soltas", "As duas revisões", [True])):
            banco = Banco(self.raiz / "dados" / nome / "relicario.db", self.raiz / "fotos")
            banco.gravar_acao("x", "a", {}, {})
            banco.fechar()
            self.assertEqual(self.abrir_anotando(K.Key_Return), pedido)
            self.assertIn(aviso, self.texto)

    def test_as_duas_revisoes_da_pasta_nao_abrem_juntas(self):
        self.dividir()
        a, b = self.janela(), self.janela()
        a.abrir(self.raiz / "fotos")
        fim = time.monotonic() + 10
        while a.telas.currentWidget() is not a.divisao and time.monotonic() < fim:
            app.processEvents()
        b.abrir(self.raiz / "fotos")
        self.assertIn("já está aberta", b.erro.text())

class Resumo(unittest.TestCase):
    """O programa com a leva já analisada e uma lixeira de mentira."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.pasta = Path(t.name)
        banco, medidas = montar(self.pasta)
        self.r = Revisao(banco, medidas)
        self.j = modulo_app.Janela()
        self.j.preferencias = QSettings(str(self.pasta / "p.ini"), QSettings.Format.IniFormat)
        self.addCleanup(self.j.close)
        self.j.pasta, self.j.destino, self.j.medidas, self.j.fora, self.j.banco = self.pasta, self.pasta, medidas, {}, banco
        self.j.show()
        self.j._mostrar_revisao("", "")
        self.enviados = []
        for nome, valor in (("impedimento", lambda: None), ("efetivar", self.efetivar)):
            troca = mock.patch.object(modulo_app.efetivacao, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def efetivar(self, pasta, destino, descartes, avisar, parar):
        banco = Banco(self.pasta / "relicario.db", self.pasta)
        for k, d in enumerate(descartes):
            avisar(k, len(descartes))
            banco.confirmar_envio(banco.iniciar_envio(d.id), "R")
            self.enviados.append(d.id)
        banco.fechar()
        return modulo_app.efetivacao.Resultado(len(descartes), 10**6 * len(descartes), {"x.png": "em uso"})

    def tecla(self, t):
        QTest.keyClick(self.j.telas.currentWidget(), t)

    def concluir(self, *ids):
        for f in ids:
            self.j.revisao.ir_ao_item(f)
            self.j.revisao.r.concluir(f, True)
        self.j.revisao.atualizar()

    def esperar_envio(self):
        fim = time.monotonic() + 5
        while self.j.envio and time.monotonic() < fim:
            app.processEvents()
        self.assertIsNone(self.j.envio)

    def test_so_envia_com_dois_enter_e_volta_a_revisao(self):
        self.j.revisao.r.fica_so_este("a1")
        self.concluir("a1", "z")
        self.tecla(K.Key_E)
        texto = " ".join(l.text() for l in self.j.resumo.findChildren(modulo_app.QLabel)) + self.j.resumo.enviar.text()
        for trecho in ("Aplicar decisões", "1 fica, 4 saem (4 MB)", "Enviar 4 fotos", "2 unidades ainda pendentes", "esvaziar a Lixeira"):
            self.assertIn(trecho, texto)
        self.assertEqual([f for _, f, _ in self.j.resumo.grade.areas() if f], ["a2", "a3", "a4", "z"])
        self.tecla(K.Key_Return)
        app.processEvents()
        self.assertEqual((self.j.resumo.cartao.isVisible(), self.j.envio), (True, None))
        self.tecla(K.Key_Return)
        self.esperar_envio()
        self.assertEqual(self.enviados, ["a2", "a3", "a4", "z"])
        self.assertIn("4 arquivos enviados à Lixeira", self.j.revisao.cartao.texto.text())
        self.assertIn("x.png: em uso", self.j.revisao.cartao.texto.text())
        self.assertEqual(self.j.revisao.r.descartes(), [])

    def enfases(self):
        t = self.j.revisao
        return t.aplicar.isEnabled(), t.aplicar.enfase, t.botoes["Enter"].enfase

    def test_com_impedimento_nao_envia(self):
        self.concluir("z")
        with mock.patch.object(modulo_app.efetivacao, "impedimento", lambda: "Envio bloqueado"):
            self.tecla(K.Key_E)
        self.tecla(K.Key_Return)
        self.tecla(K.Key_Return)
        self.assertFalse(self.j.resumo.cartao.isVisible() or self.j.envio)
        self.tecla(K.Key_Escape)
        self.assertIs(self.j.telas.currentWidget(), self.j.revisao)

    def test_sem_nada_a_aplicar_avisa_e_nao_sai_da_revisao(self):
        self.assertEqual(self.enfases(), (False, "contorno", "cheio"))
        self.tecla(K.Key_E)
        self.assertIs(self.j.telas.currentWidget(), self.j.revisao)
        self.assertIn("Nada a aplicar ainda", self.j.revisao.recado.text())

    def test_ultima_conclusao_abre_a_conferencia_sem_enviar(self):
        self.concluir("a1", "b1", "c1")
        self.j.revisao.ir_ao_item("z")
        altura = self.j.revisao.botoes["Enter"].sizeHint().height()
        self.assertEqual(self.enfases(), (True, "contorno", "cheio"))
        self.tecla(K.Key_Return)  # nada fica: pede confirmação
        self.tecla(K.Key_Return)
        self.assertIs(self.j.telas.currentWidget(), self.j.resumo)
        self.assertIn("Revisão concluída", [l.text() for l in self.j.resumo.findChildren(modulo_app.QLabel)])
        self.tecla(K.Key_Return)  # um Enter a mais só abre a pergunta
        self.assertEqual((self.j.resumo.cartao.isVisible(), self.j.envio), (True, None))
        self.tecla(K.Key_Escape)
        self.tecla(K.Key_Escape)
        self.assertIs(self.j.telas.currentWidget(), self.j.revisao)
        self.assertEqual(self.enfases(), (True, "cheio", ""))
        self.assertEqual(self.j.revisao.botoes["Enter"].sizeHint().height(), altura)
        self.tecla(K.Key_U)  # reabre a avulsa
        self.assertEqual(self.enfases(), (True, "contorno", "cheio"))

    def test_quando_tudo_fica_nao_ha_o_que_enviar(self):
        for f in ("a1", "b1", "c1", "z"):
            self.j.revisao.ir_ao_item(f)
            self.tecla(K.Key_A)
            self.j.revisao.concluir(confirmado=True)
        self.assertIs(self.j.telas.currentWidget(), self.j.resumo)
        app.processEvents()
        self.assertIn("Revisão concluída: tudo fica", [l.text() for l in self.j.resumo.findChildren(modulo_app.QLabel)])
        self.assertFalse(self.j.resumo.enviar.isVisible())
        self.tecla(K.Key_Return)
        self.tecla(K.Key_Return)
        self.assertFalse(self.j.resumo.cartao.isVisible() or self.j.envio)
        self.tecla(K.Key_Escape)
        self.assertEqual(self.enfases(), (True, "contorno", ""))

    def test_conferencia_segue_a_linha_do_tempo_e_marca_onde_nada_fica(self):
        self.j.revisao.r.fica_so_este("a1")
        self.concluir("a1", "b1", "c1", "z")
        self.tecla(K.Key_E)
        app.processEvents()
        grade = self.j.resumo.grade
        self.assertEqual(grade.secoes, [("qua 01/07/2026: 7 saem", ["a2", "a3", "a4", "b1", "b2", "c1", "c2"]),
                                        ("Data incerta: 1 sai", ["z"])])
        self.assertEqual([d.id for d in self.j.resumo.descartes], [f for _, fs in grade.secoes for f in fs])
        self.assertEqual(grade.sozinhos, {"b1", "b2", "c1", "c2", "z"})
        im = grade.grab().toImage()
        marcados = {f for _, f, a in grade.areas()
                    if f and im.pixelColor(int(a.right()) - 11, int(a.y()) + 11).name() == estilo.ALERTA}
        self.assertEqual(marcados, grade.sozinhos)

    def test_miniatura_leva_de_volta_ao_item(self):
        self.concluir("b1")
        self.tecla(K.Key_E)
        app.processEvents()
        area = next(a for _, f, a in self.j.resumo.grade.areas() if f == "b2")
        QTest.mouseClick(self.j.resumo.grade, Qt.MouseButton.LeftButton, pos=area.center().toPoint())
        self.assertIs(self.j.telas.currentWidget(), self.j.revisao)
        self.assertEqual(self.j.revisao.atual, "b2")

    def test_tudo_concluido_enter_abre_o_resumo_e_no_fim_volta_ao_inicio(self):
        self.concluir("a1", "b1", "c1", "z")
        self.tecla(K.Key_Return)
        self.assertIs(self.j.telas.currentWidget(), self.j.resumo)
        self.tecla(K.Key_Return)
        self.tecla(K.Key_Return)
        self.esperar_envio()
        self.assertIs(self.j.telas.currentWidget(), self.j.inicio)
        self.assertIn("9 arquivos enviados", self.j.erro.text())

    def test_fechar_durante_o_envio_para_e_espera(self):
        def demorado(pasta, destino, descartes, avisar, parar):
            while not parar():
                time.sleep(0.01)
            self.enviados.append("parou")
            return modulo_app.efetivacao.Resultado(interrompido=True)
        self.concluir("z")
        self.tecla(K.Key_E)
        with mock.patch.object(modulo_app.efetivacao, "efetivar", demorado):
            self.tecla(K.Key_Return)
            self.tecla(K.Key_Return)
            self.j.close()
        app.processEvents()
        self.assertEqual((self.enviados, self.j.envio), (["parou"], None))


if __name__ == "__main__":
    unittest.main()
