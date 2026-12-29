"""Conta as correções (dividir, juntar, tirar, incluir) para levar um agrupamento ao gabarito.

Agrupamento = dict {grupo: [fotos]}; foto fora de qualquer grupo = avulsa.
Contagem gulosa, como o usuário faria na página:
1. Em cada grupo proposto, fotos que no gabarito são avulsas: "tirar" (1 cada).
2. O que sobra no grupo, se mistura k grupos do gabarito: k-1 "dividir".
   Pedaço de 1 foto que precisa ir para outro grupo conta como "tirar".
3. Para cada grupo do gabarito, com m pedaços (de 2+ fotos) e s fotos soltas:
   m-1 "juntar" e s "incluir". Sem nenhum pedaço: 1 "juntar" para formar o
   grupo com 2 soltas e s-2 "incluir".
"""
from collections import Counter, defaultdict


def contar(proposto: dict, gabarito: dict, universo=None) -> Counter:
    universo = set(universo) if universo is not None else (
        {f for fs in proposto.values() for f in fs} | {f for fs in gabarito.values() for f in fs})
    rot_g = {f: g for g, fs in gabarito.items() for f in fs if f in universo}
    c = Counter()
    pedacos = defaultdict(int)   # grupo do gabarito -> pedaços de 2+ fotos
    soltas = defaultdict(int)    # grupo do gabarito -> fotos soltas que precisam entrar
    em_proposto = set()
    for fs in proposto.values():
        fs = [f for f in fs if f in universo]
        em_proposto.update(fs)
        if len(fs) < 2:
            for f in fs:
                if f in rot_g:
                    soltas[rot_g[f]] += 1
            continue
        por_g = defaultdict(list)
        for f in fs:
            if f in rot_g:
                por_g[rot_g[f]].append(f)
            else:
                c["tirar"] += 1
        partes = sorted(por_g.items(), key=lambda kv: -len(kv[1]))
        for k, (g, membros) in enumerate(partes):
            if k == 0:  # o maior pedaço fica no grupo, sem custo
                if len(membros) >= 2:
                    pedacos[g] += 1
                else:
                    soltas[g] += 1  # sobrou sozinha: o grupo se desfaz
            elif len(membros) >= 2:
                c["dividir"] += 1
                pedacos[g] += 1
            else:
                c["tirar"] += 1  # foto única de outro grupo sai deste
                soltas[g] += 1
    for f in universo - em_proposto:  # avulsas no proposto
        if f in rot_g:
            soltas[rot_g[f]] += 1
    for g in {rot_g[f] for f in rot_g}:
        m, s = pedacos[g], soltas[g]
        if m >= 1:
            c["juntar"] += m - 1
            c["incluir"] += s
        elif s >= 2:
            c["juntar"] += 1
            c["incluir"] += s - 2
    c["total"] = c["dividir"] + c["juntar"] + c["tirar"] + c["incluir"]
    return c
