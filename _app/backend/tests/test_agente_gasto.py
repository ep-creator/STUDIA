import datetime
import shutil
import sqlite3
from contextlib import closing

from estudos.agente import conversas
from estudos.agente.gasto import ARQUIVO, ESTIMATIVA_PADRAO, Gasto
from estudos.db.conexao import conectar
from estudos.workspace import criar_materia, mover_para_lixeira

HOJE = datetime.date(2026, 10, 27)


def _respostas(materia, custos, quando=None):
    with closing(conectar(materia.db)) as con:
        c = conversas.conversa_ativa(con, "geral", "estrategista")
        for v in custos:
            conversas.adicionar(con, c.id, "agente", "x", tokens_entrada=10, tokens_saida=5, custo_brl=v, modelo="m")
        if quando:
            con.execute("UPDATE mensagem SET criada_em = ?", (quando,))
        con.commit()


def test_copia_inicial_soma_as_materias_e_a_lixeira(tmp_path):
    estado = tmp_path / "_estado"
    a, b, c = (criar_materia(tmp_path, n) for n in ("A", "B", "C"))
    _respostas(a, [0.10, 0.20], "2026-10-05T10:00:00")
    _respostas(b, [0.05], "2026-10-06T10:00:00")
    _respostas(c, [0.30], "2026-10-07T10:00:00")
    with closing(conectar(b.db)) as con:   # mês passado não entra no total do mês
        cid = conversas.conversa_ativa(con, "geral", "estrategista").id
        con.execute("INSERT INTO mensagem (conversa_id, autor, texto, tokens_entrada, tokens_saida, custo_brl, criada_em) "
                    "VALUES (?, 'agente', 'velha', 0, 0, 9.0, '2026-09-30T10:00:00')", (cid,))
        con.commit()
    mover_para_lixeira(tmp_path, c.uid)    # na lixeira antes da primeira abertura: o gasto dela também conta
    assert Gasto(estado, tmp_path).total_do_mes(HOJE) == 0.65


def test_apagar_a_materia_nao_zera_o_mes(tmp_path):
    estado = tmp_path / "_estado"
    m = criar_materia(tmp_path, "A")
    gasto = Gasto(estado, tmp_path)
    gasto.registrar(m.uid, "gemini-3.8-flash", 100, 50, 0.40)
    shutil.rmtree(m.pasta)
    assert Gasto(estado, tmp_path).total_do_mes(datetime.date.today()) == 0.40


def test_copia_roda_uma_vez_so_mesmo_sem_gasto(tmp_path):
    estado = tmp_path / "_estado"
    assert Gasto(estado, tmp_path).total_do_mes(HOJE) == 0     # instalação nova: marca a cópia como feita, sem nada
    m = criar_materia(tmp_path, "A")
    _respostas(m, [0.50], "2026-10-05T10:00:00")              # gasto já registrado pelo laço não pode entrar de novo
    assert Gasto(estado, tmp_path).total_do_mes(HOJE) == 0
    with closing(sqlite3.connect(estado / ARQUIVO)) as con:
        assert con.execute("SELECT count(*) FROM meta WHERE chave = 'copia_das_materias'").fetchone()[0] == 1


def test_estimativa_padrao_e_pelo_maior_recente(tmp_path):
    gasto = Gasto(tmp_path / "_estado", tmp_path)
    assert gasto.estimativa() == ESTIMATIVA_PADRAO
    for v in (0.01, 0.08, 0.02):
        gasto.registrar("uid", "m", 1, 1, v)
    assert gasto.estimativa() == 0.08


def test_materia_antiga_sem_tabelas_do_agente_e_ignorada(tmp_path):
    pasta = tmp_path / "Velha"
    pasta.mkdir()
    with closing(sqlite3.connect(pasta / "materia.db")) as con:
        con.execute("CREATE TABLE materia (uid TEXT, nome TEXT)")
        con.commit()
    assert Gasto(tmp_path / "_estado", tmp_path).total_do_mes(HOJE) == 0
