"""Regras da revisão (brief, seções 5 e 6). Não conhece a tela nem toca em arquivos.

O banco guarda o que é decidido; cada ação é uma transação e só vale aqui depois de gravada.
Num grupo, a conclusão vale para o grupo inteiro; nas avulsas, para cada item.
"""
from dataclasses import dataclass, replace
from datetime import datetime

from relicario.calculo import indicadores
from relicario.calculo.cena import mesma_cena
from relicario.leva.banco import Banco

DIAS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


class Recusa(Exception):
    """A ação não se aplica aqui. A mensagem é para a pessoa."""


@dataclass(frozen=True)
class Item:
    id: str
    arquivo: str
    tamanho: int
    hora: datetime | None
    a_vista: bool  # falso quando o arquivo sumiu ou ficou ilegível
    visto: bool
    grupo: int | None
    marca: str | None
    concluido: bool
    tipo: str = "foto"  # ou "video"

    @property
    def estado(self) -> tuple:
        return self.grupo, self.marca, self.concluido


@dataclass(frozen=True)
class Unidade:
    grupo: int | None       # nulo no trecho de avulsas
    itens: tuple[str, ...]
    titulo: str             # o dia
    cena: tuple[int, int] | None = None  # (2, 3): segundo de três grupos seguidos da mesma cena


@dataclass(frozen=True)
class Contagem:
    ficam: int
    saem: int
    sem_marca: int
    nao_vistos: int
    nada_fica: bool  # do que esta conclusão decide: o que já estava concluído no trecho não conta

    @property
    def pede_confirmacao(self) -> bool:
        return self.nada_fica or self.nao_vistos > 0


@dataclass(frozen=True)
class Descarte:
    id: str
    ficam: tuple[str, ...]  # as do mesmo grupo que ficam: sem elas, o descarte perde o motivo


def ordem(i: Item) -> tuple:
    return i.hora is None, i.hora or datetime.min, i.id


def titulo_do_dia(hora: datetime | None) -> str:
    return f"{DIAS[hora.weekday()]} {hora:%d/%m/%Y}" if hora else "Data incerta"


def linha_do_tempo(itens: list[Item]) -> list[Unidade]:
    """Cada unidade entra pela hora do primeiro item. Um trecho termina no próximo grupo ou na virada
    do dia. Avulsas sem hora confiável ficam num trecho próprio, no fim."""
    grupos: dict[int, list[Item]] = {}
    for i in itens:
        if i.grupo is not None:
            grupos.setdefault(i.grupo, []).append(i)
    grupos = {g: sorted(fs, key=ordem) for g, fs in grupos.items() if len(fs) >= 2}
    avulsas = [i for i in itens if i.grupo not in grupos]
    # No empate de hora, o grupo vem antes.
    eventos = [(ordem(fs[0])[:2], 0, fs[0].id, g) for g, fs in grupos.items()]
    eventos += [(ordem(i)[:2], 1, i.id, i) for i in avulsas if i.hora]
    unidades: list[Unidade] = []
    trecho: list[Item] = []

    def fechar():
        if trecho:
            unidades.append(Unidade(None, tuple(i.id for i in trecho), titulo_do_dia(trecho[0].hora)))
            trecho.clear()
    for _, tipo, _, x in sorted(eventos, key=lambda e: e[:3]):
        if tipo == 0:
            fechar()
            unidades.append(Unidade(x, tuple(i.id for i in grupos[x]), titulo_do_dia(grupos[x][0].hora)))
        else:
            if trecho and trecho[-1].hora.date() != x.hora.date():
                fechar()
            trecho.append(x)
    fechar()
    trecho += sorted((i for i in avulsas if not i.hora), key=ordem)
    fechar()
    return unidades


