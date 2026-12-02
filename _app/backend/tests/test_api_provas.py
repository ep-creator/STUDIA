import threading
import time

from fastapi.testclient import TestClient

from estudos.agente.modelo import ErroModelo, LeitorFalso, Uso
from estudos.agente.segredos import gravar_chave
from estudos.config import carregar_settings
from estudos.db.conexao import conectar
from estudos.historico import operacao
from estudos.main import create_app
from estudos.modelos import QuestaoEntrada
from estudos.repos import documentos, livros, listas, topicos, unidades
from estudos.workspace import ARQUIVO_DB, criar_materia


def _setup_workspace(tmp_path):
    app_dir = tmp_path / "_app"
    app_dir.mkdir()
    ws = tmp_path / "ws"
    ws.mkdir()
    ref = criar_materia(ws, "Geometria Analitica")
    con = conectar(ref.pasta / ARQUIVO_DB)
    with operacao(con, "init", ref.pasta) as op:
        u1 = unidades.criar(op, 1, "Vetores")
        t1 = topicos.criar(op, u1, "Produto vetorial")
        t2 = topicos.criar(op, u1, "Produto misto")

        con.execute("INSERT INTO fonte (tipo, caminho, sha256, importada_em, origem) VALUES ('livro', 'fontes/livros/l.pdf', 'h', '2026', 'manual')")
        fid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        livros.criar(op, fid, "principal", titulo_obra="GA")
        s1 = livros.criar_secao(op, fid, "1.1", "Vetorial", 1, 10)
        livros.vincular_topico(op, t1, s1, confianca=0.9, confirmado=True)

        pid = listas.criar(op, "EE1 26.1", "EE1 26.1", None, liberacao="aberta", origem="importado", tipo="prova", semestre="2026.1")
        q_ids = listas.sincronizar_questoes(
            op, pid,
            [QuestaoEntrada("1", enunciado_md="Q1", pagina_pdf=1), QuestaoEntrada("2", enunciado_md="Q2", pagina_pdf=1)],
        )
        documentos.salvar(op, "resolucao", "ee1-1", "Resolução EE1 26.1-1", "Corpo", unidade_id=u1, secao_id=s1, questao_id=q_ids["1"], origem="manual")
    con.close()
    settings = carregar_settings(app_dir, ws)
    return app_dir, settings, ref.uid, [t1, t2], q_ids


def test_api_provas_listar_e_editar_manual_com_desfazer(tmp_path):
    _, settings, uid, tids, q_ids = _setup_workspace(tmp_path)
    cliente = TestClient(create_app(settings), base_url="http://127.0.0.1:8790")

    r = cliente.get(f"/api/materias/{uid}/provas")
    assert r.status_code == 200
    dados = r.json()
    assert dados["total_questoes"] == 2
    assert dados["pendentes_classificacao"] == 2
    assert str(q_ids["1"]) in dados["resolucoes"]
    assert dados["topicos"][0]["secao"]["codigo"] == "1.1"

    put = cliente.put(
        f"/api/materias/{uid}/provas/questoes/{q_ids['1']}/topicos",
        json={"topico_ids": [tids[0], tids[1]], "fora_ementa": False},
    )
    assert put.status_code == 200
    assert [t["id"] for t in put.json()["topicos"]] == tids
    assert put.json()["classificada"] is True

    # Desfazer desfaz edição manual
    desf = cliente.post(f"/api/materias/{uid}/historico/desfazer")
    assert desf.status_code == 200
    r2 = cliente.get(f"/api/materias/{uid}/provas").json()
    assert r2["provas"][0]["questoes"][0]["topicos"] == []
    assert r2["provas"][0]["questoes"][0]["classificada"] is False

    # Tópico inexistente → 422; questão inexistente → 404
    assert cliente.put(f"/api/materias/{uid}/provas/questoes/{q_ids['1']}/topicos", json={"topico_ids": [999]}).status_code == 422
    assert cliente.put(f"/api/materias/{uid}/provas/questoes/9999/topicos", json={"topico_ids": [tids[0]]}).status_code == 404


