"""Leitura de um vídeo: hora, duração e lugar gravados no MP4 ou MOV, e alguns quadros. Só lê."""
import re
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import BinaryIO

import cv2
import numpy as np
from PySide6.QtCore import QDateTime, QTimeZone

QUADROS = (0.1, 0.5, 0.9)  # partes da duração; o primeiro vira a miniatura
MAC = datetime(1904, 1, 1, tzinfo=timezone.utc)
UNIX = datetime(1970, 1, 1, tzinfo=timezone.utc)
NOME = re.compile(r"(?<!\d)(20\d\d)[-_.]?(\d\d)[-_.]?(\d\d)[-_. ]?(\d\d)[-_.]?(\d\d)[-_.]?(\d\d)")
# WhatsApp, Telegram e Signal: a data do nome é a de quem recebeu
MENSAGEIRO = re.compile(r"-WA\d+|whatsapp|^signal-|^video_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d", re.IGNORECASE)
DURACAO_MAXIMA = 24 * 3600  # acima disso, o número gravado no arquivo está errado


def _caixas(arq: BinaryIO, pos: int, fim: int) -> Iterator[tuple[bytes, int, int]]:
    """As caixas do MP4 entre pos e fim: (tipo, começo do conteúdo, fim)."""
    while pos + 8 <= fim:
        arq.seek(pos)
        cab = arq.read(16)
        n, cabeca = int.from_bytes(cab[:4]), 8
        if n == 1:
            n, cabeca = int.from_bytes(cab[8:16]), 16
        elif n == 0:
            n = fim - pos
        if n < cabeca or pos + n > fim:  # arquivo cortado ou fora do padrão
            return
        yield cab[4:8], pos + cabeca, pos + n
        pos += n


def _ler(arq: BinaryIO, a: int, b: int, maximo=4096) -> bytes:
    arq.seek(a)
    return arq.read(min(b - a, maximo))


def _mvhd(dados: bytes) -> tuple[datetime | None, float]:
    """(criação em UTC, duração em segundos)"""
    t = 8 if dados[:1] == b"\x01" else 4
    criacao, escala = int.from_bytes(dados[4:4 + t]), int.from_bytes(dados[4 + 2 * t:8 + 2 * t])
    bruta = dados[8 + 2 * t:8 + 3 * t]
    duracao = 0.0 if not escala or bruta == b"\xff" * t else int.from_bytes(bruta) / escala
    if duracao > DURACAO_MAXIMA:
        duracao = 0.0
    for origem in (MAC, UNIX):  # alguns aparelhos contam desde 1970
        try:
            hora = origem + timedelta(seconds=criacao)
        except OverflowError:
            continue
        if 2000 <= hora.year < 2100:
            return hora, duracao
    return None, duracao


def _coordenadas(texto: str) -> list[float] | None:
    """ISO 6709: +27.5916+086.5640+8850/"""
    m = re.match(r"([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)", texto)
    if not m:
        return None
    lat, lon = map(float, m.groups())
    return [lat, lon] if abs(lat) <= 90 and abs(lon) <= 180 and (lat, lon) != (0, 0) else None


def _chaves(arq: BinaryIO, a: int, b: int) -> dict[str, str]:
    """Os pares de nome e texto da caixa meta, como a Apple grava."""
    if _ler(arq, a, b, 8)[4:] != b"hdlr":
        a += 4  # no padrão ISO, a caixa começa com a versão
    partes = {tipo: (x, y) for tipo, x, y in _caixas(arq, a, b)}
    if b"keys" not in partes or b"ilst" not in partes:
        return {}
    x, y = partes[b"keys"]
    nomes = [_ler(arq, i, f).decode("utf-8", "replace") for _, i, f in _caixas(arq, x + 8, y)]
    valores = {}
    for tipo, x, y in _caixas(arq, *partes[b"ilst"]):
        k = int.from_bytes(tipo) - 1
        for dado, i, f in _caixas(arq, x, y):
            if dado == b"data" and 0 <= k < len(nomes):
                valores[nomes[k]] = _ler(arq, i + 8, f).decode("utf-8", "replace").strip(" \x00")
    return valores


