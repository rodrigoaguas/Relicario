"""Regras da revisão e retomada, com itens fictícios: nenhuma imagem é aberta.
Traz os cenários de teste_selecao.py e teste_avulsas.py do protótipo.
Uso: python -m unittest testes.teste_revisao"""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path

import numpy as np

from relicario.leva import banco as modulo_banco
from relicario.leva.banco import Banco
from relicario.leva.inventario import Item
from relicario.revisao import Recusa, Revisao

DIA = "2026-03-14T"
LUZ = {"media": 0.5, "estourado": 0.0, "escuro": 0.0}


def medida(hora, cena=0, gps=None, nitida=1.0, mp=12.0):
    v = np.zeros(8, np.float32)
    v[cena] = 1
    return {"hora": datetime.fromisoformat(hora) if hora else None, "gps": gps, "cls": v, "patch": v,
            "indicadores": {"mp": mp, "rostos": [], "area_nitida": nitida, "luz": LUZ}}


class Base(unittest.TestCase):
    # Dois grupos de três fotos; avulsas no mesmo dia, no dia seguinte e sem hora.
    LEVA = {"g1": "09:00:00", "g2": "09:00:10", "g3": "09:00:20", "h1": "10:00:00", "h2": "10:00:10", "h3": "10:00:20",
            "a": "08:00:00", "b": "09:30:00", "c": "23:50:00", "d": "2026-03-15T00:10:00", "x": None, "y": None}
    GRUPOS = [["g1", "g2", "g3"], ["h1", "h2", "h3"]]

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.caminho = Path(t.name) / "relicario.db"
        self.banco = Banco(self.caminho, Path(t.name))
        self.addCleanup(lambda: self.banco.fechar())
        self.horas = {f: h if h is None or "T" in h else DIA + h for f, h in self.LEVA.items()}
        self.versao = dict.fromkeys(self.LEVA, 1)
        self.motivos = {}
        self.r = self.analisar(self.GRUPOS)

    def analisar(self, grupos=()):
        """Como ao reabrir a leva: o banco recebe a pasta de agora e a revisão começa de novo."""
        self.banco.gravar_analise([
            (Item(f, f + ".jpg", "foto", self.tamanho(f), self.versao[f], None), None if f in self.motivos else h,
             self.motivos.get(f)) for f, h in self.horas.items()], list(grupos))
        return Revisao(self.banco, {f: medida(h, cena=ord(f[0]) % 8) for f, h in self.horas.items()})

    @staticmethod
    def tamanho(id_):
        return int(id_.encode().hex(), 16)

    def unidades(self, r=None):
        return ["".join(("G:" if u.grupo is not None else "", " ".join(u.itens))) for u in (r or self.r).unidades]

    def marcas(self, ids, r=None):
        return [(r or self.r).itens[f].marca for f in ids.split()]

    def pendente(self, id_, r=None):
        r = r or self.r
        return not r.concluida(r.unidades[r.localizar(id_)[0]])

    def ver_todos(self):
        self.r.ver(list(self.r.itens), "a")


class LinhaDoTempo(Base):
    def test_grupos_e_trechos_pela_hora_do_primeiro_item(self):
        self.assertEqual(self.unidades(), ["a", "G:g1 g2 g3", "b", "G:h1 h2 h3", "c", "d", "x y"])
        self.assertEqual([u.titulo for u in self.r.unidades][3:], [
            "sáb 14/03/2026", "sáb 14/03/2026", "dom 15/03/2026", "Data incerta"])

    def test_avulsa_no_meio_do_grupo_vem_depois_dele(self):
        self.horas["b"] = DIA + "09:00:15"
        self.assertEqual(self.unidades(self.analisar(self.GRUPOS))[:3], ["a", "G:g1 g2 g3", "b"])

    def test_no_empate_o_grupo_vem_antes(self):
        self.horas["a"] = self.horas["g1"]
        self.assertEqual(self.unidades(self.analisar(self.GRUPOS))[:2], ["G:g1 g2 g3", "a b"])


