"""Ensaio da tela "Por onde começar": quais pastas do acervo têm mais chance de render uma boa limpeza.

Só usa nome, tamanho e data dos arquivos. Não abre nem baixa nenhum, não grava nada e não consulta o que já foi revisado.
Cada pasta com nome de ano vira várias linhas: uma por pasta dentro dela e uma para as fotos soltas.
Uso: python -m prova.por_onde_comecar [PASTA]   (sem PASTA, abre uma janela para escolher)
"""
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

from relicario.leva.inventario import EXTENSOES_FOTO, EXTENSOES_VIDEO, PELA_EXTENSAO
from relicario.leva.video import MENSAGEIRO, hora_de_inicio

ANO = re.compile(r"(19|20)\d\d")
CAPTURA = re.compile(r"screen ?-?_?shot|captura[ _]de[ _]tela", re.IGNORECASE)
COPIA = re.compile(r"(\s*\(\d+\)|\s*[-_]\s*(c[óo]pia|copy))+$", re.IGNORECASE)
REVISAVEIS = {e for e, f in PELA_EXTENSAO.items() if f != "HEIC"} | {".png"}
SEM_DADOS = {"local": None, "criacao": None}  # só o nome: o resto exigiria abrir o arquivo

SEGUIDAS = timedelta(minutes=1)
MULTIDAO = 20      # mais fotos que isso com data de modificação no mesmo minuto: é a data de uma cópia, não da foto
FOLGA = 10         # somada ao total de cada pasta, para poucas fotos seguidas não valerem nota alta
POUCOS = 30
DESTAQUE = 0.7     # nota a partir da qual o aspecto aparece como motivo
# aspecto: (peso, proporção que já vale nota máxima, motivo). Sem proporção, a nota é relativa às maiores pastas.
ASPECTOS = {
    "seguidas": (3, 0.6, "Muitas fotos seguidas"),
    "tamanho": (3, None, "Pasta grande"),
    "videos": (2, None, "Vídeos pesados"),
    "copias": (2, 0.2, "Prováveis cópias"),
    "recebidos": (1, 0.5, "Muitas capturas de tela ou WhatsApp"),
}


@dataclass
class Arquivo:
    nome: str
    tamanho: int
    modificado: datetime

    @property
    def extensao(self) -> str:
        return os.path.splitext(self.nome)[1].lower()


@dataclass
class Linha:
    nome: str
    ano: int | None
    arquivos: list[Arquivo] = field(default_factory=list)

    def medir(self):
        itens = [a for a in self.arquivos if a.extensao in REVISAVEIS]
        self.fora = len(self.arquivos) - len(itens)
        videos = [a for a in itens if a.extensao in EXTENSOES_VIDEO]
        self.total, self.n_videos, self.n_fotos = len(itens), len(videos), len(itens) - len(videos)
        recebidos = [a for a in itens if MENSAGEIRO.search(a.nome) or CAPTURA.search(a.nome)]
        ids = {id(a) for a in recebidos}
        da_camera = [a for a in itens if a.extensao not in EXTENSOES_VIDEO and id(a) not in ids]
        horas = self._horas(da_camera)
        perto = sum(b - a < SEGUIDAS for a, b in zip(horas, horas[1:]))
        self.sem_data = len(horas) < len(da_camera) / 2
        self.parte_seguidas = perto / len(horas) if horas and not self.sem_data else None
        iguais = Counter((COPIA.sub("", os.path.splitext(a.nome)[0]).lower(), a.extensao, a.tamanho) for a in itens)
        n = max(1, len(itens)) + FOLGA
        self.valores = {
            "seguidas": None if self.sem_data else perto / (len(horas) + FOLGA),
            "tamanho": sum(a.tamanho for a in itens),
            "videos": sum(a.tamanho for a in videos),
            "copias": (len(itens) - len(iguais)) / n,
            "recebidos": len(recebidos) / n,
        }

    def _horas(self, fotos: list[Arquivo]) -> list[datetime]:
        """Em ordem, só as confiáveis: a do nome ou, sem ela, a de modificação, se parecer a da foto."""
        do_nome = [hora_de_inicio(a.nome, SEM_DADOS) for a in fotos]
        resto = [a.modificado for a, h in zip(fotos, do_nome) if h is None]
        por_minuto = Counter(h.replace(second=0, microsecond=0) for h in resto)
        boas = [h for h in resto if por_minuto[h.replace(second=0, microsecond=0)] <= MULTIDAO and self.ano in (None, h.year)]
        return sorted([h for h in do_nome if h] + boas)


