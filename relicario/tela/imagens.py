"""Leitura das imagens fora da tela, com as mais recentes guardadas na memória. Só lê."""
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QImage, QImageReader

from relicario.leva.nuvem import so_na_nuvem

GUARDAR = {"original": 4, "grande": 24, "mini": 500}
LADO_MINI = 240
MEMORIA_MB = 1024  # o limite de fábrica do Qt (256) recusa fotos de 108 MP


def ler(caminho: Path, lado: int | None = None) -> QImage:
    """Imagem nula quando o arquivo não abre."""
    leitor = QImageReader(str(caminho))
    leitor.setAutoTransform(True)  # orientação do EXIF
    if lado and leitor.size().isValid():
        leitor.setScaledSize(leitor.size().scaled(lado, lado, Qt.AspectRatioMode.KeepAspectRatio))
    im = leitor.read()
    return im if im.isNull() else im.convertToFormat(QImage.Format.Format_RGB32)


class _Avisos(QObject):
    pronta = Signal(object, QImage)


class _Leitura(QRunnable):
    def __init__(self, avisos: _Avisos, chave: tuple[str, str], caminho: Path):
        super().__init__()
        self.avisos, self.chave, self.caminho = avisos, chave, caminho

    def run(self):
        try:
            distante = self.chave[0] == "original" and so_na_nuvem(self.caminho.stat())  # abrir baixaria sem licença
        except OSError:
            distante = True
        self.avisos.pronta.emit(self.chave, QImage() if distante else ler(self.caminho, LADO_MINI if self.chave[0] == "mini" else None))


class Imagens(QObject):
    """Chave: (tipo, id do item). Tipos: original, grande e mini."""
    chegou = Signal(object)

    def __init__(self, caminhos):
        """caminhos(tipo, id) devolve o arquivo."""
        super().__init__()
        QImageReader.setAllocationLimit(MEMORIA_MB)
        self.caminhos, self.memoria, self.pedidas = caminhos, {}, set()
        self.fila = QThreadPool()
        self.avisos = _Avisos()
        self.avisos.pronta.connect(self._guardar)

    def pegar(self, tipo: str, id_: str) -> QImage | None:
        """Nulo enquanto não chega. O sinal chegou avisa."""
        chave = (tipo, id_)
        if chave in self.memoria:
            self.memoria[chave] = self.memoria.pop(chave)  # usada por último
            return self.memoria[chave]
        if chave not in self.pedidas:
            self.pedidas.add(chave)
            self.fila.start(_Leitura(self.avisos, chave, self.caminhos(tipo, id_)), 0 if tipo == "mini" else 1)
        return None

    def _guardar(self, chave, im: QImage):
        self.pedidas.discard(chave)
        self.memoria[chave] = im
        for c in [c for c in self.memoria if c[0] == chave[0]][:-GUARDAR[chave[0]]]:
            del self.memoria[c]
        self.chegou.emit(chave)

    def encerrar(self):
        self.fila.clear()
        self.fila.waitForDone()


def tamanho_ajustado(original: QSize, area: QSize) -> QSize:
    return original.scaled(area, Qt.AspectRatioMode.KeepAspectRatio)
