"""A lixeira do Linux, só com arquivos sintéticos e com a lixeira pessoal em uma pasta temporária.
Uso: python -m unittest testes.teste_lixeira_linux"""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

if sys.platform != "linux":
    raise unittest.SkipTest("a do Windows é testada em teste_lixeira.py")

from relicario import lixeira_linux as L


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = Path(t.name).resolve()
        self.lixeira = self.raiz / "dados" / "Trash"
        troca = mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.raiz / "dados")})  # nunca a de verdade
        troca.start()
        self.addCleanup(troca.stop)
        self.pasta = self.raiz / "disco" / "fotos"
        self.pasta.mkdir(parents=True)
        self.arquivo = self.pasta / "praia é 100%.jpg"
        self.arquivo.write_bytes(b"sintetico")

    def recusa(self, texto: str, arquivo: Path | None = None):
        with self.assertRaisesRegex(L.LixeiraRecusou, texto):
            L.enviar(arquivo or self.arquivo)
        self.assertEqual(self.arquivo.read_bytes(), b"sintetico")
        self.assertEqual(list(self.raiz.rglob("*.trashinfo")), [])

    def outro_disco(self, tipo="ext4", montado=True):
        """A pasta das fotos passa a parecer de um disco à parte, montado em self.raiz / "disco"."""
        disco = L._disco
        for nome, valor in (("_disco", lambda p: -1 if p == self.lixeira else disco(p)),
                            ("_montagem", lambda p: (self.raiz / "disco" if montado else Path("/proc"), tipo))):
            troca = mock.patch.object(L, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)
        return self.raiz / "disco" / f".Trash-{os.getuid()}"


class Pessoal(Base):
    def test_envia_com_a_origem_anotada_e_o_mesmo_conteudo(self):
        antes = self.arquivo.stat()
        destino = L.enviar(self.arquivo)
        self.assertFalse(self.arquivo.exists())
        self.assertEqual((destino.parent, destino.read_bytes(), destino.suffix), (self.lixeira / "files", b"sintetico", ".jpg"))
        self.assertEqual((destino.stat().st_ino, destino.stat().st_mtime_ns), (antes.st_ino, antes.st_mtime_ns))
        linhas = (self.lixeira / "info" / f"{destino.name}.trashinfo").read_text("ascii").splitlines()
        self.assertEqual(linhas[0], "[Trash Info]")
        self.assertEqual(unquote(linhas[1].removeprefix("Path=")), str(self.arquivo))
        self.assertRegex(linhas[2], r"^DeletionDate=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")
        self.assertEqual({p.stat().st_mode & 0o777 for p in (self.lixeira, self.lixeira / "info", self.lixeira / "files")}, {0o700})

    def test_nomes_iguais_nao_se_substituem(self):
        destinos = [L.enviar(self.arquivo)]
        self.arquivo.write_bytes(b"outro")
        destinos.append(L.enviar(self.arquivo))
        self.assertEqual([d.read_bytes() for d in destinos], [b"sintetico", b"outro"])
        self.assertEqual(L.localizar(self.arquivo, 9), destinos[0])
        self.assertEqual(L.localizar(self.arquivo, 5), destinos[1])
        self.assertIsNone(L.localizar(self.arquivo, 6))
        self.assertIsNone(L.localizar(self.pasta / "outra.jpg", 9))

    def test_nao_toma_o_lugar_de_arquivo_sem_anotacao(self):
        (self.lixeira / "files").mkdir(parents=True)
        orfao = self.lixeira / "files" / "praia é 100%.aa.jpg"
        orfao.write_bytes(b"de outra pessoa")
        with mock.patch.object(L.secrets, "token_hex", side_effect=["aa", "bb"]):
            self.assertEqual(L.enviar(self.arquivo).name, "praia é 100%.bb.jpg")
        self.assertEqual(orfao.read_bytes(), b"de outra pessoa")

    def test_nome_longo(self):
        longo = self.pasta / f"{'é' * 120}.jpg"
        longo.write_bytes(b"x")
        self.assertEqual(L.localizar(longo, 1), None)
        self.assertEqual(L.enviar(longo), L.localizar(longo, 1))

    def test_atalho_pasta_e_o_que_ja_esta_na_lixeira(self):
        atalho = self.pasta / "atalho.jpg"
        atalho.symlink_to(self.arquivo)
        self.recusa("atalho", atalho)
        self.recusa("não encontrado", self.pasta)
        destino = L.enviar(self.arquivo)
        with self.assertRaisesRegex(L.LixeiraRecusou, "já está"):
            L.enviar(destino)
        self.assertTrue(destino.exists())

    def test_mover_recusado_nao_deixa_rastro(self):
        with mock.patch.object(L.os, "rename", side_effect=OSError(18, "outro disco")):
            self.recusa("outro disco")

    def test_sumico_sem_chegar_para_o_lote(self):
        with mock.patch.object(L.os, "rename", lambda de, para: Path(de).unlink()), self.assertRaises(L.EnvioNaoConfirmado):
            L.enviar(self.arquivo)

    def test_lixeira_que_e_atalho_e_recusada(self):
        (self.raiz / "fora").mkdir()
        self.lixeira.parent.mkdir()
        self.lixeira.symlink_to(self.raiz / "fora")
        self.recusa("não pertence")

    @unittest.skipIf(os.getuid() == 0, "o administrador grava em qualquer pasta")
    def test_sem_permissao(self):
        self.pasta.chmod(0o500)
        self.addCleanup(self.pasta.chmod, 0o700)
        self.recusa("recusou o envio")
        with self.assertRaisesRegex(L.LixeiraRecusou, "arquivo de teste"):
            L.testar(self.pasta)

    def test_arquivo_de_teste(self):
        self.assertTrue(L.testar(self.pasta).is_relative_to(self.lixeira))
        with mock.patch.object(L, "_escolher", side_effect=L.LixeiraRecusou("sem lixeira")), self.assertRaises(L.LixeiraRecusou):
            L.testar(self.pasta)
        self.assertEqual(list(self.pasta.iterdir()), [self.arquivo])


