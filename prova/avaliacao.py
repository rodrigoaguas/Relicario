"""Mede o agrupamento contra um gabarito feito à mão, às cegas, na tela de prova/gabarito.py.

Tudo fica em avaliacao/, na pasta de dados do programa, separado das revisões. A pasta das fotos só é lida.
A saída tem só contagens. Parte dos dias fica reservada: serve para conferir uma mudança, nunca para escolhê-la.
Uso: python -m prova.avaliacao PASTA [--reservada]
"""
import hashlib
import json
import shutil
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from unittest import mock

from relicario.calculo.correcoes import contar
from relicario.caminhos import pasta_dados, pasta_leva
from relicario.leva import analise
from relicario.leva.leitura import miniaturas

PARTE_RESERVADA = 0.3


@dataclass(frozen=True)
class Item:
    id: str
    arquivo: str
    tipo: str
    hora: datetime | None
    aparelho: str | None


@dataclass
class Preparada:
    destino: Path
    itens: list[Item]        # fotos e depois vídeos, em ordem de data; sem data, no fim
    grupos: list[list[str]]  # os do programa: a tela do gabarito não os mostra
    fora: int                # arquivos que o programa não analisa
    medidas: dict[str, dict] = field(default_factory=dict)

    def miniatura(self, tipo: str, id_: str) -> Path:
        grande, mini = miniaturas(self.destino / "leva" / "miniaturas", id_)
        return mini if tipo == "mini" else grande


def pasta_avaliacao(pasta: Path) -> Path:
    return pasta_dados() / "avaliacao" / pasta_leva(pasta).name


def preparar(pasta: Path, avisar=lambda etapa, feitas, total: None) -> Preparada:
    """Analisa com o código atual. O que já foi medido é reaproveitado; os grupos são sempre refeitos."""
    destino = pasta_avaliacao(pasta)
    with mock.patch.object(analise, "pasta_leva", lambda *_: destino / "leva"):  # longe das revisões do programa
        r = analise.analisar(pasta, avisar)
    itens = [Item(i.id, i.arquivo, i.tipo, m["hora"], m["aparelho"])
             for i in r.inventario.itens if (m := r.medidas.get(i.id))]
    itens.sort(key=lambda i: (i.tipo, i.hora is None, i.hora or datetime.min, i.arquivo))
    return Preparada(destino, itens, r.grupos, len(r.motivos) + r.inventario.outros, r.medidas)


def _gravar(caminho: Path, dados):
    parcial = caminho.with_suffix(".parcial")
    parcial.write_text(json.dumps(dados), encoding="utf-8")
    parcial.replace(caminho)


class Gabarito:
    """Um número de grupo por item e os itens em dúvida. Cada mudança é salva na hora."""

    def __init__(self, destino: Path):
        self.caminho = destino / "gabarito.json"
        self.grupo: dict[str, int] = {}
        self.duvidas: set[str] = set()
        self._antes = []
        if self.caminho.exists():
            dados = json.loads(self.caminho.read_text(encoding="utf-8"))
            self.grupo, self.duvidas = dados["grupo"], set(dados["duvidas"])
            shutil.copyfile(self.caminho, destino / "gabarito_copia.json")

    def _mudar(self, grupo: dict, duvidas: set):
        self._antes = self._antes[-199:] + [(self.grupo, self.duvidas)]
        self._trocar(grupo, duvidas)

    def _trocar(self, grupo, duvidas):
        self.grupo, self.duvidas = grupo, duvidas
        _gravar(self.caminho, {"grupo": grupo, "duvidas": sorted(duvidas)})

    def membros(self, g: int) -> list[str]:
        return [f for f, x in self.grupo.items() if x == g]

    def por(self, ids: list[str], g: int | None = None):
        """No grupo g ou, sem ele, em um novo."""
        g = max(self.grupo.values(), default=0) + 1 if g is None else g
        self._mudar(self.grupo | dict.fromkeys(ids, g), self.duvidas)

    def duvidar(self, id_: str):
        self._mudar(self.grupo, self.duvidas ^ {id_})

    def desfazer(self) -> bool:
        if not self._antes:
            return False
        self._trocar(*self._antes.pop())
        return True


