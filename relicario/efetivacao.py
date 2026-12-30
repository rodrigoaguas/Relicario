"""Envio dos descartes à lixeira do sistema, no Windows ou no Linux (arquitetura, seção 4).

Confere tudo de novo antes de cada arquivo, registra antes e depois do envio e para o lote
se um arquivo sair da pasta sem ser localizado na lixeira.
"""
import os
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from relicario import lixeira_linux
from relicario.caminhos import selo_lixeira
from relicario.leva import nuvem
from relicario.leva.banco import Banco
from relicario.leva.leitura import miniaturas
from relicario.revisao import Descarte

FOLGA = 4096  # por arquivo: a lixeira guarda também o caminho de origem


@dataclass
class Resultado:
    enviados: int = 0
    bytes: int = 0
    mantidos: dict[str, str] = field(default_factory=dict)  # {arquivo: motivo}
    alerta: str = ""        # o lote parou ou nem começou
    interrompido: bool = False


def _lixeira():
    """A do sistema em uso, ou nulo onde o programa não envia."""
    if sys.platform == "win32":
        from relicario import lixeira  # só abre no Windows
        return lixeira
    if sys.platform == "linux" and not lixeira_linux.no_wsl():
        return lixeira_linux
    return None


def impedimento() -> str | None:
    """Por que este computador não pode efetivar, ou nulo."""
    lixeira = _lixeira()
    if lixeira is None:
        return ("O envio à Lixeira não funciona no WSL: abra o programa direto no Windows." if sys.platform == "linux"
                else "O envio à Lixeira só funciona no Windows e no Linux.")
    if lixeira is lixeira_linux:  # só move dentro do disco: não há limite que leve o sistema a apagar de vez
        return None
    selo = selo_lixeira()
    if not selo.exists() or selo.read_text(encoding="ascii").strip() != lixeira.impressao():
        return "Envio bloqueado: falta a prova de limites da lixeira (prova.prova_lixeira --disco)."
    return None


