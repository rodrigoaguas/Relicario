"""Lixeira do Windows pela interface do sistema (IFileOperation). Nunca apaga em definitivo.

Quatro barreiras: conferir antes o limite e o espaço livre da lixeira do disco; cancelar
quando o Windows avisa que a exclusão não iria para a lixeira; fazer o Windows perguntar à
pessoa se ainda assim fosse apagar de vez, o que ele faz calado com arquivo maior que a
lixeira; e só dar por enviado o que foi localizado nela, com o mesmo tamanho. Não há código
para esvaziar a lixeira.
"""
import hashlib
import os
import struct
import time
import winreg
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pythoncom
import win32com.client
import win32file
import winerror
from win32com.server.exception import COMException
from win32com.server.policy import DesignatedWrapPolicy
from win32com.shell import shell, shellcon

CHAVE_VOLUMES = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume"
CHAVE_POLITICA = r"Software\Microsoft\Windows\CurrentVersion\Policies\Explorer"
FOFX_RECYCLEONDELETE = 0x00080000
FOFX_EARLYFAILURE = 0x00100000
SINALIZADORES = (shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT
                 | shellcon.FOF_NOERRORUI | shellcon.FOF_WANTNUKEWARNING | FOFX_RECYCLEONDELETE | FOFX_EARLYFAILURE)
METODOS = ["StartOperations", "FinishOperations", "PreRenameItem", "PostRenameItem", "PreMoveItem",
           "PostMoveItem", "PreCopyItem", "PostCopyItem", "PreDeleteItem", "PostDeleteItem",
           "PreNewItem", "PostNewItem", "UpdateProgress", "ResetTimer", "PauseTimer", "ResumeTimer"]


class LixeiraRecusou(Exception):
    """O arquivo não foi enviado e continua no lugar."""


class EnvioNaoConfirmado(Exception):
    """O arquivo saiu do lugar e não foi localizado na lixeira. O lote precisa parar."""


@dataclass(frozen=True)
class Estado:
    limite: int  # bytes
    usado: int   # bytes

    @property
    def livre(self) -> int:
        return max(0, self.limite - self.usado)


def impressao() -> str:
    """Identifica este módulo: mudá-lo exige refazer a prova de limites."""
    return hashlib.sha256(Path(__file__).read_text(encoding="utf-8").encode("utf-8")).hexdigest()


@contextmanager
def sessao():
    """Obrigatória fora da linha de execução principal: prepara a comunicação com o Windows."""
    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


def _valor(raiz, chave: str, nome: str):
    try:
        with winreg.OpenKey(raiz, chave) as k:
            return winreg.QueryValueEx(k, nome)[0]
    except FileNotFoundError:
        return None


def estado(pasta: Path) -> Estado:
    """Limite e uso da lixeira do disco da pasta. Recusa se ela não existe ou está desligada."""
    raiz = win32file.GetVolumePathName(str(Path(pasta).resolve()))
    if win32file.GetDriveType(raiz) != win32file.DRIVE_FIXED:
        raise LixeiraRecusou("esta pasta não fica em um disco interno com lixeira")
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        if _valor(hive, CHAVE_POLITICA, "NoRecycleFiles"):
            raise LixeiraRecusou("a lixeira está desligada neste computador")
        if _valor(hive, CHAVE_POLITICA, "RecycleBinSize") is not None:
            raise LixeiraRecusou("o limite da lixeira é definido por uma política do Windows, e o programa não sabe calculá-lo")
    volume = win32file.GetVolumeNameForVolumeMountPoint(raiz)
    chave = CHAVE_VOLUMES + "\\" + volume[volume.index("{"):volume.index("}") + 1]
    if _valor(winreg.HKEY_CURRENT_USER, chave, "NukeOnDelete"):
        raise LixeiraRecusou("a lixeira está desligada neste disco")
    limite_mb = _valor(winreg.HKEY_CURRENT_USER, chave, "MaxCapacity")
    if limite_mb is None:
        raise LixeiraRecusou("o Windows não informa o limite da lixeira deste disco")
    usado, _ = shell.SHQueryRecycleBin(raiz)
    return Estado(limite_mb * 2**20, usado)


