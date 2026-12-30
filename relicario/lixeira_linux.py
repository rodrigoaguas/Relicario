"""Lixeira do Linux, no padrão da freedesktop.org que GNOME, KDE e outros usam. Nunca apaga em definitivo.

Três barreiras: só mover dentro do mesmo sistema de arquivos, o que o sistema faz por inteiro
ou não faz, sem copiar nem apagar; recusar onde isso não é possível ou onde a lixeira não é do
usuário; e só dar por enviado o que foi localizado nela, com o mesmo tamanho. Não há código
para esvaziar a lixeira.
Padrão: https://specifications.freedesktop.org/trash/1.0/
"""
import math
import os
import re
import secrets
import stat
import time
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote_to_bytes

MONTAGENS = Path("/proc/self/mountinfo")
VERSAO_DO_NUCLEO = Path("/proc/sys/kernel/osrelease")
SEM_LIXEIRA = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "9p", "afs", "ceph", "tmpfs", "ramfs", "overlay"}


class LixeiraRecusou(Exception):
    """O arquivo não foi enviado e continua no lugar."""


class EnvioNaoConfirmado(Exception):
    """O arquivo saiu do lugar e não foi localizado na lixeira. O lote precisa parar."""


@dataclass(frozen=True)
class Estado:
    livre: float  # bytes


@dataclass(frozen=True)
class Lixeira:
    pasta: Path
    raiz: Path | None  # onde o disco está montado; nulo na lixeira da pasta pessoal


sessao = nullcontext  # no Windows, prepara a comunicação com o sistema; aqui não é preciso


def no_wsl() -> bool:
    try:
        return "microsoft" in VERSAO_DO_NUCLEO.read_text(encoding="ascii", errors="replace").lower()
    except OSError:
        return False


def _pessoal() -> Lixeira:
    dados = os.environ.get("XDG_DATA_HOME", "")
    return Lixeira((Path(dados) if os.path.isabs(dados) else Path.home() / ".local" / "share") / "Trash", None)


def _disco(pasta: Path) -> int:
    """Sistema de arquivos da pasta ou, se ela ainda não existe, de onde seria criada."""
    while not pasta.exists():
        pasta = pasta.parent
    return pasta.stat().st_dev


def _montagem(pasta: Path) -> tuple[Path, str]:
    """Onde está montado o disco da pasta e o tipo do sistema de arquivos."""
    raiz, tipo = Path("/"), ""
    for linha in MONTAGENS.read_bytes().splitlines():
        antes, _, depois = linha.partition(b" - ")
        ponto = Path(os.fsdecode(re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), antes.split()[4])))
        if pasta.is_relative_to(ponto) and len(ponto.parts) >= len(raiz.parts):  # a última montagem cobre as anteriores
            raiz, tipo = ponto, depois.split()[0].decode("ascii", "replace")
    return raiz, tipo


def _minha(pasta: Path) -> bool:
    st = pasta.lstat()
    return stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid()


def _candidatas(raiz: Path) -> list[Lixeira]:
    """As da raiz de um disco, na ordem do padrão. A pasta comum .Trash só vale se tiver a proteção contra troca."""
    comum, usuario, achadas = raiz / ".Trash", os.getuid(), []
    try:
        modo = comum.lstat().st_mode
        if stat.S_ISDIR(modo) and modo & stat.S_ISVTX:
            achadas.append(Lixeira(comum / str(usuario), raiz))
    except OSError:
        pass
    return [*achadas, Lixeira(raiz / f".Trash-{usuario}", raiz)]


def _preparar(lixeira: Lixeira):
    if lixeira.raiz is None:
        lixeira.pasta.parent.mkdir(parents=True, exist_ok=True)
    for pasta in (lixeira.pasta, lixeira.pasta / "info", lixeira.pasta / "files"):
        pasta.mkdir(mode=0o700, exist_ok=True)
        if not _minha(pasta):
            raise LixeiraRecusou("a lixeira deste disco não pertence a você")


def _escolher(pasta: Path) -> Lixeira:
    """A lixeira que serve à pasta, já criada. Recusa se só daria para enviar copiando e apagando."""
    pessoal = _pessoal()
    disco = pasta.stat().st_dev
    if _disco(pessoal.pasta) == disco:
        possiveis = [pessoal]
    else:
        raiz, tipo = _montagem(pasta)
        if tipo in SEM_LIXEIRA or tipo.startswith("fuse."):  # os discos NTFS e exFAT aparecem como fuseblk
            raise LixeiraRecusou("esta pasta fica na rede ou em um disco sem lixeira")
        if raiz.stat().st_dev != disco:
            raise LixeiraRecusou("esta pasta fica em uma divisão do disco sem lixeira")
        possiveis = _candidatas(raiz)
    recusa = LixeiraRecusou("a lixeira não está disponível")
    for lixeira in possiveis:
        try:
            _preparar(lixeira)
            return lixeira
        except LixeiraRecusou as e:
            recusa = e
        except OSError as e:
            recusa = LixeiraRecusou(f"não foi possível criar a lixeira deste disco ({e.strerror})")
    raise recusa


