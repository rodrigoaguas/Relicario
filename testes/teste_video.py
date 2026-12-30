"""Vídeos: dados do arquivo, agrupamento, regras, análise e reprodução. Só vídeos sintéticos.
Uso: python -m unittest testes.teste_video"""
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import cv2
import numpy as np
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt, QTimeZone
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from relicario.calculo import videos
from relicario.caminhos import modelo_landmarker, modelo_visual, modelo_yunet
from relicario.leva import analise, video
from relicario.leva.banco import Banco
from relicario.leva.inventario import Item
from relicario.leva.leitura import miniaturas
from relicario.revisao import Recusa, Revisao
from relicario.tela import estilo
from relicario.tela.resumo import TelaResumo
from relicario.tela.revisao import TelaRevisao
from testes.leva_sintetica import fundo

K = Qt.Key
app = QApplication.instance() or QApplication([])
estilo.aplicar(app)
CRIACAO = datetime(2026, 7, 1, 13, 0, 30, tzinfo=timezone.utc)


def gravar_video(caminho: Path, semente: int, segundos=2.0, criacao: datetime | None = None, desloca=0):
    im = cv2.cvtColor(np.asarray(fundo(semente, (320, 240), desloca)), cv2.COLOR_RGB2BGR)
    w = cv2.VideoWriter(str(caminho), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*"mp4v"), 10, (320, 240))
    for _ in range(round(segundos * 10)):
        w.write(im)
    w.release()
    if criacao:
        dados = bytearray(caminho.read_bytes())
        p = dados.index(b"mvhd") + 8
        dados[p:p + 4] = int((criacao - video.MAC).total_seconds()).to_bytes(4)
        caminho.write_bytes(dados)


def deitar(caminho: Path):
    """Como o celular grava em pé: quadros deitados e a ordem de girar 90 graus."""
    dados = bytearray(caminho.read_bytes())
    p = dados.index(b"tkhd") + 44
    dados[p:p + 36] = b"".join(v.to_bytes(4, signed=True) for v in (0, 65536, 0, -65536, 0, 0, 0, 0, 1 << 30))
    caminho.write_bytes(dados)


def caixa(tipo: bytes, conteudo: bytes, longa=False) -> bytes:
    n = len(conteudo) + (16 if longa else 8)
    return (b"\0\0\0\x01" + tipo + n.to_bytes(8) if longa else n.to_bytes(4) + tipo) + conteudo


def mvhd(criacao: int, segundos: int, versao=0) -> bytes:
    t = 8 if versao else 4
    return caixa(b"mvhd", bytes([versao, 0, 0, 0]) + criacao.to_bytes(t) * 2 + (1000).to_bytes(4) + (segundos * 1000).to_bytes(t))


def meta_da_apple(iso=False, **valores) -> bytes:
    nomes = [b"com.apple.quicktime." + n.replace("_", ".").encode() for n in valores]
    keys = caixa(b"keys", bytes(4) + len(nomes).to_bytes(4) + b"".join(caixa(b"mdta", n) for n in nomes))
    ilst = caixa(b"ilst", b"".join(caixa(k.to_bytes(4), caixa(b"data", (1).to_bytes(4) + bytes(4) + v.encode()))
                                   for k, v in enumerate(valores.values(), 1)))
    return caixa(b"meta", bytes(4) * iso + caixa(b"hdlr", bytes(24)) + keys + ilst)


