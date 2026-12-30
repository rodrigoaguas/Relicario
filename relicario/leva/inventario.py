"""Lista os itens da pasta. Só lê o começo de cada arquivo, e nem isso dos que estão só na nuvem."""
import hashlib
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from relicario.leva.nuvem import so_na_nuvem

ANALISADOS = ("JPEG", "PNG")
EXTENSOES_FOTO = {".jpg", ".jpeg", ".jfif", ".jpe", ".png", ".heic", ".heif", ".avif", ".webp", ".gif"}
EXTENSOES_VIDEO = {".mp4", ".mov", ".m4v", ".3gp", ".avi", ".mkv", ".webm"}
PELA_EXTENSAO = {".jpg": "JPEG", ".jpeg": "JPEG", ".jfif": "JPEG", ".jpe": "JPEG", ".heif": "HEIC"} | dict.fromkeys((".mp4", ".mov", ".m4v", ".3gp"), "video")
LIXEIRAS = re.compile(r"\$recycle\.bin|\.trash(-\d+)?", re.IGNORECASE)  # na raiz de um disco: o que já foi descartado
MARCAS_HEIC = (b"heic", b"heix", b"heim", b"heis", b"mif1", b"msf1", b"hevc")


@dataclass(frozen=True)
class Item:
    id: str
    arquivo: str        # relativo à pasta, sempre com /
    tipo: str           # "foto" ou "video"
    tamanho: int
    mtime_ns: int
    motivo: str | None  # por que não pode ser analisado
    na_nuvem: bool = False  # sem cópia neste computador: ler o conteúdo o baixa


@dataclass
class Inventario:
    itens: list[Item] = field(default_factory=list)
    outros: int = 0  # arquivos que não são foto nem vídeo
    pastas_sem_acesso: list[str] = field(default_factory=list)


def id_item(arquivo: str) -> str:
    return hashlib.sha1(arquivo.encode("utf-8")).hexdigest()[:12]


def formato(cab: bytes) -> str | None:
    """Pelo conteúdo, e não pela extensão."""
    if cab.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if cab.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if cab[4:8] == b"ftyp":
        if cab[8:12] in MARCAS_HEIC:
            return "HEIC"
        return "AVIF" if cab[8:12] in (b"avif", b"avis") else "video"
    if cab.startswith(b"RIFF") and cab[8:12] == b"WEBP":
        return "WEBP"
    if cab[:6] in (b"GIF87a", b"GIF89a"):
        return "GIF"
    return None


def _ler(caminho: Path, arquivo: str, conhecidos: dict) -> Item | None:
    tamanho = mtime_ns = 0
    motivo, na_nuvem = None, False
    f, extensao = None, caminho.suffix.lower()
    try:
        arquivo.encode("utf-8")
    except UnicodeEncodeError:
        arquivo = arquivo.encode("utf-8", "backslashreplace").decode("utf-8")
        motivo = "o nome do arquivo tem caracteres inválidos"
    try:
        st = caminho.stat()
        tamanho, mtime_ns = st.st_size, st.st_mtime_ns
        na_nuvem = so_na_nuvem(st)
        if na_nuvem:  # até baixar, vale o que a análise já viu nele ou, sem isso, a extensão
            tipo, *visto = conhecidos.get(id_item(arquivo), (None,))
            if visto == [tamanho, mtime_ns]:
                return Item(id_item(arquivo), arquivo, tipo, tamanho, mtime_ns, None, True)
            f = PELA_EXTENSAO.get(extensao) or (extensao[1:].upper() if extensao in EXTENSOES_FOTO else None)
        else:
            with caminho.open("rb") as arq:
                f = formato(arq.read(32))
    except OSError as e:
        motivo = f"não foi possível ler o arquivo ({e.strerror})"
    if f is None and extensao not in EXTENSOES_FOTO | EXTENSOES_VIDEO:
        return None
    video = f == "video" or (f is None and extensao in EXTENSOES_VIDEO)
    if f is None:
        motivo = motivo or "formato não reconhecido"
    elif not video and f not in ANALISADOS:
        motivo = motivo or f"fotos {f} ainda não são analisadas"
    return Item(id_item(arquivo), arquivo, "video" if video else "foto", tamanho, mtime_ns, motivo, na_nuvem)


@dataclass(frozen=True)
class Partes:
    soltos: int     # fotos e vídeos direto na pasta
    dentro: int     # nas subpastas, em qualquer nível
    subpastas: int  # as da pasta que têm fotos ou vídeos


def _andar(pasta: Path, com_erro: Callable[[OSError], None] | None = None):
    """Como Path.walk, sem entrar nas lixeiras."""
    for raiz, subpastas, nomes in pasta.walk(on_error=com_erro):
        subpastas[:] = [s for s in subpastas if not LIXEIRAS.fullmatch(s)]
        yield raiz, subpastas, nomes


def partes(pasta: Path, avisar: Callable[[], None] = lambda: None) -> Partes:
    """Só pelas extensões: nenhum arquivo é aberto. Uma exceção de avisar interrompe."""
    soltos, dentro, com_itens = 0, 0, set()
    for raiz, _, nomes in _andar(pasta):
        avisar()
        n = sum(os.path.splitext(nome)[1].lower() in EXTENSOES_FOTO | EXTENSOES_VIDEO for nome in nomes)
        if raiz == pasta:
            soltos = n
        elif n:
            dentro += n
            com_itens.add(raiz.relative_to(pasta).parts[0])
    return Partes(soltos, dentro, len(com_itens))


def listar(pasta: Path, conhecidos: dict[str, tuple[str, int, int]] = {}, soltas: bool = False) -> Inventario:
    """conhecidos: {id: (tipo, tamanho, mtime_ns)} do que já foi analisado. soltas: sem entrar nas subpastas."""
    inv = Inventario()
    for raiz, _, nomes in _andar(pasta, lambda e: inv.pastas_sem_acesso.append(str(e.filename))):
        for nome in nomes:
            if nome.endswith("Zone.Identifier"):
                continue
            caminho = raiz / nome
            # Atalho do sistema (link): o arquivo de verdade pode estar fora da leva.
            item = None if caminho.is_symlink() else _ler(caminho, caminho.relative_to(pasta).as_posix(), conhecidos)
            if item:
                inv.itens.append(item)
            else:
                inv.outros += 1
        if soltas:
            break
    inv.itens.sort(key=lambda i: i.arquivo)
    return inv
