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
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from prova import avaliacao, gabarito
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
            self.assertEqual(antes, {f: f.stat().st_mtime_ns for f in (t / "fotos").rglob("*")})


if __name__ == "__main__":
    unittest.main()
