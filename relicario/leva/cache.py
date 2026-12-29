"""analise/: medidas que o programa pode recalcular. Apagar a pasta só custa tempo."""
import json
import sqlite3
from io import BytesIO
from pathlib import Path

import numpy as np

from relicario.leva.inventario import Item

VERSAO = 1  # aumentar quando uma medida mudar: tudo é refeito
TABELAS = """
CREATE TABLE foto (id TEXT PRIMARY KEY, tamanho INTEGER, mtime_ns INTEGER, medidas TEXT, vetores BLOB);
CREATE TABLE par (a TEXT, b TEXT, medidas TEXT, PRIMARY KEY (a, b)) WITHOUT ROWID;
"""


def _empacotar(matrizes: dict) -> bytes:
    b = BytesIO()
    np.savez(b, **matrizes)
    return b.getvalue()


def _abrir_pacote(dados: bytes) -> dict:
    with np.load(BytesIO(dados), allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


class Cache:
    def __init__(self, pasta: Path):
        pasta.mkdir(parents=True, exist_ok=True)
        medidas, self._pontos = pasta / "medidas.db", pasta / "pontos.db"
        self.con = sqlite3.connect(medidas)
        if self.con.execute("PRAGMA user_version").fetchone()[0] != VERSAO:
            self.con.close()
            medidas.unlink()
            self._pontos.unlink(missing_ok=True)
            self.con = sqlite3.connect(medidas)
            self.con.executescript(f"BEGIN; {TABELAS} PRAGMA user_version = {VERSAO}; COMMIT;")
        # Os pontos do fundo ocupam muito e só servem até os pares serem comparados.
        self.con.execute("ATTACH ? AS temp_pontos", (str(self._pontos),))
        self.con.execute("CREATE TABLE IF NOT EXISTS temp_pontos.ponto (id TEXT PRIMARY KEY, dados BLOB)")
        self.con.commit()

    def fechar(self, apagar_pontos: bool):
        self.con.close()
        if apagar_pontos:
            self._pontos.unlink(missing_ok=True)

    def validas(self, itens: list[Item]) -> set[str]:
        guardadas = {i: (t, m) for i, t, m in self.con.execute("SELECT id, tamanho, mtime_ns FROM foto")}
        return {i.id for i in itens if guardadas.get(i.id) == (i.tamanho, i.mtime_ns)}

    def conhecidos(self) -> dict[str, tuple[str, int, int]]:
        """{id: (tipo, tamanho, mtime_ns)}: só o vídeo tem duração."""
        return {i: ("video" if v else "foto", t, m) for i, v, t, m in self.con.execute(
            "SELECT id, json_extract(medidas, '$.duracao') IS NOT NULL, tamanho, mtime_ns FROM foto")}

    def gravar_foto(self, item: Item, medidas: dict, vetores: dict, pontos: dict):
        with self.con:
            self.con.execute("DELETE FROM par WHERE a = ? OR b = ?", (item.id, item.id))
            self.con.execute("REPLACE INTO temp_pontos.ponto VALUES (?, ?)", (item.id, _empacotar(pontos)))
            self.con.execute("REPLACE INTO foto VALUES (?, ?, ?, ?, ?)", (
                item.id, item.tamanho, item.mtime_ns, json.dumps(medidas), _empacotar(vetores)))

    def fotos(self, ids: set[str]) -> dict[str, dict]:
        return {i: {**json.loads(m), **_abrir_pacote(v)}
                for i, m, v in self.con.execute("SELECT id, medidas, vetores FROM foto ORDER BY id") if i in ids}

    def com_pontos(self) -> set[str]:
        return {i for i, in self.con.execute("SELECT id FROM temp_pontos.ponto")}

    def pontos(self, id_: str) -> dict:
        return _abrir_pacote(self.con.execute("SELECT dados FROM temp_pontos.ponto WHERE id = ?", (id_,)).fetchone()[0])

    def gravar_pontos(self, id_: str, pontos: dict):
        with self.con:
            self.con.execute("REPLACE INTO temp_pontos.ponto VALUES (?, ?)", (id_, _empacotar(pontos)))

    def pares(self) -> dict[tuple[str, str], dict]:
        return {(a, b): json.loads(m) for a, b, m in self.con.execute("SELECT a, b, medidas FROM par")}

    def gravar_pares(self, pares: list[tuple[str, str, dict]]):
        with self.con:
            self.con.executemany("REPLACE INTO par VALUES (?, ?, ?)", [(a, b, json.dumps(m)) for a, b, m in pares])
