"""Arquivos só na nuvem, imitados pela API do próprio Windows (testes/nuvem_sintetica.py). Nada do OneDrive é usado.
Uso: python -m unittest testes.teste_nuvem"""
import os
import sys
import tempfile
import time
import unittest
from io import BytesIO
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from relicario import efetivacao as E
from relicario.caminhos import modelo_landmarker, modelo_visual, modelo_yunet
from relicario.leva import analise, nuvem
from relicario.leva.banco import Banco
from relicario.leva.inventario import listar
from relicario.revisao import Revisao
from relicario.tela import app as modulo_app
from relicario.tela import estilo
from testes.leva_sintetica import fundo
from testes.teste_efetivacao import LixeiraFalsa

app = QApplication.instance() or QApplication([])
estilo.aplicar(app)


def jpg(semente: int) -> bytes:
    b = BytesIO()
    fundo(semente, (640, 480)).save(b, "JPEG")
    return b.getvalue()


def com_hora(semente: int, segundos: int) -> bytes:
    im, b = fundo(semente, (640, 480)), BytesIO()
    exif = im.getexif()
    exif.get_ifd(0x8769)[0x9003] = f"2026:07:01 09:{segundos // 60:02}:{segundos % 60:02}"
    im.save(b, "JPEG", exif=exif)
    return b.getvalue()


@unittest.skipUnless(sys.platform == "win32", "a API de nuvem é do Windows")
class NaNuvem(unittest.TestCase):
    def setUp(self):
        from testes.nuvem_sintetica import Nuvem
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = Path(t.name).resolve()
        self.pasta = self.raiz / "fotos"
        self.pasta.mkdir()
        self.n = Nuvem(self.pasta)
        self.n.__enter__()
        self.addCleanup(self.n.__exit__)
        troca = mock.patch.object(analise, "pasta_leva", lambda p, soltas=False: self.raiz / "dados")
        troca.start()
        self.addCleanup(troca.stop)

    def distantes(self):
        return sorted(p.name for p in E.na_nuvem(list(self.pasta.iterdir())))


def baixando(pasta, *resto):
    """Aceita toda pergunta. Devolve (resultado, quantos arquivos cada pergunta mostrou)."""
    licenca, perguntas = set(), []
    while True:
        try:
            return analise.analisar(pasta, *resto, baixar=licenca), perguntas
        except analise.PrecisaBaixar as e:
            perguntas.append(len(e.ids))
            licenca |= e.ids


class Originais(NaNuvem):
    def test_zoom_e_video_nao_baixam_sem_licenca(self):
        from relicario.tela.imagens import Imagens
        self.n.criar("a.jpg", jpg(1))
        im = Imagens(lambda tipo, id_: self.pasta / f"{id_}.jpg")
        im.pegar("original", "a")
        im.fila.waitForDone()
        app.processEvents()
        self.assertTrue(im.pegar("original", "a").isNull())
        self.assertEqual(self.n.pedidos, [])


class Listar(NaNuvem):
    def test_listar_nao_baixa_e_usa_a_extensao(self):
        for nome in ("a.JPG", "b.png", "c.heic", "d.mp4", "e.mkv", "f.txt"):
            self.n.criar(nome, b"x" * 5000)
        (self.pasta / "aqui.jpg").write_bytes(jpg(1))
        inv = listar(self.pasta)
        self.assertEqual({i.arquivo: (i.tipo, i.motivo, i.na_nuvem) for i in inv.itens}, {
            "a.JPG": ("foto", None, True), "b.png": ("foto", None, True), "d.mp4": ("video", None, True),
            "c.heic": ("foto", "fotos HEIC ainda não são analisadas", True),
            "e.mkv": ("video", "formato não reconhecido", True), "aqui.jpg": ("foto", None, False)})
        self.assertEqual((inv.outros, self.n.pedidos), (1, []))
        self.assertEqual({i.tamanho for i in inv.itens if i.na_nuvem}, {5000})

    def test_interromper_nao_espera_a_nuvem(self):
        self.n.criar("a.jpg", b"x" * 5000)
        self.n.demora = 3

        def avisar(_):
            raise KeyboardInterrupt
        inicio = time.monotonic()
        with self.assertRaises(KeyboardInterrupt):
            nuvem.baixar({"a": self.pasta / "a.jpg"}, avisar)
        self.assertLess(time.monotonic() - inicio, 1)
        time.sleep(3.5)  # a linha largada termina antes de a pasta de teste ser desfeita