def no_onedrive(pasta: Path) -> bool:
    raizes = [Path(os.environ[v]) for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial") if os.environ.get(v)]
    return any(pasta.is_relative_to(r) for r in raizes) or any(p.lower().startswith("onedrive") for p in pasta.parts)


def na_nuvem(caminhos: list[Path]) -> list[Path]:
    """Os que não têm cópia neste computador. O que está só na nuvem não passa pela lixeira deste computador."""
    distantes = []
    for c in caminhos:
        try:
            if nuvem.so_na_nuvem(c.stat()):
                distantes.append(c)
        except OSError:
            pass  # quem confere o arquivo é o envio
    return distantes


class _Parou(Exception):
    pass


def _baixar(pasta: Path, aptos: list, parar: Callable[[], bool], mantidos: dict[str, str]) -> list:
    """Traz para o computador os descartes que estão só na nuvem. Devolve os aptos, sem os que não vieram."""
    distantes = set(na_nuvem([pasta / item[0] for _, item in aptos]))
    if not distantes:
        return aptos
    por_id = {d.id: item for d, item in aptos if pasta / item[0] in distantes}

    def avisar(_):
        if parar():
            raise _Parou
    if sum(item[1] for item in por_id.values()) + nuvem.FOLGA_NO_DISCO > shutil.disk_usage(pasta).free:
        falharam, motivo = set(por_id), "está só na nuvem, e não há espaço neste computador para baixar"
    else:
        falharam, motivo = nuvem.baixar({f: pasta / item[0] for f, item in por_id.items()}, avisar), nuvem.NAO_BAIXOU
    mantidos |= {por_id[f][0]: motivo for f in falharam}
    return [(d, item) for d, item in aptos if d.id not in falharam]


def _conferir(pasta: Path, d: Descarte, item: tuple | None, arquivos: dict[str, tuple], baixado=False) -> str | None:
    """Motivo para não enviar, ou nulo. baixado: já precisa ter cópia neste computador."""
    if item is None:
        return "não está mais concluída como sai"
    arquivo, tamanho, mtime_ns = item
    caminho = pasta / arquivo
    try:
        if caminho.is_symlink() or not caminho.resolve().is_relative_to(pasta):
            return "é um atalho para outro lugar"
        st = caminho.stat()
    except FileNotFoundError:
        return "não está mais na pasta"
    except OSError as e:
        return f"não foi possível conferir o arquivo ({e.strerror})"
    if (st.st_size, st.st_mtime_ns) != (tamanho, mtime_ns):
        return "mudou depois da análise"
    if baixado and nuvem.so_na_nuvem(st):
        return "está só na nuvem"
    for nome, *medidas in (arquivos[f] for f in d.ficam):
        try:
            st = (pasta / nome).stat()
        except OSError:
            st = None
        if st is None or [st.st_size, st.st_mtime_ns] != medidas:
            return "um item que ficava no grupo mudou ou não está mais na pasta"
    return None


def efetivar(pasta: Path, pasta_leva: Path, descartes: list[Descarte],
             avisar: Callable[[int, int], None] = lambda feitos, total: None,
             parar: Callable[[], bool] = lambda: False, lixeira=None) -> Resultado:
    if lixeira is None:
        if motivo := impedimento():
            return Resultado(alerta=motivo)
        lixeira = _lixeira()
    r, banco = Resultado(), Banco(pasta_leva / "relicario.db", pasta)
    try:
        with lixeira.sessao():
            _enviar_lote(pasta.resolve(), pasta_leva, descartes, avisar, parar, lixeira, banco, r)
    except Exception as e:  # o que já foi enviado continua contado
        r.alerta = f"O envio parou por um erro. Reabra a pasta para conferir. Detalhe: {e}"
    finally:
        banco.fechar()
    return r


def _enviar_lote(pasta, pasta_leva, descartes, avisar, parar, lixeira, banco, r: Resultado):
    arquivos = banco.arquivos()
    try:
        lixeira.testar(pasta)
        livre = lixeira.estado(pasta).livre
    except (lixeira.LixeiraRecusou, lixeira.EnvioNaoConfirmado) as e:
        r.alerta = f"A lixeira não passou no teste, e nada foi enviado: {e}"
        return
    aptos = []
    for d in descartes:
        item = banco.descarte(d.id)
        if motivo := _conferir(pasta, d, item, arquivos):
            r.mantidos[arquivos[d.id][0]] = motivo
        else:
            aptos.append((d, item))
    precisa = sum(item[1] + FOLGA for _, item in aptos)
    if precisa > livre:
        r.alerta = (f"Os descartes ocupam {precisa / 1e6:.0f} MB e só cabem {livre / 1e6:.0f} MB na lixeira. "
                    "Nada foi enviado. Esvazie a lixeira ou aumente o limite dela.")
        return
    try:
        aptos = _baixar(pasta, aptos, parar, r.mantidos)
    except _Parou:
        r.interrompido = True
        return
    for feitos, (d, item) in enumerate(aptos):
        avisar(feitos, len(aptos))
        if parar():
            r.interrompido = True
            return
        arquivo, tamanho, _ = item
        caminho = pasta / arquivo
        if motivo := _conferir(pasta, d, banco.descarte(d.id), arquivos, baixado=True):  # de novo: o lote pode demorar
            r.mantidos[arquivo] = motivo
            continue
        envio = banco.iniciar_envio(d.id)
        try:
            destino = lixeira.enviar(caminho)
        except Exception as e:
            if caminho.exists():
                banco.cancelar_envio(envio)
                r.mantidos[arquivo] = str(e)
                continue
            banco.envio_incerto(envio)
            r.alerta = f"O lote parou. {arquivo} saiu da pasta e não foi localizado na lixeira. Detalhe: {e}"
            return
        banco.confirmar_envio(envio, str(destino))
        r.enviados += 1
        r.bytes += tamanho
        for m in miniaturas(pasta_leva / "miniaturas", d.id):
            try:
                m.unlink(missing_ok=True)
            except OSError:
                pass  # em uso: é só uma sobra na pasta de dados
    avisar(len(aptos), len(aptos))


def verificar_interrompidos(pasta: Path, pasta_leva: Path, lixeira=None) -> str:
    """Ao reabrir, resolve o envio que estava em andamento se o programa caiu. Devolve um aviso ou vazio.
    Repete o aviso até banco.aviso_dado()."""
    lixeira = lixeira or _lixeira()
    if lixeira is None or not (pasta_leva / "relicario.db").exists():
        return ""
    banco, sem_resposta = Banco(pasta_leva / "relicario.db", pasta), []
    try:
        for envio, arquivo, tamanho in banco.envios_em_andamento():
            caminho = pasta / arquivo
            if caminho.exists():
                banco.envio_sem_resposta(envio)
                continue
            try:
                with lixeira.sessao():
                    destino = lixeira.localizar(caminho, tamanho)
            except Exception:  # fica para a próxima abertura; não impede a revisão
                sem_resposta.append(arquivo)
                continue
            if destino:
                banco.confirmar_envio(envio, str(destino))
            else:
                banco.envio_incerto(envio)
        perdidos = banco.perdidos_sem_aviso()  # inclui os de um lote que parou com a janela fechando
    finally:
        banco.fechar()
    avisos = []
    if perdidos:
        avisos.append("O último envio foi interrompido, e estes arquivos não estão na pasta nem foram localizados "
                      f"na lixeira: {', '.join(perdidos)}.")
    if sem_resposta:
        avisos.append(f"Não foi possível conferir na lixeira: {', '.join(sem_resposta)}.")
    return " ".join(avisos)
