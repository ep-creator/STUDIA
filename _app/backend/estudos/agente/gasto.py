"""Gasto com o assistente, guardado fora das matérias (`<estado_dir>/gasto_ia.db`).

O teto do mês é do usuário, não da matéria: se o gasto ficasse só no `materia.db`, mandar a matéria para a lixeira (ou
apagá-la) zerava o mês. Aqui cada resposta vira uma linha que nenhuma ação na tela apaga.

Na primeira abertura num workspace que já tinha conversas, o histórico de custo das matérias (e das que estão na
lixeira) é copiado uma vez. Quem marca que a cópia já foi feita é a tabela `meta`, não "a tabela está vazia": uma
instalação nova sem gasto também começa vazia e não deve refazer a cópia a cada abertura.
"""

import datetime
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

from estudos.workspace import ARQUIVO_DB

ARQUIVO = "gasto_ia.db"
PASTA_LIXEIRA = "_lixeira"
ESTIMATIVA_PADRAO = 0.05   # R$ por resposta quando ainda não há histórico de custo
_CHAVE_COPIA = "copia_das_materias"
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS uso_ia (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    materia_uid    TEXT,
    modelo         TEXT NOT NULL DEFAULT '',
    tokens_entrada INTEGER NOT NULL DEFAULT 0,
    tokens_saida   INTEGER NOT NULL DEFAULT 0,
    custo_brl      REAL NOT NULL DEFAULT 0,
    criado_em      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_uso_ia_criado_em ON uso_ia (criado_em);
"""
_trava = threading.Lock()   # a cópia inicial roda uma vez mesmo com duas respostas começando juntas


def _agora() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _pastas_com_banco(workspace: Path) -> list[Path]:
    """Matérias ativas (pastas que não começam com _ ou .) e as da lixeira."""
    pastas: list[Path] = []
    if workspace.is_dir():
        pastas += [p for p in sorted(workspace.iterdir()) if p.is_dir() and p.name[0] not in "_." and (p / ARQUIVO_DB).is_file()]
    lixeira = workspace / PASTA_LIXEIRA
    if lixeira.is_dir():
        pastas += [p for p in sorted(lixeira.iterdir()) if p.is_dir() and (p / ARQUIVO_DB).is_file()]
    return pastas


def _custos_da_materia(pasta: Path) -> list[tuple]:
    """(uid, modelo, entrada, saída, custo, criada_em) das respostas com custo; só leitura, sem migrar o banco."""
    try:
        with closing(sqlite3.connect(f"{(pasta / ARQUIVO_DB).resolve().as_uri()}?mode=ro", uri=True)) as con:
            uid = (con.execute("SELECT uid FROM materia").fetchone() or [None])[0]
            return [(uid, *linha) for linha in con.execute(
                "SELECT coalesce(modelo, ''), tokens_entrada, tokens_saida, custo_brl, criada_em FROM mensagem "
                "WHERE custo_brl > 0 OR tokens_entrada > 0 OR tokens_saida > 0")]
    except sqlite3.DatabaseError:   # banco antigo sem as tabelas do agente, ou ilegível: não tem gasto a copiar
        return []


class Gasto:
    def __init__(self, estado_dir: Path, workspace: Path) -> None:
        self.arquivo = Path(estado_dir) / ARQUIVO
        self.workspace = Path(workspace)

    def _conectar(self) -> sqlite3.Connection:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.arquivo, timeout=5, isolation_level=None)
        con.execute("PRAGMA busy_timeout=5000")
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(_ESQUEMA)
        self._copiar_das_materias(con)
        return con

    def _copiar_das_materias(self, con: sqlite3.Connection) -> None:
        if con.execute("SELECT 1 FROM meta WHERE chave = ?", (_CHAVE_COPIA,)).fetchone():
            return
        with _trava:
            con.execute("BEGIN IMMEDIATE")
            try:
                if not con.execute("SELECT 1 FROM meta WHERE chave = ?", (_CHAVE_COPIA,)).fetchone():
                    for pasta in _pastas_com_banco(self.workspace):
                        con.executemany(
                            "INSERT INTO uso_ia (materia_uid, modelo, tokens_entrada, tokens_saida, custo_brl, criado_em) "
                            "VALUES (?, ?, ?, ?, ?, ?)", _custos_da_materia(pasta))
                    con.execute("INSERT INTO meta (chave, valor) VALUES (?, ?)", (_CHAVE_COPIA, _agora()))
                con.execute("COMMIT")
            except BaseException:
                con.execute("ROLLBACK")
                raise

    def registrar(self, materia_uid: str | None, modelo: str, tokens_entrada: int, tokens_saida: int, custo_brl: float) -> None:
        with closing(self._conectar()) as con:
            con.execute("INSERT INTO uso_ia (materia_uid, modelo, tokens_entrada, tokens_saida, custo_brl, criado_em) "
                        "VALUES (?, ?, ?, ?, ?, ?)", (materia_uid, modelo or "", tokens_entrada, tokens_saida, custo_brl, _agora()))

    def total_do_mes(self, hoje: datetime.date) -> float:
        inicio = hoje.replace(day=1).isoformat()
        with closing(self._conectar()) as con:
            return round(con.execute("SELECT coalesce(sum(custo_brl), 0) FROM uso_ia WHERE criado_em >= ?", (inicio,)).fetchone()[0], 4)

    def estimativa(self) -> float:
        """Quanto uma resposta deve custar: o maior custo entre as 10 últimas (o teto erra para o lado seguro)."""
        with closing(self._conectar()) as con:
            recentes = [r[0] for r in con.execute(
                "SELECT custo_brl FROM uso_ia WHERE custo_brl > 0 ORDER BY criado_em DESC, id DESC LIMIT 10")]
        return max(recentes) if recentes else ESTIMATIVA_PADRAO
