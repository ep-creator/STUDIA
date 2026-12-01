"""Correções feitas na revisão (PUT) chegam ao confirmar exatamente como editadas; renomear recalcula as seções."""

from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from estudos.agente.modelo import LeitorFalso
from estudos.config import carregar_settings
from estudos.db.conexao import conectar
from estudos.historico import operacao
from estudos.main import create_app
from estudos.repos import fontes, livros
from pdfs_sinteticos import criar_pdf


def _ler(cliente, base, imp, tipo):
    """A leitura roda em segundo plano: POST e consulta o GET até terminar."""
    import time
    estado = cliente.post(f"{base}/{imp}/ler-com-ia", json={"tipo": tipo}).json()
    while estado["estado"] == "lendo":
        time.sleep(0.02)
        estado = cliente.get(f"{base}/{imp}/ler-com-ia").json()
    return estado["resultado"]["importacao"]["proposta"]


def _aula(data, unidade):
    return {"data": data, "unidade": unidade, "descricao": "Aula", "hora_inicio": None, "hora_fim": None, "certeza": "alta"}


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIA_GEMINI_API_KEY", "chave")
    (tmp_path / "_app").mkdir()
    app = create_app(carregar_settings(tmp_path / "_app", tmp_path, ambiente={}))
    cliente = TestClient(app, base_url="http://127.0.0.1:8790")
    uid = cliente.post("/api/materias", json={"nome": "Cálculo 2", "periodo": "2026.2"}).json()["uid"]
    base = f"/api/materias/{uid}/importacoes"
    pdf = criar_pdf(tmp_path / "plano.pdf", ["Planejamento"])
    imp = cliente.post(base, files={"arquivo": ("plano.pdf", pdf.read_bytes(), "application/pdf")}).json()["id"]
    pasta = next(p for p in tmp_path.iterdir() if (p / "materia.db").is_file())
    return app, cliente, base, imp, pasta


def test_calendario_corrigido_confirma_o_corrigido(api):
    app, cliente, base, imp, pasta = api
    app.state.leitor_ia = LeitorFalso([{"calendario": {
        "aulas": [_aula("2026-09-01", 1), _aula("2026-09-03", 1), _aula("2026-09-08", 1), _aula("2026-10-06", 2)],
        "provas": [], "outros_eventos": []}}])
    proposta = _ler(cliente, base, imp, "calendario")
    u1, u2 = proposta["unidades"]
    u1["aulas"][0]["data"] = "2026-09-02"                 # data corrigida
    u2["aulas"].append(u1["aulas"].pop(1))                # aula movida para a 2ª unidade
    u1["aulas"].pop(1)                                    # aula removida (era 08/09)
    assert cliente.put(f"{base}/{imp}", json=proposta).status_code == 200
    assert cliente.post(f"{base}/{imp}/confirmar").status_code == 200
    with closing(conectar(pasta / "materia.db")) as con:
        eventos = con.execute("SELECT e.data, u.numero FROM evento e JOIN unidade u ON u.id = e.unidade_id ORDER BY e.data").fetchall()
    assert [(e["data"], e["numero"]) for e in eventos] == [("2026-09-02", 1), ("2026-09-03", 2), ("2026-10-06", 2)]


def test_renomear_topico_recalcula_as_secoes(api):
    app, cliente, base, imp, pasta = api
    criar_pdf(pasta / "fontes/livros/livro.pdf", ["capa", "1.1 Coordenadas polares\nr e theta", "fim"])
    with closing(conectar(pasta / "materia.db")) as con:
        with operacao(con, "livro", pasta) as op:
            f = fontes.registrar(op, "livro", "fontes/livros/livro.pdf")
            livros.criar(op, f, "principal")
            livros.criar_secao(op, f, "1.1", "Coordenadas polares", 2, 2)
    app.state.leitor_ia = LeitorFalso([{"programa": {"unidades": [{"numero": 1, "titulo": "U1", "topicos": [
        {"titulo": "Matrizes", "certeza": "alta", "subtopicos": []}]}]}}])
    proposta = _ler(cliente, base, imp, "programa")
    assert proposta["unidades"][0]["topicos"][0]["secoes"] == []
    proposta["unidades"][0]["topicos"][0]["titulo"] = "Coordenadas polares"
    salvo = cliente.put(f"{base}/{imp}", json=proposta).json()["proposta"]["unidades"][0]["topicos"][0]
    assert [s["codigo"] for s in salvo["secoes"]] == ["1.1"]          # a resposta do PUT já vem recalculada
    topico = cliente.get(f"{base}/{imp}").json()["proposta"]["unidades"][0]["topicos"][0]
    assert topico["titulo"] == "Coordenadas polares" and [s["codigo"] for s in topico["secoes"]] == ["1.1"]
