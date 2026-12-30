"""Vetores visuais (DINOv2 pequeno), no processador. Mesma matemática do protótipo: os pesos
do agrupamento foram calibrados com ela. Recebe imagens e devolve vetores; não grava nada."""
from pathlib import Path

import numpy as np
import onnxruntime

onnxruntime.disable_telemetry_events()  # no Windows; no Linux, relicario/__init__.py já a impediu

LADO_MAIOR_PX = 224
LOTE = 16
MEDIA = np.array([0.485, 0.456, 0.406], dtype=np.float32)
DESVIO = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def preparar(im) -> np.ndarray:
    """Imagem RGB inteira, sem recorte: proporção mantida, cada lado múltiplo de 14."""
    w, h = im.size
    escala = LADO_MAIOR_PX / max(w, h)
    nw = max(14, round(w * escala / 14) * 14)
    nh = max(14, round(h * escala / 14) * 14)
    im = im.resize((nw, nh), resample=3)  # bicúbica
    return para_entrada(np.asarray(im))


def para_entrada(rgb: np.ndarray) -> np.ndarray:
    """Imagem RGB de 0 a 255, com lados múltiplos de 14, para o formato do modelo (C, H, W)."""
    return ((rgb.astype(np.float32) / 255.0 - MEDIA) / DESVIO).transpose(2, 0, 1)


def normalizar(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v, axis=1, keepdims=True)


class Executor:
    def __init__(self, arquivo_modelo: Path, threads: int = 0):
        """threads: 0 usa todos os núcleos."""
        opcoes = onnxruntime.SessionOptions()
        opcoes.intra_op_num_threads = threads
        self.sessao = onnxruntime.InferenceSession(arquivo_modelo, opcoes, providers=["CPUExecutionProvider"])

    def rodar(self, x: np.ndarray):
        """x: N, C, H, W, já preparado. Devolve (cls, média dos patches), N vetores cada."""
        cls, patch = [], []
        for i in range(0, len(x), LOTE):
            saida = self.sessao.run(["last_hidden_state"], {"pixel_values": x[i:i + LOTE]})[0]
            cls.append(saida[:, 0])
            patch.append(saida[:, 1:].mean(axis=1))
        return np.concatenate(cls), np.concatenate(patch)
