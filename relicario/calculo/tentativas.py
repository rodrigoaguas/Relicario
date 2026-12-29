"""Agrupamento por tentativas da mesma foto (ADR 0002), com pesos calibrados por prova/calibrar.py.

1. Percorre a sequência de cada aparelho: entre cada foto e a anterior, uma regressão
   logística estima a chance de ser a mesma tentativa. Abaixo do limiar, começa outra.
2. Une tentativas próximas no tempo, do mesmo aparelho ou não, quando o conjunto das fotos combina:
   a pessoa voltou à mesma composição, ou outra pessoa fez a mesma foto.
3. Foto sem hora confiável só entra onde há uma quase idêntica.
"""
import heapq
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

CONFIG = json.loads(Path(__file__).with_name("config_tentativas.json").read_text(encoding="utf-8"))


def distancia_m(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


class Dados:
    """fotos: {id: medidas}, com hora, gps, aparelho, zoom, focal35, vertical, principais (caixas),
    cls e patch (vetores normalizados) e pessoas (um vetor normalizado por pessoa principal).
    pares: os de composicao.pares_proximos, já com o resultado de composicao.comparar."""

    def __init__(self, fotos: dict, pares: list[dict]):
        self.fotos = fotos
        self.pares = {(p["a"], p["b"]): p for p in pares}
        self.sequencias = defaultdict(list)
        for f, m in fotos.items():
            if m["hora"]:
                self.sequencias[m["aparelho"]].append(f)
        self.ritmo_local = {}
        for fs in self.sequencias.values():
            fs.sort(key=lambda f: (fotos[f]["hora"], f))
            pausas = [None] + [(fotos[b]["hora"] - fotos[a]["hora"]).total_seconds() for a, b in zip(fs, fs[1:])]
            for k, f in enumerate(fs):
                viz = [pausas[j] for j in range(max(1, k - 3), min(len(fs), k + 4)) if j != k]
                self.ritmo_local[f] = float(np.median(viz)) if viz else 30.0

    def sim_visual(self, a, b) -> float:
        A, B = self.fotos[a], self.fotos[b]
        return float((A["cls"] @ B["cls"] + A["patch"] @ B["patch"]) / 2)

    def sim_pessoas(self, a, b) -> float | None:
        A, B = self.fotos[a]["pessoas"], self.fotos[b]["pessoas"]
        if not len(A) or not len(B):
            return None
        M = np.array([[float(x @ y) for y in B] for x in A])
        return float((M.max(axis=1).mean() + M.max(axis=0).mean()) / 2)

    def gps_longe(self, a, b, limite) -> bool:
        ga, gb = self.fotos[a]["gps"], self.fotos[b]["gps"]
        return bool(ga and gb and distancia_m(ga, gb) > limite)

    def atributos(self, a, b, neutralizar_pessoas=False) -> list | None:
        """Na ordem de CONFIG["atributos"]. None quando o par não é próximo."""
        p = self.pares.get((a, b))
        if p is None:
            return None
        A, B = self.fotos[a], self.fotos[b]
        dt = max(0.0, p["dt"])
        za, zb = ((m["focal35"] or 0) * (m["zoom"] or 1) or None for m in (A, B))
        sp = None if neutralizar_pessoas else self.sim_pessoas(a, b)
        na, nb = len(A["principais"]), len(B["principais"])
        sem = p["escala"] is None
        return [math.log1p(dt), math.log((dt + 1) / (self.ritmo_local[b] + 1)), self.sim_visual(a, b),
                math.log1p(p["alinhados"]), p["alinhados"] / max(1, p["kp_min"]), float(sem),
                0.0 if sem else abs(math.log(max(1e-3, p["escala"]))), 0.0 if sem else p["desloc"],
                0.0 if sem else abs(p["giro"]) / 90, float(A["vertical"] != B["vertical"]),
                abs(math.log(zb / za)) if za and zb else 0.0,
                0.0 if sp is None else sp, 0.0 if sp is None else abs(na - nb) / max(na, nb, 1),
                float(sp is None)]

    def seguidas(self, seq: list[str], L: dict = CONFIG["limiares"]):
        """(anterior, foto, sinais) de cada par de fotos seguidas que não esteja longe uma da outra."""
        for k in range(1, len(seq)):
            a, b = seq[k - 1], seq[k]
            if self.gps_longe(a, b, L["gps_longe_m"]):
                continue
            neutro = False
            if k + 1 < len(seq):  # cabeça virada numa única foto: pessoas não pesam
                sab, sac = self.sim_pessoas(a, b), self.sim_pessoas(a, seq[k + 1])
                neutro = sab is not None and sac is not None and sac - sab >= L["cabeca_virada_dif"]
            yield a, b, self.atributos(a, b, neutralizar_pessoas=neutro)


def _chance(modelo: dict, x: list) -> float:
    z = (np.asarray(x) - modelo["media"]) / np.asarray(modelo["desvio"])
    return float(1 / (1 + np.exp(-(z @ np.asarray(modelo["pesos"]) + modelo["intercepto"]))))


def _unir_proximas(d: Dados, modelo: dict, L: dict, raiz, pai: dict):
    """Une primeiro as duas tentativas mais parecidas, pela chance média de todos os pares próximos entre
    elas: um par parecido não basta para juntar dois grupos inteiros."""
    ligacoes = defaultdict(dict)  # {grupo: {outro: (soma das chances, pares)}}, nos dois sentidos
    fila = []

    def ligar(a, b, soma, n):
        ligacoes[a][b] = ligacoes[b][a] = (soma, n)
        heapq.heappush(fila, (-soma / n, min(a, b), max(a, b), n))

    somas = defaultdict(lambda: (0.0, 0))
    for (a, b), par in d.pares.items():
        ra, rb = sorted((raiz(a), raiz(b)))
        if ra != rb and par["dt"] <= L["retorno_min"] * 60 and not d.gps_longe(a, b, L["gps_longe_m"]):
            soma, n = somas[ra, rb]
            somas[ra, rb] = (soma + _chance(modelo, d.atributos(a, b)), n + 1)
    for (a, b), (soma, n) in somas.items():
        ligar(a, b, soma, n)
    while fila and -fila[0][0] >= L["retorno"]:
        media, a, b, n = heapq.heappop(fila)
        soma, atuais = ligacoes[a].get(b, (0.0, 0))
        if atuais != n or -soma / n != media:
            continue  # um dos dois já mudou
        pai[b] = a
        del ligacoes[a][b]
        for c, (soma, n) in ligacoes.pop(b).items():
            if c != a:
                del ligacoes[c][b]
                antes = ligacoes[a].get(c, (0.0, 0))
                ligar(a, c, antes[0] + soma, antes[1] + n)


def agrupar(d: Dados, cfg: dict = CONFIG) -> list[list[str]]:
    """Grupos de 2 fotos ou mais, em ordem de data. O que não aparece é avulsa."""
    modelo, L = cfg["modelo"], cfg["limiares"]
    fotos = sorted(d.fotos)
    pai = {f: f for f in fotos}

    def raiz(f):
        while pai[f] != f:
            pai[f] = pai[pai[f]]
            f = pai[f]
        return f

    def unir(a, b):
        pai[raiz(a)] = raiz(b)

    for seq in d.sequencias.values():
        for a, b, x in d.seguidas(seq, L):
            if x is not None and _chance(modelo, x) >= L["mesma_tentativa"]:
                unir(a, b)
    _unir_proximas(d, modelo, L, raiz, pai)
    for f in fotos:
        if d.fotos[f]["hora"] is None:
            melhor = max((g for g in fotos if g != f), key=lambda g: d.sim_visual(f, g), default=None)
            if melhor and d.sim_visual(f, melhor) >= L["copia_semelhanca"]:
                unir(f, melhor)

    grupos = defaultdict(list)
    for f in fotos:
        grupos[raiz(f)].append(f)
    ordem = lambda f: (str(d.fotos[f]["hora"]), f)  # sem hora fica no fim
    return sorted((sorted(fs, key=ordem) for fs in grupos.values() if len(fs) >= 2), key=lambda fs: ordem(fs[0]))