def ler_dados(caminho: Path) -> dict:
    """criacao (UTC), duracao, gps, aparelho, local (hora local da Apple) e apple. O que falta fica nulo."""
    d = {"criacao": None, "duracao": 0.0, "gps": None, "aparelho": None, "local": None, "apple": False}
    with caminho.open("rb") as arq:
        fim = arq.seek(0, 2)
        for tipo, a, b in _caixas(arq, 0, fim):
            if tipo == b"ftyp":
                d["apple"] = _ler(arq, a, b, 4) == b"qt  "
            elif tipo == b"moov":
                for tipo, a, b in _caixas(arq, a, b):
                    if tipo == b"mvhd":
                        d["criacao"], d["duracao"] = _mvhd(_ler(arq, a, b))
                    elif tipo == b"udta":
                        for tipo, x, y in _caixas(arq, a, b):
                            if tipo == b"\xa9xyz":
                                d["gps"] = d["gps"] or _coordenadas(_ler(arq, x + 4, y).decode("ascii", "replace"))
                    elif tipo == b"meta":
                        c = _chaves(arq, a, b)
                        qt = "com.apple.quicktime."
                        d["gps"] = _coordenadas(c.get(qt + "location.ISO6709", "")) or d["gps"]
                        d["aparelho"] = f"{c.get(qt + 'make', '')} {c.get(qt + 'model', '')}".strip() or None
                        try:
                            d["local"] = datetime.fromisoformat(c.get(qt + "creationdate", "")).replace(tzinfo=None)
                        except ValueError:
                            pass
                break
    return d


def hora_de_inicio(nome: str, d: dict) -> datetime | None:
    """Hora local do começo da gravação. O fuso é o deste computador quando o arquivo só traz UTC."""
    if MENSAGEIRO.search(nome):  # recebido: a data é a do envio
        return None
    if d["local"]:
        return d["local"]
    if m := NOME.search(nome):
        try:
            hora = datetime(*map(int, m.groups()))
        except ValueError:
            pass
        else:  # o Pixel grava o nome em UTC
            return _local(hora.replace(tzinfo=timezone.utc)) if nome[:m.start()].upper().endswith("PXL_") else hora
    if d["criacao"] is None:
        return None
    # O iPhone grava a hora do começo; o Android, a do fim, quando fecha o arquivo.
    return _local(d["criacao"]) - (timedelta() if d["apple"] else timedelta(seconds=d["duracao"]))


def _local(hora: datetime) -> datetime:
    """No fuso deste computador. O astimezone do Python, no Windows, ignora o antigo horário de verão."""
    return QDateTime.fromSecsSinceEpoch(int(hora.timestamp()), QTimeZone.systemTimeZone()).toPython()


def quadros(caminho: Path, duracao: float) -> tuple[list[np.ndarray], float]:
    """(quadros RGB já na posição certa, duração em segundos)"""
    video = cv2.VideoCapture(str(caminho), cv2.CAP_FFMPEG)
    try:
        if not video.isOpened():
            raise ValueError("o vídeo não abre")
        por_segundo = video.get(cv2.CAP_PROP_FPS)
        if not duracao and por_segundo > 0:
            duracao = min(DURACAO_MAXIMA, max(0.0, video.get(cv2.CAP_PROP_FRAME_COUNT) / por_segundo))
        lidos = []
        for parte in QUADROS:
            video.set(cv2.CAP_PROP_POS_MSEC, parte * duracao * 1000)
            ok, q = video.read()
            if ok:
                lidos.append(cv2.cvtColor(q, cv2.COLOR_BGR2RGB))
    finally:
        video.release()
    if not lidos:
        raise ValueError("nenhum quadro do vídeo pôde ser lido")
    return lidos, duracao
