"""Instala o Relicário na pasta de dados: ambiente Python, dependências e modelos.

Só esta etapa usa a internet. Pode ser repetida: o que já existe é reaproveitado.
Uso: python instalar.py
"""
import hashlib
import subprocess
import sys
import urllib.request
import venv
from pathlib import Path

from relicario.caminhos import modelo_landmarker, modelo_visual, modelo_yunet, pasta_dados

RAIZ = Path(__file__).resolve().parent
MODELOS = (  # destino, tamanho, SHA-256 e endereço, sempre em uma versão fixa
    (modelo_visual(), "84 MB", "6266c3cd72db6953cecdcbfeab9422a9f783d96f1a4e296ba70ffbac43b54a18",
     "https://huggingface.co/onnx-community/dinov2-small-ONNX/resolve/"
     "08c606e3123472a388efa59181b677d428f69bbd/onnx/model.onnx"),
    (modelo_yunet(), "0,2 MB", "ebafce4e3c118d6554634be5c27ab333b4c047a9a8c3faf1d7cf93101c22f0f0",
     "https://media.githubusercontent.com/media/opencv/opencv_zoo/"
     "26cc381e4d2594bb9f47a26eb8fd96c94a13660d/models/face_detection_yunet/face_detection_yunet_2026may.onnx"),
    (modelo_landmarker(), "3,6 MB", "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
     "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"),
)


def baixar_modelo(destino: Path, tamanho: str, sha256: str, endereco: str):
    if destino.exists() and hashlib.sha256(destino.read_bytes()).hexdigest() == sha256:
        return
    print(f"Baixando {destino.name} ({tamanho})", flush=True)
    with urllib.request.urlopen(endereco, timeout=60) as r:
        dados = r.read()
    if hashlib.sha256(dados).hexdigest() != sha256:
        sys.exit(f"{destino.name} não confere com o esperado. Nada foi gravado.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".parcial")
    parcial.write_bytes(dados)
    parcial.replace(destino)


def main():
    if sys.version_info[:2] != (3, 14):
        sys.exit(f"O Relicário precisa do Python 3.14. Este é o {sys.version.split()[0]}.")
    ambiente = pasta_dados() / "ambiente"
    python = ambiente / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    # Sem o pip, a criação anterior foi interrompida: refaz.
    if not python.exists() or subprocess.run([python, "-m", "pip", "--version"], capture_output=True).returncode:
        print(f"Criando o ambiente em {ambiente}", flush=True)
        # No Linux, atalhos: a cópia do Python instalado pelo uv não funciona fora do lugar.
        venv.create(ambiente, with_pip=True, symlinks=sys.platform != "win32")
    print("Instalando as dependências", flush=True)
    subprocess.run([python, "-m", "pip", "install", "--disable-pip-version-check",
                    "--progress-bar", "off", "-r", RAIZ / "requirements.txt"], check=True)
    subprocess.run([python, "-m", "pip", "check"], check=True)
    for modelo in MODELOS:
        baixar_modelo(*modelo)
    print(f"Instalação concluída. Python do programa: {python}")


if __name__ == "__main__":
    main()
