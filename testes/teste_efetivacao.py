"""Efetivação com uma lixeira de mentira (uma pasta temporária) e arquivos sintéticos.
As de verdade são testadas em teste_lixeira.py (e prova/prova_lixeira.py), no Windows, e em teste_lixeira_linux.py.
Uso: python -m unittest testes.teste_efetivacao"""
import ast
import os
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from relicario import efetivacao as E
from relicario.leva.banco import Banco
from relicario.leva.inventario import listar
from relicario.leva.leitura import miniaturas
from relicario.revisao import Revisao


class Recusou(Exception):
    pass


class NaoConfirmado(Exception):
    pass


class LixeiraFalsa:
    LixeiraRecusou, EnvioNaoConfirmado = Recusou, NaoConfirmado
    sessao = staticmethod(nullcontext)

    def __init__(self, pasta: Path, livre=10**9):
        self.pasta, self.livre, self.guardados, self.antes = pasta, livre, {}, lambda arquivo: None
        self.testada = 0

    def testar(self, _):
        self.testada += 1

    def estado(self, _):
        return SimpleNamespace(livre=self.livre)

    def enviar(self, arquivo):
        self.antes(arquivo)
        destino = self.pasta / f"$R{len(self.guardados)}"
        os.rename(arquivo, destino)
        self.guardados[arquivo] = destino
        return destino

    def localizar(self, arquivo, tamanho):
        return self.guardados.get(arquivo)


