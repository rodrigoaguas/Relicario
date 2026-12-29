"""Abre o programa numa leva sintética, percorre a revisão pelo teclado e mede. Só arquivos sintéticos.
Uso: python -m prova.medir_revisao PASTA_NOVA_OU_JA_GERADA_AQUI [FOTOS_12MP]"""
import json
import shutil
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from relicario.tela import estilo
from relicario.tela.app import Janela
from testes.leva_sintetica import gerar

K = Qt.Key


def esperar(ms: int):
    laco = QEventLoop()
    QTimer.singleShot(ms, laco.quit)
    laco.exec()


def resumir(tempos: list[float]) -> dict:
    t = sorted(tempos)
    return {"vezes": len(t), "mediana_ms": round(t[len(t) // 2], 1), "maior_ms": round(t[-1], 1)}


def main():
    pasta = Path(sys.argv[1])
    selo = pasta / "leva_sintetica.selo"
    if pasta.exists() and not selo.exists():
        sys.exit("Esta pasta não foi gerada por este roteiro. Ele marca itens e grava telas: não o use com fotos reais.")
    if not pasta.exists():
        gerar(pasta)
        selo.touch()
        for k, f in enumerate(sorted(Path(sys.argv[2]).glob("*.jpg"))[:8] if len(sys.argv) > 2 else []):
            shutil.copyfile(f, pasta / f"grande_{k}.jpg")  # cópia dentro da leva sintética
    app = QApplication(sys.argv[:1])
    estilo.aplicar(app)
    j = Janela()
    j.showMaximized()
    pausas, ultimo = [], [time.perf_counter()]

    def tique():
        agora = time.perf_counter()
        pausas.append((agora - ultimo[0]) * 1000)
        ultimo[0] = agora
    relogio = QTimer(j, interval=5)
    relogio.timeout.connect(tique)
    relogio.start()
    inicio = time.perf_counter()
    j.abrir(pasta)
    while j.revisao is None and j.analise is not None:
        esperar(50)
    if j.revisao is None:
        sys.exit(j.erro.text())
    r = {"abrir_s": round(time.perf_counter() - inicio, 1), "maior_pausa_da_tela_na_analise_ms": round(max(pausas))}
    t = j.revisao
    r["unidades"] = len(t.r.unidades)
    r["cenas"] = [u.cena for u in t.r.unidades if u.cena]
    esperar(1500)
    pausas.clear()
    fim: dict = {}
    for v in t.vistas:
        v.pintada.connect(lambda chave: fim.setdefault(chave, time.perf_counter()))

    def apertar(tecla, tipo="grande") -> float:
        fim.clear()
        comeco = time.perf_counter()
        QTest.keyClick(t, tecla)
        while (tipo, t.atual) not in fim:
            app.processEvents()
            if time.perf_counter() - comeco > 5:
                raise RuntimeError(f"{t.atual} não apareceu")
        return (fim[tipo, t.atual] - comeco) * 1000

    def percorrer(espera: int) -> dict:
        tempos = []
        while t.unidade > 0:
            QTest.keyClick(t, K.Key_Up)
        for _ in range(len(t.r.unidades) - 1):
            for _ in range(len(t.lista) - 1):
                tempos.append(apertar(K.Key_Right))
                esperar(espera)
            tempos.append(apertar(K.Key_Down))
            esperar(espera)
        return resumir(tempos)

    r["troca_em_ritmo_normal"] = percorrer(200)
    r["troca_com_tecla_segurada"] = percorrer(30)
    zooms = []
    for f in [i for i in t.r.itens if t.r.medidas[i]["largura"] >= 3000][:4]:
        t.ir_ao_item(f)
        esperar(300)
        zooms.append(apertar(K.Key_Z, "original"))
        esperar(100)
        QTest.keyClick(t, K.Key_Z)
    if zooms:
        r["zoom_12mp"] = resumir(zooms)
    while t.unidade > 0:
        QTest.keyClick(t, K.Key_Up)
    marcas = []
    for tecla in (K.Key_P, K.Key_X, K.Key_X, K.Key_U) * 5:
        comeco = time.perf_counter()
        QTest.keyClick(t, tecla)
        marcas.append((time.perf_counter() - comeco) * 1000)
    r["marcar_e_salvar"] = resumir(marcas)
    r["maior_pausa_da_tela_na_revisao_ms"] = round(max(pausas))

    saida = pasta.with_name(pasta.name + "_telas")
    saida.mkdir(exist_ok=True)

    def retrato(nome):
        esperar(500)
        j.grab().save(str(saida / f"{nome}.png"))
    grupo = max((u for u in t.r.unidades if u.grupo is not None), key=lambda u: len(u.itens))
    t.ir_ao_item(grupo.itens[0])
    for tecla in (K.Key_1, K.Key_P, K.Key_X, K.Key_P):
        QTest.keyClick(t, tecla)
    retrato("grupo")
    QTest.keyClick(t, K.Key_V)
    QTest.keyClick(t, K.Key_C)
    retrato("escolhidas")
    QTest.keyClick(t, K.Key_Z)
    retrato("escolhidas_zoom")
    t.ir_ao_item(next(u for u in t.r.unidades if u.grupo is None).itens[0])
    retrato("avulsas")
    QTest.keyClick(t, K.Key_Return)
    retrato("confirmar")
    QTest.keyClick(t, K.Key_Escape)
    QTest.keyClicks(t, "?")
    retrato("atalhos")
    QTest.keyClick(t, K.Key_Escape)
    r["tela"] = f"{j.width()}x{j.height()}, escala {j.devicePixelRatioF():.2f}"
    j.close()
    print(json.dumps(r, ensure_ascii=False, indent=1), flush=True)


if __name__ == "__main__":
    main()
