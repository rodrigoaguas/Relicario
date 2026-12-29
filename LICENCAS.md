# Licenças

Regra: verificar na fonte oficial a licença do código e a dos pesos. Recusar as que proíbem uso comercial.

| Item | Versão | Licença do código | Pesos | Uso comercial | Fonte verificada | Situação |
|---|---|---|---|---|---|---|
| Pillow | 13.0.0 | MIT-CMU | não se aplica | Sim (permissiva, manter aviso de copyright) | github.com/python-pillow/Pillow/blob/main/LICENSE; pypi.org/project/pillow | Adotada |
| pillow-heif | 1.9.0 | BSD-3-Clause (código-fonte) | não se aplica | **Wheels binárias são GPLv2** (embutem x265 GPLv2, libheif e libde265 LGPLv3) | github.com/bigcat88/pillow_heif/blob/master/LICENSES_bundled.txt | **Não instalada.** Decidir antes de aceitar HEIC |
| DINOv2 ViT-S/14 (facebook/dinov2-small) | revisão ed25f3a31f01632728cabb09d1542f84ab7b0056 | Apache-2.0 | Apache-2.0 | Sim | github.com/facebookresearch/dinov2 (README: "code and model weights are released under the Apache License 2.0"); huggingface.co/facebook/dinov2-small | Adotado |
| DINOv2 pequeno em ONNX (onnx-community/dinov2-small-ONNX) | revisão 08c606e3123472a388efa59181b677d428f69bbd; sha256 6266c3cd… | — | Conversão dos pesos acima (Apache-2.0). O repositório da conversão indica o modelo de origem, mas não declara licença própria | Sim, pela licença do modelo de origem. Ao distribuir, considerar gerar a própria conversão | huggingface.co/onnx-community/dinov2-small-ONNX | Adotado: é o arquivo instalado |
| ONNX Runtime | 1.32.0 | MIT | não se aplica | Sim | github.com/microsoft/onnxruntime (LICENSE) | Adotado |
| PyTorch | 2.16.0 (CUDA 13.2) | BSD-3-Clause | não se aplica | Sim | github.com/pytorch/pytorch/blob/main/LICENSE | Só no protótipo: trocado pelo ONNX Runtime |
| NumPy | 2.5.5 | BSD-3-Clause (e componentes 0BSD, MIT, Zlib, CC0-1.0) | não se aplica | Sim | pypi.org/project/numpy | Adotado |
| transformers (Hugging Face) | 5.27.1 | Apache-2.0 | não se aplica | Sim | github.com/huggingface/transformers | Só no protótipo: trocado pelo ONNX Runtime |
| DINOv3 | — | DINOv3 License (própria) | DINOv3 License | Incerto: licença própria com restrições de uso e redistribuição | github.com/facebookresearch/dinov3/blob/main/LICENSE.md | **Recusado** |
| Cell-DINO / XRay-DINO | — | CC BY-NC | FAIR Noncommercial | Não | README do dinov2 | **Recusado** (não usar) |
| OpenCV (opencv-contrib-python) | 5.1.0.95 | Apache-2.0 (OpenCV); MIT (empacotamento); FFmpeg embutido LGPLv2.1 | não se aplica | Sim (LGPL do FFmpeg exige aviso/possibilidade de troca da biblioteca) | github.com/opencv/opencv (LICENSE); github.com/opencv/opencv-python (README, Licensing) | Adotado |
| YuNet (face_detection_yunet_2026may.onnx, OpenCV Zoo) | sha256 ebafce4e… | MIT | MIT ("All files in this directory are licensed under MIT License") | Sim | github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet | Adotado |
| MediaPipe | 1.5.0 | Apache-2.0 | não se aplica | Sim. **Atenção:** puxa opencv-contrib-python como dependência (versão não headless; as wheels Linux não headless incluem Qt LGPLv3). Revisar antes do produto | github.com/google-ai-edge/mediapipe (LICENSE); pypi.org/project/mediapipe | Adotado |
| MediaPipe Face Landmarker (face_landmarker.task, com blendshapes) | sha256 64184e22… | — | Apache-2.0 (cartão no Hugging Face, citando os model cards do Google) | Sim | huggingface.co/litert-community/MediaPipe-FaceLandmarker; developers.google.com/edge/mediapipe/solutions/vision/face_landmarker | Adotado (licença dos pesos vista no cartão do HF; PDFs do Google não abertos) |
| dlib shape_predictor_68_face_landmarks | — | — | Exclui uso comercial (base iBUG 300-W) | Não | github.com/davisking/dlib-models | **Recusado** |
| InsightFace (pesos) | — | MIT | Só pesquisa não comercial | Não | github.com/deepinsight/insightface (README, License) | **Recusado** |
| SIFT / ORB + RANSAC (OpenCV, já instalado) | 5.1.0 | Apache-2.0 (patente do SIFT expirada) | não se aplica | Sim | github.com/opencv/opencv (LICENSE); cv2.SIFT_create presente no módulo principal (conferido localmente) | Adotado (SIFT) |
| SFace (face_recognition_sface_2021dec.onnx, OpenCV Zoo) | — | Apache-2.0 | Apache-2.0 ("All files in this directory are licensed under Apache 2.0") | Sim pela licença; **base de treino não informada** no README (risco a verificar no artigo/repo original) | github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface | Não adotado (opção A escolhida: pessoas pelo DINOv2) |
| LightGlue | — | Apache-2.0 | Apache-2.0 (DISK Apache, ALIKED BSD-3) | Sim, exceto com SuperPoint | github.com/cvg/LightGlue | Não proposto agora (SIFT basta para começar) |
| SuperPoint (Magic Leap) | — | Licença restritiva | Licença restritiva | Não liberado | github.com/cvg/LightGlue (README) | **Recusado** |
| Send2Trash | — | BSD-3-Clause | não se aplica | Sim | github.com/arsenetar/send2trash | **Não adotado**: pode apagar de vez sem avisar (arquitetura, seção 4) |
| PySide6 (Essentials, Addons e shiboken6) | 6.12.1 | LGPL-3.0 (ou GPL-2.0, GPL-3.0) | não se aplica | Sim, cumprindo a LGPL ao distribuir. FFmpeg incluído sob LGPLv2.1+. **Atenção:** o pacote Addons traz também módulos oferecidos só sob GPL (Qt Graphs, Virtual Keyboard, Quick 3D e outros): não usar e retirar antes de distribuir. Patentes de codecs, como HEVC e H.264, não são cobertas pela licença do Qt | pypi.org/project/PySide6; doc.qt.io/qt-6/licensing.html; doc.qt.io/qt-6/qtmultimedia-index.html | Adotado: Widgets, Multimedia e Multimedia Widgets |
| pywin32 | 312 | BSD de 3 cláusulas (win32 e com); PSF no pacote | não se aplica | Sim. **Atenção:** inclui o adodbapi, sob LGPL, que não usamos: retirar antes de distribuir | github.com/mhammond/pywin32 (win32/License.txt, com/License.txt); license.txt do adodbapi instalado | Adotado |
| Conversor de vídeo e codec HEVC do Windows | componentes do Windows | do sistema operacional | não se aplica | Sim (nada é distribuído) | — | Só na prova, para gerar o vídeo sintético |