class Efetivar(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        raiz = Path(t.name).resolve()
        self.pasta, self.leva = raiz / "fotos", raiz / "leva"
        (raiz / "lixeira").mkdir()
        (self.pasta / "sub").mkdir(parents=True)
        for k, nome in enumerate(("g1", "g2", "sub/g3", "a", "b")):
            (self.pasta / f"{nome}.jpg").write_bytes(b"\xff\xd8\xff" + bytes(100 + k))
        self.lixeira = LixeiraFalsa(raiz / "lixeira")
        self.banco = None
        self.addCleanup(lambda: self.banco.fechar())
        self.reabrir()
        self.ids = {i.arquivo.removesuffix(".jpg").removeprefix("sub/"): i.id for i in self.r.itens.values()}
        for f in self.ids.values():
            for m in miniaturas(self.leva / "miniaturas", f):
                m.parent.mkdir(parents=True, exist_ok=True)
                m.write_bytes(b"m")

    def reabrir(self):
        if self.banco:
            self.banco.fechar()
        itens = listar(self.pasta).itens
        self.banco = Banco(self.leva / "relicario.db", self.pasta)
        grupo = [i.id for i in itens if "g" in Path(i.arquivo).stem]
        self.banco.gravar_analise([(i, None, None) for i in itens], [] if self.banco.decidida() else [grupo])
        self.recarregar()

    def recarregar(self):
        v = np.zeros(1)
        self.r = Revisao(self.banco, {f: {"hora": None, "gps": None, "cls": v, "patch": v} for f in self.banco.na_linha()})

    def decidir(self):
        """Do grupo, fica g1. Das avulsas, a e b saem."""
        self.r.fica_so_este(self.ids["g1"])
        self.r.concluir(self.ids["g1"], True)
        self.r.concluir(self.ids["a"], True)

    def efetivar(self, **k):
        return E.efetivar(self.pasta, self.leva, self.r.descartes(), lixeira=self.lixeira, **k)

    def na_pasta(self):
        return sorted(p.stem for p in self.pasta.rglob("*.jpg"))

    def estados(self):
        return [e for e, in self.banco.con.execute("SELECT estado FROM envio ORDER BY id")]

    def test_envia_so_o_concluido_como_sai(self):
        self.r.fica_so_este(self.ids["g1"])
        self.r.concluir(self.ids["g1"], True)
        self.r.marcar(self.ids["a"], "sai")  # marcada, mas pendente
        antes = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.pasta.glob("*.jpg") if p.stem in ("g1", "a", "b")}
        r = self.efetivar()
        self.assertEqual((r.enviados, r.bytes, r.mantidos, r.alerta), (2, 104 + 105, {}, ""))
        self.assertEqual(self.na_pasta(), ["a", "b", "g1"])
        self.assertEqual({p: (p.read_bytes(), p.stat().st_mtime_ns) for p in antes}, antes)
        self.assertEqual(self.estados(), ["enviado", "enviado"])
        self.assertFalse(any(m.exists() for m in miniaturas(self.leva / "miniaturas", self.ids["g2"])))
        self.assertTrue(all(m.exists() for m in miniaturas(self.leva / "miniaturas", self.ids["g1"])))
        self.recarregar()
        self.assertEqual(self.r.descartes(), [])
        self.assertEqual((self.r.itens[self.ids["g1"]].marca, self.r.ficam()), ("fica", 1))

    def test_depois_do_envio_nao_ha_o_que_desfazer_nem_ao_reabrir(self):
        self.decidir()
        self.efetivar()
        self.reabrir()
        self.assertIsNone(self.banco.desfazer())
        self.assertEqual([len(u.itens) for u in self.r.unidades], [1])

    def test_restaurada_volta_pendente_e_sem_marca(self):
        self.decidir()
        self.efetivar()
        for origem, destino in self.lixeira.guardados.items():
            os.rename(destino, origem)
        self.reabrir()
        self.assertEqual(self.r.descartes(), [])
        self.assertEqual({(self.r.itens[self.ids[n]].marca, self.r.itens[self.ids[n]].concluido) for n in ("g2", "g3", "a")},
                         {(None, False)})
        self.assertEqual(set(self.estados()), {"restaurado"})
        self.r.marcar(self.ids["a"], "sai")
        self.r.concluir(self.ids["a"], True)
        self.reabrir()  # a nova decisão não é apagada de novo
        self.assertTrue(self.r.itens[self.ids["a"]].concluido)

    def test_sem_espaco_ou_sem_lixeira_nada_sai(self):
        self.decidir()
        self.lixeira.livre = 1000
        self.assertIn("só cabem", self.efetivar().alerta)
        with mock.patch.object(self.lixeira, "testar", side_effect=Recusou("desligada")):
            self.assertIn("desligada", self.efetivar().alerta)
        self.assertEqual((len(self.na_pasta()), self.estados()), (5, []))

    def test_mudou_sumiu_ou_virou_atalho(self):
        self.decidir()
        (self.pasta / "a.jpg").write_bytes(b"outra")
        (self.pasta / "b.jpg").unlink()
        r = self.efetivar()
        self.assertEqual(r.mantidos, {"a.jpg": "mudou depois da análise", "b.jpg": "não está mais na pasta"})
        self.assertEqual((r.enviados, self.na_pasta()), (2, ["a", "g1"]))

    @unittest.skipIf(os.name == "nt", "criar atalhos no Windows exige permissão")
    def test_atalho_e_recusado(self):
        self.decidir()
        fora = self.leva / "a.jpg"
        os.rename(self.pasta / "a.jpg", fora)
        (self.pasta / "a.jpg").symlink_to(fora)
        self.assertEqual(self.efetivar().mantidos, {"a.jpg": "é um atalho para outro lugar"})
        self.assertTrue(fora.exists())

    def test_sem_a_que_ficava_o_grupo_nao_e_enviado(self):
        self.decidir()
        (self.pasta / "g1.jpg").unlink()
        r = self.efetivar()
        self.assertEqual((r.enviados, len(r.mantidos), self.na_pasta()), (2, 2, ["g2", "g3"]))

    def test_mudou_durante_o_lote(self):
        self.decidir()
        self.lixeira.antes = lambda arquivo: [(self.pasta / n).write_bytes(b"x") for n in ("a.jpg", "b.jpg")
                                              if (self.pasta / n).exists() and arquivo.stem == "g2"]
        r = self.efetivar()
        self.assertIn("a.jpg", r.mantidos)
        self.assertIn("b.jpg", r.mantidos)

    def test_recusa_de_um_nao_para_os_outros(self):
        self.decidir()

        def recusar(arquivo):
            if arquivo.stem == "g2":
                raise Recusou("em uso")
        self.lixeira.antes = recusar
        r = self.efetivar()
        self.assertEqual((r.enviados, r.mantidos, r.alerta), (3, {"g2.jpg": "em uso"}, ""))
        self.recarregar()
        self.assertEqual([d.id for d in self.r.descartes()], [self.ids["g2"]])

    def test_sumir_sem_confirmacao_para_o_lote(self):
        self.decidir()

        def sumir(arquivo):
            arquivo.unlink()
            raise NaoConfirmado("sumiu")
        self.lixeira.antes = sumir
        r = self.efetivar()
        self.assertEqual((r.enviados, len(self.na_pasta()), self.estados()), (0, 4, ["incerto"]))
        self.assertIn("O lote parou", r.alerta)

    def test_parar_no_meio(self):
        self.decidir()
        r = self.efetivar(parar=lambda: len(self.lixeira.guardados) == 1)
        self.assertEqual((r.enviados, r.interrompido, len(self.na_pasta())), (1, True, 4))

    def test_queda_no_meio_do_envio(self):
        self.decidir()
        for quando, esperado, aviso in (("antes", ["incerto"], ""), ("depois", ["enviado"], ""), ("perdido", ["incerto"], "a.jpg")):
            with self.subTest(quando):
                self.banco.con.execute("DELETE FROM envio")
                self.banco.con.execute("UPDATE item SET motivo = NULL")
                self.banco.con.commit()
                self.banco.iniciar_envio(self.ids["a"])  # e o programa cai aqui
                if quando == "depois":
                    self.lixeira.enviar(self.pasta / "a.jpg")
                elif quando == "perdido":
                    self.lixeira.guardados.clear()
                self.assertIn(aviso, E.verificar_interrompidos(self.pasta, self.leva, self.lixeira))
                self.assertEqual(self.estados(), esperado)

    def test_restaurada_depois_de_uma_queda_nao_volta_aos_descartes(self):
        self.decidir()
        self.banco.iniciar_envio(self.ids["a"])  # enviado, caiu sem confirmar, e a pessoa restaurou
        self.assertIsNone(self.banco.descarte(self.ids["a"]))  # nem na mesma sessão
        E.verificar_interrompidos(self.pasta, self.leva, self.lixeira)
        self.reabrir()
        self.assertNotIn(self.ids["a"], [d.id for d in self.r.descartes()])
        self.assertEqual(self.r.itens[self.ids["a"]].marca, None)

    def test_aviso_de_perdido_se_repete_ate_ser_mostrado(self):
        self.decidir()
        self.banco.envio_incerto(self.banco.iniciar_envio(self.ids["a"]))
        for _ in range(2):
            self.assertIn("a.jpg", E.verificar_interrompidos(self.pasta, self.leva, self.lixeira))
        self.banco.aviso_dado()
        self.assertEqual(E.verificar_interrompidos(self.pasta, self.leva, self.lixeira), "")

    def test_erro_de_acesso_ou_inesperado_nao_perde_a_conta(self):
        self.decidir()
        ler = Path.stat

        def stat(p, **k):
            if p.name == "a.jpg":
                raise PermissionError(13, "acesso negado")
            return ler(p, **k)
        with mock.patch.object(Path, "stat", stat), mock.patch.object(Path, "resolve", lambda p, strict=False: p):
            r = self.efetivar()
        self.assertEqual((r.enviados, list(r.mantidos), r.alerta), (3, ["a.jpg"], ""))

    def test_erro_ao_registrar_para_e_mostra_o_que_ja_foi(self):
        self.decidir()
        confirmar, vezes = Banco.confirmar_envio, []

        def falhar(banco, *a):
            vezes.append(a)
            if len(vezes) == 2:
                raise OSError("disco cheio")
            confirmar(banco, *a)
        with mock.patch.object(Banco, "confirmar_envio", falhar):
            r = self.efetivar()
        self.assertEqual((r.enviados, len(self.na_pasta())), (1, 3))
        self.assertIn("disco cheio", r.alerta)

    def test_a_que_ficava_mudou(self):
        self.decidir()
        (self.pasta / "g1.jpg").write_bytes(b"")
        self.assertEqual((self.efetivar().enviados, self.na_pasta()), (2, ["g1", "g2", "g3"]))

    def test_lixeira_que_nao_responde_nao_impede_abrir(self):
        self.decidir()
        self.banco.iniciar_envio(self.ids["a"])
        (self.pasta / "a.jpg").unlink()
        with mock.patch.object(self.lixeira, "localizar", side_effect=OSError):
            self.assertIn("Não foi possível conferir", E.verificar_interrompidos(self.pasta, self.leva, self.lixeira))
        self.assertEqual(self.estados(), ["enviando"])

    def test_bloqueado_nada_e_enviado(self):
        self.decidir()
        with mock.patch.object(E, "impedimento", lambda: "Envio bloqueado"):
            r = E.efetivar(self.pasta, self.leva, self.r.descartes())
        self.assertEqual((r.alerta, len(self.na_pasta())), ("Envio bloqueado", 5))

    @unittest.skipUnless(sys.platform == "win32", "a prova de limites é só do Windows")
    def test_sem_a_prova_de_limites_o_windows_fica_bloqueado(self):
        with mock.patch.object(E, "selo_lixeira", lambda: self.leva / "não existe"):
            self.assertIn("falta a prova", E.impedimento())

    def test_onde_o_programa_envia(self):
        with mock.patch.object(E.sys, "platform", "linux"):
            with mock.patch.object(E.lixeira_linux, "no_wsl", lambda: False):
                self.assertIs(E._lixeira(), E.lixeira_linux)
                self.assertIsNone(E.impedimento())
            with mock.patch.object(E.lixeira_linux, "no_wsl", lambda: True):
                self.assertIn("WSL", E.impedimento())
                self.assertEqual(E.verificar_interrompidos(self.pasta, self.leva), "")
        with mock.patch.object(E.sys, "platform", "darwin"):
            self.assertIn("só funciona no Windows e no Linux", E.impedimento())

    def test_onedrive(self):
        with mock.patch.dict(os.environ, {"OneDrive": str(self.pasta)}):
            self.assertTrue(E.no_onedrive(self.pasta / "sub"))
        self.assertTrue(E.no_onedrive(Path("/x/OneDrive - Casa/fotos")))
        self.assertFalse(E.no_onedrive(Path("/x/fotos")))