class Marcas(Base):
    def test_fica_so_este_ficam_todos_e_desfazer(self):
        self.r.marcar("g1", "fica")
        self.r.fica_so_este("g3")
        self.assertEqual(self.marcas("g1 g2 g3"), ["sai", "sai", "fica"])
        self.assertEqual(self.r.desfazer(), ("fica só este", "g3"))
        self.assertEqual(self.marcas("g1 g2 g3"), ["fica", None, None])
        self.r.ficam_todos("g2")
        self.assertEqual(self.marcas("g1 g2 g3"), ["fica"] * 3)
        self.assertEqual(self.marcas("h1 a"), [None, None])

    def test_f_nao_vale_em_avulsas(self):
        with self.assertRaisesRegex(Recusa, "só em grupos"):
            self.r.fica_so_este("a")

    def test_repetir_a_marca_nao_gasta_o_desfazer(self):
        self.r.marcar("a", "fica")
        self.r.marcar("a", "fica")
        self.r.desfazer()
        self.assertEqual(self.marcas("a"), [None])
        with self.assertRaisesRegex(Recusa, "Nada a desfazer"):
            self.r.desfazer()


class Concluir(Base):
    def test_sem_marca_sai_e_so_o_concluido_libera_espaco(self):
        self.ver_todos()
        self.r.marcar("g1", "fica")
        self.r.marcar("g2", "sai")
        self.assertEqual(self.r.progresso(), (0, 7, 0))
        c = self.r.concluir("g1")
        self.assertEqual((c.ficam, c.saem, c.sem_marca), (1, 2, 1))
        self.assertEqual(self.marcas("g1 g2 g3"), ["fica", "sai", "sai"])
        self.assertEqual(self.r.progresso(), (1, 7, self.tamanho("g2") + self.tamanho("g3")))
        self.assertEqual(self.r.proxima_pendente(1), (2, 0))

    def test_nada_fica_pede_confirmacao(self):
        self.ver_todos()
        for id_ in ("g1", "a", "x"):
            with self.subTest(id_):
                with self.assertRaises(Recusa):
                    self.r.concluir(id_)
                self.assertTrue(self.pendente(id_))
                self.r.concluir(id_, confirmado=True)
                self.assertFalse(self.pendente(id_))

    def test_item_nao_visto_pede_confirmacao(self):
        self.r.ver(["g1", "g2"], "g2")
        self.r.marcar("g1", "fica")
        self.assertEqual(self.r.contar(self.r.unidades[1]).nao_vistos, 1)
        with self.assertRaises(Recusa):
            self.r.concluir("g1")
        self.r.ver(["g3"], "g3")
        self.r.concluir("g1")

    def test_tirar_a_marca_reabre_o_grupo_inteiro(self):
        self.r.ficam_todos("g1")
        self.r.concluir("g1", True)
        self.r.marcar("g2", None)
        self.assertTrue(self.pendente("g1"))
        self.assertEqual(self.marcas("g1 g2 g3"), ["fica", None, "fica"])
        self.assertEqual(self.r.progresso()[0], 0)
        self.r.desfazer()
        self.assertFalse(self.pendente("g1"))

    def test_sai_a_unica_que_ficava_e_o_grupo_reabre(self):
        self.r.fica_so_este("g1")
        self.r.concluir("g1", True)
        self.r.marcar("g2", "fica")
        self.r.marcar("g1", "sai")  # g2 ainda fica
        self.assertFalse(self.pendente("g1"))
        self.r.marcar("g2", "sai")
        self.assertTrue(self.pendente("g1"))
        self.assertEqual(self.r.progresso()[2], 0)

    def test_tirar_a_marca_reabre_so_a_avulsa(self):
        self.r.marcar("x", "fica")
        self.r.concluir("x", True)
        self.r.marcar("y", None)
        self.assertEqual([self.r.itens[f].concluido for f in "xy"], [True, False])
        self.assertEqual(self.r.proxima_pendente(5), (6, 1))  # vai direto ao pendente do trecho

    def test_concluir_nao_reorganiza(self):
        antes = self.unidades()
        self.r.concluir("a", True)
        self.assertEqual(self.unidades(), antes)

    def test_tudo_concluido(self):
        for u in list(self.r.unidades):
            self.r.concluir(u.itens[0], True)
        self.assertIsNone(self.r.proxima_pendente(0))
        self.assertEqual(self.r.progresso()[:2], (7, 7))