class Dados(unittest.TestCase):
    def ler(self, *caixas: bytes, marca=b"isom") -> dict:
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "v.mp4"
            p.write_bytes(caixa(b"ftyp", marca + bytes(8)) + b"".join(caixas))
            return video.ler_dados(p)

    def segundos(self, origem=video.MAC):
        return int((CRIACAO - origem).total_seconds())

    def test_android_com_o_indice_no_fim_e_lugar(self):
        lugar = caixa(b"udta", caixa(b"\xa9xyz", b"\x00\x12\x15\xc7-22.9000-043.1700/"))
        for versao in (0, 1):
            d = self.ler(caixa(b"mdat", bytes(500), longa=True), caixa(b"moov", mvhd(self.segundos(), 30, versao) + lugar))
            self.assertEqual((d["criacao"], d["duracao"], d["gps"], d["apple"]), (CRIACAO, 30.0, [-22.9, -43.17], False))

    def test_hora_contada_desde_1970_e_ausente(self):
        self.assertEqual(self.ler(caixa(b"moov", mvhd(self.segundos(video.UNIX), 5)))["criacao"], CRIACAO)
        self.assertIsNone(self.ler(caixa(b"moov", mvhd(0, 5)))["criacao"])

    def test_apple(self):
        for iso in (False, True):
            d = self.ler(caixa(b"moov", mvhd(self.segundos(), 5) + meta_da_apple(
                iso, make="Apple", model="iPhone", creationdate="2026-07-01T10:00:30-0300", location_ISO6709="-22.9-043.17+008/")),
                marca=b"qt  ")
            self.assertEqual((d["local"], d["aparelho"], d["gps"], d["apple"]),
                             (datetime(2026, 7, 1, 10, 0, 30), "Apple iPhone", [-22.9, -43.17], True))

    def test_arquivo_cortado_ou_estranho_nao_derruba(self):
        inteiro = caixa(b"moov", mvhd(self.segundos(), 5) + meta_da_apple(make="x"))
        for n in range(len(inteiro)):
            self.ler(inteiro[:n])
        self.assertIsNone(self.ler(caixa(b"moov", caixa(b"udta", caixa(b"\xa9xyz", b"abcdxx"))))["gps"])

    def test_hora_do_comeco(self):
        utc = lambda *h: datetime(2026, 7, 1, *h, tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
        base = {"criacao": CRIACAO, "duracao": 30.0, "local": None, "apple": False}
        for nome, extra, esperada in (
                ("VID_20260701_101112.mp4", {}, datetime(2026, 7, 1, 10, 11, 12)),
                ("VID20260701101112.mp4", {}, datetime(2026, 7, 1, 10, 11, 12)),
                ("PXL_20260701_131112123.mp4", {}, utc(13, 11, 12)),
                ("Cópia de PXL_20260701_131112123.mp4", {}, utc(13, 11, 12)),
                ("video_2026-07-01_10-11-12.mp4", {}, None),
                ("signal-2026-07-01-10-11-12-123.mp4", {}, None),
                ("filme.mp4", {}, utc(13, 0, 0)),                         # Android: a hora gravada é a do fim
                ("IMG_1234.MOV", {"apple": True}, utc(13, 0, 30)),
                ("IMG_1234.MOV", {"apple": True, "local": datetime(2026, 7, 1, 9)}, datetime(2026, 7, 1, 9)),
                ("20269999_999999.mp4", {}, utc(13, 0, 0)),
                ("VID-20260701-WA0003.mp4", {}, None),
                ("filme.mp4", {"criacao": None}, None)):
            with self.subTest(nome, **extra):
                self.assertEqual(video.hora_de_inicio(nome, base | extra), esperada)


    @unittest.skipUnless(QTimeZone.systemTimeZoneId() == b"America/Sao_Paulo", "depende do fuso do computador")
    def test_antigo_horario_de_verao(self):
        for ano, hora in ((2018, 10), (2026, 9)):
            self.assertEqual(video._local(datetime(ano, 1, 10, 12, tzinfo=timezone.utc)), datetime(ano, 1, 10, hora))

    def test_duracao_absurda_e_ignorada(self):
        d = self.ler(caixa(b"moov", caixa(b"mvhd", b"\x01\0\0\0" + bytes(16) + (1).to_bytes(4) + (2**63 - 1).to_bytes(8))))
        self.assertEqual(d["duracao"], 0.0)


def medidas(inicio: float | None, duracao: float, cena=0, gps=None) -> dict:
    """inicio em segundos depois das 9 h; cenas diferentes não têm nada em comum."""
    return {"hora": None if inicio is None else datetime(2026, 7, 1, 9) + timedelta(seconds=inicio), "duracao": duracao,
            "gps": gps, "cls": np.eye(9)[[cena] * 3], "patch": np.eye(9)[[cena] * 3], "largura": 320, "altura": 240}


class Agrupamento(unittest.TestCase):
    RIO, SP = [-22.90, -43.17], [-23.55, -46.63]

    def test_grupos(self):
        for nome, itens, esperado in (
                ("ao mesmo tempo, mesmo com imagens diferentes", {"a": (0, 60, 0), "b": (30, 60, 1)}, [["a", "b"]]),
                ("um curto dentro do longo e outro depois", {"a": (0, 600, 0), "b": (10, 5, 1), "c": (300, 5, 2)}, [["a", "b", "c"]]),
                ("em sequência e parecidos", {"a": (0, 10, 0), "b": (60, 10, 0)}, [["a", "b"]]),
                ("em sequência e diferentes", {"a": (0, 10, 0), "b": (60, 10, 1)}, []),
                ("emendados pela hora em segundos inteiros", {"a": (0, 10, 0), "b": (9, 10, 1)}, []),
                ("parecidos, mas com pausa longa", {"a": (0, 10, 0), "b": (700, 10, 0)}, []),
                ("ao mesmo tempo, em lugares distantes", {"a": (0, 60, 0, self.RIO), "b": (5, 60, 0, self.SP)}, []),
                ("um sem lugar no meio não une os distantes",
                 {"a": (0, 60, 0, self.RIO), "b": (5, 60, 0), "c": (10, 60, 0, self.SP)}, [["a", "b"]]),
                ("dois celulares alternados", {"a": (0, 10, 0), "b": (12, 8, 1), "c": (25, 10, 0)}, [["a", "c"]]),
                ("depois de um longo, com um curto no meio",
                 {"a": (0, 600, 0), "b": (10, 5, 1), "c": (605, 10, 0)}, [["a", "b", "c"]]),
                ("sem hora", {"a": (None, 10, 0), "b": (None, 10, 0)}, []),
                ("dois grupos", {"d": (900, 60, 0), "c": (890, 60, 1), "b": (5, 20, 1), "a": (0, 20, 0)}, [["a", "b"], ["c", "d"]])):
            with self.subTest(nome):
                self.assertEqual(videos.agrupar({f: medidas(*m) for f, m in itens.items()}), esperado)


class Base(unittest.TestCase):
    """Dois grupos de fotos com um de vídeos no meio, um vídeo avulso e uma foto avulsa."""
    ITENS = {"f1": 0, "f2": 5, "v1": 60, "v2": 70, "g1": 200, "g2": 205, "va": 3000, "fa": 3010}
    GRUPOS = [["f1", "f2"], ["v1", "v2"], ["g1", "g2"]]

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.pasta = Path(t.name)
        self.medidas, itens = {}, []
        for f, inicio in self.ITENS.items():
            m = self.medidas[f] = medidas(inicio, 2.0)
            if not f.startswith("v"):
                del m["duracao"]
                m |= {"cls": m["cls"][0], "patch": m["patch"][0], "indicadores": {
                    "mp": 1.0, "rostos": [], "area_nitida": 1.0, "luz": {"media": 0.5, "estourado": 0.0, "escuro": 0.0}}}
            tipo = "video" if f.startswith("v") else "foto"
            itens.append((Item(f, f + (".mp4" if tipo == "video" else ".jpg"), tipo, 10**6, 1, None), m["hora"].isoformat(), None))
        self.itens = itens
        self.banco = Banco(self.pasta / "relicario.db", self.pasta)
        self.addCleanup(self.banco.fechar)
        self.banco.gravar_analise(itens, self.GRUPOS)
        self.r = Revisao(self.banco, self.medidas)


class Regras(Base):
    def test_grupos_nao_misturam_fotos_e_videos(self):
        self.assertEqual([u.cena for u in self.r.unidades if u.grupo is not None], [(1, 2), None, (2, 2)])
        self.r.incluir_proxima("v1")
        self.assertEqual(self.r.unidades[1].itens, ("v1", "v2", "va"))
        with self.assertRaisesRegex(Recusa, "mesmo tipo"):
            self.r.incluir_proxima("v1")
        with self.assertRaisesRegex(Recusa, "mesmo tipo"):
            self.r.juntar("v1")
        self.r.juntar("f1")
        self.assertEqual(self.r.unidades[0].itens, ("f1", "f2", "g1", "g2"))

    def test_indicadores_so_das_fotos(self):
        self.assertEqual(self.r.indicadores(self.r.unidades[1]), {})
        self.assertEqual(set(self.r.indicadores(self.r.unidades[3])), {"fa"})

    def test_leva_decidida_na_versao_sem_videos_ganha_os_videos(self):
        """Antes, os vídeos ficavam no banco, mas fora da linha do tempo."""
        with self.banco.con:
            self.banco.con.execute("DELETE FROM grupo_item WHERE item LIKE 'v%'")
            self.banco.con.execute("UPDATE item SET na_linha = 0 WHERE tipo = 'video'")
        r = Revisao(self.banco, self.medidas)
        r.concluir("f1", True)
        self.assertNotIn("v1", self.banco.na_linha())
        self.banco.gravar_analise(self.itens, [["v1", "v2"]])
        r = Revisao(self.banco, self.medidas)
        self.assertEqual([u.itens for u in r.unidades], [("f1", "f2"), ("v1", "v2"), ("g1", "g2"), ("va", "fa")])
        self.assertEqual([r.concluida(u) for u in r.unidades], [True, False, False, False])


    def test_video_novo_em_trecho_concluido_pede_o_segundo_enter(self):
        self.r.marcar("fa", "fica")
        self.r.concluir("fa", True)
        self.r.marcar("va", None)  # só ele volta a pendente
        for f in ("va", "fa"):
            self.r.ver([f], f)
        c = self.r.contar(self.r.unidades[3])
        self.assertEqual((c.ficam, c.nada_fica), (1, True))
        with self.assertRaisesRegex(Recusa, "confirmar"):
            self.r.concluir("va")
        self.r.marcar("va", "fica")
        self.r.concluir("va")


class Tela(Base):
    def setUp(self):
        super().setUp()
        for sub in ("grande", "mini"):
            (self.pasta / "miniaturas" / sub).mkdir(parents=True)
        for f in self.ITENS:
            for m in miniaturas(self.pasta / "miniaturas", f):
                fundo(1, (320, 240)).save(m, "JPEG")
        for f in ("v1", "v2", "va"):
            gravar_video(self.pasta / f"{f}.mp4", 1)
        self.t = TelaRevisao(self.r, self.pasta, self.pasta / "miniaturas",
                             QSettings(str(self.pasta / "p.ini"), QSettings.Format.IniFormat), {})
        self.addCleanup(self.t.close)
        self.addCleanup(self.t.encerrar)
        self.t.resize(1200, 760)
        self.t.show()
        self.t.ir_ao_item("v1")

    def esperar(self, pronto, limite=10):
        fim = time.monotonic() + limite
        while not pronto() and time.monotonic() < fim:
            app.processEvents()
        self.assertTrue(pronto())

    def tecla(self, t):
        QTest.keyClick(self.t, t)

    def tocar(self):
        self.tecla(K.Key_Space)
        self.esperar(lambda: self.t.tocador.quadro.isVisible())

    def solto(self, f):
        """No Windows, um arquivo aberto não pode ser renomeado."""
        p = self.pasta / f"{f}.mp4"
        p.rename(p.with_suffix(".x")).rename(p)

    def test_espaco_toca_pausa_e_no_fim_volta_a_miniatura(self):
        self.tocar()
        foto = self.t.vistas[0]
        self.assertTrue(foto.andamento[2])
        self.assertTrue(foto.area_ajustada().adjusted(-1, -1, 1, 1).contains(self.t.tocador.quadro.geometry()))
        self.tecla(K.Key_Space)
        self.esperar(lambda: not self.t.tocador.tocando)
        self.assertTrue(self.t.tocador.quadro.isVisible())
        self.tecla(K.Key_Space)
        self.assertTrue(self.t.tocador.tocando)
        self.esperar(lambda: self.t.tocador.id is None)
        self.assertEqual((foto.andamento, self.t.tocador.quadro.isVisible()), (None, False))
        self.solto("v1")

    def test_mouse_toca_e_pausa(self):
        self.esperar(lambda: self.r.itens["v1"].visto)
        QTest.mouseClick(self.t.vistas[0], Qt.MouseButton.LeftButton)
        self.esperar(lambda: self.t.tocador.quadro.isVisible())
        QTest.mouseClick(self.t.tocador.quadro, Qt.MouseButton.LeftButton)
        self.assertFalse(self.t.tocador.tocando)
        self.assertEqual(self.t.tocador.id, "v1")

    def test_barra_leva_ao_ponto_clicado_ou_arrastado(self):
        foto = self.t.vistas[0]
        self.tocar()
        player = self.t.tocador.player
        self.tecla(K.Key_Space)
        self.esperar(lambda: not self.t.tocador.tocando)
        foto.grab()

        def ponto(fracao):
            return QPointF(foto._barra.x() + foto._barra.width() * fracao, foto._barra.center().y() + 8).toPoint()
        QTest.mouseClick(foto, Qt.MouseButton.LeftButton, pos=ponto(0.75))
        self.assertAlmostEqual(player.position() / player.duration(), 0.75, delta=0.02)
        self.assertAlmostEqual(foto.andamento[0], 1.5, delta=0.05)
        QTest.mousePress(foto, Qt.MouseButton.LeftButton, pos=ponto(0.5))
        QTest.mouseMove(foto, ponto(0.25))
        self.assertAlmostEqual(player.position() / player.duration(), 0.25, delta=0.02)
        QTest.mouseMove(foto, ponto(-3))  # fora da barra, vale a ponta
        self.assertEqual(player.position(), 0)
        QTest.mouseRelease(foto, Qt.MouseButton.LeftButton, pos=ponto(0.25))
        QTest.mouseMove(foto, ponto(0.75))  # solto, não arrasta mais
        self.assertEqual((player.position(), self.t.tocador.tocando, self.t.tocador.id), (0, False, "v1"))

    def test_levar_ao_fim_enquanto_toca_volta_a_miniatura(self):
        foto = self.t.vistas[0]
        self.tocar()
        foto.grab()
        barra = foto._barra
        QTest.mousePress(foto, Qt.MouseButton.LeftButton, pos=barra.center().toPoint())
        QTest.mouseMove(foto, barra.topRight().toPoint() + QPoint(5, 0))
        self.esperar(lambda: self.t.tocador.id is None)
        QTest.mouseMove(foto, barra.center().toPoint())
        QTest.mouseRelease(foto, Qt.MouseButton.LeftButton, pos=barra.center().toPoint())
        self.assertEqual((foto.andamento, self.t.tocador.id), (None, None))

    def test_velocidade_pela_tecla_e_pelo_mouse(self):
        foto = self.t.vistas[0]
        self.tecla(K.Key_L)  # antes de tocar, já vale
        self.assertEqual((self.t.tocador.velocidade, self.t.recado.text()), (1.25, "Velocidade: 1,25x"))
        self.tocar()
        self.assertEqual((self.t.tocador.player.playbackRate(), foto.andamento[3]), (1.25, 1.25))
        foto.grab()
        QTest.mouseClick(foto, Qt.MouseButton.LeftButton, pos=foto._velocidade.center().toPoint())
        self.assertEqual((self.t.tocador.player.playbackRate(), self.t.tocador.tocando), (1.5, True))
        self.tecla(K.Key_Right)
        self.tocar()
        self.assertEqual((self.t.tocador.id, self.t.tocador.player.playbackRate()), ("v2", 1.5))  # continua no seguinte
        self.tecla(K.Key_L)
        self.assertEqual(self.t.tocador.player.playbackRate(), 2)
        self.tecla(K.Key_L)
        self.assertEqual(self.t.tocador.player.playbackRate(), 1)
        self.t.ir_ao_item("fa")
        self.tecla(K.Key_L)
        self.assertEqual((self.t.tocador.velocidade, self.t.recado.text()), (1, "Este item não é um vídeo"))

    def test_para_e_solta_o_arquivo_ao_sair_dele(self):
        for nome, sair in (("outro item", lambda: self.tecla(K.Key_Right)), ("comparação", lambda: self.tecla(K.Key_Enter)),
                           ("ajuda", self.t.mostrar_ajuda), ("outra tela", self.t.hide)):
            with self.subTest(nome):
                self.t.show()
                self.t._fechar_cartao()
                self.t.ir_ao_item("v1")
                self.tocar()
                sair()
                self.assertIsNone(self.t.tocador.id)
                self.assertFalse(self.t.tocador.quadro.isVisible())
                self.solto("v1")

    def test_na_comparacao_toca_o_atual_e_marcar_nao_interrompe(self):
        self.tecla(K.Key_C)
        self.t.botao_avanco.click()
        self.tecla(K.Key_Right)
        self.tocar()
        self.assertIs(self.t.tocador.foto, self.t.vistas[self.t._comparadas().index("v2")])
        self.tecla(K.Key_P)
        self.assertEqual((self.t.tocador.id, self.r.itens["v2"].marca), ("v2", "fica"))

    def test_aviso_nao_interrompe_nem_fica_sob_o_video(self):
        self.tocar()
        self.tecla(K.Key_Z)
        self.assertTrue(self.t.tocador.tocando)
        self.assertFalse(self.t.recado.geometry().intersects(self.t.tocador.quadro.geometry()))

    def test_zoom_da_foto_ignora_o_video_ao_lado(self):
        self.r.medidas["va"].update(largura=3840, altura=2160)
        self.t.ir_ao_item("fa")
        self.tecla(K.Key_C)
        self.tecla(K.Key_Z)
        self.assertEqual({v.e.lado for v in self.t.vistas[:2]}, {320})

    def test_zoom_e_espaco_no_item_errado_avisam(self):
        self.tecla(K.Key_Z)
        self.assertEqual((self.t.zoom, self.t.recado.text()), (False, "O zoom vale só para fotos"))
        self.assertIn("vídeo de 0:02", self.t.vistas[0].e.legenda)
        v = self.t.vistas[0]
        meio = QPointF(v.width() / 2, v.height() / 2)
        app.sendEvent(v, QWheelEvent(meio, v.mapToGlobal(meio), QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
                                     Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
        self.assertFalse(self.t.zoom)  # a rodinha também não vale em vídeos
        self.assertFalse(self.t.botoes["Z"].isEnabled())
        self.t.ir_ao_item("fa")
        self.tecla(K.Key_Space)
        self.assertIn("não é um vídeo", self.t.recado.text())
        self.tecla(K.Key_Z)
        self.assertTrue(self.t.vistas[0].e.zoom)
        self.tecla(K.Key_Left)  # o vídeo do mesmo trecho não entra no zoom
        self.assertEqual((self.t.atual, self.t.vistas[0].e.zoom), ("va", False))

    def test_video_que_nao_toca_avisa(self):
        (self.pasta / "v1.mp4").write_bytes(b"x" * 100)
        self.tecla(K.Key_Space)
        self.esperar(lambda: "Não foi possível tocar" in self.t.recado.text())
        self.assertIsNone(self.t.tocador.id)

    def test_conferencia_conta_fotos_e_videos(self):
        for f in ("f1", "v1"):
            self.r.concluir(f, True)
        t = TelaResumo(self.r, self.t.imagens, None, False)
        self.addCleanup(t.close)
        self.assertEqual(t.enviar.text(), "Enviar 2 fotos e 2 vídeos à Lixeira")
        self.assertIn("0:02", t.grade.legendas["v1"])
        t.pedir()
        self.assertIn("2 fotos e 2 vídeos", t.cartao.texto.text())


@unittest.skipUnless(all(m().exists() for m in (modelo_landmarker, modelo_visual, modelo_yunet)), "modelos não instalados")
class Analise(unittest.TestCase):
    def test_leva_com_videos(self):
        with tempfile.TemporaryDirectory() as t:
            raiz = Path(t).resolve()
            pasta = raiz / "Praia à tarde"
            pasta.mkdir()
            gravar_video(pasta / "a.mp4", 1, 4, CRIACAO)
            gravar_video(pasta / "b.mp4", 2, 4, CRIACAO + timedelta(seconds=1))   # ao mesmo tempo que a
            gravar_video(pasta / "sozinho.mp4", 3, 2, CRIACAO + timedelta(hours=2))
            deitar(pasta / "sozinho.mp4")
            gravar_video(pasta / "sem data.mp4", 1, 2)
            (pasta / "ruim.mp4").write_bytes(caixa(b"ftyp", b"isom" + bytes(200)))
            fundo(4, (640, 480)).save(pasta / "foto.jpg")
            antes = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in pasta.iterdir()}
            with mock.patch.object(analise, "pasta_leva", lambda p, soltas=False: raiz / "dados"):
                r = analise.analisar(pasta)
                de_novo = analise.analisar(pasta)
            nomes = {i.id: i.arquivo for i in r.inventario.itens}
            self.assertEqual([[nomes[f] for f in g] for g in r.grupos], [["a.mp4", "b.mp4"]])
            self.assertEqual((list(r.motivos), r.avulsas, r.analisadas), (["ruim.mp4"], 3, 5))
            self.assertEqual((de_novo.analisadas, de_novo.reaproveitadas, de_novo.grupos), (0, 5, r.grupos))
            m = next(r.medidas[f] for f, n in nomes.items() if n == "a.mp4")
            self.assertEqual((round(m["duracao"]), m["largura"], m["altura"], m["cls"].shape[0]), (4, 320, 240, 3))
            em_pe = next(r.medidas[f] for f, n in nomes.items() if n == "sozinho.mp4")
            self.assertEqual((em_pe["largura"], em_pe["altura"]), (240, 320))
            self.assertEqual(m["hora"], (CRIACAO - timedelta(seconds=4)).astimezone().replace(tzinfo=None))
            for f in r.medidas:
                self.assertTrue(all(p.exists() for p in miniaturas(raiz / "dados" / "miniaturas", f)))
            self.assertEqual({p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in pasta.iterdir()}, antes)


if __name__ == "__main__":
    unittest.main()
