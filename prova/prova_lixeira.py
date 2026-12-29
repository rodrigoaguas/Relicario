"""Prova da lixeira do Windows, só com arquivos sintéticos criados aqui.

Sem argumentos: envio, restauração e efetivação no C:, com arquivos pequenos. Com --rede: recusa em pasta de rede.
Com --disco R: arquivo grande demais, lixeira quase cheia, remoção automática e lixeira
desligada, só no disco descartável criado por prova/disco_descartavel.ps1. Esses testes
nunca rodam no C:, onde poderiam apagar de vez itens da lixeira do usuário.
Uso: python -m prova.prova_lixeira [--rede PASTA] [--disco LETRA]
"""
import argparse
import hashlib
import multiprocessing
import os
import shutil
import subprocess
import sys
import time
import winreg
from pathlib import Path

import numpy as np
import win32api
import win32com.client
import win32file
from win32com.shell import shell

from relicario import lixeira as L
from relicario.caminhos import pasta_dados, selo_lixeira
from relicario.efetivacao import efetivar
from relicario.leva.banco import Banco
from relicario.leva.inventario import listar
from relicario.revisao import Revisao

ROTULO = "RELICARIO"
MB = 2**20
ESPERA_S = 12


def criar(pasta: Path, nome: str, tamanho: int) -> Path:
    p = pasta / nome
    with p.open("wb") as f:
        for _ in range(tamanho // MB):
            f.write(os.urandom(MB))
        f.write(os.urandom(tamanho % MB))
    return p


def sha(p: Path) -> str:
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def restaurar(na_lixeira: Path, original: Path):
    """O mesmo comando Restaurar que o usuário aciona na Lixeira."""
    itens = win32com.client.Dispatch("Shell.Application").Namespace(10).Items()
    achados = [i for i in itens if i.Path.lower() == str(na_lixeira).lower()]
    assert len(achados) == 1, "o item não aparece na Lixeira do Windows"
    assert achados[0].ExtendedProperty("System.Recycle.DeletedFrom") == str(original.parent)
    achados[0].InvokeVerb("undelete")
    for _ in range(50):
        if original.exists():
            return
        time.sleep(0.1)
    raise AssertionError("o arquivo não voltou da lixeira")


def recusa(arquivo: Path) -> str:
    try:
        L.enviar(arquivo)
    except L.LixeiraRecusou as e:
        assert arquivo.exists()
        return str(e)
    raise AssertionError("deveria ter recusado")


def _excluir_a_parte(arquivo: Path, fila):
    aviso, _ = L._excluir(arquivo)
    fila.put((aviso.definitiva, aviso.na_lixeira))


def cancelamento(arquivo: Path) -> str:
    """Sem a conferência prévia: o próprio Windows precisa impedir a exclusão ou perguntar antes."""
    fila = multiprocessing.Queue()
    processo = multiprocessing.Process(target=_excluir_a_parte, args=(arquivo, fila))
    processo.start()
    processo.join(ESPERA_S)
    if processo.is_alive():  # a pergunta do Windows ficou aberta: encerrar o processo a cancela
        processo.kill()
        processo.join()
        return "o Windows perguntou antes de apagar" if arquivo.exists() else "APAGADO DE VEZ"
    definitiva, na_lixeira = fila.get(timeout=5)
    if arquivo.exists():
        return "cancelado pelo aviso do Windows" if definitiva else "arquivo mantido, sem aviso"
    return "foi para a lixeira" if na_lixeira and na_lixeira.exists() else "APAGADO DE VEZ"


def ok(texto: str):
    print(f"  ok  {texto}", flush=True)


def envio_e_restauracao(pasta: Path, descartavel: bool = False):
    pasta.mkdir(parents=True)
    e = L.estado(pasta)
    print(f"Envio e restauração em {pasta}\n  limite {e.limite / 2**30:.1f} GiB, livre {e.livre / 2**30:.1f} GiB")
    if e.livre < 1024 * MB and not descartavel:
        sys.exit("A lixeira deste disco está quase cheia. Prova não feita, para não remover itens do usuário.")
    ok(f"arquivo de teste localizado na lixeira: {L.testar(pasta).name}")
    for nome, tamanho in (("pequeno.jpg", 300_000), ("médio com espaço e acentuação.png", 5_000_000),
                          ("vídeo de 40 MB.mp4", 40 * MB)):
        p = criar(pasta, nome, tamanho)
        antes, t = sha(p), time.perf_counter()
        destino = L.enviar(p)
        dt = time.perf_counter() - t
        assert not p.exists() and sha(destino) == antes
        restaurar(destino, p)
        assert sha(p) == antes and not destino.exists()
        ok(f"{nome}: enviado em {dt:.2f} s, restaurado com SHA-256 idêntico")
        p.unlink()
    pasta.rmdir()


def rede(base: Path):
    if win32file.GetDriveType(win32file.GetVolumePathName(str(base.resolve()))) != win32file.DRIVE_REMOTE:
        sys.exit(f"{base} não é uma pasta de rede. Nada foi feito nela.")
    pasta = base / f"relicario-prova-rede-{os.getpid()}"
    pasta.mkdir()
    print(f"Pasta de rede, sem lixeira: {pasta}")
    p = criar(pasta, "fica.jpg", 50_000)
    try:
        ok(f"recusado: {recusa(p)}")
        r = cancelamento(p)
        assert r == "cancelado pelo aviso do Windows", r
        ok(f"sem a conferência prévia: {r}")
    finally:
        p.unlink(missing_ok=True)
        pasta.rmdir()


def efetivacao():
    """O caminho inteiro do programa: decidir, enviar, localizar, restaurar e reabrir a leva."""
    base = pasta_dados() / "prova" / f"efetivacao-{os.getpid()}"
    pasta, dados = base / "fotos", base / "leva"
    (pasta / "praia é").mkdir(parents=True)
    fotos = [criar(pasta, "fica.jpg", 200_000), criar(pasta / "praia é", "sai.jpg", 300_000), criar(pasta, "avulsa.jpg", 100_000)]
    for p in fotos:
        with p.open("r+b") as f:
            f.write(b"\xff\xd8\xff")  # o bastante para o inventário aceitar
    somas = {p: sha(p) for p in fotos}

    def reabrir() -> tuple[Banco, dict, Revisao]:
        itens = listar(pasta).itens
        banco = Banco(dados / "relicario.db", pasta)
        ids = {i.arquivo: i.id for i in itens}
        banco.gravar_analise([(i, None, None) for i in itens],
                             [] if banco.decidida() else [[ids["fica.jpg"], ids["praia é/sai.jpg"]]])
        v = np.zeros(1)
        return banco, ids, Revisao(banco, {f: {"hora": None, "gps": None, "cls": v, "patch": v} for f in banco.na_linha()})

    print("Efetivação do começo ao fim, com três arquivos sintéticos")
    banco, ids, r = reabrir()
    # Estes arquivos sintéticos não são imagens; aqui só importam as decisões.
    r.fica_so_este(ids["fica.jpg"])
    r.concluir(ids["fica.jpg"], True)
    r.concluir(ids["avulsa.jpg"], True)
    resultado = efetivar(pasta, dados, r.descartes(), lixeira=L)
    assert (resultado.enviados, resultado.mantidos, resultado.alerta) == (2, {}, ""), resultado
    assert [p.name for p in pasta.rglob("*") if p.is_file()] == ["fica.jpg"] and sha(fotos[0]) == somas[fotos[0]]
    ok("2 enviados; o que fica continua idêntico")
    for p in fotos[1:]:
        destino = L.localizar(p, {"sai.jpg": 300_000, "avulsa.jpg": 100_000}[p.name])
        assert destino and sha(destino) == somas[p]
        restaurar(destino, p)
        assert sha(p) == somas[p]
    ok("localizados na lixeira pelo caminho de origem e restaurados com SHA-256 idêntico")
    banco.fechar()
    banco, ids, r = reabrir()
    assert r.descartes() == [] and not any(i.concluido for i in r.itens.values() if i.arquivo != "fica.jpg")
    banco.fechar()
    ok("ao reabrir, os restaurados voltam pendentes e sem marca")
    shutil.rmtree(base)


def configurar(raiz: str, **valores):
    """Muda a lixeira só do disco descartável."""
    assert win32api.GetVolumeInformation(raiz)[0] == ROTULO
    volume = win32file.GetVolumeNameForVolumeMountPoint(raiz)
    chave = L.CHAVE_VOLUMES + "\\" + volume[volume.index("{"):volume.index("}") + 1]
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, chave) as k:
        for nome, valor in valores.items():
            winreg.SetValueEx(k, nome, 0, winreg.REG_DWORD, valor)


