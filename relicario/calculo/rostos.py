"""Rostos confirmados: o YuNet encontra e o MediaPipe confirma. Sem nome nem identidade."""
import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from relicario.calculo.imagem import recorte_quadrado

LADO_RECORTE = 512  # rosto recortado e ampliado para a confirmação
SCORE_MIN_ROSTO = 0.6


class Rostos:
    """Recebe o conteúdo dos modelos, e não os caminhos: o OpenCV falha com acentos no Windows."""

    def __init__(self, yunet: bytes, landmarker: bytes):
        self.detector = cv2.FaceDetectorYN.create(
            "onnx", np.frombuffer(yunet, np.uint8), np.empty(0, np.uint8), (320, 320),
            score_threshold=SCORE_MIN_ROSTO, nms_threshold=0.3, top_k=50)
        self.confirmador = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=landmarker), output_face_blendshapes=True,
            num_faces=1, output_facial_transformation_matrixes=True, min_face_detection_confidence=0.3))

    def confirmados(self, rgb: np.ndarray) -> list[tuple[float, float, float, float]]:
        """Caixas (x, y, largura, altura) na imagem recebida, que já vem reduzida."""
        self.detector.setInputSize((rgb.shape[1], rgb.shape[0]))
        _, achados = self.detector.detect(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        caixas = [tuple(float(v) for v in f[:4]) for f in (achados if achados is not None else [])]
        return [c for c in caixas if self._confirma(rgb, c)]

    def _confirma(self, rgb: np.ndarray, caixa) -> bool:
        x, y, w, h = caixa
        recorte = recorte_quadrado(rgb, x + w / 2, y + h / 2, 2.0 * max(w, h))
        recorte = cv2.resize(recorte, (LADO_RECORTE, LADO_RECORTE), interpolation=cv2.INTER_CUBIC)
        imagem = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(recorte))
        return bool(self.confirmador.detect(imagem).face_blendshapes)