class SoALixeiraTocaNasFotos(unittest.TestCase):
    """Quem apaga, move, renomeia ou grava arquivos. Aumentar esta lista exige motivo."""
    PERMITIDOS = {
        ("leva/cache.py", "unlink"),       # medidas de outra versão
        ("leva/leitura.py", "replace"),    # miniatura parcial na pasta de dados
        ("leva/leitura.py", "save"),       # miniatura
        ("efetivacao.py", "unlink"),       # miniatura do que foi enviado
        ("lixeira.py", "unlink"),          # o arquivo de teste
        ("lixeira.py", "write_text"),      # o arquivo de teste
        ("lixeira.py", "DeleteItem"),
        ("lixeira_linux.py", "rename"),            # o envio
        ("lixeira_linux.py", "open para gravar"),  # a anotação de origem, na lixeira
        ("lixeira_linux.py", "unlink"),            # a anotação de um envio recusado e o arquivo de teste
        ("lixeira_linux.py", "write_text"),        # o arquivo de teste
        ("tela/estilo.py", "save"),        # o estado do pincel, ao desenhar um ícone
        ("tela/textos.py", "move"), ("tela/revisao.py", "move"),  # posição de um aviso na janela
    }
    PROIBIDOS = {"unlink", "remove", "rename", "replace", "rmdir", "rmtree", "move", "removedirs", "renames", "truncate",
                 "write_text", "write_bytes", "touch", "save", "copy", "copyfile", "copy2", "utime", "symlink_to", "hardlink_to",
                 "DeleteItem", "DeleteItems", "MoveItem", "MoveItems", "RenameItem", "CopyItem", "SHFileOperation",
                 "SHEmptyRecycleBin", "DeleteFile", "MoveFile", "MoveFileEx", "system", "Popen", "run_command"}

    def test_chamadas(self):
        raiz, achados = Path(E.__file__).parent, set()
        for arquivo in raiz.rglob("*.py"):
            nome = arquivo.relative_to(raiz).as_posix()
            for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
                if not isinstance(no, ast.Call):
                    continue
                f = no.func.attr if isinstance(no.func, ast.Attribute) else getattr(no.func, "id", "")
                texto = f == "replace" and (isinstance(no.func, ast.Name) or len(no.args) != 1)  # dataclass e str
                if f in self.PROIBIDOS and not texto:
                    achados.add((nome, f))
                modo = [a.value for a in [*no.args, *(k.value for k in no.keywords)]
                        if isinstance(a, ast.Constant) and isinstance(a.value, str)] if f == "open" else []
                if any(set(m) & set("wax+") and len(m) <= 3 for m in modo):
                    achados.add((nome, "open para gravar"))
        self.assertEqual(achados, self.PERMITIDOS)


if __name__ == "__main__":
    unittest.main()