class MudarGrupos(Base):
    def concluir_tudo(self):
        for u in list(self.r.unidades):
            self.r.ficam_todos(u.itens[0])
            self.r.concluir(u.itens[0], True)

    def test_dividir_mantem_marcas_e_reabre(self):
        self.horas["g4"], self.versao["g4"] = DIA + "09:00:30", 1
        self.r = self.analisar([["g1", "g2", "g3", "g4"], self.GRUPOS[1]])
        self.concluir_tudo()
        self.r.dividir("g3")
        self.assertEqual(self.unidades()[1:3], ["G:g1 g2", "G:g3 g4"])
        self.assertEqual(self.marcas("g1 g2 g3 g4"), ["fica"] * 4)
        self.assertTrue(self.pendente("g1") and self.pendente("g3"))
        self.assertFalse(self.pendente("h1"))
        self.r.desfazer()
        self.assertEqual(self.unidades()[1], "G:g1 g2 g3 g4")
        self.assertFalse(self.pendente("g1"))

    def test_dividir_no_primeiro_e_recusado(self):
        with self.assertRaisesRegex(Recusa, "primeiro"):
            self.r.dividir("g1")

    def test_pedaco_de_uma_foto_vira_avulsa_pendente_sem_marca(self):
        self.concluir_tudo()
        self.r.dividir("g3")
        self.assertEqual(self.unidades()[1:3], ["G:g1 g2", "g3 b"])
        self.assertEqual((self.marcas("g3"), self.r.itens["g3"].concluido), ([None], False))
        self.assertTrue(self.r.itens["b"].concluido)  # a vizinha continua concluída

    def test_juntar_com_o_seguinte(self):
        self.concluir_tudo()
        self.r.juntar("g2")
        self.assertEqual(self.unidades()[:3], ["a", "G:g1 g2 g3 h1 h2 h3", "b c"])
        self.assertTrue(self.pendente("g1"))
        self.assertEqual(self.marcas("g1 h3"), ["fica", "fica"])
        with self.assertRaisesRegex(Recusa, "Não há grupo seguinte"):
            self.r.juntar("g1")

    def test_tirar(self):
        self.concluir_tudo()
        self.r.tirar("g2")
        self.assertEqual(self.unidades()[1:3], ["G:g1 g3", "g2 b"])
        self.assertEqual((self.marcas("g2"), self.r.itens["g2"].concluido), ([None], False))
        self.assertTrue(self.pendente("g1"))
        self.r.tirar("g1")  # sobra uma: o grupo acaba
        self.assertEqual(self.unidades()[0:2], ["a g1 g2 g3 b", "G:h1 h2 h3"])
        self.assertEqual(self.marcas("g1 g3"), [None, None])

    def test_incluir_a_avulsa_mais_proxima(self):
        self.concluir_tudo()
        self.assertEqual(self.r.incluir_proxima("g3"), "b")
        self.assertEqual(self.unidades()[1], "G:g1 g2 g3 b")
        self.assertEqual((self.marcas("b"), self.pendente("b")), ([None], True))
        self.r.desfazer()
        self.assertEqual((self.marcas("b"), self.pendente("b"), self.pendente("g1")), (["fica"], False, False))

    def test_incluir_sem_hora_ou_sem_avulsa(self):
        self.r = self.analisar([["x", "y"], ["a", "b", "c", "d", "g1", "g2", "g3", "h1", "h2", "h3"]])
        with self.assertRaisesRegex(Recusa, "não tem hora"):
            self.r.incluir_proxima("x")
        with self.assertRaisesRegex(Recusa, "Não há avulsa"):
            self.r.incluir_proxima("a")

    def test_acoes_de_grupo_nao_valem_em_avulsas(self):
        for acao in (self.r.dividir, self.r.juntar, self.r.tirar, self.r.incluir_proxima):
            with self.subTest(acao.__name__), self.assertRaisesRegex(Recusa, "só em grupos"):
                acao("a")

    def test_grupo_novo_nunca_repete_numero_depois_de_desfazer(self):
        self.r.dividir("g2")
        numero = self.r.itens["g2"].grupo
        self.r.desfazer()
        self.r.dividir("h2")
        self.assertNotEqual(self.r.itens["h2"].grupo, numero)


