"""Rotas ler-com-ia (em segundo plano) e estimativa-ia: os portões respondem na hora, a leitura roda numa thread e o
GET conta como ela está; motivos sem gasto, erros do modelo e a trava por matéria."""

import time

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


def ler(cliente, base, imp, **corpo):
    """POST e, se ficou lendo, consulta o GET até terminar (como a tela faz)."""
    r = cliente.post(f"{base}/{imp}/ler-com-ia", json=corpo)
    assert r.status_code in (200, 202), r.text
    estado = r.json()
    limite = time.monotonic() + 10
    while estado["estado"] == "lendo" and time.monotonic() < limite:
        time.sleep(0.02)
        estado = cliente.get(f"{base}/{imp}/ler-com-ia").json()
    return estado


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIA_GEMINI_API_KEY", "chave")
    monkeypatch.setattr(rotas, "_leituras", {})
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
    estado = ler(cliente, base, imp, tipo="calendario")
    assert estado["estado"] == "pronto" and estado["erro"] is None
    corpo = estado["resultado"]
    assert corpo["motivo"] is None and corpo["custo_brl"] > 0 and corpo["irmas"] == []
    assert corpo["importacao"]["tipo"] == "calendario" and corpo["importacao"]["leitura_ia"]["modelo"] == "gemini-4-neon"


def test_post_volta_na_hora_e_o_get_conta_que_esta_lendo(api):
    """A chamada lenta não segura a requisição (Cloudflare corta em 100 s; o celular bloqueia a tela)."""
    app, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    import threading
    liberar = threading.Event()

    class Lento(LeitorFalso):
        def ler_json(self, *a):
            liberar.wait(5)
            return super().ler_json(*a)

    app.state.leitor_ia = Lento([CAL])
    r = cliente.post(f"{base}/{imp}/ler-com-ia", json={"tipo": "calendario"})
    assert r.status_code == 202 and r.json()["estado"] == "lendo"
    assert cliente.get(f"{base}/{imp}/ler-com-ia").json()["estado"] == "lendo"
    assert cliente.post(f"{base}/{imp}/ler-com-ia", json={}).status_code == 409   # não lê duas vezes
    liberar.set()
    limite = time.monotonic() + 5
    while cliente.get(f"{base}/{imp}/ler-com-ia").json()["estado"] == "lendo" and time.monotonic() < limite:
        time.sleep(0.02)
    assert cliente.get(f"{base}/{imp}/ler-com-ia").json()["estado"] == "pronto"


def test_sem_leitura_o_get_diz_nenhuma(api):
    _, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    assert cliente.get(f"{base}/{imp}/ler-com-ia").json() == {"estado": "nenhuma", "resultado": None, "erro": None,
                                                              "motivo": None}


def test_irmas_com_tipo(api):
    app, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    prog = {"programa": {"unidades": [{"numero": 1, "titulo": "U1", "topicos": [
        {"titulo": "Vetores", "certeza": "alta", "subtopicos": []}]}]}}
    app.state.leitor_ia = LeitorFalso([{**CAL, **prog}])
    [irma] = ler(cliente, base, imp, tipo="calendario")["resultado"]["irmas"]
    assert irma["tipo"] == "programa" and cliente.get(f"{base}/{irma['id']}").json()["tipo"] == "programa"


def test_motivos_sem_gasto_respondem_na_hora(api, monkeypatch):
    app, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    monkeypatch.delenv("STUDIA_GEMINI_API_KEY")
    app.state.leitor_ia = LeitorFalso([CAL])
    r = cliente.post(f"{base}/{imp}/ler-com-ia", json={})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["estado"] == "pronto" and corpo["resultado"]["motivo"] == "sem_chave"
    assert corpo["resultado"]["importacao"] is None and app.state.leitor_ia.pedidos == []


@pytest.mark.parametrize("motivo", ["tempo_esgotado", "indisponivel"])
def test_erros_do_modelo(api, motivo):
    app, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    app.state.leitor_ia = LeitorFalso([ErroModelo(motivo, "detalhe")])
    estado = ler(cliente, base, imp)
    assert estado["estado"] == "erro" and estado["motivo"] == motivo and estado["erro"] == "detalhe"


def test_confirmada_e_grande_respondem_na_hora(api):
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
    monkeypatch.setattr(rotas, "_leituras", {(uid, imp): {"estado": "lendo"}})
    app.state.leitor_ia = LeitorFalso([CAL])
    r = cliente.post(f"{base}/{imp}/ler-com-ia", json={})
    assert r.status_code == 409 and "já está lendo" in r.json()["erro"]


def test_mesmo_id_em_duas_materias(api, monkeypatch):
    app, cliente, nova = api
    uid_a, _, imp_a = nova("Cálculo 2")
    _, base_b, imp_b = nova("Geometria Analítica")
    assert imp_a == imp_b == 1
    monkeypatch.setattr(rotas, "_leituras", {(uid_a, imp_a): {"estado": "lendo"}})
    app.state.leitor_ia = LeitorFalso([CAL])
    assert ler(cliente, base_b, imp_b)["estado"] == "pronto"


def test_estimativa(api, monkeypatch):
    _, cliente, nova = api
    _, base, imp = nova("Cálculo 2")
    r = cliente.get(f"{base}/{imp}/estimativa-ia").json()
    assert r["paginas"] == 4 and r["pode"] is True and r["motivo"] is None and 0 < r["custo_estimado_brl"] < 1.0   # gemini-4-neon: ~R$ 0,50 reais num PDF de 4 páginas
    monkeypatch.delenv("STUDIA_GEMINI_API_KEY")
    r = cliente.get(f"{base}/{imp}/estimativa-ia").json()
    assert r["pode"] is False and r["motivo"] == "sem_chave"


def test_tempo_limite_padrao_passa_dos_100_s_da_cloudflare(api):
    """Em segundo plano o limite da Cloudflare não vale mais: a leitura pode esperar o Gemini lento."""
    app, _, _ = api
    assert app.state.settings.importacao_ia_tempo_limite_s >= 150


def test_descartada_durante_leitura_em_segundo_plano_vira_conflito(api):
    app, cliente, nova = api
    _, base, imp = nova("Cálculo 2")

    class Descarta(LeitorFalso):
        def ler_json(self, *a):
            assert cliente.post(f"{base}/{imp}/descartar").status_code == 200
            return super().ler_json(*a)

    app.state.leitor_ia = Descarta([CAL])
    estado = ler(cliente, base, imp)
    assert estado["estado"] == "erro" and estado["motivo"] == "conflito"
