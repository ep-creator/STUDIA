import datetime

from fastapi.testclient import TestClient

from estudos import conta
from estudos.config import Settings
from estudos.main import create_app


def test_saude_aberta_sem_login_no_modo_remoto(tmp_path):
    app_dir = tmp_path / "_app"
    conta.criar_conta(app_dir, "enzo", "senha123")
    settings = Settings(workspace=tmp_path, app_dir=app_dir, acesso_remoto=True, hosts_permitidos=("studia.exemplo.com",))
    c = TestClient(create_app(settings), base_url="http://127.0.0.1:8790", client=("172.28.0.2", 50000))
    r = c.get("/api/saude", headers={"Host": "studia.exemplo.com", "CF-Connecting-IP": "198.51.100.1"})
    assert r.status_code == 200
    dados = r.json()
    assert dados["status"] == "ok" and dados["data_local"] == datetime.date.today().isoformat()
    assert dados["hora_local"].startswith(dados["data_local"]) and len(dados["offset"]) == 5
    assert c.get("/api/materias", headers={"Host": "studia.exemplo.com"}).status_code == 401   # o resto continua fechado
