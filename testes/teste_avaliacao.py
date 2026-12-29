"""O gabarito e a medição do agrupamento (prova/), com uma leva sintética.
Uso: python -m unittest testes.teste_avaliacao"""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from prova import amostras, avaliacao, gabarito, gabarito_amostras
from relicario.caminhos import modelo_landmarker, modelo_visual, modelo_yunet
from relicario.tela import estilo
from testes.leva_sintetica import gerar
from testes.teste_video import gravar_video

K = Qt.Key
app = QApplication.instance() or QApplication([])
estilo.aplicar(app)


class Medicao(unittest.TestCase):
    def test_contas(self):
        grupo = {"a": 1, "b": 1, "c": 1, "d": 2, "e": 2, "f": 3, "x": 2}
        c = avaliacao.comparar([["a", "b"], ["d", "e", "x"], ["c", "f"]], grupo, set("abcdef"))  # x em dúvida
        self.assertEqual((c["grupos_certos"], c["grupos_feitos"], c["iguais"]), (2, 3, 1))
        self.assertEqual((c["avulsas_certas"], c["avulsas_feitas"]), (1, 0))
        self.assertEqual((c["juntou_certo"], c["juntou"], c["devia_juntar"]), (2, 3, 4))
        self.assertEqual(c["correcoes"]["total"], 2)  # tirar f e incluir c
        self.assertIn("1 de 2 (50%)", avaliacao.relatorio("Fotos", c))

    def test_dias_reservados_nao_mudam(self):
        with tempfile.TemporaryDirectory() as t:
            itens = [avaliacao.Item(f"i{k}", f"{k}.jpg", "foto", datetime(2026, 1, 1) + timedelta(days=k // 10), None)
                     for k in range(200)] + [avaliacao.Item("z", "z.jpg", "foto", None, None)]
            p = avaliacao.Preparada(Path(t), itens, [], 0)
            r = avaliacao.reservados(p)
            self.assertTrue(50 <= len(r) <= 70, len(r))
            self.assertNotIn("z", r)
            p.itens = itens[:100]
            self.assertEqual(avaliacao.reservados(p), r & {i.id for i in itens[:100]})


class TelaDoGabarito(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = Path(t.name)
        for sub in ("grande", "mini"):
            (self.raiz / "leva" / "miniaturas" / sub).mkdir(parents=True)
        ids = ["a1", "a2", "b1", "a3", "c1", "z"]
        horas = [datetime(2026, 5, 1, 9, 0, k) for k in range(5)] + [None]
        itens = [avaliacao.Item(f, f"{f}.jpg", "foto", h, "B" if f == "b1" else "A") for f, h in zip(ids, horas)]
        self.p = avaliacao.Preparada(self.raiz, itens, [["a1", "c1"]], 0)
        for k, f in enumerate(ids):
            im = Image.fromarray(np.random.default_rng(0 if f == "z" else k).integers(0, 255, (60, 80, 3), np.uint8))
            for tipo in ("grande", "mini"):
                im.save(self.p.miniatura(tipo, f), "JPEG")
        self.abrir()

    def abrir(self):
        self.tela = gabarito.Tela(self.p, gabarito.assinaturas(self.p), self.raiz)
        self.addCleanup(self.tela.imagens.encerrar)

    def teclar(self, *teclas):
        for t in teclas:
            t, mod = t if isinstance(t, tuple) else (t, Qt.KeyboardModifier.NoModifier)
            QTest.keyClick(self.tela, t, mod)

    def grupos(self):
        g = {}
        for f, n in self.tela.g.grupo.items():
            g.setdefault(n, []).append(f)
        return sorted(sorted(fs) for fs in g.values())

    def test_sequencia_pelo_teclado(self):
        self.teclar(K.Key_J)  # ainda não há anterior
        self.assertEqual(self.grupos(), [])
        self.teclar(K.Key_N, K.Key_J, K.Key_N)
        self.assertEqual(self.tela.ref.id, "a2", "compara com a anterior do mesmo aparelho")
        self.teclar(K.Key_J, K.Key_D, K.Key_N)
        self.assertEqual(self.grupos(), [["a1", "a2", "a3"], ["b1"], ["c1"]])
        self.assertEqual(self.tela.g.duvidas, {"c1"})
        # z, sem data, é cópia de a1: o grupo dela aparece entre os outros
        n = [g for g, _ in self.tela.candidatos].index(self.tela.g.grupo["a1"])
        self.teclar(K.Key_1 + n)
        self.assertEqual(self.grupos(), [["a1", "a2", "a3", "z"], ["b1"], ["c1"]])

        self.abrir()  # continua de onde parou
        self.assertEqual(len(self.tela.g.grupo), 6)
        self.assertTrue((self.raiz / "gabarito_copia.json").exists())

    def test_correcoes_e_desfazer(self):
        self.teclar(K.Key_N, K.Key_J, K.Key_J, K.Key_J, K.Key_J, K.Key_J)
        self.assertEqual(len(self.grupos()), 1)
        self.tela._abrir("a3")
        self.teclar(K.Key_S)
        self.assertEqual(self.grupos(), [["a1", "a2", "b1"], ["a3", "c1", "z"]])
        self.teclar((K.Key_J, Qt.KeyboardModifier.ControlModifier))
        self.assertEqual(len(self.grupos()), 1)
        self.teclar(*[(K.Key_Z, Qt.KeyboardModifier.ControlModifier)] * 2)
        self.assertEqual(len(self.grupos()), 1)
        salvo = json.loads((self.raiz / "gabarito.json").read_text(encoding="utf-8"))
        self.assertEqual(salvo["grupo"], self.tela.g.grupo)

    def test_conferencia(self):
        self.teclar(K.Key_N, K.Key_J, K.Key_N, K.Key_N, K.Key_N, K.Key_N, K.Key_V)
        self.assertEqual([len(ids) for _, ids in self.tela._linhas()], [2, 4])
        self.teclar(K.Key_J)  # na conferência, nada é decidido
        self.tela.fitas[1][1].clicada.emit("a3")
        self.assertEqual((self.tela.telas.currentIndex(), self.tela.k), (0, 3))


class Amostras(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = Path(t.name)
        for sub in ("grande", "mini"):
            (self.raiz / "leva" / "miniaturas" / sub).mkdir(parents=True)
        ids = ["a", "b", "c", "d", "e"]
        nitidez = dict(zip(ids, (100, 100, 4, 100, 30)))
        medidas = {f: {"largura": 800, "altura": 600, "rostos": [], "indicadores": {
            "mp": 12.0, "rostos": [], "area_nitida": nitidez[f], "luz": {"media": 0.5, "estourado": 0.0, "escuro": 0.0}}} for f in ids}
        itens = [avaliacao.Item(f, f"{f}.jpg", "foto", datetime(2026, 5, 1, 9, 0, k), "A") for k, f in enumerate(ids)]
        self.p = avaliacao.Preparada(self.raiz, itens, [], 0, medidas)
        self.g = avaliacao.Gabarito(self.raiz)
        self.g.por(["a", "b", "c"])
        self.g.por(["d", "e"])
        for f in ids:
            im = Image.new("RGB", (800, 600), (90, 120, 150))
            for destino in (self.p.miniatura("grande", f), self.p.miniatura("mini", f), self.raiz / f"{f}.jpg"):
                im.save(destino, "JPEG")

    def test_rostos_pelo_mouse(self):
        def c(x, nota, presenca):
            return {"caixa": [x, 0.4, 0.1, 0.2], "nota": nota, "nota_reduzida": 0.0, "presenca": presenca, "lado": 100}
        amostra = [{"id": "a", "rostos": [c(0.1, 0.9, 1.0), c(0.3, 0.9, 0.1), c(0.5, 0.9, 1.0), c(0.7, 0.9, 1.0)]}, {"id": "d", "rostos": []}]
        tela = gabarito_amostras.TelaRostos(self.p, amostra, self.raiz)
        self.addCleanup(tela.imagens.encerrar)
        tela.resize(900, 800)
        tela.show()
        for _ in range(100):
            if tela.marcador._area():
                break
            QTest.qWait(20)
        a = tela.marcador._area()

        def clicar(x, y, botao=Qt.MouseButton.LeftButton):
            QTest.mouseClick(tela.marcador, botao, pos=QPointF(a.x() + x * a.width(), a.y() + y * a.height()).toPoint())
        clicar(0.55, 0.5)  # não é rosto
        clicar(0.75, 0.5, Qt.MouseButton.RightButton)  # desconhecido
        clicar(0.35, 0.5)
        clicar(0.35, 0.5)  # voltou a rosto
        clicar(0.5, 0.1)
        clicar(0.9, 0.9)
        clicar(0.9, 0.9)  # tirou
        QTest.keyClick(tela, K.Key_Return)
        QTest.keyClick(tela, K.Key_Return)
        r = amostras.Respostas(self.raiz, "rostos").dadas
        self.assertEqual(r["a"]["tipos"], ["rosto", "rosto", "nao", "fundo"])
        self.assertEqual((len(r["a"]["perdidos"]), r["d"]), (1, {"tipos": [], "perdidos": []}))
        k = amostras.medir_rostos(amostra, r)
        self.assertEqual((k["fotos"], k["fotos_certas"], k["rosto"], k["rosto", "aceito"], k["sem_caixa"]), (2, 1, 3, 1, 1))
        self.assertEqual((k["nao", "aceito"], k["fundo", "principal"]), (1, 1))
        self.assertIn("1 recusados pelos limites, 1 nem candidatos", amostras.relatorio_rostos(k))
        dobrado = [{"id": "a", "rostos": [c(0.1, 0.9, 1.0), c(0.11, 0.0, 1.0)]}]
        k = amostras.medir_rostos(dobrado, {"a": {"tipos": ["rosto", "rosto"], "perdidos": []}})
        self.assertEqual((k["rosto"], k["rosto", "aceito"], k["fotos_certas"]), (1, 1, 1), "duas caixas no mesmo rosto")

    def test_nitidez_pelo_teclado(self):
        pares = amostras.amostra_de_pares(self.p, self.g)
        self.assertEqual(len(pares), 2)
        self.assertEqual(pares, amostras.amostra_de_pares(self.p, self.g), "o sorteio não muda")
        pares = [["a", "c"], ["a", "b"], ["d", "e"]]
        tela = gabarito_amostras.TelaNitidez(self.p, pares, self.raiz)
        self.addCleanup(tela.imagens.encerrar)
        for t in (K.Key_Space, K.Key_1, K.Key_3, K.Key_0, K.Key_Left, K.Key_Left):
            QTest.keyClick(tela, t)
        self.assertEqual((tela.k, tela.zoom), (0, True))
        r = amostras.Respostas(self.raiz, "nitidez").dadas
        self.assertEqual(r, {"a|c": -2, "a|b": 0, "d|e": None})
        k = amostras.medir_pares(self.p, self.g, pares, r)
        self.assertEqual((k[2, "certo"], k[2, "ordem"], k[0, "igual"], k["nao_da"]), (1, 1, 1, 1))
        self.assertIn("nível maior na certa em 1 de 1", amostras.relatorio_pares(k))
        tela._mover(0, QPointF(0.6, 0.5))
        self.assertAlmostEqual(tela.centros[1].x(), 0.6)
        tela.so_uma = True
        tela._mover(0, QPointF(0.7, 0.5))
        self.assertAlmostEqual(tela.centros[1].x(), 0.6)


@unittest.skipUnless(all(m().exists() for m in (modelo_landmarker, modelo_visual, modelo_yunet)), "modelos não instalados")
class DoComecoAoFim(unittest.TestCase):
    def test_analise_separada_das_revisoes(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t).resolve()
            gerar(t / "fotos")
            gravar_video(t / "fotos" / "v.mp4", 1)
            antes = {f: f.stat().st_mtime_ns for f in (t / "fotos").rglob("*")}
            with mock.patch.object(avaliacao, "pasta_dados", lambda: t / "dados"):
                p = avaliacao.preparar(t / "fotos")
                gabarito.quadros_dos_videos(p, t / "fotos", lambda *_: None)
            self.assertEqual(p.itens[-1].tipo, "video")
            with Image.open(gabarito._quadros(p, p.itens[-1].id)) as im:
                self.assertEqual(im.size, (3 * 320 + 16, 240))
            self.assertEqual(len(gabarito.assinaturas(p)), len(p.itens))
            igual = {f: k for k, g in enumerate(p.grupos) for f in g}
            igual |= {i.id: 1000 + k for k, i in enumerate(p.itens) if i.id not in igual}
            c = avaliacao.comparar(p.grupos, igual, set(igual))
            self.assertEqual((c["iguais"], c["correcoes"]["total"]), (len(p.grupos), 0))
            g = avaliacao.Gabarito(p.destino)
            for ids in p.grupos:
                g.por(ids)
            amostra = amostras.amostra_de_rostos(p, g, t / "fotos")
            for foto in amostra:  # os aceitos aqui são os mesmos do programa
                self.assertEqual(sum(map(amostras.aceito, foto["rostos"])), len(p.medidas[foto["id"]]["rostos"]))
            self.assertTrue(any(foto["rostos"] for foto in amostra))
            self.assertEqual(antes, {f: f.stat().st_mtime_ns for f in (t / "fotos").rglob("*")})


if __name__ == "__main__":
    unittest.main()
