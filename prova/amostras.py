"""Mede os rostos e a nitidez contra as respostas dadas em prova/gabarito_amostras.py. A saída tem só contagens.

As amostras vêm do gabarito dos grupos: uma foto por cena para os rostos e um par por grupo para a nitidez.
Uso: python -m prova.amostras PASTA [--reservada]
"""
import hashlib
import json
import shutil
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from prova.avaliacao import Gabarito, Preparada, _gravar, _parte, preparar, reservados
from relicario.calculo.composicao import LADO_MIN_PESSOA, PRINCIPAL_AREA_REL
from relicario.calculo.confirmacao import PRESENCA_MIN
from relicario.calculo.imagem import reduzir
from relicario.calculo.indicadores import niveis
from relicario.calculo.rostos import SCORE_MIN_ROSTO, Rostos, recorte_do_rosto
from relicario.caminhos import modelo_landmarker, modelo_yunet
from relicario.leva.leitura import LADO

FOTOS, PARES = 160, 150
NOTA_MIN = 0.3        # abaixo do limite do programa, para medir também o que ele perde
LADO_REDUZIDO = 640   # segunda leitura: rostos muito grandes podem escapar da primeira
MESMO, MESMO_ROSTO = 0.4, 0.7  # sobreposição entre as duas leituras e, nas respostas, pela menor caixa


def _sorteio(x: str) -> str:
    return hashlib.sha256(x.encode()).hexdigest()


def cenas(p: Preparada, g: Gabarito) -> list[list[str]]:
    """Grupos e avulsas do gabarito, só de fotos, em ordem sorteada e sempre igual."""
    grupos = defaultdict(list)
    for i in p.itens:
        if i.tipo == "foto" and i.id in g.grupo and i.id not in g.duvidas:
            grupos[g.grupo[i.id]].append(i.id)
    return sorted(grupos.values(), key=lambda ids: _sorteio(min(ids)))


class Respostas:
    """Uma por foto ou par, salva na hora."""

    def __init__(self, destino: Path, nome: str):
        self.caminho = destino / f"respostas_{nome}.json"
        self.dadas = {}
        if self.caminho.exists():
            self.dadas = json.loads(self.caminho.read_text(encoding="utf-8"))
            shutil.copyfile(self.caminho, destino / f"respostas_{nome}_copia.json")

    def dar(self, chave: str, resposta):
        self.dadas[chave] = resposta
        _gravar(self.caminho, self.dadas)


def _guardada(p: Preparada, nome: str, sortear) -> list:
    """A amostra é sorteada uma vez."""
    caminho = p.destino / f"amostra_{nome}.json"
    if not caminho.exists():
        _gravar(caminho, sortear())
    return json.loads(caminho.read_text(encoding="utf-8"))


# ---- rostos ----

def _sobrepostas(a, b, pela_menor=False) -> float:
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    comum = max(0, w) * max(0, h)
    return comum / (min(a[2] * a[3], b[2] * b[3]) if pela_menor else a[2] * a[3] + b[2] * b[3] - comum)


def candidatos(rostos: Rostos, rgb: np.ndarray) -> list[dict]:
    """rgb já com LADO no lado maior. Caixas em proporção da foto, com as notas de cada etapa."""
    H, W = rgb.shape[:2]
    rostos.detector.setScoreThreshold(NOTA_MIN)
    achados = []
    for campo, im in (("nota", rgb), ("nota_reduzida", reduzir(rgb, LADO_REDUZIDO))):
        rostos.detector.setInputSize((im.shape[1], im.shape[0]))
        _, linhas = rostos.detector.detect(im[:, :, ::-1].copy())
        e = W / im.shape[1]
        for f in linhas if linhas is not None else []:
            caixa = [float(v) * e for v in f[:4]]
            igual = next((c for c in achados if campo not in c and _sobrepostas(c["caixa"], caixa) >= MESMO), None)
            if igual:
                igual[campo] = float(f[14])
            else:
                achados.append({"caixa": caixa, campo: float(f[14])})
    return [{"nota": 0.0, "nota_reduzida": 0.0} | c | {"presenca": rostos.confirmador.presenca(recorte_do_rosto(rgb, c["caixa"])),
             "lado": min(c["caixa"][2:]), "caixa": [v / t for v, t in zip(c["caixa"], (W, H, W, H))]} for c in achados]


