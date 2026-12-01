"""Rotas ler-com-ia e estimativa-ia: resposta, motivos sem gasto, erros do modelo e a trava por matéria."""

import pytest
from fastapi.testclient import TestClient

from estudos.agente.modelo import ErroModelo, LeitorFalso
from estudos.api import importacoes as rotas
from estudos.config import carregar_settings
from estudos.main import create_app
from pdfs_sinteticos import criar_pdf

CAL = {"calendario": {"aulas": [{"data": "2026-09-01", "unidade": 1, "descricao": "Aula", "hora_inicio": None,
                                 "hora_fim": None, "certeza": "alta"}], "provas": [], "outros_eventos": []},
       "observacoes": "ok"}


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIA_GEMINI_API_KEY", "chave")
    (tmp_path / "_app").mkdir()
    app = create_app(carregar_settings(tmp_path / "_app", tmp_path, ambiente={}))
    cliente = TestClient(app, base_url="http://127.0.0.1:8790")

    def nova_materia(nome):
        uid = cliente.post("/api/materias", json={"nome": nome, "periodo": "2026.2"}).json()["uid"]
        base = f"/api/materias/{uid}/importacoes"
        pdf = criar_pdf(tmp_path / f"{nome}.pdf", ["Planejamento", "Aula 1", "Aula 2", "Prova 1"])
        imp = cliente.post(base, files={"arquivo": ("plano.pdf", pdf.read_bytes(), "application/pdf")}).json()
        return uid, base, imp["id"]

    return app, cliente, nova_materia


def test_ler_com_ia_ok(api):
    app, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    app.state.leitor_ia = LeitorFalso([CAL])
    r = cliente.post(f"{base}/{imp}/ler-com-ia", json={"tipo": "calendario"})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["motivo"] is None and corpo["custo_brl"] > 0 and corpo["irmas"] == []
    assert corpo["importacao"]["tipo"] == "calendario" and corpo["importacao"]["leitura_ia"]["modelo"] == "gemini-3.8-flash"


def test_irmas_com_tipo(api):
    app, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    prog = {"programa": {"unidades": [{"numero": 1, "titulo": "U1", "topicos": [
        {"titulo": "Vetores", "certeza": "alta", "subtopicos": []}]}]}}
    app.state.leitor_ia = LeitorFalso([{**CAL, **prog}])
    corpo = cliente.post(f"{base}/{imp}/ler-com-ia", json={"tipo": "calendario"}).json()
    [irma] = corpo["irmas"]
    assert irma["tipo"] == "programa" and cliente.get(f"{base}/{irma['id']}").json()["tipo"] == "programa"


def test_motivos_sem_gasto(api, monkeypatch):
    app, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    monkeypatch.delenv("STUDIA_GEMINI_API_KEY")
    app.state.leitor_ia = LeitorFalso([CAL])
    corpo = cliente.post(f"{base}/{imp}/ler-com-ia", json={}).json()
    assert corpo["motivo"] == "sem_chave" and corpo["importacao"] is None and app.state.leitor_ia.pedidos == []


@pytest.mark.parametrize("motivo,status", [("tempo_esgotado", 504), ("indisponivel", 502)])
def test_erros_do_modelo(api, motivo, status):
    app, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    app.state.leitor_ia = LeitorFalso([ErroModelo(motivo, "detalhe")])
    r = cliente.post(f"{base}/{imp}/ler-com-ia", json={})
    assert r.status_code == status and r.json()["motivo"] == motivo


def test_confirmada_e_grande(api):
    app, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    cliente.post(f"{base}/{imp}/tipo", json={"tipo": "outro"})
    cliente.post(f"{base}/{imp}/confirmar")
    app.state.leitor_ia = LeitorFalso([CAL])
    assert cliente.post(f"{base}/{imp}/ler-com-ia", json={}).status_code == 409
    _, base2, imp2 = nova("Geometria Analítica")
    app.state.settings = __import__("dataclasses").replace(app.state.settings, importacao_ia_max_paginas=1)
    r = cliente.post(f"{base2}/{imp2}/ler-com-ia", json={})
    assert r.status_code == 422 and "grande demais" in r.json()["erro"]


def test_ja_lendo(api, monkeypatch):
    app, cliente, nova = api
    uid, base, imp = nova("Cálculo 2")
    monkeypatch.setattr(rotas, "_lendo", {(uid, imp)})
    app.state.leitor_ia = LeitorFalso([CAL])
    r = cliente.post(f"{base}/{imp}/ler-com-ia", json={})
    assert r.status_code == 409 and "já está lendo" in r.json()["erro"]


def test_mesmo_id_em_duas_materias(api, monkeypatch):
    app, cliente, nova = api
    uid_a, _, imp_a = nova("Cálculo 2")
    _, base_b, imp_b = nova("Geometria Analítica")
    assert imp_a == imp_b == 1
    monkeypatch.setattr(rotas, "_lendo", {(uid_a, imp_a)})
    app.state.leitor_ia = LeitorFalso([CAL])
    assert cliente.post(f"{base_b}/{imp_b}/ler-com-ia", json={}).status_code == 200


def test_estimativa(api, monkeypatch):
    _, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    r = cliente.get(f"{base}/{imp}/estimativa-ia").json()
    assert r["paginas"] == 4 and r["pode"] is True and r["motivo"] is None and 0 < r["custo_estimado_brl"] < 0.5
    monkeypatch.delenv("STUDIA_GEMINI_API_KEY")
    r = cliente.get(f"{base}/{imp}/estimativa-ia").json()
    assert r["pode"] is False and r["motivo"] == "sem_chave"
