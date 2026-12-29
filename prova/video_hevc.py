"""Gera um vídeo HEVC sintético (1080p, 30 qps, com som): o Qt grava em H.264 e o Windows converte.
Uso: python -m prova.video_hevc DESTINO.mp4"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PySide6.QtCore import QSize, QTimer, QUrl
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter
from PySide6.QtMultimedia import (QAudioBuffer, QAudioBufferInput, QAudioFormat, QMediaCaptureSession,
                                  QMediaFormat, QMediaRecorder, QVideoFrame, QVideoFrameFormat,
                                  QVideoFrameInput)
from PySide6.QtWidgets import QApplication

QUADROS_POR_S, SEGUNDOS, TAMANHO, TAXA = 30, 8, QSize(1920, 1080), 48000


def quadro(i: int) -> QVideoFrame:
    im = QImage(TAMANHO, QImage.Format.Format_RGBX8888)
    p = QPainter(im)
    g = QLinearGradient(0, 0, TAMANHO.width(), TAMANHO.height())
    g.setColorAt(0, QColor.fromHsv(i % 360, 120, 90))
    g.setColorAt(1, QColor.fromHsv((i + 120) % 360, 160, 200))
    p.fillRect(im.rect(), g)
    p.setBrush(QColor("white"))
    p.drawEllipse(40 + i * 7 % 1700, 420, 200, 200)
    p.setPen(QColor("white"))
    p.setFont(QFont("Segoe UI", 60))
    p.drawText(80, 160, f"Vídeo sintético  {i / QUADROS_POR_S:04.1f} s")
    p.end()
    f = QVideoFrame(im)
    f.setStartTime(i * 1_000_000 // QUADROS_POR_S)
    f.setEndTime((i + 1) * 1_000_000 // QUADROS_POR_S)
    return f


def gravar(destino: Path):
    app = QApplication.instance() or QApplication([])
    formato_som = QAudioFormat()
    formato_som.setSampleRate(TAXA)
    formato_som.setChannelCount(1)
    formato_som.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    imagem = QVideoFrameInput(QVideoFrameFormat(TAMANHO, QVideoFrameFormat.PixelFormat.Format_RGBX8888))
    som = QAudioBufferInput(formato_som)
    sessao, gravador = QMediaCaptureSession(), QMediaRecorder()
    sessao.setVideoFrameInput(imagem)
    sessao.setAudioBufferInput(som)
    sessao.setRecorder(gravador)
    formato = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
    formato.setVideoCodec(QMediaFormat.VideoCodec.H264)
    formato.setAudioCodec(QMediaFormat.AudioCodec.AAC)
    if not formato.isSupported(QMediaFormat.ConversionMode.Encode):
        sys.exit("O Qt não consegue gravar vídeo neste computador.")
    gravador.setMediaFormat(formato)
    gravador.setVideoResolution(TAMANHO)
    gravador.setVideoFrameRate(QUADROS_POR_S)
    gravador.setOutputLocation(QUrl.fromLocalFile(str(destino)))
    gravador.setAutoStop(True)
    total, n, erros = QUADROS_POR_S * SEGUNDOS, {"v": 0, "a": 0}, []

    def enviar_imagem():
        while n["v"] <= total:
            if not imagem.sendVideoFrame(quadro(n["v"]) if n["v"] < total else QVideoFrame()):
                return
            n["v"] += 1

    def enviar_som():
        while n["a"] <= SEGUNDOS * 10:
            if n["a"] < SEGUNDOS * 10:
                t = (np.arange(TAXA // 10) + n["a"] * TAXA // 10) / TAXA
                onda = (np.sin(2 * np.pi * 440 * t) * 2500).astype(np.int16)
                b = QAudioBuffer(onda.tobytes(), formato_som, n["a"] * 100_000)
            else:
                b = QAudioBuffer()
            if not som.sendAudioBuffer(b):
                return
            n["a"] += 1

    def mudou(estado):
        if estado == QMediaRecorder.RecorderState.StoppedState:
            app.quit()

    imagem.readyToSendVideoFrame.connect(enviar_imagem)
    som.readyToSendAudioBuffer.connect(enviar_som)
    gravador.recorderStateChanged.connect(mudou)
    gravador.errorOccurred.connect(lambda e, texto: (erros.append(texto), app.quit()))
    gravador.record()
    QTimer.singleShot(0, enviar_imagem)
    QTimer.singleShot(0, enviar_som)
    QTimer.singleShot(90_000, lambda: (erros.append("tempo esgotado"), app.quit()))
    app.exec()
    if erros:
        destino.unlink(missing_ok=True)
        sys.exit("Falha ao gerar o vídeo: " + "; ".join(erros))


def gerar(destino: Path):
    origem = destino.with_name("sintetico_h264.mp4")
    parcial = destino.with_name("parcial_hevc.mp4")  # só vira o destino depois de conferido
    gravar(origem)
    # O PowerShell não aceita um script em pasta de rede sem liberar a política nesta chamada.
    subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                    str(Path(__file__).with_name("para_hevc.ps1")), str(origem), str(parcial)], check=True)
    dados = parcial.read_bytes()
    if b"hvc1" not in dados and b"hev1" not in dados:
        sys.exit("O vídeo gerado não é HEVC.")
    parcial.replace(destino)
    print(f"{destino.name}: HEVC, {len(dados) / 2**20:.1f} MiB")


if __name__ == "__main__":
    gerar(Path(sys.argv[1]))