class _Acompanhamento(DesignatedWrapPolicy):
    """Recebe os avisos do Windows durante a exclusão de um arquivo."""
    _com_interfaces_ = [shell.IID_IFileOperationProgressSink]
    _public_methods_ = METODOS

    def __init__(self):
        self._wrap_(self)
        self.definitiva = False
        self.na_lixeira = None

    def PreDeleteItem(self, sinalizadores, item):
        if sinalizadores & shellcon.TSF_DELETE_RECYCLE_IF_POSSIBLE:
            return 0
        self.definitiva = True
        # Precisa ser exceção: o pywin32 ignora o valor devolvido, e o Windows apagaria de vez.
        raise COMException("não iria para a lixeira", scode=winerror.E_ABORT)

    def PostDeleteItem(self, sinalizadores, item, resultado, novo):
        if novo is not None:
            self.na_lixeira = Path(novo.GetDisplayName(shellcon.SHGDN_FORPARSING))

    def _ignorar(self, *_):
        return 0


for _nome in METODOS:
    if not hasattr(_Acompanhamento, _nome):
        setattr(_Acompanhamento, _nome, _Acompanhamento._ignorar)


def _excluir(arquivo: Path) -> tuple[_Acompanhamento, str]:
    """Pede a exclusão ao Windows. Não confere o espaço: use enviar()."""
    aviso, erro = _Acompanhamento(), ""
    operacao = pythoncom.CoCreateInstance(shell.CLSID_FileOperation, None,
                                          pythoncom.CLSCTX_ALL, shell.IID_IFileOperation)
    operacao.SetOperationFlags(SINALIZADORES)
    operacao.Advise(pythoncom.WrapObject(aviso, shell.IID_IFileOperationProgressSink))
    try:
        operacao.DeleteItem(shell.SHCreateItemFromParsingName(str(arquivo), None, shell.IID_IShellItem), None)
        operacao.PerformOperations()
    except pythoncom.com_error as e:
        erro = f"o Windows recusou o envio (0x{e.hresult & 0xFFFFFFFF:08X})"
    return aviso, erro


def enviar(arquivo: Path) -> Path:
    """Envia um arquivo e devolve onde ele ficou na lixeira."""
    arquivo = Path(arquivo)
    if arquivo.is_symlink():
        raise LixeiraRecusou("é um atalho para outro lugar")
    arquivo = arquivo.resolve()
    if not arquivo.is_file():
        raise LixeiraRecusou("arquivo não encontrado")
    tamanho = arquivo.stat().st_size
    if tamanho > estado(arquivo.parent).livre:
        raise LixeiraRecusou("não cabe no espaço livre da lixeira")
    aviso, erro = _excluir(arquivo)
    if arquivo.exists():
        raise LixeiraRecusou("o Windows apagaria de vez: envio cancelado" if aviso.definitiva
                             else erro or "o arquivo continua no lugar")
    destino = aviso.na_lixeira
    # O Windows guarda o conteúdo em $R… e o caminho de origem em $I…, lado a lado.
    if (destino is None or not destino.name.startswith("$R") or not destino.is_file()
            or destino.stat().st_size != tamanho
            or not destino.with_name("$I" + destino.name[2:]).is_file()):
        raise EnvioNaoConfirmado(f"{arquivo} saiu da pasta e não foi localizado na lixeira. {erro}".strip())
    return destino


def localizar(arquivo: Path, tamanho: int) -> Path | None:
    """Procura na lixeira um arquivo que estava nesta pasta. Só lê."""
    for item in win32com.client.Dispatch("Shell.Application").Namespace(shellcon.CSIDL_BITBUCKET).Items():
        guardado = Path(item.Path)
        try:
            # $I…: versão, tamanho, data, número de letras e o caminho de origem.
            dados = guardado.with_name("$I" + guardado.name[2:]).read_bytes()
            versao, original, _, letras = struct.unpack_from("<qqqi", dados)
            origem = dados[28:28 + 2 * letras].decode("utf-16-le").rstrip("\0")
            if (versao == 2 and original == tamanho and os.path.normcase(origem) == os.path.normcase(arquivo)
                    and guardado.stat().st_size == tamanho):
                return guardado
        except (OSError, struct.error, UnicodeDecodeError):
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
