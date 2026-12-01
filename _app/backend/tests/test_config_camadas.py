import pytest

from estudos.config import carregar_settings


def test_estado_padrao_e_o_proprio_app(tmp_path):
    s = carregar_settings(tmp_path / "_app", ambiente={})
    assert s.estado_dir == tmp_path / "_app" and s.limite_upload_mb == 95
    assert s.proxies_confiaveis == ("127.0.0.1/32", "::1/128") and not s.teto_rigido and not s.chave_bloqueada


def test_camadas_app_estado_ambiente(tmp_path):
    app, estado = tmp_path / "_app", tmp_path / "data" / "_estado"
    app.mkdir()
    estado.mkdir(parents=True)
    (app / "config.toml").write_text('[servidor]\nporta = 9001\nhosts_permitidos = ["A.exemplo.com"]\n'
                                     "[agente]\nteto_mensal_brl = 20\n", encoding="utf-8")
    (estado / "config.toml").write_text("[agente]\nteto_mensal_brl = 10\nteto_rigido = true\n", encoding="utf-8")
    ambiente = {"STUDIA_WORKSPACE": str(tmp_path / "data"), "STUDIA_ESTADO_DIR": str(estado), "STUDIA_PORTA": "8790",
                "STUDIA_ACESSO_REMOTO": "1", "STUDIA_HOSTS_PERMITIDOS": "amigo.exemplo.com, outro.exemplo.com",
                "STUDIA_PROXIES_CONFIAVEIS": "172.28.0.2/32", "STUDIA_CHAVE_BLOQUEADA": "1"}
    s = carregar_settings(app, ambiente=ambiente)
    assert s.workspace == tmp_path / "data" and s.estado_dir == estado
    assert s.porta == 8790 and s.acesso_remoto is True                    # o ambiente vence o config.toml
    assert s.teto_mensal_brl == 10 and s.teto_rigido is True              # o config.toml do estado vence o do app
    assert s.hosts_permitidos == ("amigo.exemplo.com", "outro.exemplo.com")
    assert s.proxies_confiaveis == ("172.28.0.2/32",) and s.chave_bloqueada is True


def test_config_do_estado_igual_ao_do_app_nao_e_lido_duas_vezes(tmp_path):
    app = tmp_path / "_app"
    app.mkdir()
    (app / "config.toml").write_text("[servidor]\nporta = 9001\n", encoding="utf-8")
    assert carregar_settings(app, ambiente={}).porta == 9001


def test_linha_de_comando_vence_o_ambiente(tmp_path):
    ambiente = {"STUDIA_WORKSPACE": str(tmp_path / "env"), "STUDIA_ESTADO_DIR": str(tmp_path / "env-estado")}
    s = carregar_settings(tmp_path / "_app", tmp_path / "cli", tmp_path / "cli-estado", ambiente=ambiente)
    assert s.workspace == tmp_path / "cli" and s.estado_dir == tmp_path / "cli-estado"


def test_valor_booleano_invalido_no_ambiente_falha(tmp_path):
    with pytest.raises(ValueError):
        carregar_settings(tmp_path / "_app", ambiente={"STUDIA_TETO_RIGIDO": "talvez"})


def test_defaults_da_leitura_ia(tmp_path):
    s = carregar_settings(tmp_path / "_app", ambiente={})
    assert (s.importacao_ia_modelo, s.importacao_ia_tempo_limite_s, s.importacao_ia_max_paginas,
            s.importacao_ia_max_mb) == ("gemini-4-neon", 170, 20, 12)


def test_leitura_ia_pelo_config_toml(tmp_path):
    app = tmp_path / "_app"
    app.mkdir()
    (app / "config.toml").write_text('[importacao]\nia_modelo = "gemini-3.8-flash"\nia_max_paginas = 10\n', encoding="utf-8")
    s = carregar_settings(app, ambiente={})
    assert s.importacao_ia_modelo == "gemini-3.8-flash" and s.importacao_ia_max_paginas == 10


def test_modelo_sem_preco_recusa(tmp_path):
    app = tmp_path / "_app"
    app.mkdir()
    (app / "config.toml").write_text('[importacao]\nia_modelo = "modelo-x"\n', encoding="utf-8")
    with pytest.raises(ValueError) as e:
        carregar_settings(app, ambiente={})
    assert "modelo-x" in str(e.value) and "[agente.precos]" in str(e.value)
