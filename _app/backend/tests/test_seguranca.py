import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from estudos.seguranca import CaminhoInvalido, OrigemLocalMiddleware, caminho_seguro, eh_requisicao_local


def _scope(host: str, client: tuple[str, int] | None, *extras: tuple[bytes, bytes]) -> dict:
    return {"type": "http", "headers": [(b"host", host.encode()), *extras], "client": client}


@pytest.mark.parametrize("peer", ["127.0.0.1", "127.8.0.1", "::1", "::ffff:127.0.0.1", "::1%1"])
def test_local_exige_host_local_e_conexao_de_loopback(peer):
    assert eh_requisicao_local(_scope("localhost:8790", (peer, 50000)))


@pytest.mark.parametrize("peer", ["192.168.1.50", "100.101.102.103", "::ffff:192.168.1.50", "fe80::1", "testclient", ""])
def test_conexao_de_fora_nunca_e_local(peer):
    assert not eh_requisicao_local(_scope("localhost:8790", (peer, 50000)))


def test_sem_endereco_de_conexao_nao_e_local():
    assert not eh_requisicao_local(_scope("127.0.0.1:8790", None))


def test_loopback_com_cabecalho_de_tunel_nao_e_local():
    assert not eh_requisicao_local(_scope("127.0.0.1:8790", ("127.0.0.1", 50000), (b"cf-connecting-ip", b"198.51.100.1")))
    assert not eh_requisicao_local(_scope("studia.exemplo.com.br", ("127.0.0.1", 50000)))


@pytest.mark.parametrize(
    "rel",
    ["../Calculo 2 - backup/x.pdf", "..\\x", "C:\\Windows\\x", "\\\\srv\\x", "/etc/passwd", "a/../../b"],
)
def test_caminho_seguro_rejeita(tmp_path, rel):
    base = tmp_path / "Calculo 2"
    base.mkdir()
    with pytest.raises(CaminhoInvalido):
        caminho_seguro(base, rel)


def test_caminho_seguro_aceita_subpasta(tmp_path):
    assert caminho_seguro(tmp_path, "fontes/livros/a b.pdf") == (tmp_path / "fontes/livros/a b.pdf").resolve()


@pytest.fixture
def cliente():
    app = FastAPI()

    @app.get("/x")
    def ler():
        return {"ok": True}

    @app.post("/x")
    def gravar():
        return {"ok": True}

    app.add_middleware(OrigemLocalMiddleware, porta=8790)
    return TestClient(app, base_url="http://127.0.0.1:8790")


def test_post_origem_estrangeira_bloqueado(cliente):
    r = cliente.post("/x", json={}, headers={"Origin": "https://malicioso.com"})
    assert r.status_code == 403


def test_post_text_plain_bloqueado(cliente):
    assert cliente.post("/x", content=b"{}", headers={"Content-Type": "text/plain"}).status_code == 403


def test_host_estrangeiro_bloqueado(cliente):
    assert cliente.get("/x", headers={"Host": "evil.com"}).status_code == 403


def test_post_local_json_permitido(cliente):
    assert cliente.post("/x", json={}, headers={"Origin": "http://127.0.0.1:8790"}).status_code == 200


def test_post_sem_corpo_permitido(cliente):
    assert cliente.post("/x").status_code == 200
