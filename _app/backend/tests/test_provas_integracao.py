import datetime

from fastapi.testclient import TestClient

from estudos import progresso
from estudos.agente import contexto, ferramentas
from estudos.config import carregar_settings
from estudos.historico import operacao
from estudos.main import create_app
from estudos.modelos import QuestaoEntrada
from estudos.repos import listas, livros, marcacoes, provas, topicos, unidades


def test_provas_isoladas_do_placar_e_integradas_ao_revisar_e_tutor(con, materia, tmp_path):
    hoje = datetime.date(2026, 4, 10)
    with operacao(con, "materia completa", materia.pasta) as op:
        u1 = unidades.criar(op, 1, "Vetores")
        u2 = unidades.criar(op, 2, "Retas e Planos")
        t1 = topicos.criar(op, u1, "Produto vetorial")
        t2 = topicos.criar(op, u2, "Equação do plano")

        l1 = listas.criar(op, "L1", "Lista 1", u1, liberacao="aberta")
        q_reg = listas.sincronizar_questoes(op, l1, [QuestaoEntrada("1", enunciado_md="Regular 1")])["1"]
        listas.vincular_topico(op, l1, t1)

        con.execute(
            "INSERT INTO fonte (tipo, caminho, sha256, importada_em, origem) VALUES ('livro', 'fontes/livros/l.pdf', 'h', '2026', 'manual')"
        )
        fid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        livros.criar(op, fid, "principal", titulo_obra="GA")
        s1 = livros.criar_secao(op, fid, "1.1", "Produto vetorial", 1, 10)
        s2 = livros.criar_secao(op, fid, "2.1", "Planos", 11, 20)
        livros.vincular_topico(op, t1, s1, confianca=0.9, confirmado=True)
        livros.vincular_topico(op, t2, s2, confianca=0.9, confirmado=True)

        p1 = listas.criar(op, "Final 26.1", "Final 26.1", None, liberacao="aberta", origem="importado", tipo="prova", semestre="2026.1")
        q_ids = listas.sincronizar_questoes(
            op, p1,
            [
                QuestaoEntrada("1", enunciado_md="Calcule u x v", pagina_pdf=1),
                QuestaoEntrada("2", enunciado_md="Ache o plano", pagina_pdf=1),
                QuestaoEntrada("3", enunciado_md="Questao sem topico", pagina_pdf=2),
            ],
        )
        provas.definir_topicos_manual(op, q_ids["1"], [t1], False)
        provas.definir_topicos_manual(op, q_ids["2"], [t2], False)
        marcacoes.definir(op, q_ids["1"], "ok")
        marcacoes.definir(op, q_ids["2"], "err")
        marcacoes.definir(op, q_ids["3"], "dub")

    # Progresso regular e placar continuam contando apenas L1 (1 questão)
    placar_u1 = marcacoes.placar(con, u1)
    assert (placar_u1.total, placar_u1.ok, placar_u1.err) == (1, 0, 0)
    top_u1 = progresso.topicos(con, u1, hoje)
    assert top_u1[0]["total"] == 1 and top_u1[0]["trabalhadas"] == 0
    assert [i["id"] for i in progresso.indice(con)["questoes"]] == [q_reg]

    # painel.marcacoes inclui marcações de provas
    estados = marcacoes.estados(con, u1)
    assert estados[q_ids["1"]] == "ok"
    assert estados[q_ids["2"]] == "err"
    assert estados[q_ids["3"]] == "dub"

    # revisar() agrupa questões de prova err/dub por (lista_id, unidade_da_questao)
    grupos = [g for g in progresso.revisar(con) if g["eh_prova"]]
    assert [(g["lista_codigo"], g["unidade"], [q["rotulo"] for q in g["questoes"]]) for g in grupos] == [
        ("Final 26.1", 2, ["2"]),
        ("Final 26.1", None, ["3"]),
    ]

    # Contexto da IA identifica como [Prova ...] e acha seção via questao_topico
    pedacos = contexto.montar_contexto(con, materia.pasta, f"questao:{q_ids['1']}", "tutor")
    assert pedacos[0].rotulo == "[Prova Final 26.1 #1]"

    # _salvar_resolucao da IA vincula unidade_id e secao_id do tópico da questão de prova
    settings = carregar_settings(tmp_path / "_app", materia.pasta.parent)
    ambiente = ferramentas.Ambiente(
        con=con, raiz=materia.pasta, settings=settings,
        alvo=f"questao:{q_ids['1']}", acao=lambda desc: operacao(con, desc, materia.pasta),
    )
    ferramentas._salvar_resolucao(ambiente, {"texto": "Use a regra da mão direita."})
    doc = con.execute("SELECT unidade_id, secao_id, questao_id FROM documento WHERE questao_id = ?", (q_ids["1"],)).fetchone()
    assert tuple(doc) == (u1, s1, q_ids["1"])

    # API PUT /marcacoes/{qid} devolve placar: None em questão de prova
    cliente = TestClient(create_app(settings), base_url="http://127.0.0.1:8790")
    resp = cliente.put(f"/api/materias/{materia.uid}/marcacoes/{q_ids['1']}", json={"estado": "dub"})
    assert resp.status_code == 200
    assert resp.json() == {"placar": None}