@unittest.skipUnless(all(m().exists() for m in (modelo_landmarker, modelo_visual, modelo_yunet)), "modelos não instalados")
class Analisar(NaNuvem):
    def test_so_baixa_com_licenca_e_nao_baixa_de_novo(self):
        for nome in ("a.jpg", "b.jpg"):
            self.n.criar(nome, jpg(1))
        self.n.criar("c.heic", b"x" * 5000)
        with self.assertRaises(analise.PrecisaBaixar) as e:
            analise.analisar(self.pasta)
        self.assertEqual((len(e.exception.ids), e.exception.bytes, e.exception.cabe), (2, 2 * len(jpg(1)), True))
        self.assertEqual(self.n.pedidos, [])
        with mock.patch.object(analise.shutil, "disk_usage", lambda p: mock.Mock(free=10**9)), \
                self.assertRaises(analise.PrecisaBaixar):  # sem espaço, nem com licença
            analise.analisar(self.pasta, baixar=e.exception.ids)
        self.assertEqual(self.n.pedidos, [])

        r, _ = baixando(self.pasta)
        self.assertEqual((set(self.n.pedidos), len(r.grupos), list(r.motivos)), ({"a.jpg", "b.jpg"}, 1, ["c.heic"]))
        self.n.pedidos.clear()
        self.n.esvaziar("a.jpg")
        self.assertEqual(self.distantes(), ["a.jpg", "c.heic"])
        r = analise.analisar(self.pasta)  # já analisada: reabrir não pede nada
        self.assertEqual((self.n.pedidos, r.analisadas, len(r.grupos)), ([], 0, 1))

    def test_nuvem_fora_do_ar_nao_para_a_leva(self):
        self.n.criar("a.jpg", jpg(1))
        (self.pasta / "aqui.jpg").write_bytes(jpg(2))
        self.n.fora_do_ar = True
        r, _ = baixando(self.pasta)
        self.assertEqual((r.motivos, r.analisadas), ({"a.jpg": nuvem.NAO_BAIXOU}, 1))


    def test_vizinha_na_nuvem_tambem_pede_licenca(self):
        for nome in ("a.jpg", "b.jpg"):
            self.n.criar(nome, com_hora(1, 0))
        baixando(self.pasta)
        for nome in ("a.jpg", "b.jpg"):
            self.n.esvaziar(nome)
        self.n.pedidos.clear()
        self.n.criar("c.jpg", com_hora(1, 5))
        etapas = []
        r, perguntas = baixando(self.pasta, lambda etapa, *_: etapas.append(etapa))
        self.assertEqual((perguntas, sorted(self.n.pedidos), len(r.grupos[0])), ([1, 2], ["a.jpg", "b.jpg", "c.jpg"], 3))
        self.assertGreater(etapas[-3:].count("Agrupando"), 1)  # a releitura também pode ser interrompida

    def test_extensao_errada_nao_perde_decisoes(self):
        """Na nuvem, o conteúdo não pode ser visto: vale o que a análise já sabia."""
        from testes.teste_video import gravar_video
        gravar_video(self.raiz / "v.mp4", 3, 1)
        self.n.criar("a.HEIC", com_hora(1, 0))
        self.n.criar("b.jpg", com_hora(1, 3))
        self.n.criar("v.jpg", (self.raiz / "v.mp4").read_bytes())
        self.n.criar("d.jfif", com_hora(9, 900))
        for nome in ("a.HEIC", "v.jpg"):
            (self.pasta / nome).read_bytes()  # chegaram a ser baixados, e a análise viu o conteúdo
        r, _ = baixando(self.pasta)
        self.assertEqual((r.motivos, len(r.grupos)), ({}, 1))
        for decidida in (False, True):
            if decidida:
                banco = Banco(self.raiz / "dados" / "relicario.db", self.pasta)
                regras = Revisao(banco, r.medidas)
                for u in regras.unidades:
                    regras.marcar(u.itens[0], "fica")
                    regras.concluir(u.itens[0], True)
                antes = banco.itens()
                banco.fechar()
            for nome in ("a.HEIC", "b.jpg", "v.jpg", "d.jfif"):
                if not nuvem.so_na_nuvem((self.pasta / nome).stat()):
                    self.n.esvaziar(nome)
            r = analise.analisar(self.pasta)
            self.assertEqual((r.motivos, len(r.grupos)), ({}, 1))
        banco = Banco(self.raiz / "dados" / "relicario.db", self.pasta)
        self.assertEqual(banco.itens(), antes)
        banco.fechar()