def reservados(p: Preparada) -> set[str]:
    """Itens dos dias reservados. O sorteio é feito uma vez, sem olhar o conteúdo, e fica gravado."""
    caminho = p.destino / "dias_reservados.json"
    if not caminho.exists():
        por_dia = Counter(str(i.hora.date()) for i in p.itens if i.hora)
        dias, soma, total = [], 0, sum(por_dia.values())
        for dia in sorted(por_dia, key=lambda d: hashlib.sha256(d.encode()).hexdigest()):
            if soma + por_dia[dia] <= (PARTE_RESERVADA + 0.05) * total and soma < PARTE_RESERVADA * total:
                dias.append(dia)
                soma += por_dia[dia]
        _gravar(caminho, dias)
    dias = set(json.loads(caminho.read_text(encoding="utf-8")))
    return {i.id for i in p.itens if i.hora and str(i.hora.date()) in dias}


def comparar(proposto: list[list[str]], grupo: dict[str, int], universo: set[str]) -> dict:
    """Só com os itens do universo. Grupo é de 2 ou mais; o resto é avulsa."""
    por_grupo = defaultdict(set)
    for f in universo:
        por_grupo[grupo[f]].add(f)
    certos = {frozenset(fs) for fs in por_grupo.values() if len(fs) >= 2}
    feitos = {g for g in (frozenset(universo & set(fs)) for fs in proposto) if len(g) >= 2}
    pares_c, pares_f = ({frozenset((a, b)) for g in gs for a in g for b in g if a < b} for gs in (certos, feitos))
    return {"itens": len(universo), "grupos_certos": len(certos), "grupos_feitos": len(feitos),
            "avulsas_certas": len(universo) - sum(map(len, certos)),
            "avulsas_feitas": len(universo) - sum(map(len, feitos)), "iguais": len(certos & feitos),
            "correcoes": contar(dict(enumerate(feitos)), dict(enumerate(certos)), universo),
            "juntou_certo": len(pares_c & pares_f), "juntou": len(pares_f), "devia_juntar": len(pares_c)}


def _parte(a: int, b: int) -> str:
    return f"{a} de {b} ({100 * a / b:.0f}%)" if b else "nenhum caso"


def relatorio(nome: str, c: dict) -> str:
    k, n = c["correcoes"], c["grupos_certos"]
    return "\n".join([
        f"== {nome}: {c['itens']} itens ==",
        f"Grupos: {n} no gabarito, {c['grupos_feitos']} no programa",
        f"Avulsas: {c['avulsas_certas']} no gabarito, {c['avulsas_feitas']} no programa",
        f"Grupos idênticos ao gabarito: {_parte(c['iguais'], n)}",
        f"Correções: {k['total']} (juntar {k['juntar']}, dividir {k['dividir']}, tirar {k['tirar']}, incluir {k['incluir']})"
        + (f"; {10 * k['total'] / n:.1f} a cada 10 grupos" if n else ""),
        f"Pares que o programa juntou e estavam certos: {_parte(c['juntou_certo'], c['juntou'])}",
        f"Pares do gabarito que o programa juntou: {_parte(c['juntou_certo'], c['devia_juntar'])}"])


def main():
    argumentos = [a for a in sys.argv[1:] if a != "--reservada"]
    if len(argumentos) != 1:
        sys.exit(__doc__)
    reservada = "--reservada" in sys.argv
    p = preparar(Path(argumentos[0]))
    g, guardados = Gabarito(p.destino), reservados(p)
    print(f"{len(p.itens)} itens analisados; {p.fora} arquivos fora")
    print("Parte RESERVADA: use só para conferir uma mudança já escolhida" if reservada else "Parte de ajuste")
    for tipo, nome in (("foto", "Fotos"), ("video", "Vídeos")):
        da_parte = [i.id for i in p.itens if i.tipo == tipo and (i.id in guardados) == reservada]
        feitos = {f for f in da_parte if f in g.grupo}
        print(f"\n{nome}: {len(feitos)} de {len(da_parte)} decididos; {len(feitos & g.duvidas)} em dúvida, fora da conta")
        if universo := feitos - g.duvidas:
            print(relatorio(nome, comparar(p.grupos, g.grupo, universo)))


if __name__ == "__main__":
    main()
