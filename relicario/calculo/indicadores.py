"""Indicadores técnicos: nitidez relativa, luz e resolução. Não recomendam uma foto."""
import json
from pathlib import Path

import cv2
import numpy as np

CONFIG = json.loads(Path(__file__).with_name("config_indicadores.json").read_text(encoding="utf-8"))
GRADE = 4


def laplaciano(cinza: np.ndarray) -> float:
    return float(cv2.Laplacian(cinza, cv2.CV_64F).var()) if cinza.size else 0.0


def area_mais_nitida(cinza: np.ndarray, grade: int = GRADE) -> float:
    h, w = cinza.shape
    return max(laplaciano(cinza[i * h // grade:(i + 1) * h // grade, j * w // grade:(j + 1) * w // grade])
               for i in range(grade) for j in range(grade))


def _miolo(caixa, W, H, recuo=0.15):
    x, y, w, h = caixa
    return (int(max(0, x + recuo * w)), int(max(0, y + recuo * h)),
            int(min(W, x + (1 - recuo) * w)), int(min(H, y + (1 - recuo) * h)))


def medir(rgb: np.ndarray, caixas: list, megapixels: float) -> dict:
    """rgb já reduzida; caixas dos rostos confirmados nela; megapixels da foto original."""
    H, W = rgb.shape[:2]
    cinza = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    faces = []
    for c in caixas:
        x0, y0, x1, y1 = _miolo(c, W, H)
        if x1 - x0 < 6 or y1 - y0 < 6:
            continue
        faces.append({"area": c[2] * c[3] / (W * H), "lado": round(min(c[2], c[3])),
                      "nitidez": laplaciano(cinza[y0:y1, x0:x1])})
    peq = cv2.resize(cinza, (W // 3, H // 3), interpolation=cv2.INTER_AREA)
    return {"mp": round(megapixels, 2), "rostos": faces, "area_nitida": area_mais_nitida(cinza),
            "luz": {"media": float(peq.mean() / 255), "estourado": float((peq >= 250).mean()),
                    "escuro": float((peq <= 5).mean())}}


def luz(m: dict, c: dict = CONFIG) -> str:
    L = m["luz"]
    if L["media"] < c["escura_media"] or L["escuro"] > c["escura_pixels"]:
        return "Escura"
    if L["estourado"] > c["estourada_pixels"] or L["media"] > c["estourada_media"]:
        return "Estourada"
    return ""


def niveis(grupo: list, medidas: dict, c: dict = CONFIG) -> dict:
    """Indicadores de cada foto do grupo. Nitidez em 3 níveis, relativa à mais nítida."""
    ms = {f: medidas[f] for f in grupo if f in medidas}
    if not ms:
        return {}
    maior = max([r["area"] for m in ms.values() for r in m["rostos"]] or [0])
    principais = {f: [r for r in m["rostos"] if maior and r["area"] >= c["rosto_principal_area_rel"] * maior
                      and r["lado"] >= c["rosto_lado_min"]] for f, m in ms.items()}
    por_rosto = all(principais.values())  # mesma régua para o grupo todo
    nit = {f: (np.mean([r["nitidez"] for r in principais[f]]) if por_rosto else ms[f]["area_nitida"])
           for f in ms}
    topo = max(nit.values()) or 1.0
    mps = [m["mp"] for m in ms.values()]
    dif_res = min(mps) < c["resolucao_dif_rel"] * max(mps)
    out = {}
    for f, m in ms.items():
        r = (nit[f] / topo) ** 0.5  # variância do laplaciano cresce com o quadrado da nitidez
        nivel = 3 if r >= c["nivel3_rel"] else 2 if r >= c["nivel2_rel"] else 1
        out[f] = {"nitidez": nivel if len(ms) > 1 else None, "razao": float(r), "base": "rostos" if por_rosto else "área mais nítida",
                  "luz": luz(m, c), "resolucao": (f"{m['mp']:.1f} MP".replace(".", ",") if dif_res else "")}
    return out
