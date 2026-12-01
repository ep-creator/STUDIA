from pathlib import Path

from estudos.agente.modelo import LeitorFalso, Uso
from estudos.avaliacao.provas_ia import CasoProva, TopicoGabarito, avaliar_modelo, tabela_provas


def test_avaliar_modelo_calcula_recall_e_fora_ementa(tmp_path):
    topicos = [
        TopicoGabarito(1, "Vetores e combinações lineares"),
        TopicoGabarito(1, "Produto escalar e projeção"),
        TopicoGabarito(2, "Planos e retas"),
    ]
    casos = [
        CasoProva("EE1 26.1", "1", "Calcule o angulo entre u e v.", aceitos=("Produto escalar",), fora_ementa=False),
        CasoProva("EE1 26.1", "2", "Ache o plano tangente.", aceitos=("Planos",), fora_ementa=False),
        CasoProva("EE1 23.1", "1", "Inverta a matriz A.", aceitos=(), fora_ementa=True),
    ]
    respostas = [{
        "classificacoes": [
            {"questao_id": 1, "topico_ids": [2], "fora_ementa": False, "confianca": "alta"},
            {"questao_id": 2, "topico_ids": [3], "fora_ementa": False, "confianca": "alta"},
            {"questao_id": 3, "topico_ids": [], "fora_ementa": True, "confianca": "alta"},
        ]
    }]
    leitor = LeitorFalso(respostas, uso=Uso(1200, 300), nome="gemini-3.8-flash")
    r = avaliar_modelo(casos, topicos, leitor, tmp_path)

    assert r.modelo == "gemini-3.8-flash"
    assert r.recall_topico == 1.0
    assert r.fora_ementa_recall == 1.0
    assert r.falso_positivo_ementa == 0
    assert r.custo_brl > 0

    md = tabela_provas([r])
    assert "gemini-3.8-flash" in md
    assert "100%" in md
