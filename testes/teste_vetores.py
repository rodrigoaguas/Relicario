"""O modelo precisa dar os mesmos vetores do protótipo, com que o agrupamento foi calibrado.
referencia_vetores.npz: imagens sintéticas preparadas e os vetores do PyTorch no protótipo.
Uso: python -m unittest testes.teste_vetores"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from relicario.calculo.vetores import LOTE, Executor, normalizar, preparar
from relicario.caminhos import modelo_visual


class Vetores(unittest.TestCase):
    @unittest.skipUnless(modelo_visual().exists(), "modelo não instalado")
    def test_iguais_aos_do_prototipo_em_cada_formato(self):
        ex = Executor(modelo_visual())
        ref = np.load(Path(__file__).with_name("referencia_vetores.npz"))
        for k in range(4):  # 4:3 e 16:9, horizontal e vertical
            with self.subTest(formato=ref[f"x{k}"].shape[2:]):
                for obtido, nome in zip(ex.rodar(ref[f"x{k}"]), "cp"):
                    cosseno = (normalizar(obtido) * normalizar(ref[f"{nome}{k}"])).sum(axis=1)
                    self.assertGreater(cosseno.min(), 0.99999)

    @unittest.skipUnless(sys.platform == "linux" and modelo_visual().exists(), "no Windows, a biblioteca não usa a rede")
    def test_o_onnx_runtime_nao_cria_identificador_nem_fila_de_eventos(self):
        codigo = "import sys; from relicario.calculo.vetores import Executor; Executor(sys.argv[1])"
        with tempfile.TemporaryDirectory() as t:
            ambiente = {k: v for k, v in os.environ.items() if k not in ("ORT_DISABLE_TELEMETRY", "XDG_CACHE_HOME")} | {"HOME": t}
            subprocess.run([sys.executable, "-B", "-c", codigo, str(modelo_visual())], env=ambiente, check=True,
                           cwd=Path(__file__).parents[1])
            self.assertEqual(list(Path(t).rglob("*")), [])

    def test_lotes_mantem_ordem_e_quantidade(self):
        class Sessao:
            def run(self, _, entradas):
                x = entradas["pixel_values"]
                assert len(x) <= LOTE
                return [np.broadcast_to(x.mean(axis=(1, 2, 3))[:, None, None], (len(x), 3, 4))]
        ex = Executor.__new__(Executor)
        ex.sessao = Sessao()
        n = 2 * LOTE + 5
        for v in ex.rodar(np.arange(n, dtype=np.float32).reshape(n, 1, 1, 1) * np.ones((1, 3, 14, 14), np.float32)):
            np.testing.assert_allclose(v[:, 0], np.arange(n))

    def test_preparo_mantem_a_proporcao_em_multiplos_de_14(self):
        for tamanho, forma in (((4000, 3000), (3, 168, 224)), ((3000, 4000), (3, 224, 168)),
                               ((4000, 100), (3, 14, 224))):
            self.assertEqual(preparar(Image.new("RGB", tamanho)).shape, forma)


if __name__ == "__main__":
    unittest.main()
