import sqlite3
from contextlib import closing

import pytest

from estudos.__main__ import main
from estudos.agente.gasto import Gasto
from estudos.backup import MARCA, FalhaBackup, fazer_backup
from estudos.workspace import criar_materia, mover_para_lixeira


def _linhas(db, tabela):
    with closing(sqlite3.connect(db)) as con:
        return con.execute(f"SELECT count(*) FROM {tabela}").fetchone()[0]


@pytest.fixture
def servidor(tmp_path):
    """O layout do contêiner: /data com as matérias, a lixeira e _estado/ (gasto_ia.db) dentro."""
    data = tmp_path / "data"
    data.mkdir()
    criar_materia(data, "Cálculo 2")
    lixo = criar_materia(data, "Física")
    mover_para_lixeira(data, lixo.uid)
    estado = data / "_estado"
    Gasto(estado, data).registrar("uid", "m", 1, 1, 0.1)
    (data / "Cálculo 2" / ".indice").mkdir()
    sqlite3.connect(data / "Cálculo 2" / ".indice" / "indice.db").close()
    (data / "Cálculo 2" / "figuras" / "Thumbs.db").write_bytes(b"\xd0\xcf\x11\xe0 nao e sqlite")
    return data, estado


def test_copia_todo_banco_menos_o_indice(servidor):
    data, estado = servidor
    destino = data / "_backup_dbs"
    copiados = {p.relative_to(destino).as_posix() for p in fazer_backup(data, estado, destino)}
    [na_lixeira] = [c for c in copiados if c.startswith("_lixeira/")]
    assert copiados == {"Cálculo 2/materia.db", na_lixeira, "_estado/gasto_ia.db"}
    assert na_lixeira.endswith("/materia.db")
    assert _linhas(destino / "_estado/gasto_ia.db", "uso_ia") == 1
    assert _linhas(destino / "Cálculo 2/materia.db", "materia") == 1


def test_refazer_o_backup_nao_copia_a_copia(servidor):
    data, estado = servidor
    destino = data / "_backup_dbs"
    fazer_backup(data, estado, destino)
    segunda = fazer_backup(data, estado, destino)
    assert len(segunda) == 3 and not any("_backup_dbs" in p.relative_to(destino).as_posix() for p in segunda)


def test_estado_fora_do_workspace_vai_para_estado(tmp_path):
    data, app = tmp_path / "ws", tmp_path / "_app"
    criar_materia(data, "A")
    Gasto(app, data).registrar("uid", "m", 1, 1, 0.1)
    copiados = {p.relative_to(tmp_path / "out").as_posix() for p in fazer_backup(data, app, tmp_path / "out")}
    assert copiados == {"A/materia.db", "_estado/gasto_ia.db"}


def test_nao_esvazia_pasta_que_nao_criou(servidor):
    data, estado = servidor
    with pytest.raises(FalhaBackup):
        fazer_backup(data, estado, data / "Cálculo 2")         # --destino errado: a matéria fica intacta
    assert (data / "Cálculo 2" / "materia.db").is_file()
    with pytest.raises(FalhaBackup):
        fazer_backup(data, estado, data.parent)                 # destino que contém o workspace


def test_comando_backup(servidor, capsys):
    data, estado = servidor
    with pytest.raises(SystemExit) as saida:
        main(["backup", "--destino", str(data / "_backup_dbs"), "--workspace", str(data), "--estado", str(estado)],
             app_dir=data.parent / "_app")
    assert saida.value.code == 0 and "3 banco(s)" in capsys.readouterr().out
    assert (data / "_backup_dbs" / MARCA).is_file()
