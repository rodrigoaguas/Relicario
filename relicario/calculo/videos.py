"""Vídeos candidatos à mesma cena (brief, seção 4). Só compara vídeos com vídeos; a pessoa decide.

Formam grupo os gravados ao mesmo tempo e os gravados em sequência com quadros parecidos. O lugar só
separa: dois vídeos distantes nunca ficam no mesmo grupo.
"""
from datetime import timedelta

from relicario.calculo.tentativas import CONFIG, distancia_m

L = CONFIG["limiares"]  # os mesmos limites das fotos, ainda não conferidos com vídeos reais
FOLGA = timedelta(seconds=2)  # a hora vem em segundos inteiros: vídeos emendados não contam como simultâneos


def semelhanca(a: dict, b: dict) -> float:
    """Do par de quadros mais parecido."""
    return float(((a["cls"] @ b["cls"].T + a["patch"] @ b["patch"].T) / 2).max())


def _longe(a: dict, b: dict) -> bool:
    return bool(a["gps"] and b["gps"] and distancia_m(a["gps"], b["gps"]) > L["gps_longe_m"])


def agrupar(videos: dict[str, dict]) -> list[list[str]]:
    """videos: {id: medidas}, com hora (início), duracao em segundos, gps, cls e patch (um vetor normalizado
    por quadro). Grupos de 2 ou mais, em ordem de data. Sem hora, o vídeo é avulso."""
    ordem = sorted((f for f, m in videos.items() if m["hora"]), key=lambda f: (videos[f]["hora"], f))
    inicio = {f: videos[f]["hora"] for f in ordem}
    fim = {f: inicio[f] + timedelta(seconds=videos[f]["duracao"]) for f in ordem}
    grupo = {f: [f] for f in ordem}

    def unir(a, b):
        A, B = grupo[a], grupo[b]
        if A is B or any(_longe(videos[x], videos[y]) for x in A for y in B):
            return
        A += B
        for f in B:
            grupo[f] = A

    for k, a in enumerate(ordem):
        for b in ordem[k + 1:]:
            if inicio[b] >= fim[a] - FOLGA:
                break
            unir(a, b)
    # Não só com o anterior: outro celular pode ter gravado no meio.
    for k, b in enumerate(ordem):
        for a in reversed(ordem[:k]):
            if inicio[b] - fim[a] <= timedelta(minutes=L["retorno_min"]) and grupo[a] is not grupo[b] \
                    and semelhanca(videos[a], videos[b]) >= L["cruzado_semelhanca"]:
                unir(a, b)
    unicos = {id(g): g for g in grupo.values() if len(g) >= 2}
    return sorted((sorted(g, key=ordem.index) for g in unicos.values()), key=lambda g: ordem.index(g[0]))