def test_api_provas_classificacao_segundo_plano_concorrencia_e_erro(tmp_path):
    app_dir, settings, uid, tids, q_ids = _setup_workspace(tmp_path)
    gravar_chave(app_dir, "chave-teste")
    app = create_app(settings)
    cliente = TestClient(app, base_url="http://127.0.0.1:8790")

    est = cliente.get(f"/api/materias/{uid}/provas/classificacao/estimativa")
    assert est.status_code == 200
    assert est.json()["questoes"] == 2 and est.json()["pode"] is True

    evento = threading.Event()
    class LeitorLento(LeitorFalso):
        def ler_json(self, sistema, partes, esquema):
            evento.wait(timeout=2)
            return super().ler_json(sistema, partes, esquema)

    app.state.leitor_ia = LeitorLento([
        {"classificacoes": [
            {"questao_id": q_ids["1"], "topico_ids": [tids[0]], "fora_ementa": False, "confianca": "alta"},
            {"questao_id": q_ids["2"], "topico_ids": [tids[1]], "fora_ementa": False, "confianca": "alta"},
        ]}
    ], uso=Uso(500, 200))

    r_post = cliente.post(f"/api/materias/{uid}/provas/classificacao", json={})
    assert r_post.status_code == 202
    assert r_post.json()["estado"] == "classificando"
    # Segunda chamada concorrente → 409
    assert cliente.post(f"/api/materias/{uid}/provas/classificacao", json={}).status_code == 409

    evento.set()
    for _ in range(40):
        estado = cliente.get(f"/api/materias/{uid}/provas/classificacao").json()
        if estado["estado"] != "classificando":
            break
        time.sleep(0.05)
    assert estado["estado"] == "pronto"
    assert estado["classificadas"] == 2

    # Erro do modelo em reclassificar → estado == "erro"
    app.state.leitor_ia = LeitorFalso([ErroModelo("indisponivel", "503")])
    assert cliente.post(f"/api/materias/{uid}/provas/classificacao", json={"reclassificar": True}).status_code == 202
    for _ in range(40):
        estado2 = cliente.get(f"/api/materias/{uid}/provas/classificacao").json()
        if estado2["estado"] != "classificando":
            break
        time.sleep(0.05)
    assert estado2["estado"] == "erro" and estado2["motivo"] == "indisponivel"


def test_api_simulados_registra_e_lista_mais_recente_primeiro(tmp_path):
    _, settings, uid, _, q_ids = _setup_workspace(tmp_path)
    cliente = TestClient(create_app(settings), base_url="http://127.0.0.1:8790")
    assert cliente.get(f"/api/materias/{uid}/provas/simulados").json() == []

    corpo = {"titulo": "EE1 26.1", "duracao_s": 3120, "questao_ids": [q_ids["1"], q_ids["2"]],
             "acertos": 1, "erros": 1, "duvidas": 0, "nota": 5.5}
    r = cliente.post(f"/api/materias/{uid}/provas/simulados", json=corpo)
    assert r.status_code == 200
    salvo = r.json()
    assert salvo["titulo"] == "EE1 26.1" and salvo["questoes"] == 2 and salvo["nota"] == 5.5
    assert salvo["feito_em"]

    cliente.post(f"/api/materias/{uid}/provas/simulados", json={**corpo, "titulo": "Montado · 2 questões", "nota": None})
    lista = cliente.get(f"/api/materias/{uid}/provas/simulados").json()
    assert [s["titulo"] for s in lista] == ["Montado · 2 questões", "EE1 26.1"]

    # questão que não é de prova antiga, nota fora de 0..10 e contagens que não batem → 422
    assert cliente.post(f"/api/materias/{uid}/provas/simulados", json={**corpo, "questao_ids": [9999]}).status_code == 422
    assert cliente.post(f"/api/materias/{uid}/provas/simulados", json={**corpo, "nota": 11}).status_code == 422
    assert cliente.post(f"/api/materias/{uid}/provas/simulados", json={**corpo, "acertos": 3}).status_code == 422

    # fica no histórico: desfazer tira o último
    cliente.post(f"/api/materias/{uid}/historico/desfazer")
    assert [s["titulo"] for s in cliente.get(f"/api/materias/{uid}/provas/simulados").json()] == ["EE1 26.1"]
