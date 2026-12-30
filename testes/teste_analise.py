"""Análise de levas sintéticas do começo ao fim, em pastas temporárias.
referencia_grupos.json: os grupos formados com os pesos de 29/12/2026. Mudam só quando o agrupamento é recalibrado.
Uso: python -m unittest testes.teste_analise"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

from relicario.caminhos import modelo_landmarker, modelo_visual, modelo_yunet, pasta_leva
from relicario.leva import analise, leitura
from relicario.leva.banco import Banco
from relicario.leva.inventario import Partes, listar, partes
from relicario.revisao import Revisao
from testes.leva_sintetica import fundo, gerar

if not all(m().exists() for m in (modelo_landmarker, modelo_visual, modelo_yunet)):
    raise unittest.SkipTest("modelos não instalados")


def medir_ou_cair(caminho, *resto):
    if caminho.name == "derruba.jpg":
        os._exit(1)
    return leitura.medir_foto(caminho, *resto)


def reler_ou_falhar(caminho, id_, caixas):
    if caminho.name == "v1.jpg":
        raise PermissionError(13, "arquivo em uso")
    return leitura.reler_pontos(caminho, id_, caixas)


def retrato(pasta: Path) -> dict:
    return {p.relative_to(pasta): (p.stat().st_mtime_ns, p.read_bytes()) for p in pasta.rglob("*") if p.is_file()}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporaria = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporaria.cleanup)
        cls.raiz = Path(temporaria.name).resolve()
        troca = mock.patch.object(analise, "pasta_leva", lambda p, soltas=False: cls.raiz / "dados" / (p.name + "_soltas" * soltas))
        troca.start()
        cls.addClassCleanup(troca.stop)

    def arquivos(self, r, grupos):
        nomes = {i.id: i.arquivo for i in r.inventario.itens}
        return [[nomes[f] for f in g] for g in grupos]


class LevaCompleta(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fotos = cls.raiz / "leva"
        gerar(cls.fotos)
        cls.antes = retrato(cls.fotos)
        cls.r = analise.analisar(cls.fotos)

    def test_grupos_de_referencia(self):
        esperado = json.loads(Path(__file__).with_name("referencia_grupos.json").read_text(encoding="utf-8"))
        self.assertEqual(self.arquivos(self.r, self.r.grupos), esperado)

    def test_o_que_nao_e_analisado_aparece_com_motivo(self):
        self.assertEqual(set(self.r.motivos), {"cortada.jpg", "vazia.jpg", "foto.heic", "video.mp4"})
        self.assertEqual([i.arquivo for i in self.r.inventario.itens if i.tipo == "video"], ["video.mp4"])
        self.assertEqual(self.r.inventario.outros, 1)

    def test_pasta_das_fotos_fica_intocada(self):
        self.assertEqual(retrato(self.fotos), self.antes)

    def test_reabrir_reaproveita_e_apagar_a_analise_nao_toca_no_banco(self):
        r = analise.analisar(self.fotos)
        # A foto com erro é tentada de novo; as outras não.
        self.assertEqual((r.analisadas, r.reaproveitadas, r.grupos), (0, 48, self.r.grupos))
        self.assertFalse((r.pasta_leva / "analise" / "pontos.db").exists())
        shutil.rmtree(r.pasta_leva / "analise")
        banco = Banco(r.pasta_leva / "relicario.db", self.fotos)
        self.addCleanup(banco.fechar)
        self.assertEqual(banco.grupos_da_analise(), self.r.grupos)


class Mudancas(Base):
    def leva(self, nome, **fotos):
        pasta = self.raiz / nome
        pasta.mkdir()
        for arquivo, semente in fotos.items():
            fundo(semente, (640, 480)).save(pasta / f"{arquivo}.jpg")
        return pasta

    @staticmethod
    def listras(caminho, cor, passo):
        """Bem diferente dos fundos coloridos, que o modelo vê como quase cópias entre si."""
        a = np.full((480, 640, 3), 245, np.uint8)
        a[:, np.arange(640) // passo % 2 == 0] = cor
        Image.fromarray(a).save(caminho)

    def test_foto_trocada_nova_e_retirada(self):
        pasta = self.leva("trocas", a=1)
        self.listras(pasta / "b.jpg", (200, 30, 30), 40)
        Image.new("RGB", (640, 480), "black").save(pasta / "c.jpg")
        r = analise.analisar(pasta)
        self.assertEqual((r.analisadas, r.avulsas), (3, 3))
        fundo(1, (800, 600)).save(pasta / "b.jpg")  # agora é cópia de a
        self.listras(pasta / "d.jpg", (0, 0, 0), 9)
        (pasta / "c.jpg").unlink()
        r = analise.analisar(pasta)
        self.assertEqual((r.analisadas, r.reaproveitadas), (2, 1))
        self.assertEqual((self.arquivos(r, r.grupos), r.avulsas), ([["a.jpg", "b.jpg"]], 1))

    def test_depois_da_primeira_decisao_so_as_novas_se_agrupam(self):
        pasta = self.leva("decidida", a=1, b=1)
        self.listras(pasta / "c.jpg", (200, 30, 30), 40)
        r = analise.analisar(pasta)
        self.assertEqual(self.arquivos(r, r.grupos), [["a.jpg", "b.jpg"]])
        banco = Banco(r.pasta_leva / "relicario.db", pasta)
        self.addCleanup(banco.fechar)
        ids = {i.arquivo: i.id for i in r.inventario.itens}
        Revisao(banco, r.medidas).marcar(ids["a.jpg"], "fica")
        fundo(1, (640, 480)).save(pasta / "a2.jpg")       # cópia de a: não entra no grupo que já existe
        for nome in ("d.jpg", "e.jpg"):                   # duas novas iguais a c, a avulsa
            self.listras(pasta / nome, (200, 30, 30), 40)
        r = analise.analisar(pasta)
        regras = Revisao(banco, r.medidas)
        self.assertEqual(self.arquivos(r, [u.itens for u in regras.unidades if u.grupo is not None]),
                         self.arquivos(r, r.grupos))
        self.assertCountEqual(map(sorted, self.arquivos(r, r.grupos)), [["a.jpg", "b.jpg"], ["d.jpg", "e.jpg"]])
        self.assertEqual(regras.itens[ids["a.jpg"]].marca, "fica")

    def test_miniatura_apagada_e_refeita(self):
        pasta = self.leva("miniaturas", a=1)
        r = analise.analisar(pasta)
        mini = leitura.miniaturas(r.pasta_leva / "miniaturas", r.inventario.itens[0].id)[1]
        mini.unlink()
        analise.analisar(pasta)
        self.assertTrue(mini.exists())

    def test_foto_que_derruba_o_processo_nao_para_as_outras(self):
        pasta = self.leva("queda", a=1, derruba=2, c=3, d=4)
        r = analise.analisar(pasta, medir=medir_ou_cair)
        self.assertEqual(list(r.motivos), ["derruba.jpg"])
        self.assertEqual(r.analisadas, 3)

    def test_interrompida_continua_de_onde_parou(self):
        pasta = self.leva("retomada", a=1, b=2, c=3)

        def parar(etapa, feitas, _):
            if etapa == analise.ANALISANDO and feitas == 2:
                raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            analise.analisar(pasta, parar)
        r = analise.analisar(pasta)
        self.assertEqual((r.analisadas, r.reaproveitadas), (1, 2))

    def test_interrompida_nao_espera_a_fila(self):
        pasta = self.leva("fila", **{f"f{k:02d}": k for k in range(40)})
        feitas = []

        def parar(etapa, n, _):
            if etapa == analise.ANALISANDO:
                feitas.append(n)
                if n == 1:
                    raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            analise.analisar(pasta, parar)
        prontas = len(list((self.raiz / "dados" / "fila" / "miniaturas" / "mini").glob("*.jpg")))
        self.assertLess(prontas, 25)

    def test_vizinha_ilegivel_nao_para_a_leva(self):
        pasta = self.raiz / "vizinhas"
        pasta.mkdir()

        def salvar(nome, segundo):
            im = fundo(1, (640, 480), desloca=segundo)
            exif = im.getexif()
            exif.get_ifd(0x8769)[0x9003] = f"2026:07:01 10:00:{segundo:02d}"
            im.save(pasta / nome, exif=exif)
        for k in range(3):
            salvar(f"v{k}.jpg", 4 * k)
        self.assertEqual(len(analise.analisar(pasta).grupos), 1)
        salvar("nova.jpg", 12)
        ler = leitura.reler_pontos
        with mock.patch.object(leitura, "reler_pontos", reler_ou_falhar):
            r = analise.analisar(pasta)
        self.assertIs(leitura.reler_pontos, ler)
        self.assertEqual(list(r.motivos), ["v1.jpg"])
        self.assertEqual(self.arquivos(r, r.grupos), [["v0.jpg", "v2.jpg", "nova.jpg"]])
        r = analise.analisar(pasta)  # voltou a ser legível
        self.assertEqual((r.motivos, len(r.grupos[0])), ({}, 4))

    def test_soltas_e_tudo_sao_revisoes_separadas(self):
        pasta = self.leva("2019", a=1, b=1)
        (pasta / "festa").mkdir()
        fundo(1, (640, 480)).save(pasta / "festa" / "c.jpg")
        antes = retrato(pasta)
        soltas = analise.analisar(pasta, soltas=True)
        self.assertEqual(self.arquivos(soltas, soltas.grupos), [["a.jpg", "b.jpg"]])
        banco = Banco(soltas.pasta_leva / "relicario.db", pasta)
        regras = Revisao(banco, soltas.medidas)
        regras.fica_so_este(soltas.grupos[0][0])
        regras.concluir(soltas.grupos[0][0], True)
        saem = [banco.descarte(d.id)[0] for d in regras.descartes()]
        banco.fechar()
        self.assertEqual(len(saem), 1)
        self.assertNotIn("/", saem[0])
        tudo = analise.analisar(pasta)
        self.assertEqual([sorted(g) for g in self.arquivos(tudo, tudo.grupos)], [["a.jpg", "b.jpg", "festa/c.jpg"]])
        banco = Banco(tudo.pasta_leva / "relicario.db", pasta)
        self.assertEqual((banco.decidida(), Revisao(banco, tudo.medidas).descartes()), (False, []))
        banco.fechar()
        r = analise.analisar(pasta, soltas=True)  # reabrir continua de onde parou, sem trazer a subpasta
        banco = Banco(r.pasta_leva / "relicario.db", pasta)
        self.assertEqual((r.analisadas, len(Revisao(banco, r.medidas).descartes()), len(banco.arquivos())), (0, 1, 2))
        banco.fechar()
        self.assertEqual(retrato(pasta), antes)

    def test_recusa_a_pasta_que_contem_os_dados_do_programa(self):
        with mock.patch.object(analise, "pasta_dados", lambda: self.raiz / "casa" / "Relicario"):
            (self.raiz / "casa").mkdir()
            with self.assertRaisesRegex(RuntimeError, "dados do próprio"):
                analise.analisar(self.raiz / "casa")
        self.assertEqual(list((self.raiz / "casa").iterdir()), [])

    def test_pasta_vazia_e_pasta_inexistente(self):
        r = analise.analisar(self.leva("vazia"))
        self.assertEqual((r.grupos, r.avulsas, r.motivos), ([], 0, {}))
        with self.assertRaises(FileNotFoundError):
            analise.analisar(self.raiz / "não existe")


class Listagem(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.pasta = Path(t.name)

    def test_arquivo_ilegivel_nunca_some_da_lista(self):
        for nome in ("a.jpg", "b.mp4", "c.mov", "d.txt"):
            (self.pasta / nome).write_bytes(b"conteudo qualquer")
        self.assertEqual({i.arquivo: (i.tipo, i.motivo) for i in listar(self.pasta).itens}, {
            "a.jpg": ("foto", "formato não reconhecido"), "b.mp4": ("video", "formato não reconhecido"),
            "c.mov": ("video", "formato não reconhecido")})
        with mock.patch.object(Path, "open", side_effect=PermissionError(13, "acesso negado")):
            inv = listar(self.pasta)
        self.assertEqual([i.arquivo for i in inv.itens], ["a.jpg", "b.mp4", "c.mov"])
        self.assertTrue(all("acesso negado" in i.motivo for i in inv.itens))

    def test_partes_e_soltas(self):
        for nome in ("a.jpg", "b.MP4", "c.txt", "festa/d.jpg", "festa/dia 2/e.heic", "notas/f.txt", "praia/g.png"):
            p = self.pasta / nome
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x")
        with mock.patch.object(Path, "open", side_effect=AssertionError("abriu")):
            self.assertEqual(partes(self.pasta), Partes(2, 3, 2))
        inv = listar(self.pasta, soltas=True)
        self.assertEqual(([i.arquivo for i in inv.itens], inv.outros), (["a.jpg", "b.MP4"], 1))
        self.assertEqual(len(listar(self.pasta).itens), 5)

    def test_o_que_ja_esta_na_lixeira_do_disco_nao_volta(self):
        for nome in ("a.jpg", "$RECYCLE.BIN/S-1/$Rx.jpg", ".Trash-1000/files/b.jpg", ".Trash/1000/files/c.jpg", "Trash/d.jpg"):
            p = self.pasta / nome
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"\xff\xd8\xff")
        self.assertEqual([i.arquivo for i in listar(self.pasta).itens], ["Trash/d.jpg", "a.jpg"])
        self.assertEqual(partes(self.pasta), Partes(1, 1, 1))

    @unittest.skipUnless(sys.platform == "linux", "só o Linux aceita nomes fora do UTF-8")
    def test_nome_invalido_aparece_com_motivo(self):
        with open(os.fsencode(self.pasta) + b"/f\xe9rias.jpg", "wb") as f:
            f.write(b"\xff\xd8\xff")
        item, = listar(self.pasta).itens
        item.arquivo.encode("utf-8")
        self.assertIn("caracteres inválidos", item.motivo)


class PastaDaLeva(unittest.TestCase):
    def test_cada_caminho_e_uma_leva(self):
        with tempfile.TemporaryDirectory() as t:
            a, b = pasta_leva(Path(t) / "x" / "Férias"), pasta_leva(Path(t) / "y" / "Férias")
            self.assertNotEqual(a, b)
            self.assertEqual(a, pasta_leva(Path(t) / "x" / "." / "Férias"))
            self.assertEqual(len({a, pasta_leva(Path(t) / "x" / "Férias", True), pasta_leva(Path(t) / "x" / "Férias_soltas")}), 3)


if __name__ == "__main__":
    unittest.main()
