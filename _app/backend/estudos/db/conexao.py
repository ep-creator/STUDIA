"""Conexões SQLite da matéria: PRAGMAs padronizados, transações explícitas e migrações versionadas."""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import count
from pathlib import Path

PASTA_MIGRACOES = Path(__file__).parent / "migracoes"
_PADRAO_MIGRACAO = re.compile(r"^(\d{4})_[\w-]+\.sql$")
_savepoints = count(1)


def conectar(caminho: Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(caminho), isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=5000")
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    return con


@contextmanager
def transacao(con: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Transação de escrita; quando já existe uma aberta, vira SAVEPOINT (desfaz só o bloco interno)."""
    if con.in_transaction:
        nome = f"sp_{next(_savepoints)}"
        con.execute(f"SAVEPOINT {nome}")
        try:
            yield con
        except BaseException:
            con.execute(f"ROLLBACK TO {nome}")
            con.execute(f"RELEASE {nome}")
            raise
        con.execute(f"RELEASE {nome}")
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
    except BaseException:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")


def _comandos(script: str) -> Iterator[str]:
    """Divide um script SQL em comandos completos (respeita ';' dentro de strings e triggers)."""
    buffer = ""
    for parte in script.split(";"):
        buffer += parte + ";"
        if sqlite3.complete_statement(buffer):
            if buffer.strip(" \t\r\n;"):
                yield buffer
            buffer = ""
    if buffer.strip(" \t\r\n;"):
        raise sqlite3.OperationalError(f"Comando SQL incompleto na migração: {buffer[:80]}")


def aplicar_migracoes(con: sqlite3.Connection, pasta: Path = PASTA_MIGRACOES) -> int:
    con.execute("CREATE TABLE IF NOT EXISTS schema_versao (versao INTEGER PRIMARY KEY, aplicada_em TEXT NOT NULL)")
    atual = con.execute("SELECT coalesce(max(versao), 0) FROM schema_versao").fetchone()[0]
    arquivos = sorted(
        (int(m.group(1)), p) for p in pasta.glob("*.sql") if (m := _PADRAO_MIGRACAO.match(p.name))
    )
    pendentes = [(versao, arquivo) for versao, arquivo in arquivos if versao > atual]
    if not pendentes:
        return atual
    # Em SQLite, PRAGMA foreign_keys = OFF é ignorado dentro de transações: precisa desligar antes do BEGIN para que
    # migrações que recriam tabelas (ex.: 0009) não acionem ON DELETE CASCADE, validando com foreign_key_check ao fim.
    fk_ativo = bool(con.execute("PRAGMA foreign_keys").fetchone()[0])
    desligar_fk = fk_ativo and not con.in_transaction
    if desligar_fk:
        con.execute("PRAGMA foreign_keys = OFF")
    try:
        for versao, arquivo in pendentes:
            with transacao(con):
                for comando in _comandos(arquivo.read_text(encoding="utf-8")):
                    con.execute(comando)
                erros = con.execute("PRAGMA foreign_key_check").fetchall()
                if erros:
                    raise sqlite3.IntegrityError(f"Violação de chave estrangeira na migração {versao}: {len(erros)} linha(s)")
                con.execute(
                    "INSERT INTO schema_versao (versao, aplicada_em) VALUES (?, datetime('now'))", (versao,)
                )
            atual = versao
    finally:
        if desligar_fk:
            con.execute("PRAGMA foreign_keys = ON")
    return atual
