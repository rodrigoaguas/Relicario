"""Reduções de imagem compartilhadas pelos cálculos."""
import cv2
import numpy as np


def reduzir(a: np.ndarray, lado: int) -> np.ndarray:
    """Leva o lado maior a `lado`. Imagem menor é ampliada: todas são medidas no mesmo tamanho."""
    h, w = a.shape[:2]
    e = lado / max(h, w)
    return cv2.resize(a, (round(w * e), round(h * e)),
                      interpolation=cv2.INTER_AREA if e < 1 else cv2.INTER_CUBIC)


def recorte_quadrado(rgb: np.ndarray, cx, cy, lado) -> np.ndarray:
    """Recorte quadrado centrado, com preenchimento preto onde passa da borda."""
    h, w = rgb.shape[:2]
    x0, y0 = int(round(cx - lado / 2)), int(round(cy - lado / 2))
    x1, y1 = x0 + int(lado), y0 + int(lado)
    saida = np.zeros((y1 - y0, x1 - x0, 3), dtype=rgb.dtype)
    sx0, sy0, sx1, sy1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    if sx1 > sx0 and sy1 > sy0:
        saida[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = rgb[sy0:sy1, sx0:sx1]
    return saida
