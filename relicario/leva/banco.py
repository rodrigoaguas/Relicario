"""relicario.db: o que não pode ser recalculado. Cada gravação é uma transação."""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from relicario.leva.inventario import Item

SUMIU = "o arquivo não está mais na pasta"
NA_LIXEIRA = "enviado à lixeira"
VERSOES = ["""
CREATE TABLE leva (pasta TEXT NOT NULL);
CREATE TABLE item (
    id TEXT PRIMARY KEY, arquivo TEXT NOT NULL UNIQUE, tipo TEXT NOT NULL,
    tamanho INTEGER NOT NULL, mtime_ns INTEGER NOT NULL,
    hora TEXT,      -- hora confiável da captura, ou nulo
    motivo TEXT     -- por que está fora da revisão: nunca pode ser descartado
);
CREATE TABLE grupo_item (item TEXT PRIMARY KEY REFERENCES item(id), grupo INTEGER NOT NULL);
""", """
ALTER TABLE leva ADD COLUMN posicao TEXT;                        -- último item à vista
ALTER TABLE leva ADD COLUMN decidida INTEGER NOT NULL DEFAULT 0; -- os grupos existentes não mudam mais
ALTER TABLE leva ADD COLUMN proximo_grupo INTEGER NOT NULL DEFAULT 1;
ALTER TABLE item ADD COLUMN na_linha INTEGER NOT NULL DEFAULT 0; -- já entrou na linha do tempo
ALTER TABLE item ADD COLUMN marca TEXT CHECK (marca IN ('fica', 'sai'));
ALTER TABLE item ADD COLUMN visto INTEGER NOT NULL DEFAULT 0;
ALTER TABLE item ADD COLUMN concluido INTEGER NOT NULL DEFAULT 0;
ALTER TABLE item ADD COLUMN grupo_analise INTEGER;               -- antes das correções da pessoa
CREATE TABLE desfazer (id INTEGER PRIMARY KEY, rotulo TEXT NOT NULL, item TEXT NOT NULL, antes TEXT NOT NULL);
UPDATE item SET na_linha = (tipo = 'foto' AND motivo IS NULL),
                grupo_analise = (SELECT grupo FROM grupo_item WHERE item = item.id);
UPDATE leva SET proximo_grupo = (SELECT COALESCE(MAX(grupo), 0) + 1 FROM grupo_item);
""", """
CREATE TABLE envio (
    id INTEGER PRIMARY KEY, item TEXT NOT NULL REFERENCES item(id), arquivo TEXT NOT NULL, tamanho INTEGER NOT NULL,
    quando TEXT NOT NULL, na_lixeira TEXT,  -- onde o Windows o guardou
    estado TEXT NOT NULL CHECK (estado IN ('enviando', 'enviado', 'incerto', 'restaurado'))
);
""", """
ALTER TABLE envio ADD COLUMN avisado INTEGER NOT NULL DEFAULT 0;  -- a pessoa já soube que este não foi localizado
"""]
VISIVEL = "na_linha AND motivo IS NULL"
ORDEM = "hora IS NULL, hora, id"


