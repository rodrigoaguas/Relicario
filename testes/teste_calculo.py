"""Correções, indicadores e agrupamento, só com números e imagens sintéticas.
Uso: python -m unittest testes.teste_calculo"""
import unittest
from datetime import datetime, timedelta
from unittest import mock

import cv2
import numpy as np
from PIL import Image

from relicario.calculo.composicao import comparar, pares_proximos, pontos_do_fundo, principais
from relicario.calculo.confirmacao import Confirmador
from relicario.calculo.correcoes import contar
from relicario.calculo.indicadores import area_mais_nitida, niveis
from relicario.calculo.tentativas import CONFIG, Dados, agrupar
from relicario.caminhos import modelo_landmarker
from testes.leva_sintetica import ANA, BETO, fundo, rosto


class Correcoes(unittest.TestCase):
    def test_contagem(self):
        gabarito, todas = {"A": ["a1", "a2", "a3"], "B": ["b1", "b2"]}, ["a1", "a2", "a3", "b1", "b2", "s1"]
        for proposto, esperado in (
                (gabarito, {}),
                ({"x": ["a1", "a2", "a3", "b1", "b2"]}, {"dividir": 1}),
                ({"x": ["a1", "a2"], "y": ["a3", "b1", "b2"]}, {"tirar": 1, "incluir": 1}),
                ({"x": ["a1", "a2"], "y": ["a3"], "z": ["b1", "b2"]}, {"incluir": 1}),
                ({"x": ["a1"], "y": ["a2", "a3"], "z": ["b1", "b2", "s1"]}, {"tirar": 1, "incluir": 1}),
                ({}, {"juntar": 2, "incluir": 1})):
            with self.subTest(proposto=proposto):
                c = contar(proposto, gabarito, todas)
                self.assertEqual({k: v for k, v in c.items() if v and k != "total"}, esperado)
                self.assertEqual(c["total"], sum(esperado.values()))


def medida(nitidez, area=None, mp=12.0, rosto=True, media=0.5):
    return {"mp": mp, "area_nitida": area or nitidez,
            "rostos": [{"area": 0.02, "lado": 100, "nitidez": nitidez}] if rosto else [],
            "luz": {"media": media, "estourado": 0.0, "escuro": 0.0}}


