"""Conta na pasta de estado e confiança nos cabeçalhos do túnel só quando quem conecta é o túnel."""

from fastapi.testclient import TestClient

from estudos import conta
from estudos.api import auth
from estudos.config import Settings
from estudos.main import create_app


def test_conta_fica_na_pasta_de_estado(tmp_path):
    app_dir, ws = tmp_path / "_app", tmp_path / "data"
    estado = ws / "_estado"
    app_dir.mkdir()
    ws.mkdir()
    settings = Settings(workspace=ws, app_dir=app_dir, estado_dir=estado, acesso_remoto=True)
    c = TestClient(create_app(settings), base_url="http://127.0.0.1:8790", client=("127.0.0.1", 50000))
    assert c.post("/api/auth/registrar", json={"usuario": "enzo", "senha": "senha123"},
                  headers={"Origin": "http://127.0.0.1:8790"}).status_code == 200
    assert (estado / ".conta.toml").is_file() and not (app_dir / ".conta.toml").exists()


def _cliente_docker(tmp_path, peer):
    """O servidor no Docker: o túnel é o contêiner cloudflared, de IP fixo 172.28.0.2."""
    app_dir = tmp_path / "_app"
    (tmp_path / "ws").mkdir(exist_ok=True)
    if not conta.tem_conta(app_dir):
        conta.criar_conta(app_dir, "enzo", "senha123")
    settings = Settings(workspace=tmp_path / "ws", app_dir=app_dir, acesso_remoto=True,
                        hosts_permitidos=("studia.exemplo.com",), proxies_confiaveis=("172.28.0.2/32",))
    return TestClient(create_app(settings), base_url="http://127.0.0.1:8790", client=(peer, 50000))


def _tentar(c, ip_inventado, senha="errada"):
    return c.post("/api/auth/entrar", json={"usuario": "enzo", "senha": senha},
                  headers={"Host": "studia.exemplo.com", "Origin": "https://studia.exemplo.com",
                           "CF-Connecting-IP": ip_inventado, "X-Forwarded-Proto": "https"})


def test_ip_inventado_por_quem_nao_e_o_tunel_nao_escapa_do_limite(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "_limitador", conta.LimitadorLogin())
    c = _cliente_docker(tmp_path, "172.28.0.3")            # outro contêiner da rede (ex.: a instância do amigo)
    codigos = [_tentar(c, f"198.51.100.{i}").status_code for i in range(11)]
    assert codigos[:10] == [401] * 10 and codigos[10] == 429


def test_ip_do_visitante_vale_quando_vem_do_tunel(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "_limitador", conta.LimitadorLogin())
    c = _cliente_docker(tmp_path, "172.28.0.2")
    assert [_tentar(c, f"198.51.100.{i}").status_code for i in range(11)] == [401] * 11   # cada visitante, seu limite


def test_cookie_seguro_so_com_https_informado_pelo_tunel(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "_limitador", conta.LimitadorLogin())
    for peer, seguro in (("172.28.0.2", True), ("172.28.0.3", False)):
        r = _tentar(_cliente_docker(tmp_path, peer), "198.51.100.9", senha="senha123")
        assert r.status_code == 200
        assert ("secure" in r.headers["set-cookie"].lower()) is seguro
