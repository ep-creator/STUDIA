from fastapi.testclient import TestClient

from estudos import conta
from estudos.config import Settings
from estudos.main import create_app


def _cliente(tmp_path, remoto: bool = True, hosts_permitidos: tuple[str, ...] = (),
             peer: str = "127.0.0.1") -> TestClient:
    """`peer` é o endereço TCP de quem conecta (o navegador no próprio PC é 127.0.0.1)."""
    app_dir = tmp_path / "_app"
    ws = tmp_path / "ws"
    app_dir.mkdir(exist_ok=True)
    ws.mkdir(exist_ok=True)
    settings = Settings(workspace=ws, app_dir=app_dir, acesso_remoto=remoto, hosts_permitidos=hosts_permitidos)
    return TestClient(create_app(settings), base_url="http://127.0.0.1:8790", client=(peer, 50000))


def test_aparelho_da_rede_fingindo_host_local_precisa_de_login(tmp_path):
    # Com --remoto o servidor escuta em 0.0.0.0: um aparelho do Wi-Fi pode mandar "Host: localhost"
    conta.criar_conta(tmp_path / "_app", "enzo", "senha123", "Enzo")
    c = _cliente(tmp_path, peer="192.168.1.50")
    for host in ("localhost", "127.0.0.1:8790", "[::1]:8790"):
        assert c.get("/api/materias", headers={"Host": host}).status_code == 401
        assert c.get("/arquivos/x/fontes/a.pdf", headers={"Host": host}).status_code == 401
    assert c.get("/api/auth/estado", headers={"Host": "localhost"}).json()["local"] is False


def test_aparelho_da_rede_nao_cria_conta(tmp_path):
    c = _cliente(tmp_path, peer="192.168.1.50")
    r = c.post("/api/auth/registrar", json={"usuario": "intruso", "senha": "senha123"},
               headers={"Host": "localhost", "Origin": "http://localhost:8790"})
    assert r.status_code == 403
    assert not conta.tem_conta(tmp_path / "_app")


def test_navegador_do_proprio_pc_continua_sem_login(tmp_path):
    conta.criar_conta(tmp_path / "_app", "enzo", "senha123", "Enzo")
    for peer in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
        c = _cliente(tmp_path, peer=peer)
        for host in ("localhost", "127.0.0.1:8790", "[::1]:8790"):
            assert c.get("/api/materias", headers={"Host": host}).status_code == 200, (peer, host)


def test_tunel_no_proprio_pc_continua_exigindo_login(tmp_path):
    # O cloudflared do Windows conecta de 127.0.0.1, mas manda o domínio e o IP do visitante
    conta.criar_conta(tmp_path / "_app", "enzo", "senha123", "Enzo")
    c = _cliente(tmp_path, hosts_permitidos=("studia.exemplo.com.br",))
    r = c.get("/api/materias", headers={"Host": "studia.exemplo.com.br", "CF-Connecting-IP": "198.51.100.1",
                                        "X-Forwarded-For": "198.51.100.1"})
    assert r.status_code == 401


def test_remoto_sem_conta_bloqueia_acesso_externo(tmp_path):
    c = _cliente(tmp_path, remoto=True)
    # Direto no PC local passa; por túnel (Host ou X-Forwarded-For) bloqueia até criar a conta
    assert c.get("/api/materias").status_code == 200
    r = c.get("/api/materias", headers={"Host": "meu-tunel.trycloudflare.com", "CF-Connecting-IP": "198.51.100.1"})
    assert r.status_code == 403
    assert "conta" in r.json()["erro"].lower()


def test_remoto_exige_login_e_trata_tunel_local_como_remoto(tmp_path):
    c = _cliente(tmp_path, remoto=True, hosts_permitidos=("studia.exemplo.com.br",))
    conta.criar_conta(tmp_path / "_app", "enzo", "senha123", "Enzo")

    # Mesmo que TCP client seja 127.0.0.1, cabeçalho de proxy ou host externo não é local
    r = c.get("/api/materias", headers={"Host": "studia.exemplo.com.br"})
    assert r.status_code == 401
    r_proxy = c.get("/api/materias", headers={"Host": "127.0.0.1:8790", "X-Forwarded-For": "203.0.113.5"})
    assert r_proxy.status_code == 401

    # Login invalido falha e valido libera via cookie HttpOnly
    assert c.post("/api/auth/entrar", json={"usuario": "enzo", "senha": "errada"},
                  headers={"Host": "studia.exemplo.com.br", "Origin": "https://studia.exemplo.com.br"}).status_code == 401
    ok = c.post("/api/auth/entrar", json={"usuario": "enzo", "senha": "senha123"},
                headers={"Host": "studia.exemplo.com.br", "Origin": "https://studia.exemplo.com.br"})
    assert ok.status_code == 200
    assert ok.json()["autenticado"] is True
    assert c.get("/api/materias", headers={"Host": "studia.exemplo.com.br"}).status_code == 200

    # Origem cruzada continua bloqueada no modo remoto
    cruzada = c.post("/api/materias", json={"nome": "Física"},
                     headers={"Host": "studia.exemplo.com.br", "Origin": "https://malicioso.com"})
    assert cruzada.status_code == 403

    # Sair revoga o cookie
    assert c.post("/api/auth/sair", headers={"Host": "studia.exemplo.com.br", "Origin": "https://studia.exemplo.com.br"}).status_code == 200
    assert c.get("/api/materias", headers={"Host": "studia.exemplo.com.br"}).status_code == 401


def test_registrar_pela_web_so_funciona_localmente(tmp_path):
    c = _cliente(tmp_path, remoto=True)
    fora = c.post("/api/auth/registrar", json={"usuario": "enzo", "senha": "senha123"},
                  headers={"Host": "teste.trycloudflare.com", "Origin": "https://teste.trycloudflare.com"})
    assert fora.status_code == 403

    local = c.post("/api/auth/registrar", json={"usuario": "enzo", "senha": "senha123"},
                   headers={"Origin": "http://127.0.0.1:8790"})
    assert local.status_code == 200
    assert local.json()["autenticado"] is True


def test_hosts_permitidos_ip_privado_e_tailscale(tmp_path):
    c = _cliente(tmp_path, remoto=True)
    assert c.get("/api/auth/estado", headers={"Host": "192.168.1.50:8790"}).status_code == 200
    assert c.get("/api/auth/estado", headers={"Host": "pc-enzo.tail123.ts.net"}).status_code == 200
    assert c.get("/api/auth/estado", headers={"Host": "intruso.com"}).status_code == 403