class Indicadores(unittest.TestCase):
    def test_niveis_relativos_a_mais_nitida(self):
        m = {"a": medida(100), "b": medida(90), "c": medida(30), "d": medida(5)}
        n = niveis(list(m), m)
        self.assertEqual([n[f]["nitidez"] for f in "abcd"], [3, 3, 2, 1])
        self.assertEqual({v["base"] for v in n.values()}, {"rostos"})

    def test_uma_foto_sem_rosto_muda_a_regua_do_grupo(self):
        m = {"a": medida(100), "b": medida(90, area=500, rosto=False)}
        self.assertEqual({v["base"] for v in niveis(["a", "b"], m).values()}, {"área mais nítida"})

    def test_resolucao_luz_e_avulsa(self):
        m = {"x": medida(50), "y": medida(50, mp=2), "z": medida(10, media=0.1)}
        n = niveis(["x", "y"], m)
        self.assertEqual((n["x"]["resolucao"], n["y"]["resolucao"]), ("12,0 MP", "2,0 MP"))
        self.assertEqual(niveis(["z"], m)["z"] | {"base": ""}, {"nitidez": None, "razao": 1.0, "base": "", "luz": "Escura", "resolucao": ""})

    def test_area_mais_nitida_acha_o_bloco_nitido(self):
        im = np.full((400, 400), 128, np.uint8)
        im[:100, :100] = (np.indices((100, 100)).sum(0) // 4) % 2 * 255
        self.assertGreater(area_mais_nitida(im), 10 * area_mais_nitida(cv2.GaussianBlur(im, (0, 0), 3)))


@unittest.skipUnless(modelo_landmarker().exists(), "modelo não instalado")
class Confirmacao(unittest.TestCase):
    def test_mesmas_respostas_do_mediapipe(self):
        """As respostas esperadas são as da biblioteca MediaPipe 1.5.0 para estas mesmas imagens."""
        confirmador = Confirmador(modelo_landmarker().read_bytes())

        def cena(quem=None, lado=170, giro=0, desfoque=0, vira=0.0):
            im = Image.new("RGB", (512, 512), (120, 150, 170))
            if quem:
                rosto(im, 256, 256, lado, vira=vira, **quem)
            a = cv2.warpAffine(np.asarray(im), cv2.getRotationMatrix2D((256, 256), giro, 1), (512, 512),
                               borderMode=cv2.BORDER_REPLICATE)
            return cv2.GaussianBlur(a, (0, 0), desfoque) if desfoque else a

        self.assertFalse(confirmador.confirma(cena()), "sem rosto")
        for nome, quem in (("Ana", ANA), ("Beto", BETO)):
            for caso, esperado in (
                    ({"lado": 100}, True), ({"lado": 230}, True), ({"giro": -90}, True), ({"giro": 30}, True),
                    ({"giro": 180}, True), ({"vira": -1}, True), ({"vira": 3}, True), ({"desfoque": 12}, True),
                    ({"desfoque": 20}, False), ({"desfoque": 30}, False), ({"desfoque": 45}, False)):
                with self.subTest(nome=nome, **caso):
                    self.assertIs(confirmador.confirma(cena(quem, **caso)), esperado)


class Composicao(unittest.TestCase):
    def test_mede_deslocamento_e_aproximacao(self):
        a, b, c = (pontos_do_fundo(np.asarray(im), []) for im in (fundo(1), fundo(1, desloca=160), fundo(1, escala=1.5)))
        desloca, aproxima = comparar(a, b), comparar(a, c)
        self.assertAlmostEqual(desloca["desloc"], 160 / 2000, delta=0.003)  # a diagonal é 2000
        self.assertAlmostEqual(desloca["escala"], 1.0, delta=0.01)
        self.assertAlmostEqual(aproxima["escala"], 1.5, delta=0.03)

    def test_imagem_lisa_nao_alinha(self):
        lisa = pontos_do_fundo(np.full((900, 1200, 3), 90, np.uint8), [])
        self.assertIsNone(comparar(lisa, lisa)["escala"])

    def test_descritores_guardados_sem_perda(self):
        cinza = cv2.cvtColor(np.asarray(fundo(2)), cv2.COLOR_RGB2GRAY)
        _, des = cv2.SIFT_create(nfeatures=1500).detectAndCompute(cinza, None)
        np.testing.assert_array_equal(des, des.astype(np.uint8))

    def test_desconhecidos_ao_fundo_nao_contam(self):
        self.assertEqual(principais([(0, 0, 200, 200), (0, 0, 110, 110), (0, 0, 60, 60)]),
                         [(0, 0, 200, 200), (0, 0, 110, 110)])

    def test_pares_limites_de_vizinhos_e_de_tempo(self):
        t = datetime(2026, 7, 1)
        horas = {f"a{k}": t + timedelta(seconds=k) for k in range(9)}
        horas |= {"b": t + timedelta(seconds=120), "tarde": t + timedelta(minutes=16), "sem": None}
        pares = pares_proximos(horas, {f: "B" if f == "b" else "A" for f in horas})
        de = lambda f: [p["a"] for p in pares if p["b"] == f]
        self.assertEqual(de("a8"), ["a7", "a6", "a5", "a4", "a3", "a2"])
        self.assertEqual(de("b"), [f"a{k}" for k in range(8, -1, -1)])  # até 2 minutos, entre aparelhos
        self.assertEqual((de("tarde"), de("sem")), ([], []))


class Agrupamento(unittest.TestCase):
    @staticmethod
    def foto(segundos, direcao=0, gps=None):
        v = np.zeros(8, np.float32)
        v[direcao] = 1
        return {"hora": None if segundos is None else datetime(2026, 7, 1) + timedelta(seconds=segundos), "gps": gps,
                "aparelho": "A", "zoom": None, "focal35": None, "vertical": False, "principais": [],
                "cls": v, "patch": v, "pessoas": np.zeros((0, 8), np.float32)}

    def agrupar(self, fotos):
        pares = pares_proximos({f: m["hora"] for f, m in fotos.items()}, {f: "A" for f in fotos})
        for p in pares:
            igual = (fotos[p["a"]]["cls"] == fotos[p["b"]]["cls"]).all()
            p.update({"kp_min": 500, "alinhados": 300 if igual else 0, "escala": 1.0 if igual else None,
                      "desloc": 0.0, "giro": 0.0})
        return agrupar(Dados(fotos, pares))

    def test_separa_cenas_e_junta_tentativas(self):
        f = self.foto
        self.assertEqual(self.agrupar({"a": f(0), "b": f(4), "c": f(8, 1), "d": f(12, 1), "e": f(5000, 2)}),
                         [["a", "b"], ["c", "d"]])

    def test_um_par_parecido_nao_une_dois_grupos(self):
        def agrupar_com(chances):
            """chances: {par: chance}. Os sinais são trocados pela própria chance."""
            fotos = {x: self.foto(k) for k, x in enumerate("abcd")}
            pares = [{"a": a, "b": b, "dt": 1.0, "mesmo_aparelho": True} for a, b in chances]
            modelo = {"media": [0.0], "desvio": [1.0], "pesos": [1.0], "intercepto": 0.0}
            with mock.patch.object(Dados, "atributos", lambda _, a, b, **k: [np.log(chances[a, b] / (1 - chances[a, b]))]):
                return agrupar(Dados(fotos, pares), CONFIG | {"modelo": modelo})
        base = {("a", "b"): 0.9, ("b", "c"): 0.1, ("c", "d"): 0.9}
        self.assertEqual(agrupar_com(base | {("a", "c"): 0.2, ("a", "d"): 0.2, ("b", "d"): 0.95}), [["a", "b"], ["c", "d"]])
        volta = {("a", "b"): 0.1, ("b", "c"): 0.1, ("c", "d"): 0.9, ("a", "c"): 0.9, ("a", "d"): 0.8, ("b", "d"): 0.1}
        self.assertEqual(agrupar_com(volta), [["a", "c", "d"]], "voltou à mesma foto depois de outra")

    def test_gps_longe_separa_e_falta_de_gps_e_neutra(self):
        f, rio, sp = self.foto, (-22.9, -43.2), (-23.5, -46.6)
        self.assertEqual(self.agrupar({"a": f(0, gps=rio), "b": f(4, gps=sp)}), [])
        self.assertEqual(self.agrupar({"a": f(0, gps=rio), "b": f(4)}), [["a", "b"]])

    def test_sem_hora_so_entra_se_for_copia(self):
        f = self.foto
        self.assertEqual(self.agrupar({"a": f(0), "copia": f(None), "outra": f(None, 3)}), [["a", "copia"]])

    def test_leva_vazia_ou_de_uma_foto(self):
        self.assertEqual(self.agrupar({}), [])
        self.assertEqual(self.agrupar({"a": self.foto(None)}), [])


if __name__ == "__main__":
    unittest.main()