def passo(nome: str, raiz: str) -> bool:
    """Cada caso roda em outro processo, para o Windows reler a configuração da lixeira."""
    return subprocess.run([sys.executable, "-m", "prova.prova_lixeira", "--disco", raiz[0],
                           "--caso", nome]).returncode == 0


def caso(nome: str, pasta: Path):
    if nome == "grande":
        # Maior que o limite inteiro: é quando o Windows apaga de vez sem avisar o programa.
        limite_mb = L.estado(pasta).limite // MB
        p = criar(pasta, "grande demais.mp4", (limite_mb + 30) * MB)
        ok(f"{limite_mb + 30} MB com limite de {limite_mb} MB, recusado: {recusa(p)}")
        r = cancelamento(p)
        assert r == "o Windows perguntou antes de apagar", r
        ok(f"sem a conferência prévia: {r}")
    elif nome == "cheia":
        antigo = L.enviar(criar(pasta, "antigo.jpg", 30 * MB))
        novo = criar(pasta, "novo.jpg", 30 * MB)
        ok(f"30 MB com {L.estado(pasta).livre // MB} MB livres, recusado: {recusa(novo)}")
        assert antigo.exists()
        r = cancelamento(novo)
        print(f"  --  sem a conferência prévia: {r}; item antigo "
              f"{'continua na lixeira' if antigo.exists() else 'REMOVIDO DE VEZ pelo Windows'}")
        assert r != "APAGADO DE VEZ", r
    elif nome == "desligada":
        p = criar(pasta, "fica.jpg", 1 * MB)
        ok(f"lixeira desligada, recusado: {recusa(p)}")
        r = cancelamento(p)
        assert r == "cancelado pelo aviso do Windows", r
        ok(f"sem a conferência prévia: {r}")
    for p in pasta.iterdir():
        p.unlink()