def estado(pasta: Path) -> Estado:
    """O padrão não tem limite de tamanho, e mover não ocupa mais espaço. Recusa se não há lixeira."""
    _escolher(Path(pasta).resolve())
    return Estado(math.inf)


def _anotar(lixeira: Lixeira, arquivo: Path) -> tuple[Path, Path]:
    """Reserva um nome na lixeira e grava de onde o arquivo veio, antes de movê-lo. Devolve a anotação e o destino."""
    origem = arquivo if lixeira.raiz is None else arquivo.relative_to(lixeira.raiz)
    texto = f"[Trash Info]\nPath={quote(os.fsencode(origem))}\nDeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n"
    while True:
        # O sorteio evita que o arquivo tome o lugar de outro que já esteja lá, mesmo sem anotação.
        nome = f"{os.fsencode(arquivo.stem)[:100].decode('utf-8', 'ignore')}.{secrets.token_hex(6)}{arquivo.suffix}"
        destino, anotacao = lixeira.pasta / "files" / nome, lixeira.pasta / "info" / f"{nome}.trashinfo"
        if os.path.lexists(destino):
            continue
        try:
            arq = open(anotacao, "x", encoding="ascii")
        except FileExistsError:
            continue
        try:
            with arq:
                arq.write(texto)
                arq.flush()
                os.fsync(arq.fileno())  # se a energia cair, a origem não se perde
        except BaseException:
            anotacao.unlink(missing_ok=True)
            raise
        return anotacao, destino


def enviar(arquivo: Path) -> Path:
    """Envia um arquivo e devolve onde ele ficou na lixeira."""
    arquivo = Path(arquivo)
    if arquivo.is_symlink():
        raise LixeiraRecusou("é um atalho para outro lugar")
    arquivo = arquivo.resolve()
    if not arquivo.is_file():
        raise LixeiraRecusou("arquivo não encontrado")
    tamanho, lixeira = arquivo.stat().st_size, _escolher(arquivo.parent)
    if arquivo.is_relative_to(lixeira.pasta.resolve()):
        raise LixeiraRecusou("já está na lixeira")
    try:
        anotacao, destino = _anotar(lixeira, arquivo)
    except OSError as e:
        raise LixeiraRecusou(f"não foi possível gravar na lixeira ({e.strerror})") from e
    erro = ""
    try:
        os.rename(arquivo, destino)  # entre discos diferentes, o sistema recusa: nunca copia nem apaga
    except OSError as e:
        erro = f"o sistema recusou o envio ({e.strerror})"
    if os.path.lexists(arquivo) and not os.path.lexists(destino):
        anotacao.unlink(missing_ok=True)
        raise LixeiraRecusou(erro or "o arquivo continua no lugar")
    try:
        chegou = destino.lstat().st_size == tamanho and anotacao.is_file()
    except OSError:
        chegou = False
    if not chegou:
        raise EnvioNaoConfirmado(f"{arquivo} saiu da pasta e não foi localizado na lixeira. {erro}".strip())
    return destino


def localizar(arquivo: Path, tamanho: int) -> Path | None:
    """Procura na lixeira um arquivo que estava nesta pasta. Só lê."""
    arquivo = Path(arquivo)
    arquivo = arquivo.parent.resolve() / arquivo.name
    for lixeira in (_pessoal(), *_candidatas(_montagem(arquivo)[0])):
        for anotacao in (lixeira.pasta / "info").glob("*.trashinfo"):
            guardado = lixeira.pasta / "files" / anotacao.name.removesuffix(".trashinfo")
            try:
                caminho = re.search(rb"^Path=(.*)$", anotacao.read_bytes(), re.MULTILINE)
                origem = os.fsdecode(unquote_to_bytes(caminho[1])) if caminho else ""
                if (lixeira.raiz or lixeira.pasta.parent) / origem == arquivo and guardado.lstat().st_size == tamanho:
                    return guardado
            except OSError:
                continue
    return None


def testar(pasta: Path) -> Path:
    """Envia um arquivo próprio e confirma a chegada. Ele permanece na lixeira."""
    teste = Path(pasta) / f"relicario-teste-da-lixeira-{os.getpid()}-{time.time_ns()}.txt"
    try:
        try:
            teste.write_text("Teste da lixeira feito pelo Relicário. Pode apagar.\n", encoding="utf-8")
        except OSError as e:
            raise LixeiraRecusou(f"não foi possível criar o arquivo de teste ({e.strerror})") from e
        return enviar(teste)
    finally:
        teste.unlink(missing_ok=True)  # só o arquivo de teste, se não foi enviado