def amostra_de_rostos(p: Preparada, g: Gabarito, pasta: Path, avisar=lambda *a: None) -> list[dict]:
    def sortear():
        escolhidas = [min(ids, key=_sorteio) for ids in cenas(p, g)][:FOTOS]
        arquivo, por_processo = {i.id: i.arquivo for i in p.itens}, threading.local()
        yunet, landmarker = modelo_yunet().read_bytes(), modelo_landmarker().read_bytes()

        def medir(id_):
            if not hasattr(por_processo, "rostos"):
                por_processo.rostos = Rostos(yunet, landmarker)
            with Image.open(BytesIO((pasta / arquivo[id_]).read_bytes())) as im:
                rgb = reduzir(np.asarray(ImageOps.exif_transpose(im).convert("RGB")), LADO)
            return {"id": id_, "rostos": candidatos(por_processo.rostos, rgb)}
        lidas = []
        with ThreadPoolExecutor(4) as fila:
            for r in fila.map(medir, escolhidas):
                lidas.append(r)
                avisar("Procurando rostos na amostra", len(lidas), len(escolhidas))
        return lidas
    return _guardada(p, "rostos", sortear)


def aceito(c: dict) -> bool:
    """Como o programa decide hoje."""
    return c["nota"] >= SCORE_MIN_ROSTO and c["presenca"] >= PRESENCA_MIN


def medir_rostos(amostra: list[dict], respostas: dict, aceitar=aceito) -> Counter:
    """tipos: "rosto" (de quem está na foto), "fundo" (desconhecido) ou "nao" (não é rosto)."""
    k = Counter()
    for foto in amostra:
        if not (r := respostas.get(foto["id"])):
            continue
        k["fotos"] += 1
        feitos = [aceitar(c) for c in foto["rostos"]]
        areas = [c["caixa"][2] * c["caixa"][3] for c in foto["rostos"]]
        maior = max([a for a, f in zip(areas, feitos) if f], default=0)
        unicos = []  # (tipo, caixa, aceito, principal), com as caixas do mesmo rosto juntas
        for c, tipo, feito, area in zip(foto["rostos"], r["tipos"], feitos, areas):
            principal = feito and area >= PRINCIPAL_AREA_REL * maior and c["lado"] >= LADO_MIN_PESSOA
            igual = next((u for u in unicos if tipo != "nao" and u[0] == tipo
                          and _sobrepostas(u[1], c["caixa"], pela_menor=True) >= MESMO_ROSTO), None)
            if igual:
                igual[2], igual[3] = igual[2] or feito, igual[3] or principal
            else:
                unicos.append([tipo, c["caixa"], feito, principal])
        for tipo, _, feito, principal in unicos:
            k[tipo] += 1
            k[tipo, "aceito"] += feito
            k[tipo, "principal"] += principal
        k["rosto"] += len(r["perdidos"])
        k["sem_caixa"] += len(r["perdidos"])
        k["fotos_certas"] += not r["perdidos"] and all(f == (t != "nao") for t, _, f, _ in unicos if t != "fundo")
    return k


# ---- nitidez ----

def amostra_de_pares(p: Preparada, g: Gabarito) -> list[list[str]]:
    """Metade dos pares é sorteada; na outra, vão a mais e a menos nítida pelo programa, para haver diferenças."""
    def sortear():
        pares = []
        for ids in [ids for ids in cenas(p, g) if len(ids) > 1][:PARES]:
            ids = sorted(ids, key=_sorteio)
            if len(pares) % 2:
                n = nitidezes(p, ids)
                a, b = min(ids, key=n.get), max(ids, key=n.get)
                ids = sorted((a, b), key=_sorteio) if a != b else ids  # o lado não diz nada
            pares.append(ids[:2])
        return pares
    return _guardada(p, "nitidez", sortear)


def _indicadores(p: Preparada, ids: list[str]) -> dict:
    return {f: p.medidas[f]["indicadores"] for f in ids}


