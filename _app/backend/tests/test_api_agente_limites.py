"""Instância patrocinada: chave fixa (ambiente) que a tela não troca, estado com os limites e streaming sem buffer."""

import dataclasses
import json

from fastapi.testclient import TestClient

from estudos.agente.modelo import ModeloFalso, Texto, Uso
from estudos.agente.segredos import gravar_chave, ler_chave
from estudos.config import carregar_settings
from estudos.main import create_app


def _cliente(tmp_path, **ajustes):
    (tmp_path / "_app").mkdir(exist_ok=True)
    settings = dataclasses.replace(carregar_settings(tmp_path / "_app", tmp_path), **ajustes)
    app = create_app(settings)
    return app, TestClient(app, base_url="http://127.0.0.1:8790")


def test_estado_mostra_os_limites_da_instancia(tmp_path):
    _, c = _cliente(tmp_path)
    estado = c.get("/api/agente/estado").json()
    assert estado["teto_rigido"] is False and estado["chave_bloqueada"] is False and estado["total_mes"] == 0
    _, c = _cliente(tmp_path, teto_rigido=True, teto_mensal_brl=10.0)
    estado = c.get("/api/agente/estado").json()
    assert estado["teto_rigido"] is True and estado["teto"] == 10.0


def test_chave_bloqueada_nao_se_troca_pela_tela(tmp_path, monkeypatch):
    monkeypatch.delenv("STUDIA_GEMINI_API_KEY", raising=False)
    _, c = _cliente(tmp_path, chave_bloqueada=True)
    r = c.put("/api/agente/chave", json={"chave": "AIzaOutraChaveQualquer123"})
    assert r.status_code == 403 and not (tmp_path / "_app" / ".segredos.toml").exists()
    monkeypatch.setenv("STUDIA_GEMINI_API_KEY", "chave-do-ambiente")
    estado = c.get("/api/agente/estado").json()
    assert estado["chave_configurada"] is True and estado["chave_bloqueada"] is True


def test_chave_livre_continua_gravando_na_pasta_de_estado(tmp_path, monkeypatch):
    monkeypatch.delenv("STUDIA_GEMINI_API_KEY", raising=False)
    _, c = _cliente(tmp_path, estado_dir=tmp_path / "estado")
    assert c.put("/api/agente/chave", json={"chave": "AIzaMinhaChave123"}).status_code == 200
    assert ler_chave(tmp_path / "estado") == "AIzaMinhaChave123"


def test_chave_do_ambiente_vence_o_arquivo(tmp_path, monkeypatch):
    monkeypatch.delenv("STUDIA_GEMINI_API_KEY", raising=False)
    gravar_chave(tmp_path, "do-arquivo")
    assert ler_chave(tmp_path) == "do-arquivo"
    monkeypatch.setenv("STUDIA_GEMINI_API_KEY", " do-ambiente ")
    assert ler_chave(tmp_path) == "do-ambiente"


def test_streaming_nao_e_guardado_nem_comprimido_no_caminho(tmp_path):
    app, c = _cliente(tmp_path)
    uid = c.post("/api/materias", json={"nome": "Cálculo 2"}).json()["uid"]
    app.state.fabrica_modelo = lambda settings: ModeloFalso([[Texto("oi"), Uso(10, 5)]], nome="gemini-3.8-flash")
    r = c.post(f"/api/materias/{uid}/agente/mensagem", json={"alvo": "geral", "papel": "estrategista",
                                                                "texto": "monte meu plano"})
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-cache, no-transform" and r.headers["x-accel-buffering"] == "no"
    assert [json.loads(l)["tipo"] for l in r.text.splitlines() if l.strip()][-1] == "fim"
