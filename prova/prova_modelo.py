"""Prova do modelo visual no processador, só com imagens sintéticas.
Uso: python -m prova.prova_modelo"""
import json
import time

import numpy as np

from prova.sinteticos import cena
from relicario.calculo.vetores import Executor, preparar
from relicario.caminhos import modelo_visual, pasta_dados

FOTOS = 634  # tamanho da leva 2


def main():
    x = np.stack([preparar(cena(i // 3, (448, 336), 6 * (i % 3))) for i in range(FOTOS)])
    ex = Executor(modelo_visual())
    ex.rodar(x[:16])  # aquecimento, fora da medida
    t = time.perf_counter()
    cls, patch = ex.rodar(x)
    r = {"fotos": FOTOS, "segundos": round(time.perf_counter() - t, 2),
         "validos": bool(np.isfinite(cls).all() and np.isfinite(patch).all())}
    saida = pasta_dados() / "prova"
    saida.mkdir(parents=True, exist_ok=True)
    np.savez(saida / "vetores.npz", cls=cls, patch=patch)
    (saida / "modelo.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()