def disco(letra: str, um_caso: str | None):
    raiz = f"{letra.rstrip(':').upper()}:\\"
    if raiz == "C:\\" or win32api.GetVolumeInformation(raiz)[0] != ROTULO:
        sys.exit(f"{raiz} não é o disco descartável {ROTULO}. Nada foi feito.")
    pasta = Path(raiz) / "prova"
    if um_caso:
        return caso(um_caso, pasta)
    selo_lixeira().unlink(missing_ok=True)  # só volta se tudo passar
    configurar(raiz, MaxCapacity=900, NukeOnDelete=0)
    envio_e_restauracao(Path(raiz) / f"envio-{os.getpid()}", descartavel=True)
    pasta.mkdir(exist_ok=True)
    print(f"Limites da lixeira no disco descartável {raiz}\n"
          f"  Se o Windows perguntar se quer excluir algo, não responda: a pergunta fecha sozinha em {ESPERA_S} s.")
    falhas = []
    for nome in ("grande", "cheia", "desligada"):
        # 50 MB livres em cada caso, mesmo com restos de uma rodada anterior na lixeira.
        usado_mb = -(-shell.SHQueryRecycleBin(raiz)[0] // MB)
        configurar(raiz, MaxCapacity=usado_mb + 50, NukeOnDelete=int(nome == "desligada"))
        if not passo(nome, raiz):
            falhas.append(nome)
    configurar(raiz, NukeOnDelete=0)
    if falhas:
        sys.exit(f"FALHOU: {', '.join(falhas)}. A efetivação não pode ser liberada.")
    selo_lixeira().parent.mkdir(parents=True, exist_ok=True)
    selo_lixeira().write_text(L.impressao(), encoding="ascii")
    print("Envio à lixeira liberado neste computador.")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--rede", type=Path)
    a.add_argument("--disco")
    a.add_argument("--caso", help=argparse.SUPPRESS)
    a = a.parse_args()
    if a.disco:
        disco(a.disco, a.caso)
    else:
        envio_e_restauracao(pasta_dados() / "prova" / f"lixeira-{os.getpid()}")
        efetivacao()
        if a.rede:
            rede(a.rede)
    if not a.caso:
        print("Prova da lixeira concluída.")


if __name__ == "__main__":
    main()
