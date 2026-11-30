"""Cópia consistente de todos os bancos SQLite, para o backup noturno (`python -m estudos backup --destino PASTA`).

Copiar `materia.db` com cp/rsync enquanto o app escreve (WAL) pode gerar uma cópia rasgada; `Connection.backup()`
copia um retrato transacional. Roda dentro do contêiner, como o mesmo usuário (uid 1000) dono dos bancos: rodar como
root no host criaria `-wal`/`-shm` de root e trancaria o app fora dos próprios bancos.

A regra espelha exatamente o que o rsync do host deixa de fora (`*.db`, `.indice/`, `_backup_dbs/`): **todo** `*.db`
do workspace é copiado aqui — matérias, a lixeira, `_estado/` e o que vier depois —, menos o índice de busca
(refeito sozinho) e a própria pasta de destino.
"""

import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

PASTAS_IGNORADAS = frozenset({".indice"})
MARCA = ".backup-studia"   # só se esvazia uma pasta que este comando criou: um --destino errado não apaga matéria
_CABECALHO_SQLITE = b"SQLite format 3\x00"


class FalhaBackup(RuntimeError):
    pass


def _eh_sqlite(arquivo: Path) -> bool:
    """Thumbs.db do Windows e afins também terminam em .db: só copia o que é banco SQLite de verdade."""
    try:
        with arquivo.open("rb") as f:
            return f.read(16) == _CABECALHO_SQLITE
    except OSError:
        return False


def _copiar(origem: Path, destino: Path) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(f"{origem.resolve().as_uri()}?mode=ro", uri=True, timeout=30)) as src, \
            closing(sqlite3.connect(destino)) as dst:
        src.execute("PRAGMA busy_timeout=30000")
        src.backup(dst)
    with closing(sqlite3.connect(destino)) as dst:
        resultado = dst.execute("PRAGMA quick_check").fetchone()[0]
    if resultado != "ok":
        raise FalhaBackup(f"{origem}: quick_check da cópia devolveu {resultado!r}")


def _bancos(raiz: Path, pular: Path) -> list[Path]:
    achados: list[Path] = []
    for pasta, subpastas, arquivos in os.walk(raiz, followlinks=False):
        atual = Path(pasta)
        subpastas[:] = sorted(s for s in subpastas
                              if s not in PASTAS_IGNORADAS and (atual / s).resolve() != pular and not (atual / s).is_symlink())
        achados += [atual / a for a in sorted(arquivos) if a.endswith(".db") and _eh_sqlite(atual / a)]
    return achados


def fazer_backup(workspace: Path, estado_dir: Path, destino: Path) -> list[Path]:
    """Esvazia `destino` e copia para lá cada banco, no mesmo caminho relativo ao workspace. O estado fora do
    workspace (no PC, `_app/`) vai para `destino/_estado/`. Devolve as cópias feitas."""
    workspace, estado_dir, destino = Path(workspace).resolve(), Path(estado_dir).resolve(), Path(destino).resolve()
    if destino == workspace or workspace.is_relative_to(destino):
        raise FalhaBackup(f"o destino {destino} não pode conter as matérias")
    if destino.exists() and any(destino.iterdir()):
        if not (destino / MARCA).is_file():
            raise FalhaBackup(f"{destino} já tem arquivos e não foi criada por este comando; escolha uma pasta vazia")
        shutil.rmtree(destino)
    destino.mkdir(parents=True, exist_ok=True)
    (destino / MARCA).write_text("Cópia dos bancos do STUDIA: esta pasta é apagada e refeita a cada backup.\n",
                                 encoding="utf-8")

    pares = [(b, destino / b.relative_to(workspace)) for b in _bancos(workspace, destino)]
    if not estado_dir.is_relative_to(workspace) and estado_dir.is_dir():
        pares += [(b, destino / "_estado" / b.name) for b in sorted(estado_dir.glob("*.db")) if _eh_sqlite(b)]
    for origem, alvo in pares:
        try:
            _copiar(origem, alvo)
        except sqlite3.Error as e:
            raise FalhaBackup(f"{origem}: {e}") from e
    return [alvo for _, alvo in pares]
