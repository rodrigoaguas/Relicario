import os

# No Linux, o ONNX Runtime cria um identificador do computador e envia eventos à Microsoft. Só esta variável,
# definida antes de ele ser carregado, impede tudo. Os processos auxiliares a herdam.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
