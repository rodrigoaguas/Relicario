"""Calibra os pesos do agrupamento de fotos com o gabarito, só com a parte de ajuste.

Mostra o resultado em dias que cada modelo não viu. Os cortes e a força da regularização foram escolhidos assim
e ficam fixos. Depois de gravar, confira uma única vez com: python -m prova.avaliacao PASTA --reservada
Uso: python -m prova.calibrar PASTA [--gravar]
"""
import copy
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from prova.avaliacao import Gabarito, comparar, preparar, relatorio, reservados
from relicario.calculo import composicao, tentativas
from relicario.leva.cache import Cache

ARQUIVO = Path(tentativas.__file__).with_name("config_tentativas.json")
REGULARIZACAO = 5.0
DOBRAS = 5


def treinar(x: np.ndarray, y: np.ndarray) -> dict:
    """Regressão logística com os sinais padronizados, pelo método de Newton."""
    media, desvio = x.mean(axis=0), x.std(axis=0)
    desvio = np.where(desvio < 1e-6, 1.0, desvio)
    z = np.c_[(x - media) / desvio, np.ones(len(x))]
    freio = np.r_[np.full(x.shape[1], REGULARIZACAO), 1e-6]
    w = np.zeros(z.shape[1])
    for _ in range(30):
        p = 1 / (1 + np.exp(-np.clip(z @ w, -30, 30)))
        w -= np.linalg.solve((z * (p * (1 - p))[:, None]).T @ z + np.diag(freio), z.T @ (p - y) + freio * w)
    return {"media": media.tolist(), "desvio": desvio.tolist(), "pesos": w[:-1].tolist(), "intercepto": float(w[-1])}


def seguidas(d: tentativas.Dados, grupo: dict[str, int]) -> tuple[list[str], np.ndarray, np.ndarray]:
    """(segunda foto, sinais, é a mesma tentativa?) de cada par de fotos seguidas."""
    linhas = [(b, x, grupo[a] == grupo[b]) for seq in d.sequencias.values() for a, b, x in d.seguidas(seq) if x is not None]
    return [b for b, _, _ in linhas], np.array([x for _, x, _ in linhas]), np.array([y for _, _, y in linhas], float)


def main():
    argumentos = [a for a in sys.argv[1:] if a != "--gravar"]
    if len(argumentos) != 1:
        sys.exit(__doc__)
    p = preparar(Path(argumentos[0]))
    g, guardados = Gabarito(p.destino), reservados(p)
    ids = {i.id for i in p.itens if i.tipo == "foto" and i.id not in guardados and i.id in g.grupo and i.id not in g.duvidas}
    if not ids:
        sys.exit("O gabarito ainda não tem fotos decididas.")
    cache = Cache(p.destino / "leva" / "analise")
    prontos = cache.pares()
    cache.fechar(apagar_pontos=False)

    def dados(quais: set[str]) -> tentativas.Dados:
        fotos = {f: p.medidas[f] for f in sorted(quais)}
        pares = composicao.pares_proximos(*({f: m[c] for f, m in fotos.items()} for c in ("hora", "aparelho")))
        return tentativas.Dados(fotos, [q | prontos[q["a"], q["b"]] for q in pares if (q["a"], q["b"]) in prontos])

    dia = {f: str(p.medidas[f]["hora"].date()) if p.medidas[f]["hora"] else "" for f in ids}
    dobra, carga = {}, [0] * DOBRAS
    for d, n in Counter(dia.values()).most_common():
        dobra[d] = carga.index(min(carga))
        carga[dobra[d]] += n
    segunda, x, y = seguidas(dados(ids), g.grupo)
    da_dobra = np.array([dobra[dia[b]] for b in segunda])
    grupos = []
    for k in range(DOBRAS):
        if fora := {f for f in ids if dobra[dia[f]] == k}:
            grupos += tentativas.agrupar(dados(fora), tentativas.CONFIG | {"modelo": treinar(x[da_dobra != k], y[da_dobra != k])})
    print(relatorio("Fotos, em dias que o modelo não viu", comparar(grupos, g.grupo, ids)))
    if "--gravar" in sys.argv:
        novo = copy.deepcopy(tentativas.CONFIG) | {"modelo": treinar(x, y)}
        novo["pesos_legiveis"] = {n: round(w, 2) for n, w in zip(novo["atributos"], novo["modelo"]["pesos"])}
        ARQUIVO.write_text(json.dumps(novo, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Pesos gravados em {ARQUIVO.name}")


if __name__ == "__main__":
    main()