class Revisao:
    def __init__(self, banco: Banco, medidas: dict[str, dict]):
        """medidas: as da análise, para os indicadores e para reconhecer grupos da mesma cena."""
        self.banco, self.medidas = banco, medidas
        self.itens = {f: Item(f, arquivo, tamanho, datetime.fromisoformat(hora) if hora else None, bool(a_vista),
                              bool(visto), grupo, marca, bool(concluido), tipo)
                      for f, arquivo, tamanho, hora, a_vista, visto, grupo, marca, concluido, tipo in banco.itens()}
        self._cenas: dict[tuple, bool] = {}
        self._montar()

    # ---- consultas ----

    def _montar(self):
        unidades = linha_do_tempo([i for i in self.itens.values() if i.a_vista])
        grupos = [k for k, u in enumerate(unidades) if u.grupo is not None and self._tipo(u) == "foto"]
        inicio = 0
        for fim in range(1, len(grupos) + 1):
            if fim < len(grupos) and self._mesma_cena(unidades[grupos[fim - 1]], unidades[grupos[fim]]):
                continue
            for n, k in enumerate(grupos[inicio:fim], 1):
                if fim - inicio > 1:
                    unidades[k] = replace(unidades[k], cena=(n, fim - inicio))
            inicio = fim
        self.unidades = unidades

    def _tipo(self, u: Unidade) -> str:
        """De um grupo: fotos e vídeos nunca se misturam nele."""
        return self.itens[u.itens[0]].tipo

    def _mesma_cena(self, a: Unidade, b: Unidade) -> bool:
        chave = (a.itens, b.itens)
        if chave not in self._cenas:
            self._cenas[chave] = mesma_cena(*([self.medidas[f] for f in u.itens] for u in (a, b)))
        return self._cenas[chave]

    def localizar(self, id_: str) -> tuple[int, int] | None:
        """(unidade, posição do item nela)."""
        return next(((k, u.itens.index(id_)) for k, u in enumerate(self.unidades) if id_ in u.itens), None)

    def concluida(self, u: Unidade) -> bool:
        return all(self.itens[f].concluido for f in u.itens)

    def contar(self, u: Unidade) -> Contagem:
        itens = [self.itens[f] for f in u.itens]
        ficam = sum(i.marca == "fica" for i in itens)
        decididos = itens if u.grupo is not None else [i for i in itens if not i.concluido] or itens
        return Contagem(ficam, len(itens) - ficam, sum(i.marca is None for i in itens), sum(not i.visto for i in itens),
                        not any(i.marca == "fica" for i in decididos))

    def progresso(self) -> tuple[int, int, int]:
        """(unidades concluídas, total, bytes a liberar). Só conta o que sai de unidade ou avulsa concluída."""
        return (sum(map(self.concluida, self.unidades)), len(self.unidades),
                sum(self.itens[d.id].tamanho for d in self.descartes()))

    def descartes(self) -> list[Descarte]:
        """O que sai de grupo ou avulsa concluída. O que está pendente nunca entra."""
        saem = []
        for u in self.unidades:
            em_grupo = u.grupo is not None
            ficam = tuple(f for f in u.itens if em_grupo and self.itens[f].marca == "fica")
            saem += [Descarte(f, ficam) for f in u.itens if self.itens[f].marca == "sai"
                     and (self.concluida(u) if em_grupo else self.itens[f].concluido)]
        return saem

    def ficam(self) -> int:
        return sum(i.a_vista and i.concluido and i.marca == "fica" for i in self.itens.values())

    def indicadores(self, u: Unidade) -> dict[str, dict]:
        medidas = {f: self.medidas[f]["indicadores"] for f in u.itens if self.itens[f].tipo == "foto"}
        if u.grupo is not None:
            return indicadores.niveis(list(u.itens), medidas)
        return {f: {"nitidez": None, "luz": indicadores.luz(m), "resolucao": ""} for f, m in medidas.items()}

    def inicio(self) -> tuple[int, int]:
        """Onde a pessoa parou ou, na primeira vez, o primeiro pendente."""
        return self.localizar(self.banco.posicao()) or self.proxima_pendente(-1) or (0, 0)

    def proxima_pendente(self, depois_de: int) -> tuple[int, int] | None:
        n = len(self.unidades)
        for passo in range(1, n + 1):
            k = (depois_de + passo) % n
            u = self.unidades[k]
            if not self.concluida(u):
                pendente = next(p for p, f in enumerate(u.itens) if not self.itens[f].concluido)
                return k, 0 if u.grupo is not None else pendente
        return None

    # ---- ações ----

    def ver(self, ids: list[str], posicao: str):
        self.banco.gravar_vistos(ids, posicao)
        for f in ids:
            self.itens[f] = replace(self.itens[f], visto=True)

    def marcar(self, id_: str, marca: str | None):
        novos = {id_: replace(self.itens[id_], marca=marca)}
        u = self._unidade(id_)
        # Sem marca, nada fica concluído. E, se sai a única que ficava, o grupo pede nova conclusão.
        ninguem_fica = u.grupo is not None and not any(
            (marca if f == id_ else self.itens[f].marca) == "fica" for f in u.itens)
        muda = marca != self.itens[id_].marca
        if self.itens[id_].concluido and muda and (marca is None or ninguem_fica):
            novos = {f: replace(novos.get(f, self.itens[f]), concluido=False)
                     for f in ([id_] if u.grupo is None else self._membros(u.grupo))}
        self._gravar({"fica": "marcar fica", "sai": "marcar sai", None: "tirar a marca"}[marca], id_, novos)

    def fica_so_este(self, id_: str):
        u = self._so_em_grupo(id_, "F")
        self._gravar("fica só este", id_, {
            f: replace(self.itens[f], marca="fica" if f == id_ else "sai") for f in u.itens})

    def ficam_todos(self, id_: str):
        self._gravar("ficam todos", id_, {f: replace(self.itens[f], marca="fica") for f in self._unidade(id_).itens})

    def concluir(self, id_: str, confirmado: bool = False) -> Contagem:
        """Conclui a unidade do item. O que está sem marca sai (ADR 0003)."""
        u = self._unidade(id_)
        c = self.contar(u)
        if not self.concluida(u):
            if c.pede_confirmacao and not confirmado:
                raise Recusa("falta confirmar")
            self._gravar("concluir", id_, {
                f: replace(self.itens[f], marca=self.itens[f].marca or "sai", concluido=True) for f in u.itens})
        return c

    def dividir(self, id_: str):
        u = self._so_em_grupo(id_, "S")
        if u.itens[0] == id_:
            raise Recusa("Este já é o primeiro item do grupo")
        novo, corte = self.banco.proximo_grupo(), ordem(self.itens[id_])
        self._mudar_grupos("dividir o grupo", id_, {
            f: novo for f in self._membros(u.grupo) if ordem(self.itens[f]) >= corte})

    def juntar(self, id_: str):
        u = self._so_em_grupo(id_, "J")
        seguinte = next((v for v in self.unidades[self.unidades.index(u) + 1:] if v.grupo is not None
                         and self._tipo(v) == self._tipo(u)), None)
        if seguinte is None:
            raise Recusa("Não há grupo seguinte do mesmo tipo")
        self._mudar_grupos("juntar os grupos", id_, dict.fromkeys(self._membros(seguinte.grupo), u.grupo))

    def tirar(self, id_: str):
        self._so_em_grupo(id_, "R")
        self._mudar_grupos("tirar do grupo", id_, {id_: None})

    def incluir_proxima(self, id_: str) -> str:
        """Inclui no grupo a avulsa do mesmo tipo, de horário mais próximo ao do item. Devolve a incluída."""
        u, hora = self._so_em_grupo(id_, "I"), self.itens[id_].hora
        if hora is None:
            raise Recusa("Este item não tem hora confiável")
        avulsas = [self.itens[f] for v in self.unidades if v.grupo is None for f in v.itens
                   if self.itens[f].hora and self.itens[f].tipo == self._tipo(u)]
        if not avulsas:
            raise Recusa("Não há avulsa do mesmo tipo com hora confiável")
        perto = min(avulsas, key=lambda i: (abs(i.hora - hora), ordem(i)))
        self._mudar_grupos("incluir a avulsa", id_, {perto.id: u.grupo})
        return perto.id

    def desfazer(self) -> tuple[str, str]:
        """Devolve (o que foi desfeito, item em que a ação tinha sido feita)."""
        feito = self.banco.desfazer()
        if feito is None:
            raise Recusa("Nada a desfazer")
        rotulo, id_, antes = feito
        for f, (grupo, marca, concluido) in antes.items():
            self.itens[f] = replace(self.itens[f], grupo=grupo, marca=marca, concluido=concluido)
        self._montar()
        return rotulo, id_

    # ---- por dentro ----

    def _unidade(self, id_: str) -> Unidade:
        return self.unidades[self.localizar(id_)[0]]

    def _so_em_grupo(self, id_: str, tecla: str) -> Unidade:
        u = self._unidade(id_)
        if u.grupo is None:
            raise Recusa(f"{tecla} vale só em grupos")
        return u

    def _membros(self, grupo: int) -> list[str]:
        """Inclui os que estão fora de vista: se voltarem, voltam ao grupo certo."""
        return [f for f, i in self.itens.items() if i.grupo == grupo]

    def _gravar(self, rotulo: str, id_: str, novos: dict[str, Item]):
        mudam = {f: i for f, i in novos.items() if i.estado != self.itens[f].estado}
        if not mudam:
            return
        self.banco.gravar_acao(rotulo, id_, {f: self.itens[f].estado for f in mudam},
                               {f: i.estado for f, i in mudam.items()})
        self.itens.update(mudam)

    def _mudar_grupos(self, rotulo: str, id_: str, destino: dict[str, int | None]):
        """O grupo que muda volta a pendente, com as marcas. Quem passa de avulsa a grupo, ou o
        contrário, recomeça pendente e sem marca."""
        def por_grupo(itens):
            grupos: dict[int, set[str]] = {}
            for i in itens.values():
                if i.a_vista and i.grupo is not None:
                    grupos.setdefault(i.grupo, set()).add(i.id)
            return {g: fs for g, fs in grupos.items() if len(fs) >= 2}

        novos = self.itens | {f: replace(self.itens[f], grupo=g) for f, g in destino.items()}
        antes, depois = por_grupo(self.itens), por_grupo(novos)
        mudaram = {g for g in antes.keys() | depois.keys() if antes.get(g) != depois.get(g)}
        em_grupo = [{f for fs in gs.values() for f in fs} for gs in (antes, depois)]
        for f, i in novos.items():
            if i.grupo in mudaram:
                novos[f] = replace(i, concluido=False)
            if i.a_vista and (f in em_grupo[0]) != (f in em_grupo[1]):
                novos[f] = replace(i, marca=None, concluido=False)
        self._gravar(rotulo, id_, novos)
        self._montar()