Verificado em 2026-12-22 (OpenCV, YuNet, MediaPipe, dlib e InsightFace em 2026-12-24; SIFT, SFace, LightGlue e SuperPoint em 2026-12-25; Send2Trash, ONNX Runtime, PySide6 e pywin32 em 2026-12-28).

## Dependências indiretas

Instaladas por exigência das bibliotecas acima. As licenças são as declaradas nos metadados dos pacotes instalados, lidos em 2026-12-29. Todas permitem uso comercial.

| Licença | Pacotes |
|---|---|
| Apache-2.0 | absl-py, flatbuffers, packaging (ou BSD-2-Clause) |
| BSD | contourpy, cycler, kiwisolver, protobuf, pycparser, python-dateutil |
| MIT ou MIT-0 | cffi, fonttools, pyparsing, sounddevice |
| MPL-2.0 | certifi |
| Própria, baseada na da PSF | matplotlib |

## Antes de distribuir um executável

Este repositório publica só o código. As bibliotecas e os modelos são baixados das fontes oficiais pelo `instalar.py`. Um executável com tudo dentro redistribuiria os componentes abaixo. Os arquivos foram conferidos nos pacotes do Windows em 2026-12-29; as providências ainda não foram executadas.

| Componente | O que fazer |
|---|---|
| Qt, sob LGPL | O programa usa QtCore, QtGui, QtWidgets, QtMultimedia e QtMultimediaWidgets. Manter as bibliotecas separadas e substituíveis, incluir a licença e os avisos e indicar onde está o código-fonte |
| Módulos do Qt só sob GPL | Retirar os que vêm no PySide6_Addons: Canvas Painter, Graphs, HTTP Server, Lottie, Network Authorization, Qml Compiler, Quick 3D, Quick 3D Physics, Quick Timeline e Virtual Keyboard. Lista em doc.qt.io/qt-6/licensing.html |
| FFmpeg do Qt e do OpenCV, sob LGPL | O do OpenCV (`opencv_videoio_ffmpeg*.dll`) é usado para ler os quadros dos vídeos: não dá para simplesmente retirar. Incluir os avisos e indicar o código-fonte |
| OpenCV | No Windows, o pacote não traz o Qt; no Linux, traz. Incluir `LICENSE.txt` e `LICENSE-3RD-PARTY.txt` |
| pywin32 | Retirar a pasta `adodbapi` (LGPL), que não é usada |
| sounddevice | Retirar as DLLs `*asio*.dll`, que não são usadas, ou conferir antes a licença do ASIO |
| Modelos | Incluir a Apache-2.0 e a MIT com os avisos de copyright. Considerar gerar a própria conversão do DINOv2 |
| Patentes de HEVC e H.264 | Não são cobertas pelas licenças do Qt e do FFmpeg. Avaliar antes de distribuir |
| Métricas do MediaPipe | O aviso do MediaPipe atribui a quem distribui o programa a obrigação de obter o consentimento dos usuários. Avisar no programa ou trocar a biblioteca |
