"""Leitor do Gemini em modo JSON (importação com IA): pedido, resposta, uso e erros."""

import json

import httpx
import pytest

from estudos.agente.modelo import ErroModelo, GeminiLeitor, LeitorFalso, Uso

ESQUEMA = {"type": "OBJECT", "properties": {"a": {"type": "INTEGER"}}}
PARTES = [{"inlineData": {"mimeType": "application/pdf", "data": "QUJD"}}, {"text": "Extraia."}]
USO = {"promptTokenCount": 100, "candidatesTokenCount": 20, "thoughtsTokenCount": 5}


def _leitor(resposta, guardar=None):
    def tratar(pedido: httpx.Request) -> httpx.Response:
        if guardar is not None:
            guardar.append(pedido)
        return resposta(pedido) if callable(resposta) else resposta
    return GeminiLeitor("chave", "gemini-3.8-flash", 30, transporte=httpx.MockTransport(tratar))


def _ok(partes, fim="STOP"):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": partes}, "finishReason": fim}],
                                     "usageMetadata": USO})


def test_pedido_em_modo_json():
    pedidos = []
    _leitor(_ok([{"text": "{}"}]), pedidos).ler_json("Sistema", PARTES, ESQUEMA)
    [pedido] = pedidos
    assert str(pedido.url).endswith("/models/gemini-3.8-flash:generateContent")
    assert pedido.headers["x-goog-api-key"] == "chave"
    corpo = json.loads(pedido.content)
    config = corpo["generationConfig"]
    assert config["responseMimeType"] == "application/json" and config["responseSchema"] == ESQUEMA
    assert config["temperature"] == 0 and config["thinkingConfig"]["thinkingBudget"] == 1024
    assert corpo["systemInstruction"]["parts"][0]["text"] == "Sistema"
    assert corpo["contents"][0]["parts"] == PARTES


def test_le_json_e_uso():
    leitor = _leitor(_ok([{"thought": True, "text": "pensando"}, {"text": '{"a": 1}'}]))
    assert leitor.ler_json("S", PARTES, ESQUEMA) == ({"a": 1}, Uso(100, 25))


def test_json_invalido_leva_o_uso():
    with pytest.raises(ErroModelo) as e:
        _leitor(_ok([{"text": "{nao e json"}])).ler_json("S", PARTES, ESQUEMA)
    assert e.value.motivo == "resposta_invalida" and e.value.uso == Uso(100, 25)


def test_max_tokens_leva_o_uso():
    with pytest.raises(ErroModelo) as e:
        _leitor(_ok([{"text": '{"a": 1'}], fim="MAX_TOKENS")).ler_json("S", PARTES, ESQUEMA)
    assert e.value.motivo == "resposta_invalida" and e.value.uso == Uso(100, 25)


@pytest.mark.parametrize("status,motivo", [(403, "chave_invalida"), (429, "limite_de_uso"), (500, "indisponivel")])
def test_erros_http(status, motivo):
    with pytest.raises(ErroModelo) as e:
        _leitor(httpx.Response(status, text="erro")).ler_json("S", PARTES, ESQUEMA)
    assert e.value.motivo == motivo


def test_tempo_esgotado():
    def estoura(pedido):
        raise httpx.ReadTimeout("devagar", request=pedido)
    with pytest.raises(ErroModelo) as e:
        _leitor(estoura).ler_json("S", PARTES, ESQUEMA)
    assert e.value.motivo == "tempo_esgotado"


def test_leitor_falso():
    leitor = LeitorFalso([{"x": 1}, ErroModelo("indisponivel")])
    assert leitor.nome == "gemini-3.8-flash"
    assert leitor.ler_json("S", PARTES, ESQUEMA) == ({"x": 1}, Uso(1000, 500))
    with pytest.raises(ErroModelo):
        leitor.ler_json("S2", [], {})
    assert [p[0] for p in leitor.pedidos] == ["S", "S2"]