class Acervo:
    def __init__(self, raiz: Path):
        self.linhas: list[Linha] = []
        self.sem_acesso = 0
        self._abrir(raiz, "", None)
        for x in self.linhas:
            x.medir()

    def _listar(self, pasta: str) -> tuple[list[os.DirEntry], list[Arquivo]]:
        pastas, arquivos = [], []
        try:
            with os.scandir(pasta) as entradas:
                for e in entradas:
                    try:
                        if e.is_symlink() or e.is_junction():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            pastas.append(e)
                        elif os.path.splitext(e.name)[1].lower() in EXTENSOES_FOTO | EXTENSOES_VIDEO:
                            st = e.stat(follow_symlinks=False)  # vem da lista da pasta: o arquivo não é aberto
                            arquivos.append(Arquivo(e.name, st.st_size, datetime.fromtimestamp(st.st_mtime)))
                    except (OSError, ValueError, OverflowError):
                        self.sem_acesso += 1
        except OSError:
            self.sem_acesso += 1
        return sorted(pastas, key=lambda e: e.name.lower()), arquivos

    def _abrir(self, pasta, nome: str, ano: int | None):
        """A pasta escolhida, as de ano e as que contêm pastas de ano se dividem em linhas."""
        pastas, arquivos = self._listar(pasta)
        if arquivos:
            self.linhas.append(Linha(f"{nome}(soltas)", ano, arquivos))
        for p in pastas:
            deste = int(p.name) if ANO.fullmatch(p.name) else None
            dentro, _ = ([], None) if deste else self._listar(p.path)
            if deste or any(ANO.fullmatch(d.name) for d in dentro):
                self._abrir(p.path, f"{nome}{p.name}/", deste)
            else:
                linha = Linha(f"{nome}{p.name}", ano)
                self._juntar(p.path, linha)
                if linha.arquivos:
                    self.linhas.append(linha)

    def _juntar(self, pasta: str, linha: Linha):
        pastas, arquivos = self._listar(pasta)
        linha.arquivos += arquivos
        for p in pastas:
            self._juntar(p.path, linha)


def pontuar(linhas: list[Linha]):
    """Põe em cada linha a nota, os motivos e as bolas, e deixa a lista em ordem."""
    for x in linhas:
        x.notas = {}
    for aspecto, (_, cheia, _) in ASPECTOS.items():
        valores = sorted(x.valores[aspecto] for x in linhas if x.valores[aspecto] is not None)
        if cheia is None:  # as 10% maiores valem nota máxima: uma pasta enorme não apaga as outras
            cheia = valores[int(0.9 * (len(valores) - 1))] or valores[-1] or 1
            grau = 0.5
        else:
            grau = 1
        meio = median(valores) if valores else 0
        for x in linhas:
            v = x.valores[aspecto]
            x.notas[aspecto] = min(1.0, (meio if v is None else v) / cheia) ** grau
    for x in linhas:
        x.nota = sum(ASPECTOS[a][0] * n for a, n in x.notas.items())
        fortes = sorted((a for a, n in x.notas.items() if n >= DESTAQUE and x.valores[a] is not None),
                        key=lambda a: -ASPECTOS[a][0] * x.notas[a])
        x.motivos = [ASPECTOS[a][2] for a in fortes] or ["Poucos arquivos" if x.total < POUCOS else "Nada se destaca"]
        if x.sem_data and x.n_fotos:
            x.motivos.append("(datas pouco confiáveis)")
    linhas.sort(key=lambda x: -x.nota)
    for k, x in enumerate(linhas):
        x.bolas = 5 - 5 * k // len(linhas)


