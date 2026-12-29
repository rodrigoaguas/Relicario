"""Pasta de dados do Relicário. Nada do programa é gravado na pasta das fotos."""
import hashlib
import os
import re
import sys
from pathlib import Path


def pasta_dados() -> Path:
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "Relicario"
    return Path.home() / ".local" / "share" / "Relicario"


def modelo_visual() -> Path:
    return pasta_dados() / "modelos" / "dinov2-small.onnx"


def modelo_yunet() -> Path:
    return pasta_dados() / "modelos" / "face_detection_yunet_2026may.onnx"


def modelo_landmarker() -> Path:
    return pasta_dados() / "modelos" / "face_landmarker.task"


def selo_lixeira() -> Path:
    """Gravado pela prova de limites da lixeira. Sem ele, nada é enviado."""
    return pasta_dados() / "prova" / "lixeira_aprovada.txt"


def pasta_leva(fotos: Path, soltas: bool = False) -> Path:
    """Cada pasta de fotos é uma leva. Mover ou renomear a pasta cria outra leva.
    soltas: a leva só do que está fora das subpastas, separada da leva da pasta inteira."""
    chave = os.path.normcase(fotos.resolve()) + ("|soltas" if soltas else "")  # "|" não existe em caminhos do Windows
    nome = re.sub(r"[^\w-]+", "_", fotos.resolve().name).strip("_")[:40] or "leva"
    nome += "_soltas" if soltas else ""
    return pasta_dados() / "levas" / f"{nome}-{hashlib.sha1(chave.encode('utf-8')).hexdigest()[:8]}"
