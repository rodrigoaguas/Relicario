"""Confirma um rosto com os modelos do MediaPipe (face_landmarker.task), abertos pelo OpenCV.

A biblioteca MediaPipe não é usada porque envia métricas de uso (docs/decisoes.md). Os passos dela são
repetidos aqui: achar o rosto no recorte, endireitá-lo pelos olhos e medir a presença."""
import io
import zipfile

import cv2
import numpy as np

LADO_DETECTOR, LADO_PONTOS = 128, 256
DETECCAO_MIN, PRESENCA_MIN = 0.3, 0.5  # os limites com que o agrupamento foi calibrado
SOBREPOSICAO = 0.3
MARGEM = 1.5
# Centros das 896 caixas do detector: grade de 16x16 com 2 em cada ponto e de 8x8 com 6.
CENTROS = np.array([((x + .5) / n, (y + .5) / n) for n, vezes in ((16, 2), (8, 6))
                    for y in range(n) for x in range(n) for _ in range(vezes)], np.float32)


def _chance(v):
    return 1 / (1 + np.exp(-np.clip(v, -60, 60)))


def _recortar(im: np.ndarray, centro, lado: float, angulo: float, saida: int) -> np.ndarray:
    origem = cv2.boxPoints(((float(centro[0]), float(centro[1])), (lado, lado), float(np.degrees(angulo))))
    destino = np.float32([[0, saida], [0, 0], [saida, 0], [saida, saida]])
    m = cv2.getPerspectiveTransform(origem, destino)
    return cv2.warpPerspective(im, m, (saida, saida), flags=cv2.INTER_LINEAR).astype(np.float32)


class Confirmador:
    def __init__(self, landmarker: bytes):
        with zipfile.ZipFile(io.BytesIO(landmarker)) as z:
            self.detector, self.pontos = (cv2.dnn.readNetFromTFLite(np.frombuffer(z.read(n), np.uint8))
                                          for n in ("face_detector.tflite", "face_landmarks_detector.tflite"))

    def _achar(self, im: np.ndarray):
        """(caixa, olhos) do rosto mais provável, de 0 a 1, ou nulo."""
        n = im.shape[0]
        x = _recortar(im, (n / 2, n / 2), n, 0, LADO_DETECTOR) / 127.5 - 1
        self.detector.setInput(x.transpose(2, 0, 1)[None])
        caixas, notas = self.detector.forward(("regressors", "classificators"))
        chance = _chance(notas[0, :, 0])
        bons = np.flatnonzero(chance >= DETECCAO_MIN)
        if not len(bons):
            return None
        chance, r = chance[bons], caixas[0, bons] / LADO_DETECTOR
        centro, tamanho = r[:, :2] + CENTROS[bons], r[:, 2:4]
        olhos = r[:, 4:8].reshape(-1, 2, 2) + CENTROS[bons][:, None]
        c = np.hstack([centro - tamanho / 2, centro + tamanho / 2])
        m = int(chance.argmax())
        comum = np.clip(np.minimum(c[:, 2:], c[m, 2:]) - np.maximum(c[:, :2], c[m, :2]), 0, None).prod(axis=1)
        juntas = comum / (tamanho.prod(axis=1) + tamanho[m].prod() - comum) > SOBREPOSICAO
        peso = chance[juntas] / chance[juntas].sum()  # média das caixas do mesmo rosto
        return np.tensordot(peso, c[juntas], 1), np.tensordot(peso, olhos[juntas], 1)

    def confirma(self, im: np.ndarray) -> bool:
        return self.presenca(im) >= PRESENCA_MIN

    def presenca(self, im: np.ndarray) -> float:
        """im: recorte RGB quadrado. Chance de haver um rosto, de 0 a 1."""
        achado = self._achar(im)
        if achado is None:
            return 0.0
        caixa, (olho_a, olho_b) = achado
        n = im.shape[0]
        angulo = np.arctan2(olho_b[1] - olho_a[1], olho_b[0] - olho_a[0])
        lado = float((caixa[2:] - caixa[:2]).max() * n * MARGEM)
        x = _recortar(im, (caixa[:2] + caixa[2:]) / 2 * n, lado, angulo, LADO_PONTOS) / 255
        self.pontos.setInput(x.transpose(2, 0, 1)[None])
        return float(_chance(self.pontos.forward("Identity_1").ravel()[0]))