class Enviar(NaNuvem):
    def setUp(self):
        super().setUp()
        for nome in ("a.jpg", "b.jpg"):
            self.n.criar(nome, b"\xff\xd8\xff" + bytes(5000))
        (self.raiz / "lixeira").mkdir()
        self.lixeira = LixeiraFalsa(self.raiz / "lixeira")
        self.banco = Banco(self.raiz / "dados" / "relicario.db", self.pasta)
        self.addCleanup(self.banco.fechar)
        itens = listar(self.pasta).itens
        self.banco.gravar_analise([(i, None, None) for i in itens], [])
        r = Revisao(self.banco, {i.id: {"hora": None} for i in itens})
        r.concluir(itens[0].id, True)
        self.descartes = r.descartes()

    def enviar(self, **k):
        return E.efetivar(self.pasta, self.raiz / "dados", self.descartes, lixeira=self.lixeira, **k)

    def test_baixa_antes_de_enviar(self):
        no_envio = []
        self.lixeira.antes = lambda arquivo: no_envio.append(nuvem.so_na_nuvem(arquivo.stat()))
        r = self.enviar()
        self.assertEqual((r.enviados, r.mantidos, r.alerta, no_envio), (2, {}, "", [False, False]))
        self.assertEqual({p.stat().st_size for p in (self.raiz / "lixeira").iterdir()}, {5003})

    def test_o_que_nao_baixa_nao_sai(self):
        self.n.fora_do_ar = True
        r = self.enviar()
        self.assertEqual((r.enviados, r.mantidos), (0, dict.fromkeys(("a.jpg", "b.jpg"), nuvem.NAO_BAIXOU)))
        self.assertEqual(self.distantes(), ["a.jpg", "b.jpg"])

    def test_sem_espaco_nao_baixa_nem_envia(self):
        with mock.patch.object(E.shutil, "disk_usage", lambda p: mock.Mock(free=10**9)):
            r = self.enviar()
        self.assertEqual((r.enviados, len(r.mantidos), self.n.pedidos), (0, 2, []))

    def test_nao_baixa_o_que_nao_cabe_na_lixeira(self):
        self.lixeira.livre = 1000
        r = self.enviar()
        self.assertIn("Nada foi enviado", r.alerta)
        self.assertEqual((r.enviados, self.n.pedidos), (0, []))

    def test_volta_para_a_nuvem_no_meio_do_lote(self):
        self.lixeira.antes = lambda arquivo: self.n.esvaziar("b.jpg")
        r = self.enviar()
        self.assertEqual((r.enviados, r.mantidos), (1, {"b.jpg": "está só na nuvem"}))
        self.assertTrue((self.pasta / "b.jpg").exists())

    def test_parar_durante_o_download(self):
        r = self.enviar(parar=lambda: True)
        self.assertEqual((r.enviados, r.interrompido, len(self.banco.envios_em_andamento())), (0, True, 0))
        time.sleep(0.5)


class Pergunta(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz, self.pedidos = Path(t.name), []
        (self.raiz / "fotos").mkdir()
        existe = lambda: Path(__file__)
        for modulo, nome, valor in ((analise, "modelo_visual", existe), (analise, "modelo_yunet", existe),
                                    (analise, "modelo_landmarker", existe), (modulo_app, "pasta_dados", lambda: self.raiz / "dados"),
                                    (analise, "pasta_leva", lambda p, soltas=False: self.raiz / "dados" / p.name),
                                    (analise, "analisar", self.analisar)):
            troca = mock.patch.object(modulo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)
        self.j = modulo_app.Janela()
        self.addCleanup(self.j.close)
        self.j.show()

    def analisar(self, pasta, avisar, baixar, soltas):
        self.pedidos.append(baixar)
        if baixar == {"a", "b"}:
            raise RuntimeError("fim do teste")
        raise analise.PrecisaBaixar([mock.Mock(id=f, tamanho=3 * 10**6) for f in "ab"], pasta)

    def esperar(self, tela):
        fim = time.monotonic() + 10
        while self.j.telas.currentWidget() is not tela and time.monotonic() < fim:
            app.processEvents()
        self.assertIs(self.j.telas.currentWidget(), tela)

    def test_enter_baixa_e_esc_volta(self):
        self.j.activateWindow()
        self.j.abrir(self.raiz / "fotos")
        self.esperar(self.j.pergunta)
        self.assertIn("2 arquivos desta pasta estão só no OneDrive", self.j.explicacao.text())
        self.assertIn("6 MB", self.j.explicacao.text())
        QTest.keyClick(self.j.pergunta, Qt.Key.Key_Escape)
        self.assertIs(self.j.telas.currentWidget(), self.j.inicio)
        self.assertEqual((self.pedidos, self.j.trava), ([set()], None))

        self.j.abrir(self.raiz / "fotos")
        self.esperar(self.j.pergunta)
        QTest.keyClick(self.j.pergunta, Qt.Key.Key_Return)
        self.esperar(self.j.inicio)
        self.assertEqual(self.pedidos, [set(), set(), {"a", "b"}])
        self.assertIn("fim do teste", self.j.erro.text())

    def test_sem_espaco_so_da_para_voltar(self):
        with mock.patch.object(analise.shutil, "disk_usage", lambda p: mock.Mock(free=10**9)):
            self.j.abrir(self.raiz / "fotos")
            self.esperar(self.j.pergunta)
        self.j.activateWindow()
        self.assertIn("Não há espaço suficiente", self.j.explicacao.text())
        QTest.keyClick(self.j.pergunta, Qt.Key.Key_Return)
        fim = time.monotonic() + 0.5
        while time.monotonic() < fim:
            app.processEvents()
        self.assertEqual((self.j.baixar.isVisible(), self.pedidos), (False, [set()]))
        self.assertIs(self.j.telas.currentWidget(), self.j.pergunta)


if __name__ == "__main__":
    unittest.main()