def nitidezes(p: Preparada, ids: list[str]) -> dict[str, float]:
    """Nitidez em relação à maior do grupo, de 0 a 1, com a mesma régua do programa."""
    return {f: n["razao"] for f, n in niveis(ids, _indicadores(p, ids)).items()}


def medir_pares(p: Preparada, g: Gabarito, pares: list[list[str]], respostas: dict) -> Counter:
    """Resposta: de -2 (a primeira é muito mais nítida) a 2 (a segunda é); nula quando não dá para dizer."""
    k = Counter()
    for a, b in pares:
        r = respostas.get(f"{a}|{b}", "falta")
        if r == "falta" or r is None:
            k["sem_resposta" if r == "falta" else "nao_da"] += 1
            continue
        grupo = [f for f in g.membros(g.grupo[a]) if f not in g.duvidas]
        n = niveis(grupo, _indicadores(p, grupo))
        dif, sinal = n[b]["nitidez"] - n[a]["nitidez"], (r > 0) - (r < 0)
        k[abs(r), "igual" if not dif else "certo" if dif * sinal > 0 else "contrario" if sinal else "diferente"] += 1
        if r:
            k[abs(r), "ordem"] += (n[b]["razao"] - n[a]["razao"]) * r > 0
    return k


def relatorio_pares(k: Counter) -> str:
    total = {r: k[r, "igual"] + k[r, "certo"] + k[r, "contrario"] + k[r, "diferente"] for r in (0, 1, 2)}
    linhas = [f"{sum(total.values())} pares respondidos; {k['nao_da']} sem como dizer; {k['sem_resposta']} sem resposta",
              f"Iguais para você: o programa mostrou o mesmo nível em {_parte(k[0, 'igual'], total[0])}"]
    for r, nome in ((1, "Pouca diferença"), (2, "Muita diferença")):
        linhas.append(f"{nome}: nível maior na certa em {_parte(k[r, 'certo'], total[r])}, o mesmo nível em {k[r, 'igual']}, "
                      f"na errada em {k[r, 'contrario']}. Ordem certa, sem os níveis: {_parte(k[r, 'ordem'], total[r])}")
    return "\n".join(linhas)


def relatorio_rostos(k: Counter) -> str:
    return "\n".join([
        f"{k['fotos']} fotos respondidas; em {_parte(k['fotos_certas'], k['fotos'])} todos os rostos importantes estão certos",
        f"Rostos de quem está na foto, achados: {_parte(k['rosto', 'aceito'], k['rosto'])}; "
        f"tratados como principais: {_parte(k['rosto', 'principal'], k['rosto'])}",
        f"Perdidos: {k['rosto'] - k['sem_caixa'] - k['rosto', 'aceito']} recusados pelos limites, {k['sem_caixa']} nem candidatos",
        f"Falsos aceitos como rosto: {k['nao', 'aceito']} de {k['nao']} candidatos falsos ({k['nao', 'principal']} como principais)",
        f"Desconhecidos ao fundo tratados como principais: {_parte(k['fundo', 'principal'], k['fundo'])}"])


def main():
    argumentos = [a for a in sys.argv[1:] if a != "--reservada"]
    if len(argumentos) != 1:
        sys.exit(__doc__)
    reservada, pasta = "--reservada" in sys.argv, Path(argumentos[0])
    p = preparar(pasta)
    g, guardados = Gabarito(p.destino), reservados(p)
    print("Parte RESERVADA: use só para conferir uma mudança já escolhida" if reservada else "Parte de ajuste")
    fotos = [f for f in amostra_de_rostos(p, g, pasta) if (f["id"] in guardados) == reservada]
    print("\n== Rostos ==\n" + relatorio_rostos(medir_rostos(fotos, Respostas(p.destino, "rostos").dadas)))
    pares = [x for x in amostra_de_pares(p, g) if (x[0] in guardados) == reservada]
    print("\n== Nitidez ==\n" + relatorio_pares(medir_pares(p, g, pares, Respostas(p.destino, "nitidez").dadas)))


if __name__ == "__main__":
    main()