class Cena(unittest.TestCase):
    def cenas(self, *grupos):
        """grupos: (minuto, cena visual, gps), com duas fotos cada."""
        medidas, itens, ids = {}, [], []
        for k, (minuto, cena, gps) in enumerate(grupos):
            ids.append([f"{k}a", f"{k}b"])
            for s, f in enumerate(ids[-1]):
                h = f"{DIA}09:{minuto:02d}:{s:02d}"
                medidas[f] = medida(h, cena, gps)
                itens.append((Item(f, f, "foto", 1, 1, None), h, None))
        with tempfile.TemporaryDirectory() as t:
            b = Banco(Path(t) / "b.db", Path(t))
            try:
                b.gravar_analise(itens, ids)
                return [u.cena for u in Revisao(b, medidas).unidades]
            finally:
                b.fechar()

    def test_grupos_seguidos_da_mesma_cena(self):
        self.assertEqual(self.cenas((0, 1, None), (4, 1, None), (8, 1, None), (9, 2, None)),
                         [(1, 3), (2, 3), (3, 3), None])

    def test_pausa_longa_ou_lugar_distante_separam(self):
        self.assertEqual(self.cenas((0, 1, None), (6, 1, None)), [None, None])
        self.assertEqual(self.cenas((0, 1, [-22.9, -43.1]), (1, 1, [-23.5, -46.6])), [None, None])


class Indicadores(Base):
    def test_nitidez_so_em_grupos(self):
        r = Revisao(self.banco, {f: medida(h, nitida=1.0 if f == "g1" else 100.0) for f, h in self.horas.items()})
        g = r.indicadores(r.unidades[1])
        self.assertEqual([g[f]["nitidez"] for f in ("g1", "g2")], [1, 3])
        self.assertIsNone(r.indicadores(r.unidades[0])["a"]["nitidez"])


