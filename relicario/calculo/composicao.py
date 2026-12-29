"""Composição e pessoas: medidas para saber se duas fotos são tentativas da mesma foto."""
import cv2
import numpy as np

from relicario.calculo.imagem import reduzir

LADO_SIFT = 1024
PONTOS_SIFT = 1500
VIZINHOS = 6            # compara cada foto com até 6 anteriores do mesmo aparelho...
JANELA_MIN = 15         # ...dentro de 15 minutos
JANELA_CRUZADA_S = 120  # entre aparelhos diferentes: até 2 minutos
PRINCIPAL_AREA_REL = 0.25
LADO_MIN_PESSOA = 24


def principais(caixas: list) -> list:
    """Sem os desconhecidos ao fundo, muito menores que o maior rosto."""
    maior = max([w * h for (_, _, w, h) in caixas] or [0])
    return [c for c in caixas if c[2] * c[3] >= PRINCIPAL_AREA_REL * maior and min(c[2], c[3]) >= LADO_MIN_PESSOA]


def recorte_pessoa(rgb: np.ndarray, caixa) -> np.ndarray:
    """Rosto + tronco, quadrado com preenchimento, 224 px."""
    x, y, w, h = caixa
    H, W = rgb.shape[:2]
    x0, x1 = int(x - 0.6 * w), int(x + 1.6 * w)
    y0, y1 = int(y - 0.4 * h), int(y + 3.0 * h)
    lado = max(x1 - x0, y1 - y0)
    tela = np.zeros((lado, lado, 3), np.uint8)
    sx0, sy0, sx1, sy1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if sx1 > sx0 and sy1 > sy0:
        ox, oy = (lado - (x1 - x0)) // 2, (lado - (y1 - y0)) // 2
        tela[oy + sy0 - y0:oy + sy1 - y0, ox + sx0 - x0:ox + sx1 - x0] = rgb[sy0:sy1, sx0:sx1]
    return cv2.resize(tela, (224, 224), interpolation=cv2.INTER_AREA)


def pontos_do_fundo(rgb: np.ndarray, caixas: list) -> dict:
    """Pontos SIFT fora dos rostos e corpos. Os descritores do OpenCV são inteiros de 0 a 255."""
    cinza = cv2.cvtColor(reduzir(rgb, LADO_SIFT), cv2.COLOR_RGB2GRAY)
    e = cinza.shape[1] / rgb.shape[1]
    mascara = np.full(cinza.shape, 255, np.uint8)
    for (x, y, w, h) in caixas:
        cv2.rectangle(mascara, (int((x - 0.6 * w) * e), int((y - 0.4 * h) * e)),
                      (int((x + 1.6 * w) * e), int((y + 3.0 * h) * e)), 0, -1)
    kp, des = cv2.SIFT_create(nfeatures=PONTOS_SIFT).detectAndCompute(cinza, mascara)
    return {"pts": np.float32([k.pt for k in kp]).reshape(-1, 2),
            "des": np.zeros((0, 128), np.uint8) if des is None else des.astype(np.uint8),
            "forma": np.int32(cinza.shape)}


def comparar(a: dict, b: dict) -> dict:
    """Quanto o fundo de duas fotos se alinha: pontos, aproximação, deslocamento e giro."""
    n_min = min(len(a["pts"]), len(b["pts"]))
    base = {"kp_min": n_min, "alinhados": 0, "escala": None, "desloc": None, "giro": None}
    if n_min < 8:
        return base
    pares = cv2.BFMatcher(cv2.NORM_L2).knnMatch(a["des"].astype(np.float32), b["des"].astype(np.float32), k=2)
    bons = [m for m, *r in pares if r and m.distance < 0.75 * r[0].distance]
    if len(bons) < 6:
        return base
    pa = np.float32([a["pts"][m.queryIdx] for m in bons])
    pb = np.float32([b["pts"][m.trainIdx] for m in bons])
    M, inl = cv2.estimateAffinePartial2D(pa, pb, method=cv2.RANSAC, ransacReprojThreshold=8.0)
    if M is None:
        return base
    (ha, wa), (hb, wb) = a["forma"].tolist(), b["forma"].tolist()
    nx, ny = M @ np.array([wa / 2, ha / 2, 1.0])  # para onde vai o centro da imagem
    base.update({"alinhados": int(inl.sum()), "escala": float(np.hypot(M[0, 0], M[1, 0])),
                 "giro": float(np.degrees(np.arctan2(M[1, 0], M[0, 0]))),
                 "desloc": float(np.hypot(nx - wb / 2, ny - hb / 2) / float(np.hypot(ha, wa)))})
    return base


def pares_proximos(horas: dict, aparelhos: dict) -> list[dict]:
    """Pares (a, b) a comparar, com a antes de b. Só entram fotos com hora confiável."""
    seq = sorted((t, f) for f, t in horas.items() if t)
    pares = []
    for i, (ti, fi) in enumerate(seq):
        anteriores_mesmo = 0
        for tj, fj in reversed(seq[:i]):
            dt = (ti - tj).total_seconds()
            mesmo = aparelhos[fi] == aparelhos[fj]
            if dt > JANELA_MIN * 60:
                break
            if mesmo:
                if anteriores_mesmo >= VIZINHOS:
                    continue
                anteriores_mesmo += 1
            elif dt > JANELA_CRUZADA_S:
                continue
            pares.append({"a": fj, "b": fi, "dt": dt, "mesmo_aparelho": mesmo})
    return pares