# ---- apresentação ----

def espaco(b: float) -> str:
    return (f"{b / 1e9:.1f} GB" if b >= 1e9 else f"{b / 1e6:.0f} MB" if b >= 1e6 else "< 1 MB").replace(".", ",")


def curto(nome: str, largura: int) -> str:
    """Corta no meio: o ano e o fim do nome continuam à vista."""
    return nome if len(nome) <= largura else f"{nome[:largura // 2]}…{nome[-(largura - largura // 2 - 1):]}"


def mostrar(raiz: Path, acervo: Acervo):
    linhas = [x for x in acervo.linhas if x.total]
    print(f"\nPOR ONDE COMEÇAR: {raiz}")
    print("Só nomes, tamanhos e datas. Nenhum arquivo foi aberto nem baixado.")
    if not linhas:
        print("\nNão há fotos nem vídeos que o programa possa revisar nesta pasta.\n")
        return
    pontuar(linhas)
    print(f"{len(linhas)} {'pasta' if len(linhas) == 1 else 'pastas'}, {sum(x.total for x in linhas)} fotos e vídeos.")
    if len(linhas) < 5:
        print("São poucas pastas: as bolas só dizem a ordem entre elas.")
    antes = None
    for x in linhas:
        if x.bolas != antes:
            print(f"\n\n{'●' * x.bolas}{'○' * (5 - x.bolas)}")
            print(f"  {'Pasta':<40}{'Fotos':>7}{'Vídeos':>8}{'Tamanho':>10}{'Seguidas':>10}   Por quê")
            antes = x.bolas
        seguidas = "?" if x.sem_data else "-" if x.parte_seguidas is None else f"{100 * x.parte_seguidas:.0f}%"
        print(f"  {curto(x.nome, 38):<40}{x.n_fotos:>7}{x.n_videos:>8}{espaco(x.valores['tamanho']):>10}"
              f"{seguidas:>10}   {' · '.join(x.motivos)}")
    print("\n\nComo ler")
    print("  ●●●●● é a quinta parte das pastas com mais chance de render uma boa limpeza; ●○○○○, a com menos.")
    print("  Seguidas: fotos da câmera tiradas a menos de 1 minuto da anterior. \"?\": as datas não são confiáveis.")
    print("  Pesos: fotos seguidas 3, tamanho 3, vídeos 2, prováveis cópias 2, capturas de tela e WhatsApp 1.")
    if fora := sum(x.fora for x in acervo.linhas):
        print(f"  Fora da conta: {fora} em formatos que o programa ainda não revisa, como HEIC.")
    if acervo.sem_acesso:
        print(f"  Sem acesso: {acervo.sem_acesso} pastas ou arquivos.")
    print()


def escolher() -> Path | None:
    from PySide6.QtWidgets import QApplication, QFileDialog
    _app = QApplication([])
    pasta = QFileDialog.getExistingDirectory(None, "Escolha a pasta do acervo")
    return Path(pasta) if pasta else None


def main():
    if len(sys.argv) > 2:
        sys.exit(f"{__doc__}\nSe o caminho tem espaços, coloque-o entre aspas.")
    raiz = Path(sys.argv[1]) if len(sys.argv) == 2 else escolher()
    if raiz is None:
        sys.exit("Nenhuma pasta escolhida.")
    if not raiz.is_dir():
        sys.exit(f"Esta pasta não existe: {raiz}")
    sys.stdout.reconfigure(errors="replace")
    mostrar(raiz, Acervo(raiz))


if __name__ == "__main__":
    main()
