"""Analisa uma leva: inventário, medidas em paralelo, pares e grupos. Só lê a pasta das fotos."""
import multiprocessing
import os
import shutil
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from relicario.calculo import composicao, tentativas, videos
from relicario.caminhos import modelo_landmarker, modelo_visual, modelo_yunet, pasta_dados, pasta_leva
from relicario.leva import leitura, nuvem
from relicario.leva.banco import Banco
from relicario.leva.cache import Cache
from relicario.leva.inventario import Inventario, Item, listar

ANALISANDO = "Analisando fotos e vídeos"
PROCESSOS = min(6, max(1, (os.cpu_count() or 1) // 2))  # um por núcleo físico


class PrecisaBaixar(Exception):
    """Há itens a analisar que estão só na nuvem. Só são baixados se a pessoa concordar."""

    def __init__(self, itens: list[Item], pasta: Path):
        super().__init__("há arquivos só na nuvem")
        self.ids, self.bytes = {i.id for i in itens}, sum(i.tamanho for i in itens)
        self.livre = shutil.disk_usage(pasta).free
        self.cabe = self.bytes + nuvem.FOLGA_NO_DISCO <= self.livre


@dataclass
class Resultado:
    pasta_leva: Path
    inventario: Inventario
    analisadas: int             # calculadas agora
    reaproveitadas: int
    motivos: dict[str, str]     # arquivo: por que não foi analisado
    grupos: list[list[str]]     # os da análise, sem as correções da revisão
    avulsas: int
    medidas: dict[str, dict]    # dos itens analisados


def _medir(medir: Callable, pasta: Path, item: Item, extra):
    caminho = pasta / item.arquivo
    resultado = medir(caminho, item.id, extra)
    st = caminho.stat()
    if (st.st_size, st.st_mtime_ns) != (item.tamanho, item.mtime_ns):
        raise RuntimeError("o arquivo mudou durante a análise")
    return resultado


def _descrever(e: Exception) -> str:
    return f"não foi possível analisar ({type(e).__name__}: {e})"[:300]


def _abrir_processos(quantos: int) -> ProcessPoolExecutor:
    threads = max(1, (os.cpu_count() or 1) // 2 // quantos)
    return ProcessPoolExecutor(quantos, mp_context=multiprocessing.get_context("spawn"),
                               initializer=leitura.preparar_processo, initargs=(threads,))


def _medir_todas(pendentes: list[Item], medir_um: Callable, guardar: Callable, falhar: Callable):
    """Em paralelo. Se uma foto derrubar um processo, as que faltam seguem uma a uma."""
    faltam = {i.id: i for i in pendentes}
    if not faltam:
        return
    with _abrir_processos(min(PROCESSOS, len(faltam))) as processos:
        futuros = {processos.submit(*medir_um(i)): i for i in pendentes}
        try:
            for futuro in as_completed(futuros):
                item = futuros.pop(futuro)
                try:
                    resultado = futuro.result()
                except BrokenProcessPool:
                    continue
                except Exception as e:  # erro em uma foto não interrompe o lote
                    falhar(item, _descrever(e))
                else:
                    guardar(item, resultado)
                del faltam[item.id]
        except BaseException:  # interrompida: não espera a fila inteira
            processos.shutdown(wait=True, cancel_futures=True)
            raise
    while faltam:
        with _abrir_processos(1) as processo:
            try:
                processo.submit(int).result()
            except BrokenProcessPool:
                raise RuntimeError("o processo de análise não abre neste computador") from None
            for item in list(faltam.values()):
                del faltam[item.id]
                try:
                    guardar(item, processo.submit(*medir_um(item)).result())
                except BrokenProcessPool:
                    falhar(item, "a leitura deste item derrubou o processo de análise")
                    break  # segue com um processo novo
                except Exception as e:
                    falhar(item, _descrever(e))


def _comparar_pares(cache: Cache, medidas: dict, reler: Callable[[set[str]], None]) -> list[dict]:
    """reler(ids) devolve ao cache os pontos que faltam e tira de medidas as fotos ilegíveis."""
    prontos = cache.pares()
    while True:
        pares = composicao.pares_proximos({f: m["hora"] for f, m in medidas.items()},
                                          {f: m["aparelho"] for f, m in medidas.items()})
        novos = [p for p in pares if (p["a"], p["b"]) not in prontos]
        faltam = {f for p in novos for f in (p["a"], p["b"])} - cache.com_pontos()
        if not faltam:
            break
        reler(faltam)  # sem alguma foto, as vizinhas mudam: os pares são refeitos

    pontos = lru_cache(maxsize=64)(cache.pontos)
    gravar = []
    for p in novos:
        chave = (p["a"], p["b"])
        prontos[chave] = composicao.comparar(pontos(p["a"]), pontos(p["b"]))
        gravar.append((*chave, prontos[chave]))
        if len(gravar) >= 200:
            cache.gravar_pares(gravar)
            gravar = []
    cache.gravar_pares(gravar)
    for p in pares:
        p.update(prontos[p["a"], p["b"]])
    return pares


def conferir_pasta(pasta: Path, soltas: bool = False) -> tuple[Path, Path]:
    """Devolve (pasta das fotos, pasta de dados da leva). Falha quando a pasta não serve."""
    pasta = pasta.resolve(strict=True)
    if not pasta.is_dir():
        raise NotADirectoryError(f"Não é uma pasta: {pasta}")
    if faltam := [m.name for m in (modelo_visual(), modelo_yunet(), modelo_landmarker()) if not m.exists()]:
        raise RuntimeError(f"faltam modelos: {', '.join(faltam)}. Rode o instalar.py")
    dados = pasta_dados().resolve()
    if dados.is_relative_to(pasta) or pasta.is_relative_to(dados / "levas"):
        raise RuntimeError("esta pasta contém os dados do próprio Relicário. Escolha só a pasta das fotos")
    return pasta, pasta_leva(pasta, soltas)


def analisar(pasta: Path, avisar: Callable[[str, int, int], None] = lambda etapa, feitas, total: None,
             medir: Callable = leitura.medir_foto, baixar: set[str] = frozenset(), soltas: bool = False) -> Resultado:
    """soltas: só o que está fora das subpastas, como uma leva à parte.
    baixar: ids que a pessoa aceitou baixar. Falha com PrecisaBaixar quando é preciso ler outro que está só na nuvem."""
    pasta, destino = conferir_pasta(pasta, soltas)
    pasta_miniaturas = destino / "miniaturas"
    for sub in ("grande", "mini"):
        (pasta_miniaturas / sub).mkdir(parents=True, exist_ok=True)

    banco, cache, terminou = Banco(destino / "relicario.db", pasta), Cache(destino / "analise"), False

    def trazer(distantes: list[Item]) -> set[str]:
        """Devolve os que não vieram."""
        aviso = PrecisaBaixar(distantes, pasta)
        if not aviso.cabe or not aviso.ids <= baixar:
            raise aviso
        return nuvem.baixar({i.id: pasta / i.arquivo for i in distantes},
                            lambda lidos: avisar("Baixando do OneDrive, em MB", lidos // 10**6, max(1, aviso.bytes // 10**6)))
    try:
        avisar("Listando os arquivos", 0, 0)
        inv = listar(pasta, cache.conhecidos(), soltas)

        def separar():
            itens = [i for i in inv.itens if not i.motivo]
            validas = cache.validas(itens)
            return ({i.id: i.motivo for i in inv.itens if i.motivo}, itens,
                    [i for i in itens if i.id not in validas
                     or not all(m.exists() for m in leitura.miniaturas(pasta_miniaturas, i.id))])

        motivos, itens, pendentes = separar()
        if distantes := [i for i in pendentes if i.na_nuvem]:
            trazer(distantes)
            inv = listar(pasta, cache.conhecidos(), soltas)  # agora com o formato visto no conteúdo
            motivos, itens, pendentes = separar()
            motivos |= {i.id: nuvem.NAO_BAIXOU for i in pendentes if i.na_nuvem}
            pendentes = [i for i in pendentes if not i.na_nuvem]
        feitas = 0

        def contar():
            nonlocal feitas
            feitas += 1
            avisar(ANALISANDO, feitas, len(pendentes))

        def guardar(item, resultado):
            cache.gravar_foto(item, *resultado)
            contar()

        def falhar(item, motivo):
            motivos[item.id] = motivo
            contar()

        avisar(ANALISANDO, 0, len(pendentes))
        _medir_todas(pendentes, lambda i: (_medir, medir if i.tipo == "foto" else leitura.medir_video, pasta, i,
                                           pasta_miniaturas), guardar, falhar)

        avisar("Agrupando", 0, 0)
        por_id = {i.id: i for i in inv.itens}
        medidas = cache.fotos({i.id for i in itens if i.id not in motivos})
        for m in medidas.values():
            m["hora"] = datetime.fromisoformat(m["hora"]) if m["hora"] else None

        # Depois da primeira decisão, só os itens novos são agrupados, e entre si.
        antigas = banco.na_linha() if banco.decidida() else set()
        novas, novos_videos = ({f: m for f, m in medidas.items() if f not in antigas and por_id[f].tipo == tipo}
                               for tipo in ("foto", "video"))

        def ilegivel(item, motivo):
            motivos[item.id] = motivo
            del medidas[item.id], novas[item.id]

        def reler(ids):
            if distantes := [por_id[f] for f in ids if nuvem.so_na_nuvem((pasta / por_id[f].arquivo).stat())]:
                for f in trazer(distantes):
                    ilegivel(por_id[f], nuvem.NAO_BAIXOU)
                    ids = ids - {f}

            def guardar_pontos(item, pontos):
                cache.gravar_pontos(item.id, pontos)
                avisar("Agrupando", 0, 0)  # deixa interromper
            _medir_todas([por_id[f] for f in sorted(ids)],
                         lambda i: (_medir, leitura.reler_pontos, pasta, i, medidas[i.id]["rostos"]),
                         guardar_pontos, ilegivel)

        pares = _comparar_pares(cache, novas, reler)
        grupos = tentativas.agrupar(tentativas.Dados(novas, pares)) + videos.agrupar(novos_videos)
        horas = {f: m["hora"].isoformat() if m["hora"] else None for f, m in medidas.items()}
        banco.gravar_analise([(i, horas.get(i.id), motivos.get(i.id)) for i in inv.itens], grupos)
        grupos = [g for g in ([f for f in fs if f in medidas] for fs in banco.grupos_da_analise()) if len(g) >= 2]
        terminou = True
    finally:
        cache.fechar(apagar_pontos=terminou)
        banco.fechar()
    agora = {i.id for i in pendentes}
    return Resultado(destino, inv, len(medidas.keys() & agora), len(medidas.keys() - agora),
                     {por_id[f].arquivo: m for f, m in motivos.items()},
                     grupos, len(medidas) - sum(map(len, grupos)), medidas)
