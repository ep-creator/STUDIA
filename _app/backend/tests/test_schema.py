import sqlite3

import pytest

from estudos.db.conexao import aplicar_migracoes, conectar

TABELAS = {
    "materia", "unidade", "evento", "horario_aula", "topico", "fonte", "livro", "secao_livro", "topico_secao",
    "lista", "lista_secao", "lista_topico", "questao", "questao_topico", "simulado", "marcacao", "sessao_estudo", "sessao_questao", "formula",
    "documento", "nota_avaliacao", "criterio_correcao", "historico_grupo", "historico_mudanca", "schema_versao",
}


@pytest.fixture
def con_vazia(tmp_path):
    con = conectar(tmp_path / "materia.db")
    aplicar_migracoes(con)
    return con


def _lista_com_questao(con):
    con.execute("INSERT INTO unidade (numero, titulo, origem) VALUES (1, 'U1', 'manual')")
    con.execute("INSERT INTO lista (codigo, titulo, unidade_id, liberacao, ordem, origem) VALUES ('L1', 'Lista 1', 1, 'auto', 1, 'manual')")
    con.execute("INSERT INTO questao (lista_id, rotulo, ordem, linha) VALUES (1, '1', 1, 1)")


def test_tabelas_existem(con_vazia):
    nomes = {r[0] for r in con_vazia.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert TABELAS <= nomes


def test_check_estado_marcacao(con_vazia):
    _lista_com_questao(con_vazia)
    with pytest.raises(sqlite3.IntegrityError):
        con_vazia.execute("INSERT INTO marcacao (questao_id, estado, atualizado_em) VALUES (1, 'talvez', 'x')")


def test_check_origem(con_vazia):
    with pytest.raises(sqlite3.IntegrityError):
        con_vazia.execute("INSERT INTO unidade (numero, titulo, origem) VALUES (1, 'U1', 'chute')")


def test_cascade_lista_apaga_questoes_e_marcacoes(con_vazia):
    _lista_com_questao(con_vazia)
    con_vazia.execute("INSERT INTO marcacao (questao_id, estado, atualizado_em) VALUES (1, 'ok', 'x')")
    con_vazia.execute("DELETE FROM lista WHERE id = 1")
    assert con_vazia.execute("SELECT count(*) FROM questao").fetchone()[0] == 0
    assert con_vazia.execute("SELECT count(*) FROM marcacao").fetchone()[0] == 0


def test_restrict_unidade_com_lista(con_vazia):
    _lista_com_questao(con_vazia)
    with pytest.raises(sqlite3.IntegrityError):
        con_vazia.execute("DELETE FROM unidade WHERE id = 1")


def test_unique_rotulo_por_lista(con_vazia):
    _lista_com_questao(con_vazia)
    with pytest.raises(sqlite3.IntegrityError):
        con_vazia.execute("INSERT INTO questao (lista_id, rotulo, ordem, linha) VALUES (1, '1', 2, 2)")


def test_evento_sobrevive_a_unidade_apagada(con_vazia):
    con_vazia.execute("INSERT INTO unidade (numero, titulo, origem) VALUES (1, 'U1', 'manual')")
    con_vazia.execute("INSERT INTO evento (tipo, data, unidade_id, descricao, origem) VALUES ('prova', '2026-09-14', 1, '', 'manual')")
    con_vazia.execute("DELETE FROM unidade WHERE id = 1")
    assert con_vazia.execute("SELECT unidade_id FROM evento").fetchone()[0] is None


def test_migracao_0009_preserva_dados_e_fks(tmp_path):
    from estudos.db.conexao import PASTA_MIGRACOES, _comandos, transacao

    con = conectar(tmp_path / "antigo.db")
    con.execute("CREATE TABLE IF NOT EXISTS schema_versao (versao INTEGER PRIMARY KEY, aplicada_em TEXT NOT NULL)")
    arquivos = sorted(p for p in PASTA_MIGRACOES.glob("*.sql") if int(p.name[:4]) < 9)
    for p in arquivos:
        with transacao(con):
            for cmd in _comandos(p.read_text(encoding="utf-8")):
                con.execute(cmd)
            con.execute("INSERT INTO schema_versao (versao, aplicada_em) VALUES (?, datetime('now'))", (int(p.name[:4]),))

    # Popula linhas que referenciam lista(id) e questao(id): com FKs ligadas durante DROP TABLE lista, tudo seria apagado em cascata.
    con.execute("INSERT INTO unidade (numero, titulo, origem) VALUES (1, 'U1', 'manual')")
    con.execute("INSERT INTO fonte (tipo, caminho, sha256, importada_em, origem) VALUES ('lista', 'l.pdf', 'abc', '2026', 'manual')")
    con.execute("INSERT INTO lista (codigo, titulo, unidade_id, fonte_id, liberacao, ordem, origem) VALUES ('L1', 'Lista 1', 1, 1, 'auto', 1, 'manual')")
    con.execute("INSERT INTO questao (lista_id, rotulo, ordem, linha, enunciado_md) VALUES (1, '1', 1, 1, 'Calcule x')")
    con.execute("INSERT INTO marcacao (questao_id, estado, atualizado_em) VALUES (1, 'ok', '2026')")
    con.execute("INSERT INTO sessao_estudo (unidade_id, codigo, foco_md, ordem, origem) VALUES (1, 'S1', 'foco', 1, 'manual')")
    con.execute("INSERT INTO sessao_questao (sessao_id, questao_id) VALUES (1, 1)")
    con.execute("INSERT INTO documento (tipo, caminho, titulo, questao_id, origem, atualizado_em) VALUES ('resolucao', 'conteudo/resolucoes/1.md', 'R1', 1, 'manual', '2026')")

    aplicar_migracoes(con)

    assert con.execute("SELECT count(*) FROM lista WHERE codigo = 'L1' AND tipo = 'lista'").fetchone()[0] == 1
    assert con.execute("SELECT count(*) FROM questao").fetchone()[0] == 1
    assert con.execute("SELECT count(*) FROM marcacao").fetchone()[0] == 1
    assert con.execute("SELECT count(*) FROM sessao_questao").fetchone()[0] == 1
    assert con.execute("SELECT count(*) FROM documento WHERE questao_id = 1").fetchone()[0] == 1
    assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []

    # Agora aceita lista do tipo 'prova' sem unidade_id
    con.execute("INSERT INTO lista (codigo, titulo, unidade_id, tipo, semestre, liberacao, ordem, origem) VALUES ('EE1 26.1', 'EE1 26.1', NULL, 'prova', '2026.1', 'aberta', 1, 'importado')")
    assert con.execute("SELECT tipo, semestre, unidade_id FROM lista WHERE codigo = 'EE1 26.1'").fetchone()[:] == ("prova", "2026.1", None)

