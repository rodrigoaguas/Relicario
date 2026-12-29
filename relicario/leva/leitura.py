"""Uma leitura só de cada foto ou vídeo: medidas, vetores e miniaturas. Roda em processos separados."""
import math
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from relicario.calculo import composicao, indicadores, vetores
from relicario.calculo.imagem import reduzir
from relicario.calculo.rostos import Rostos
from relicario.caminhos import modelo_landmarker, modelo_visual, modelo_yunet
from relicario.leva import video

LADO = 1600      # todas as medidas, menos a do modelo visual, e a miniatura grande
LADO_MINI = 360
IFD_EXIF, IFD_GPS = 0x8769, 0x8825

_modelos = None


def preparar_processo(threads: int):
    """Carrega os modelos uma vez por processo."""
    global _modelos
    cv2.setNumThreads(threads)
    _modelos = (vetores.Executor(modelo_visual(), threads),
                Rostos(modelo_yunet().read_bytes(), modelo_landmarker().read_bytes()))


def _texto(v) -> str | None:
    return str(v).strip(" \x00") or None if v is not None else None


def _numero(v) -> float | None:
    try:
        n = float(v)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return n if math.isfinite(n) else None


def _graus(v, ref) -> float:
    g = float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
    return -g if ref in ("S", "W") else g


def _gps(g) -> list[float] | None:
    try:
        lat, lon = _graus(g[2], g.get(1, "N")), _graus(g[4], g.get(3, "E"))
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError):
        return None
    return [lat, lon] if math.isfinite(lat) and math.isfinite(lon) and (lat, lon) != (0, 0) else None


def ler_hora(texto: str | None, subseg: str | None = None) -> datetime | None:
    if not texto:
        return None
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y:%m:%d"):
        try:
            t = datetime.strptime(texto[:19], fmt)
        except ValueError:
            continue
        return t + timedelta(seconds=float("0." + subseg)) if subseg and subseg.isdecimal() else t
    return None


def _dados_exif(exif) -> dict:
    x = exif.get_ifd(IFD_EXIF)
    aparelho = f"{_texto(exif.get(0x010F)) or ''} {_texto(exif.get(0x0110)) or ''}".strip()
    hora = ler_hora(_texto(x.get(0x9003)), _texto(x.get(0x9291)))  # só a hora da captura é confiável
    return {"hora": hora.isoformat() if hora else None, "gps": _gps(exif.get_ifd(IFD_GPS)),
            "aparelho": aparelho or None, "zoom": _numero(x.get(0xA404)), "focal35": _numero(x.get(0xA405))}


def _para_o_modelo(conteudo: bytes) -> np.ndarray:
    """O modelo visual mantém a redução própria do protótipo, com que foi calibrado."""
    lado = 2 * vetores.LADO_MAIOR_PX
    with Image.open(BytesIO(conteudo)) as im:
        if im.format == "JPEG":
            im.draft("RGB", (lado, lado))
        im = ImageOps.exif_transpose(im).convert("RGB")
    return _reduzir_e_preparar(im)


def _reduzir_e_preparar(im: Image.Image) -> np.ndarray:
    im.thumbnail((2 * vetores.LADO_MAIOR_PX,) * 2, Image.Resampling.LANCZOS)
    return vetores.preparar(im)


def _gravar_miniatura(im: Image.Image, destino: Path):
    parcial = destino.with_suffix(".parcial")
    im.save(parcial, "JPEG", quality=90)
    parcial.replace(destino)


def _gravar_miniaturas(im: Image.Image, pasta: Path, id_: str):
    grande, mini = miniaturas(pasta, id_)
    _gravar_miniatura(im, grande)
    im.thumbnail((LADO_MINI, LADO_MINI), Image.Resampling.LANCZOS)
    _gravar_miniatura(im, mini)


def miniaturas(pasta: Path, id_: str) -> tuple[Path, Path]:
    return pasta / "grande" / f"{id_}.jpg", pasta / "mini" / f"{id_}.jpg"


def medir_foto(caminho: Path, id_: str, pasta_miniaturas: Path) -> tuple[dict, dict, dict]:
    """Devolve (medidas, vetores, pontos do fundo) e grava as duas miniaturas."""
    executor, rostos = _modelos
    conteudo = caminho.read_bytes()
    with Image.open(BytesIO(conteudo)) as im:
        medidas = _dados_exif(im.getexif())
        original = ImageOps.exif_transpose(im).convert("RGB")
    rgb = reduzir(np.asarray(original), LADO)
    caixas = rostos.confirmados(rgb)
    princ = composicao.principais(caixas)
    cls, patch = executor.rodar(_para_o_modelo(conteudo)[None])
    pessoas = np.zeros((0, cls.shape[1]), np.float32)
    if princ:
        pessoas, _ = executor.rodar(np.stack(
            [vetores.para_entrada(composicao.recorte_pessoa(rgb, c)) for c in princ]))
    if not all(np.isfinite(v).all() for v in (cls, patch, pessoas)):
        raise ValueError("vetor inválido")
    w, h = original.size
    medidas.update(largura=w, altura=h, vertical=rgb.shape[0] > rgb.shape[1], rostos=caixas, principais=princ,
                   indicadores=indicadores.medir(rgb, caixas, w * h / 1e6))
    _gravar_miniaturas(original if max(w, h) <= LADO else Image.fromarray(rgb), pasta_miniaturas, id_)  # sem ampliar
    norm = vetores.normalizar
    return (medidas, {"cls": norm(cls)[0], "patch": norm(patch)[0], "pessoas": norm(pessoas)},
            composicao.pontos_do_fundo(rgb, caixas))


def medir_video(caminho: Path, id_: str, pasta_miniaturas: Path) -> tuple[dict, dict, dict]:
    """Como medir_foto. Os vetores são um por quadro, e não há pontos do fundo."""
    dados = video.ler_dados(caminho)
    hora = video.hora_de_inicio(caminho.name, dados)
    quadros, duracao = video.quadros(caminho, dados["duracao"])
    cls, patch = _modelos[0].rodar(np.stack([_reduzir_e_preparar(Image.fromarray(q)) for q in quadros]))
    if not (np.isfinite(cls).all() and np.isfinite(patch).all()):
        raise ValueError("vetor inválido")
    h, w = quadros[0].shape[:2]
    medidas = {"hora": hora.isoformat() if hora else None, "gps": dados["gps"], "aparelho": dados["aparelho"],
               "duracao": duracao, "largura": w, "altura": h}
    _gravar_miniaturas(Image.fromarray(quadros[0] if max(w, h) <= LADO else reduzir(quadros[0], LADO)), pasta_miniaturas, id_)
    return medidas, {"cls": vetores.normalizar(cls), "patch": vetores.normalizar(patch)}, {}


def reler_pontos(caminho: Path, _id: str, caixas: list) -> dict:
    """Só para comparar uma foto nova com uma vizinha já analisada."""
    with Image.open(caminho) as im:
        rgb = reduzir(np.asarray(ImageOps.exif_transpose(im).convert("RGB")), LADO)
    return composicao.pontos_do_fundo(rgb, caixas)
