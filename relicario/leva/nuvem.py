"""Arquivos que o OneDrive deixou só na nuvem. Nome, tamanho e data estão no computador; ler o conteúdo os baixa."""
import os
import queue
import threading
from collections import deque
from collections.abc import Callable
from pathlib import Path

MARCAS = 0x00400000 | 0x00040000  # RECALL_ON_DATA_ACCESS e RECALL_ON_OPEN; OFFLINE também aparece em arquivo comum
JUNTOS = 4
PEDACO = 1 << 20
FOLGA_NO_DISCO = 2 * 10**9
NAO_BAIXOU = "está só na nuvem e não foi possível baixar"


def so_na_nuvem(st: os.stat_result) -> bool:
    return bool(getattr(st, "st_file_attributes", 0) & MARCAS)


def baixar(arquivos: dict[str, Path], avisar: Callable[[int], None]) -> set[str]:
    """arquivos: {id: caminho}. Chama avisar(bytes) várias vezes por segundo; uma exceção dele interrompe tudo.
    Devolve os ids que não foram baixados."""
    fila, prontos, parar, lidos = deque(arquivos.items()), queue.Queue(), threading.Event(), [0] * JUNTOS

    def trabalhar(k: int):
        while fila and not parar.is_set():
            try:
                id_, caminho = fila.popleft()
            except IndexError:
                return
            try:
                with caminho.open("rb", buffering=0) as arq:
                    while (n := len(arq.read(PEDACO))) and not parar.is_set():
                        lidos[k] += n
                baixou = not so_na_nuvem(caminho.stat())
            except Exception:  # sem resposta, quem espera esperaria para sempre
                baixou = False
            prontos.put((id_, baixou))

    # Um pedido à nuvem não pode ser cancelado: as linhas são largadas, e não esperadas, se a pessoa interrompe.
    for k in range(min(JUNTOS, len(arquivos))):
        threading.Thread(target=trabalhar, args=(k,), daemon=True).start()
    falharam, faltam = set(), len(arquivos)
    try:
        while faltam:
            avisar(sum(lidos))
            try:
                id_, baixou = prontos.get(timeout=0.2)
            except queue.Empty:
                continue
            faltam -= 1
            if not baixou:
                falharam.add(id_)
    finally:
        parar.set()
    return falharam