class Retomada(Base):
    def reabrir_programa(self):
        self.banco.fechar()
        self.banco = Banco(self.caminho, self.caminho.parent)

    def test_continua_do_mesmo_ponto(self):
        self.assertEqual(self.r.inicio(), (0, 0))
        self.r.marcar("g2", "fica")
        self.r.ver(["g2"], "g2")
        self.reabrir_programa()
        r = self.analisar()
        self.assertEqual((r.inicio(), self.marcas("g1 g2", r), r.itens["g2"].visto), ((1, 1), [None, "fica"], True))
        self.assertEqual(r.desfazer(), ("marcar fica", "g2"))

    def test_antes_da_primeira_decisao_tudo_se_reagrupa(self):
        self.r.ver(["g1"], "g1")
        r = self.analisar([["a", "b"]])
        self.assertEqual(self.unidades(r)[0], "G:a b")
        self.assertTrue(r.itens["g1"].visto)

    def test_depois_da_decisao_so_os_novos_se_agrupam(self):
        self.r.tirar("g1")
        for f, h in (("n1", "09:00:05"), ("n2", "09:00:06"), ("n3", "12:00:00")):
            self.horas[f], self.versao[f] = DIA + h, 1
        r = self.analisar([["n1", "n2"]])
        self.assertEqual(self.unidades(r)[:4], ["a g1", "G:n1 n2", "G:g2 g3", "b"])
        self.assertEqual(self.banco.grupos_da_analise(), [["g1", "g2", "g3"], ["n1", "n2"], ["h1", "h2", "h3"]])
        r.desfazer()
        self.assertEqual(self.unidades(r)[1:3], ["G:g1 g2 g3", "G:n1 n2"])

    def concluir_g(self):
        self.r.ver(["g1", "g2", "g3"], "g1")
        self.r.fica_so_este("g1")
        self.r.concluir("g1")
        self.r.ficam_todos("h1")
        self.r.concluir("h1", True)

    def test_foto_trocada_volta_a_pendente(self):
        self.concluir_g()
        self.versao["g2"] = 2
        r = self.analisar()
        self.assertEqual(self.marcas("g1 g2 g3", r), ["fica", None, "sai"])
        self.assertEqual((r.itens["g2"].visto, r.itens["g1"].visto), (False, True))
        self.assertTrue(self.pendente("g1", r))
        self.assertFalse(self.pendente("h1", r))
        with self.assertRaises(Recusa):  # desfazer traria de volta uma decisão sobre a foto antiga
            r.desfazer()

    def test_some_a_que_ficava_e_o_grupo_volta_a_pendente(self):
        self.concluir_g()
        hora = self.horas.pop("g1")
        r = self.analisar()
        self.assertTrue(self.pendente("g2", r))
        self.assertEqual(r.progresso()[2], 0)
        self.horas["g1"] = hora  # reaparece igual: volta ao grupo, com a marca
        r = self.analisar()
        self.assertIn("G:g1 g2 g3", self.unidades(r))
        self.assertEqual(self.marcas("g1", r), ["fica"])

    def test_some_a_que_saia_e_nada_muda(self):
        self.concluir_g()
        del self.horas["g2"], self.horas["g3"]
        r = self.analisar()
        self.assertEqual((self.unidades(r)[0], self.marcas("g1", r), r.itens["g1"].concluido), ("a g1 b", ["fica"], True))

    def test_grupo_pendente_que_sobra_com_uma_vira_avulsa_sem_marca(self):
        self.r.marcar("g3", "sai")
        del self.horas["g1"], self.horas["g2"]
        r = self.analisar()
        self.assertEqual((self.unidades(r)[0], self.marcas("g3", r)), ("a g3 b", [None]))

    def test_ilegivel_por_um_momento_nao_perde_a_decisao(self):
        self.concluir_g()
        self.motivos["g3"] = "em uso"
        r = self.analisar()
        self.assertEqual(self.unidades(r)[1], "G:g1 g2")
        self.motivos.clear()
        r = self.analisar()
        self.assertEqual((self.unidades(r)[1], self.pendente("g3", r)), ("G:g1 g2 g3", False))

    def test_falha_ao_ler_tamanho_e_data_nao_e_foto_trocada(self):
        self.concluir_g()
        self.motivos["g3"], self.versao["g3"] = "sem acesso", 0
        self.tamanho = lambda f: 0 if f == "g3" and self.motivos else Base.tamanho(f)
        self.analisar()
        self.motivos.clear()
        self.versao["g3"] = 1
        r = self.analisar()
        self.assertEqual((self.marcas("g1 g3", r), self.pendente("g3", r), r.itens["g3"].visto), (["fica", "sai"], False, True))

    def test_video_no_lugar_da_foto_recomeca_avulso(self):
        self.concluir_g()
        itens = lambda tipo, v: [(Item(f, f + ".jpg", tipo if f == "g1" else "foto", self.tamanho(f), v if f == "g1" else 1, None), h, None)
                                 for f, h in self.horas.items()]
        self.banco.gravar_analise(itens("video", 2), [])
        r = Revisao(self.banco, self.r.medidas)
        g1 = r.itens["g1"]
        self.assertEqual((g1.tipo, g1.grupo, g1.marca, g1.concluido), ("video", None, None, False))
        self.assertEqual((self.unidades(r)[1], self.pendente("g2", r)), ("G:g2 g3", True))
        self.banco.gravar_analise(itens("foto", 3), [])  # volta a ser foto: entra como nova
        self.assertIsNone(Revisao(self.banco, self.r.medidas).itens["g1"].grupo)

    def test_dividir_com_uma_fora_de_vista_leva_a_foto_junto(self):
        self.motivos["g3"] = "em uso"
        self.r.marcar("a", "fica")
        self.r = self.analisar()
        self.r.dividir("g2")
        self.motivos.clear()
        self.assertEqual(self.unidades(self.analisar())[0:2], ["a g1", "G:g2 g3"])

    def test_banco_da_versao_1_e_atualizado(self):
        antigo = self.caminho.with_name("antigo.db")
        with closing(sqlite3.connect(antigo)) as con:
            con.executescript(modulo_banco.VERSOES[0] + """PRAGMA user_version = 1;
                INSERT INTO leva VALUES ('p');
                INSERT INTO item VALUES ('a', 'a.jpg', 'foto', 1, 1, NULL, NULL), ('b', 'b.jpg', 'foto', 1, 1, NULL, NULL),
                                        ('c', 'c.heic', 'foto', 1, 1, NULL, 'HEIC'), ('v', 'v.mp4', 'video', 1, 1, NULL, NULL);
                INSERT INTO grupo_item VALUES ('a', 4), ('b', 4);""")
        b = Banco(antigo, Path("p"))
        self.addCleanup(b.fechar)
        self.assertEqual((b.na_linha(), b.grupos_da_analise(), b.proximo_grupo(), b.decidida()),
                         ({"a", "b"}, [["a", "b"]], 5, False))

    def test_falha_ao_gravar_nao_muda_nada(self):
        self.banco.con.execute("DROP TABLE desfazer")
        with self.assertRaises(sqlite3.Error):
            self.r.marcar("g1", "fica")
        self.assertEqual(self.marcas("g1"), [None])


if __name__ == "__main__":
    unittest.main()