class OutroDisco(Base):
    def test_usa_a_lixeira_do_proprio_disco_com_caminho_relativo(self):
        lixeira = self.outro_disco()
        destino = L.enviar(self.arquivo)
        self.assertEqual(destino.parent, lixeira / "files")
        self.assertIn("\nPath=fotos/praia%20%C3%A9%20100%25.jpg\n", next((lixeira / "info").iterdir()).read_text("ascii"))
        self.assertEqual(L.localizar(self.arquivo, 9), destino)
        self.assertFalse(self.lixeira.exists())

    def test_pasta_comum_so_com_a_protecao(self):
        lixeira = self.outro_disco()
        comum = lixeira.with_name(".Trash")
        comum.mkdir()
        self.assertEqual(L.enviar(self.arquivo).parents[1], lixeira)
        comum.chmod(0o1777)
        self.arquivo.write_bytes(b"sintetico")
        self.assertEqual(L.enviar(self.arquivo).parents[1], comum / str(os.getuid()))
        comum.rename(self.raiz / "fora")
        comum.symlink_to(self.raiz / "fora")
        self.arquivo.write_bytes(b"sintetico")
        self.assertEqual(L.enviar(self.arquivo).parents[1], lixeira)

    def test_rede_e_divisao_sem_lixeira(self):
        for tipo in ("nfs4", "cifs", "fuse.sshfs", "tmpfs"):
            with self.subTest(tipo):
                self.outro_disco(tipo)
                self.recusa("rede")
        self.outro_disco("btrfs", montado=False)
        self.recusa("divisão")

    def test_lixeira_de_outra_pessoa(self):
        self.outro_disco().mkdir()
        with mock.patch.object(L, "_minha", lambda p: False):
            self.recusa("não pertence")


@unittest.skipUnless(os.environ.get("RELICARIO_DISCOS"), "precisa de discos descartáveis em RELICARIO_DISCOS")
class DiscoDeVerdade(unittest.TestCase):
    """Em discos montados só para o teste, separados por dois-pontos. No GitHub, um ext4 e um FAT."""

    def test_envia_localiza_e_volta(self):
        for disco in map(Path, os.environ["RELICARIO_DISCOS"].split(":")):
            with self.subTest(disco), tempfile.TemporaryDirectory(dir=disco) as t:
                self.assertEqual(L._montagem(Path(t))[0], disco)
                arquivo = Path(t) / "férias na praia.jpg"
                arquivo.write_bytes(b"sintetico")
                L.testar(Path(t))
                destino = L.enviar(arquivo)
                self.assertEqual(destino.parent, disco / f".Trash-{os.getuid()}" / "files")
                self.assertEqual((arquivo.exists(), L.localizar(arquivo, 9)), (False, destino))
                destino.rename(arquivo)
                self.assertEqual(arquivo.read_bytes(), b"sintetico")


class Montagens(unittest.TestCase):
    def test_a_mais_proxima_e_nomes_com_espaco(self):
        linhas = (b"1 0 8:1 / / rw - ext4 /dev/sda1 rw\n"
                  b"2 1 0:9 / /media/meu\\040disco rw,nosuid shared:1 - autofs x rw\n"
                  b"3 1 8:17 / /media/meu\\040disco rw,nosuid shared:1 - fuseblk /dev/sdb1 rw\n")
        with tempfile.TemporaryDirectory() as t:
            falso = Path(t) / "mountinfo"
            falso.write_bytes(linhas)
            with mock.patch.object(L, "MONTAGENS", falso):
                self.assertEqual(L._montagem(Path("/media/meu disco/fotos")), (Path("/media/meu disco"), "fuseblk"))
                self.assertEqual(L._montagem(Path("/media/meu disco 2")), (Path("/"), "ext4"))
        ponto, tipo = L._montagem(Path("/proc/self"))
        self.assertTrue(ponto == Path("/proc") and re.fullmatch("proc", tipo))


if __name__ == "__main__":
    unittest.main()
