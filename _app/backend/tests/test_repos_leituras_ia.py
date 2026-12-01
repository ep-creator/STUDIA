"""Leituras com IA guardadas fora do rascunho (tabela leitura_ia) e ligadas às importações."""

import shutil
import sqlite3
from contextlib import closing

from fastapi.testclient import TestClient

from estudos.config import carregar_settings
from estudos.db.conexao import PASTA_MIGRACOES, aplicar_migracoes, conectar
from estudos.historico import operacao
from estudos.main import create_app
from estudos.repos import fontes, importacoes, leituras_ia


def _fonte(con, materia, caminho="fontes/documentos/a.pdf") -> int:
    arquivo = materia.pasta / caminho
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_bytes(b"%PDF-1.4 " + caminho.encode())
    with operacao(con, "fonte", materia.pasta) as op:
        return fontes.registrar(op, "calendario", caminho, "a", 1, origem="importado")


def test_migracao_em_banco_existente(tmp_path):
    antigas = tmp_path / "migracoes"
    antigas.mkdir()
    for p in sorted(PASTA_MIGRACOES.glob("*.sql")):
        if not p.name.startswith("0008"):
            shutil.copy(p, antigas / p.name)
    db = tmp_path / "materia.db"
    with closing(sqlite3.connect(db)) as con:
        aplicar_migracoes(con, antigas)
        con.execute("INSERT INTO fonte (tipo, caminho, titulo, paginas, sha256, origem, importada_em) "
                    "VALUES ('outro', 'x.pdf', 'x', 1, 'abc', 'importado', '2026-12-01')")
        con.execute("INSERT INTO importacao (fonte_id, tipo, proposta_json, criada_em) VALUES (1, 'outro', '{}', '2026-12-01')")
        con.commit()
    with closing(conectar(db)) as con:
        assert importacoes.obter(con, 1).leitura_ia_id is None


def test_registrar_e_obter(con, materia):
    fid = _fonte(con, materia)
    lid = leituras_ia.registrar(con, fid, "gemini-3.8-flash", 1200, 300, 0.012, {"observacoes": "nota"}, ["a"])
    leitura = leituras_ia.obter(con, lid)
    assert (leitura.fonte_id, leitura.modelo, leitura.tokens_entrada, leitura.tokens_saida, leitura.custo_brl) == (
        fid, "gemini-3.8-flash", 1200, 300, 0.012)
    assert leitura.resultado == {"observacoes": "nota"} and leitura.avisos == ["a"] and leitura.lida_em


def test_pendentes_da_fonte(con, materia):
    fid = _fonte(con, materia)
    a = importacoes.criar(con, fid, "calendario", {})
    b = importacoes.criar(con, fid, "programa", {})
    c = importacoes.criar(con, fid, "turma", {})
    importacoes.marcar(con, b, "confirmada")
    assert [i.id for i in importacoes.pendentes_da_fonte(con, fid)] == [a, c]


def test_apagar_fonte_apaga_leitura(con, materia):
    fid = _fonte(con, materia)
    lid = leituras_ia.registrar(con, fid, "m", 1, 1, 0.0, {}, [])
    con.execute("DELETE FROM importacao WHERE fonte_id = ?", (fid,))
    con.execute("DELETE FROM fonte WHERE id = ?", (fid,))
    assert con.execute("SELECT count(*) FROM leitura_ia WHERE id = ?", (lid,)).fetchone()[0] == 0


def test_vincular_e_saida(tmp_path):
    (tmp_path / "_app").mkdir()
    cliente = TestClient(create_app(carregar_settings(tmp_path / "_app", tmp_path, ambiente={})), base_url="http://127.0.0.1:8790")
    uid = cliente.post("/api/materias", json={"nome": "Cálculo 2"}).json()["uid"]
    pasta = next(p for p in tmp_path.iterdir() if (p / "materia.db").is_file())
    (pasta / "fontes/documentos").mkdir(parents=True, exist_ok=True)
    (pasta / "fontes/documentos/a.pdf").write_bytes(b"%PDF-1.4 a")
    with closing(conectar(pasta / "materia.db")) as con:
        with operacao(con, "fonte", pasta) as op:
            fid = fontes.registrar(op, "calendario", "fontes/documentos/a.pdf", "a", 1, origem="importado")
        sem = importacoes.criar(con, fid, "calendario", {"unidades": [], "eventos": []})
        com = importacoes.criar(con, fid, "programa", {"unidades": []})
        lid = leituras_ia.registrar(con, fid, "gemini-3.8-flash", 1, 1, 0.03, {"observacoes": "nota"}, ["a"])
        importacoes.vincular_leitura(con, com, lid)
        con.commit()
    base = f"/api/materias/{uid}/importacoes"
    assert cliente.get(f"{base}/{sem}").json()["leitura_ia"] is None
    leitura = cliente.get(f"{base}/{com}").json()["leitura_ia"]
    assert leitura["modelo"] == "gemini-3.8-flash" and leitura["custo_brl"] == 0.03
    assert leitura["observacoes"] == "nota" and leitura["avisos"] == ["a"] and leitura["lida_em"]