class Banco:
    def __init__(self, caminho: Path, pasta: Path):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(caminho)
        self.con.execute("PRAGMA foreign_keys = ON")
        versao, = self.con.execute("PRAGMA user_version").fetchone()
        if versao > len(VERSOES):
            self.con.close()
            raise RuntimeError(f"Esta leva foi gravada por uma versão mais nova do Relicário ({versao}).")
        for n in range(versao, len(VERSOES)):
            self.con.executescript(f"BEGIN; {VERSOES[n]} PRAGMA user_version = {n + 1}; COMMIT;")
        with self.con:
            self.con.execute("INSERT INTO leva (pasta) SELECT ? WHERE NOT EXISTS (SELECT 1 FROM leva)", (str(pasta),))

    def fechar(self):
        self.con.close()

    # ---- análise ----

    def decidida(self) -> bool:
        return bool(self.con.execute("SELECT decidida FROM leva").fetchone()[0])

    def na_linha(self) -> set[str]:
        return {i for i, in self.con.execute("SELECT id FROM item WHERE na_linha")}

    def grupos_da_analise(self) -> list[list[str]]:
        """Em ordem de data, sem as correções feitas na revisão."""
        grupos: dict[int, list[str]] = {}
        for g, f in self.con.execute(f"SELECT grupo_analise, id FROM item WHERE grupo_analise IS NOT NULL ORDER BY {ORDEM}"):
            grupos.setdefault(g, []).append(f)
        return list(grupos.values())

    def gravar_analise(self, itens: list[tuple[Item, str | None, str | None]], grupos: list[list[str]]):
        """itens: (item, hora, motivo), todos os da pasta. Antes da primeira decisão, grupos traz todos
        e troca os anteriores. Depois dela, traz só os dos itens novos, e os existentes não mudam."""
        with self.con:
            if self.decidida():
                self._conciliar(itens)
            else:
                vistos = set(self.con.execute("SELECT id, tamanho, mtime_ns FROM item WHERE visto"))
                self.con.execute("DELETE FROM grupo_item")
                self.con.execute("DELETE FROM item")
                self.con.execute("UPDATE leva SET proximo_grupo = 1")
                for i, hora, motivo in itens:
                    self._incluir(i, hora, motivo, visto=(i.id, i.tamanho, i.mtime_ns) in vistos)
            n, = self.con.execute("SELECT proximo_grupo FROM leva").fetchone()
            for k, fs in enumerate(grupos, n):
                self.con.executemany("INSERT INTO grupo_item VALUES (?, ?)", [(f, k) for f in fs])
                self.con.executemany("UPDATE item SET grupo_analise = ? WHERE id = ?", [(k, f) for f in fs])
            self.con.execute("UPDATE leva SET proximo_grupo = ?", (n + len(grupos),))

    def _incluir(self, i: Item, hora, motivo, visto=False):
        self.con.execute(
            "INSERT INTO item (id, arquivo, tipo, tamanho, mtime_ns, hora, motivo, na_linha, visto) VALUES (?,?,?,?,?,?,?,?,?)",
            (i.id, i.arquivo, i.tipo, i.tamanho, i.mtime_ns, hora, motivo, not motivo, visto))

    def _visiveis_por_grupo(self) -> dict[int, set[str]]:
        grupos: dict[int, set[str]] = {}
        for g, f in self.con.execute(f"SELECT grupo, item FROM grupo_item JOIN item ON id = item WHERE {VISIVEL}"):
            grupos.setdefault(g, set()).add(f)
        return grupos

    def _conciliar(self, itens):
        """Reabertura com decisões tomadas. Quem some ou fica ilegível só sai de vista: se voltar igual,
        volta como estava. Nenhum item é apagado do banco."""
        antes = self._visiveis_por_grupo()
        guardados = {r[0]: r[1:] for r in self.con.execute(
            f"SELECT id, tamanho, mtime_ns, na_linha, {VISIVEL}, marca, concluido, tipo FROM item")}
        reabrir, trocaram_tipo, mexeu = [], [], False
        presentes = {i.id: (i, hora, motivo) for i, hora, motivo in itens}
        for f, (tamanho, mtime_ns, na_linha, visivel, marca, concluido, tipo) in guardados.items():
            i, hora, motivo = presentes.get(f, (None, None, SUMIU))
            sem_dados = i is None or (i.tamanho, i.mtime_ns) == (0, 0)  # nem o tamanho pôde ser lido
            trocou_tipo = not sem_dados and i.tipo != tipo  # vídeo no lugar de foto, ou o contrário: não segue no grupo
            trocado = trocou_tipo or (not sem_dados and (i.tamanho, i.mtime_ns) != (tamanho, mtime_ns))
            if trocado:  # é outro item: decisão nenhuma vale mais
                self.con.execute("UPDATE item SET tamanho = ?, mtime_ns = ?, hora = ?, marca = NULL, visto = 0, "
                                 "concluido = 0 WHERE id = ?", (i.tamanho, i.mtime_ns, hora, f))
            elif not motivo:
                self.con.execute("UPDATE item SET hora = ? WHERE id = ?", (hora, f))
            if trocou_tipo:
                trocaram_tipo.append((i.tipo, f))
            self.con.execute("UPDATE item SET motivo = ?, na_linha = ? WHERE id = ?", (motivo, na_linha or not motivo, f))
            sumiu = visivel and motivo
            if na_linha and (trocado or bool(visivel) != (motivo is None)):
                mexeu = True
            if trocado or (sumiu and marca == "fica" and concluido):  # os outros saíam porque este ficava
                reabrir.append((f,))
        for f, (i, hora, motivo) in presentes.items():
            if f not in guardados:
                self._incluir(i, hora, motivo)
        self.con.executemany("UPDATE item SET concluido = 0 WHERE id IN (SELECT item FROM grupo_item WHERE grupo = "
                             "(SELECT grupo FROM grupo_item WHERE item = ?))", reabrir)
        # Quem voltou da lixeira foi resgatado de propósito: recomeça pendente e sem marca.
        voltaram = [(f,) for f, in self.con.execute(
            f"SELECT DISTINCT item FROM envio JOIN item ON item.id = item WHERE estado IN ('enviado', 'incerto') AND {VISIVEL}")]
        self.con.executemany("UPDATE item SET marca = NULL, concluido = 0 WHERE id = ?", voltaram)
        self.con.executemany("UPDATE envio SET estado = 'restaurado' WHERE item = ?", voltaram)
        self.con.executemany("DELETE FROM grupo_item WHERE item = ?", [(f,) for _, f in trocaram_tipo])
        self.con.executemany("UPDATE item SET tipo = ? WHERE id = ?", trocaram_tipo)
        depois = self._visiveis_por_grupo()
        for g, fs in antes.items():
            if len(fs) >= 2 and len(depois.get(g, ())) == 1:  # virou avulsa: se pendente, recomeça sem marca
                self.con.execute("UPDATE item SET marca = NULL WHERE id = ? AND NOT concluido", (*depois[g],))
        if mexeu:  # desfazer poderia devolver uma decisão tomada com a foto que não está mais lá
            self.con.execute("DELETE FROM desfazer")

    # ---- revisão ----

    def itens(self) -> list[tuple]:
        """(id, arquivo, tamanho, hora, à vista, visto, grupo, marca, concluido, tipo) de quem já entrou na linha do tempo."""
        return self.con.execute(f"SELECT id, arquivo, tamanho, hora, {VISIVEL}, visto, grupo, marca, concluido, tipo "
                                f"FROM item LEFT JOIN grupo_item ON item = id WHERE na_linha ORDER BY {ORDEM}").fetchall()

    def posicao(self) -> str | None:
        return self.con.execute("SELECT posicao FROM leva").fetchone()[0]

    def proximo_grupo(self) -> int:
        return self.con.execute("SELECT proximo_grupo FROM leva").fetchone()[0]

    def tem_desfazer(self) -> bool:
        return self.con.execute("SELECT 1 FROM desfazer LIMIT 1").fetchone() is not None

    def gravar_vistos(self, ids: list[str], posicao: str):
        with self.con:
            self.con.executemany("UPDATE item SET visto = 1 WHERE id = ?", [(f,) for f in ids])
            self.con.execute("UPDATE leva SET posicao = ?", (posicao,))

    def gravar_acao(self, rotulo: str, item: str, antes: dict, depois: dict):
        """antes e depois: {id: (grupo, marca, concluido)}, só dos itens que mudam."""
        with self.con:
            self.con.execute("INSERT INTO desfazer (rotulo, item, antes) VALUES (?, ?, ?)", (rotulo, item, json.dumps(antes)))
            self._aplicar(depois)
            maior = max((g for g, _, _ in depois.values() if g is not None), default=0)
            self.con.execute("UPDATE leva SET decidida = 1, proximo_grupo = MAX(proximo_grupo, ?)", (maior + 1,))

    def desfazer(self) -> tuple[str, str, dict] | None:
        """Volta a última ação. Devolve (rótulo, item em que ela foi feita, estados restaurados)."""
        with self.con:
            linha = self.con.execute("SELECT id, rotulo, item, antes FROM desfazer ORDER BY id DESC LIMIT 1").fetchone()
            if linha is None:
                return None
            antes = {f: tuple(e) for f, e in json.loads(linha[3]).items()}
            self._aplicar(antes)
            self.con.execute("DELETE FROM desfazer WHERE id = ?", (linha[0],))
        return linha[1], linha[2], antes

    # ---- efetivação ----

    def descarte(self, id_: str) -> tuple[str, int, int] | None:
        """(arquivo, tamanho, mtime_ns), se o item está à vista e concluído como sai."""
        return self.con.execute("SELECT arquivo, tamanho, mtime_ns FROM item WHERE id = ? AND marca = 'sai' "
                                f"AND concluido AND {VISIVEL} AND NOT EXISTS (SELECT 1 FROM envio WHERE item = item.id "
                                "AND estado = 'enviando')", (id_,)).fetchone()

    def arquivos(self) -> dict[str, tuple[str, int, int]]:
        """{id: (arquivo, tamanho, mtime_ns)}"""
        return {f: resto for f, *resto in self.con.execute("SELECT id, arquivo, tamanho, mtime_ns FROM item")}

    def iniciar_envio(self, id_: str) -> int:
        with self.con:
            return self.con.execute(
                "INSERT INTO envio (item, arquivo, tamanho, quando, estado) SELECT id, arquivo, tamanho, ?, 'enviando' "
                "FROM item WHERE id = ?", (datetime.now().isoformat(timespec="seconds"), id_)).lastrowid

    def cancelar_envio(self, envio: int):
        """O arquivo continua na pasta."""
        with self.con:
            self.con.execute("DELETE FROM envio WHERE id = ?", (envio,))

    def envio_sem_resposta(self, envio: int):
        """O arquivo está na pasta, mas não se sabe se nunca saiu ou se a pessoa o restaurou: volta a pendente
        ao reabrir, para não ser descartado sem nova decisão."""
        with self.con:
            self.con.execute("UPDATE envio SET estado = 'incerto', avisado = 1 WHERE id = ?", (envio,))

    def perdidos_sem_aviso(self) -> list[str]:
        return [a for a, in self.con.execute("SELECT arquivo FROM envio WHERE estado = 'incerto' AND NOT avisado")]

    def aviso_dado(self):
        with self.con:
            self.con.execute("UPDATE envio SET avisado = 1 WHERE estado = 'incerto'")

    def confirmar_envio(self, envio: int, na_lixeira: str):
        self._encerrar_envio(envio, "enviado", na_lixeira, NA_LIXEIRA)

    def envio_incerto(self, envio: int):
        self._encerrar_envio(envio, "incerto", None, SUMIU)

    def _encerrar_envio(self, envio: int, estado: str, na_lixeira: str | None, motivo: str):
        with self.con:
            self.con.execute("UPDATE envio SET estado = ?, na_lixeira = ? WHERE id = ?", (estado, na_lixeira, envio))
            self.con.execute("UPDATE item SET motivo = ? WHERE id = (SELECT item FROM envio WHERE id = ?)", (motivo, envio))
            self.con.execute("DELETE FROM desfazer")  # não há como desfazer decisões sobre o que já saiu

    def envios_em_andamento(self) -> list[tuple[int, str, int]]:
        return self.con.execute("SELECT id, arquivo, tamanho FROM envio WHERE estado = 'enviando'").fetchall()

    def _aplicar(self, estados: dict):
        for f, (grupo, marca, concluido) in estados.items():
            self.con.execute("UPDATE item SET marca = ?, concluido = ? WHERE id = ?", (marca, concluido, f))
            self.con.execute("DELETE FROM grupo_item WHERE item = ?", (f,))
            if grupo is not None:
                self.con.execute("INSERT INTO grupo_item VALUES (?, ?)", (f, grupo))
