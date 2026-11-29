import time

import pytest

from estudos import conta
from estudos.erros import Conflito, DadoInvalido


def test_hash_e_verificacao_senha():
    h = conta.hashear_senha("segredo123")
    assert h.startswith("scrypt$")
    assert conta.verificar_senha("segredo123", h) is True
    assert conta.verificar_senha("errada", h) is False
    assert conta.verificar_senha("", h) is False


def test_senha_curta_recusada():
    with pytest.raises(DadoInvalido):
        conta.hashear_senha("12345")


def test_criar_conta_e_autenticar(tmp_path):
    assert conta.tem_conta(tmp_path) is False
    criado = conta.criar_conta(tmp_path, "Enzo", "senha-forte", "Enzo Priori")
    assert criado == "enzo"
    assert conta.tem_conta(tmp_path) is True
    assert conta.autenticar(tmp_path, "enzo", "senha-forte") == {"usuario": "enzo", "nome": "Enzo Priori", "papel": "dono"}
    assert conta.autenticar(tmp_path, "enzo", "errada") is None
    with pytest.raises(Conflito):
        conta.criar_conta(tmp_path, "outro", "senha-forte")


def test_alterar_senha(tmp_path):
    conta.criar_conta(tmp_path, "enzo", "antiga123")
    with pytest.raises(DadoInvalido):
        conta.alterar_senha(tmp_path, "enzo", "errada", "nova12345")
    conta.alterar_senha(tmp_path, "enzo", "antiga123", "nova12345")
    assert conta.autenticar(tmp_path, "enzo", "antiga123") is None
    assert conta.autenticar(tmp_path, "enzo", "nova12345") is not None


def test_token_assinado_e_expiracao(tmp_path):
    conta.criar_conta(tmp_path, "enzo", "senha-forte")
    agora = 1_700_000_000
    token = conta.emitir_token(tmp_path, "enzo", agora=agora)
    assert conta.validar_token(tmp_path, token, agora=agora + 60) == {"usuario": "enzo", "nome": "enzo", "papel": "dono"}
    assert conta.validar_token(tmp_path, token + "x", agora=agora + 60) is None
    assert conta.validar_token(tmp_path, token, agora=agora + conta.TTL_SESSAO_S + 1) is None


def test_limitador_login():
    lim = conta.LimitadorLogin(max_tentativas=3, janela_s=60)
    assert lim.bloqueado("1.2.3.4", agora=10) is False
    for t in (10, 20, 30):
        lim.registrar_falha("1.2.3.4", agora=t)
    assert lim.bloqueado("1.2.3.4", agora=40) is True
    assert lim.bloqueado("1.2.3.4", agora=71) is False
    lim.registrar_falha("1.2.3.4", agora=80)
    lim.limpar("1.2.3.4")
    assert lim.bloqueado("1.2.3.4", agora=81) is False


def test_usuario_com_ponto_funciona_no_toml(tmp_path):
    criado = conta.criar_conta(tmp_path, "enzo.priori", "senha123", "Enzo")
    assert criado == "enzo.priori"
    assert conta.autenticar(tmp_path, "enzo.priori", "senha123") == {"usuario": "enzo.priori", "nome": "Enzo", "papel": "dono"}
    token = conta.emitir_token(tmp_path, "enzo.priori", agora=1_700_000_000)
    assert conta.validar_token(tmp_path, token, agora=1_700_000_060)["usuario"] == "enzo.priori"
