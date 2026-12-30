"""Recusas da lixeira do Windows e só com arquivos sintéticos na pasta temporária.
Uso: python -m unittest testes.teste_lixeira"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if sys.platform != "win32":
    raise unittest.SkipTest("a do Linux é testada em teste_lixeira_linux.py")

from win32com.shell import shellcon

from relicario import lixeira as L


class Recusas(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.arquivo = self.pasta / "fica.jpg"
        self.arquivo.write_bytes(b"sintetico")

    def recusa(self, texto: str):
        with self.assertRaisesRegex(L.LixeiraRecusou, texto):
            L.enviar(self.arquivo)
        self.assertEqual(self.arquivo.read_bytes(), b"sintetico")

    def test_cancela_quando_o_windows_apagaria_de_vez(self):
        # Exige um sinal que o Windows nunca envia: toda exclusão parece definitiva.
        with mock.patch.object(shellcon, "TSF_DELETE_RECYCLE_IF_POSSIBLE", 0x40000000):
            self.recusa("apagaria de vez")

    def test_nao_cabe_no_espaco_livre(self):
        with mock.patch.object(L, "estado", return_value=L.Estado(limite=100, usado=92)), \
                mock.patch.object(L, "_excluir") as excluir:
            self.recusa("não cabe")
        excluir.assert_not_called()

    def test_lixeira_desligada_no_disco(self):
        valor = L._valor
        with mock.patch.object(L, "_valor", lambda r, c, n: 1 if n == "NukeOnDelete" else valor(r, c, n)):
            self.recusa("desligada neste disco")

    def test_saiu_da_pasta_sem_chegar_a_lixeira(self):
        def some(arquivo):
            arquivo.unlink()
            return mock.Mock(na_lixeira=None, definitiva=False), ""
        with mock.patch.object(L, "_excluir", some), self.assertRaises(L.EnvioNaoConfirmado):
            L.enviar(self.arquivo)

    def test_arquivo_de_teste_nao_fica_na_pasta_se_for_recusado(self):
        with mock.patch.object(L, "estado", side_effect=L.LixeiraRecusou("desligada")), \
                self.assertRaises(L.LixeiraRecusou):
            L.testar(self.pasta)
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["fica.jpg"])


    def test_arquivo_de_teste_incompleto_e_retirado(self):
        def disco_cheio(caminho, *_, **__):
            caminho.write_bytes(b"parte")
            raise OSError(28, "disco cheio")
        with mock.patch.object(Path, "write_text", disco_cheio), \
                self.assertRaisesRegex(L.LixeiraRecusou, "não foi possível criar"):
            L.testar(self.pasta)
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["fica.jpg"])


if __name__ == "__main__":
    unittest.main()
