import datetime

import pytest

from estudos.erros import DadoInvalido, NaoEncontrado
from estudos.historico import desfazer_ultimo, operacao
from estudos.modelos import QuestaoEntrada
from estudos.repos import documentos, livros, listas, provas, topicos, unidades


@pytest.fixture
def materia_base(con):
    with operacao(con, "base") as op:
        u1 = unidades.criar(op, 1, "Vetores")
        u2 = unidades.criar(op, 2, "Cônicas")
        t1 = topicos.criar(op, u1, "Produto vetorial")
        t2 = topicos.criar(op, u1, "Produto misto")
        t3 = topicos.criar(op, u2, "Elipse")
        l1 = listas.criar(op, "L1", "Lista 1", u1)
        listas.sincronizar_questoes(op, l1, [QuestaoEntrada("1", enunciado_md="Regular")])

        con.execute(
            "INSERT INTO fonte (tipo, caminho, sha256, importada_em, origem) VALUES ('livro', 'fontes/livros/ga.pdf', 'h1', '2026', 'manual')"
        )
        fid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        livros.criar(op, fid, "principal", titulo_obra="GA")
        s1 = livros.criar_secao(op, fid, "1.1", "Produto vetorial", 10, 20)
        livros.vincular_topico(op, t1, s1, confianca=0.9, confirmado=True)
    return {"u1": u1, "u2": u2, "t1": t1, "t2": t2, "t3": t3, "l1": l1, "s1": s1}


def test_criar_prova_sem_unidade_e_listar(con, materia_base, tmp_path):
    with operacao(con, "importar provas", tmp_path) as op:
        p_antiga = listas.criar(op, "EE1 24.1", "EE1 24.1", None, liberacao="aberta", origem="importado", tipo="prova", semestre="2024.1")
        q_antiga = listas.sincronizar_questoes(op, p_antiga, [QuestaoEntrada("1", enunciado_md="Q antiga", pagina_pdf=1)])["1"]
        p_nova = listas.criar(op, "EE1 26.1", "EE1 26.1", None, liberacao="aberta", origem="importado", tipo="prova", semestre="2026.1")
        q_nova = listas.sincronizar_questoes(op, p_nova, [QuestaoEntrada("1", enunciado_md="Q nova", pagina_pdf=1)])["1"]
        documentos.salvar(op, "resolucao", "res-antiga", "Resolução EE1 24.1-1", "Passo a passo", unidade_id=materia_base["u1"], secao_id=materia_base["s1"], questao_id=q_antiga, origem="agente")

    assert [l.codigo for l in listas.listar(con, materia_base["u1"])] == ["L1"]

    dados = provas.listar(con)
    assert [p["codigo"] for p in dados["provas"]] == ["EE1 26.1", "EE1 24.1"]
    assert dados["total_questoes"] == 2
    assert dados["pendentes_classificacao"] == 2
    assert str(q_antiga) in dados["resolucoes"]
    assert dados["resolucoes"][str(q_antiga)]["titulo"] == "Resolução EE1 24.1-1"
    top_t1 = next(t for t in dados["topicos"] if t["id"] == materia_base["t1"])
    assert top_t1["unidade"] == 1
    assert top_t1["secao"]["codigo"] == "1.1"
    assert q_nova != q_antiga


def test_definir_topicos_manual_preserva_undo_e_protege_da_ia(con, materia_base):
    with operacao(con, "prova") as op:
        pid = listas.criar(op, "EE1 26.1", "EE1 26.1", None, liberacao="aberta", origem="importado", tipo="prova", semestre="2026.1")
        ids = listas.sincronizar_questoes(op, pid, [QuestaoEntrada("1", enunciado_md="Vetores"), QuestaoEntrada("2", enunciado_md="Matrizes")])

    with operacao(con, "tag manual") as op:
        q1 = provas.definir_topicos_manual(op, ids["1"], [materia_base["t1"], materia_base["t2"]], fora_ementa=False)
    assert [t["id"] for t in q1["topicos"]] == [materia_base["t1"], materia_base["t2"]]
    assert q1["classificada"] is True
    assert all(t["origem"] == "manual" for t in q1["topicos"])

    # Apenas Q2 entra para classificar mesmo com reclassificar=True
    assert [q["questao_id"] for q in provas.questoes_para_classificar(con, reclassificar=True)] == [ids["2"]]

    # Chamar aplicar_classificacao_ia diretamente em Q1 não sobrescreve o vínculo manual
    agora = datetime.datetime.now().isoformat(timespec="seconds")
    provas.aplicar_classificacao_ia(con, ids["1"], [materia_base["t3"]], False, 0.9, agora)
    q1_depois = provas.obter_questao(con, ids["1"])
    assert [t["id"] for t in q1_depois["topicos"]] == [materia_base["t1"], materia_base["t2"]]

    # Desfazer restaura o estado anterior de Q1
    desfazer_ultimo(con)
    q1_desfeito = provas.obter_questao(con, ids["1"])
    assert q1_desfeito["topicos"] == []
    assert q1_desfeito["classificada"] is False


def test_aplicar_classificacao_ia_vazia_sem_fora_ementa_fica_pendente(con, materia_base):
    with operacao(con, "prova") as op:
        pid = listas.criar(op, "EE1 25.1", "EE1 25.1", None, liberacao="aberta", origem="importado", tipo="prova", semestre="2025.1")
        q_id = listas.sincronizar_questoes(op, pid, [QuestaoEntrada("1", enunciado_md="Algo")])[ "1"]

    provas.aplicar_classificacao_ia(con, q_id, [], False, 0.4, "2026-12-01T20:00:00")
    q = provas.obter_questao(con, q_id)
    assert q["classificada"] is False
    assert q["fora_ementa"] is False

    provas.aplicar_classificacao_ia(con, q_id, [], True, 0.9, "2026-12-01T20:01:00")
    q_fora = provas.obter_questao(con, q_id)
    assert q_fora["classificada"] is True
    assert q_fora["fora_ementa"] is True


def test_definir_topicos_valida_questao_de_prova_e_topicos(con, materia_base):
    q_regular = listas.listar_questoes(con, materia_base["l1"])[0].id
    with operacao(con, "inválido") as op, pytest.raises(NaoEncontrado):
        provas.definir_topicos_manual(op, q_regular, [materia_base["t1"]], False)

    with operacao(con, "prova") as op:
        pid = listas.criar(op, "EE1 26.1", "EE1 26.1", None, liberacao="aberta", origem="importado", tipo="prova", semestre="2026.1")
        q_id = listas.sincronizar_questoes(op, pid, [QuestaoEntrada("1", enunciado_md="Q")])[ "1"]
    with operacao(con, "tópico inexistente") as op, pytest.raises(DadoInvalido):
        provas.definir_topicos_manual(op, q_id, [9999], False)


def test_fora_da_ementa_marcada_a_mao_fica_protegida_da_ia(con, materia_base):
    """Marcar 'fora da ementa' à mão não cria vínculo de tópico; mesmo assim o 'Reclassificar todas' não pode desfazê-la."""
    with operacao(con, "prova") as op:
        pid = listas.criar(op, "EE1 23.1", "EE1 23.1", None, liberacao="aberta", origem="importado", tipo="prova", semestre="2023.1")
        q_id = listas.sincronizar_questoes(op, pid, [QuestaoEntrada("1", enunciado_md="Matrizes")])["1"]
    with operacao(con, "fora da ementa") as op:
        provas.definir_topicos_manual(op, q_id, [], fora_ementa=True)

    assert q_id not in [q["questao_id"] for q in provas.questoes_para_classificar(con, reclassificar=True)]
    provas.aplicar_classificacao_ia(con, q_id, [materia_base["t1"]], False, 0.9, "2026-12-01T20:00:00")
    q = provas.obter_questao(con, q_id)
    assert q["fora_ementa"] is True and q["topicos"] == []

    desfazer_ultimo(con)   # desfazer a marcação devolve a questão à IA
    assert q_id in [q["questao_id"] for q in provas.questoes_para_classificar(con)]


def test_tirar_todos_os_topicos_a_mao_devolve_a_questao_para_a_ia(con, materia_base):
    with operacao(con, "prova") as op:
        pid = listas.criar(op, "EE1 22.1", "EE1 22.1", None, liberacao="aberta", origem="importado", tipo="prova", semestre="2022.1")
        q_id = listas.sincronizar_questoes(op, pid, [QuestaoEntrada("1", enunciado_md="Vetores")])["1"]
    with operacao(con, "tag") as op:
        provas.definir_topicos_manual(op, q_id, [materia_base["t1"]], fora_ementa=False)
    with operacao(con, "limpar") as op:
        provas.definir_topicos_manual(op, q_id, [], fora_ementa=False)
    assert q_id in [q["questao_id"] for q in provas.questoes_para_classificar(con)]
