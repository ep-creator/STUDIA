"""Avaliação da leitura com IA: compara o que a IA leu com o que já foi confirmado na matéria original."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from estudos.agente.modelo import LeitorFalso
from estudos.avaliacao.importacao_ia import Documento, avaliar, tabela
from estudos.config import carregar_settings
from estudos.main import create_app
from pdfs_sinteticos import criar_pdf


def _aula(data):
    return {"data": data, "unidade": 1, "descricao": "Aula", "hora_inicio": None, "hora_fim": None, "certeza": "alta"}


def _leitura(provas):
    return {
        "calendario": {
            "aulas": [_aula("2026-09-01"), _aula("2026-09-03")],
            "provas": [{"data": d, "unidade": i + 1, "hora_inicio": None, "hora_fim": None, "certeza": "alta"}
                       for i, d in enumerate(provas)],
            "outros_eventos": [],
        },
        "programa": {"unidades": [{"numero": 1, "titulo": "Unidade 1", "topicos": [
            {"titulo": "Vetores no plano", "certeza": "alta", "subtopicos": []},
            {"titulo": "Produto escalar", "certeza": "alta", "subtopicos": []}]}]},
        "observacoes": "",
    }


@pytest.fixture
def original(tmp_path):
    """Uma matéria com 2 provas, 2 aulas e 2 tópicos confirmados, e o PDF do planejamento em fontes/documentos."""
    ws = tmp_path / "ws"
    ws.mkdir()
    (tmp_path / "_app").mkdir()
    cliente = TestClient(create_app(carregar_settings(tmp_path / "_app", ws, ambiente={})), base_url="http://127.0.0.1:8790")
    cliente.post("/api/materias", json={"nome": "Geometria Analítica", "periodo": "2026.2"})
    [pasta] = [p.parent for p in ws.glob("*/materia.db")]
    con = sqlite3.connect(pasta / "materia.db")
    uid = con.execute("INSERT INTO unidade (numero, titulo, origem) VALUES (1, 'Unidade 1', 'manual')").lastrowid
    for i, t in enumerate(["Vetores no plano", "Produto Escalar"]):
        con.execute("INSERT INTO topico (unidade_id, ordem, titulo, origem) VALUES (?, ?, ?, 'manual')", (uid, i, t))
    for tipo, data in [("prova", "2026-09-11"), ("prova", "2026-10-23"), ("aula", "2026-09-01"), ("aula", "2026-09-03")]:
        con.execute("INSERT INTO evento (tipo, data, origem) VALUES (?, ?, 'manual')", (tipo, data))
    con.commit()
    con.close()
    criar_pdf(pasta / "fontes" / "documentos" / "Cronograma.pdf", ["Cronograma", "Aula 1", "Prova 1"])
    return ws, pasta.name


def test_leitura_igual_ao_confirmado_da_100(original, tmp_path):
    ws, nome = original
    doc = Documento(nome, "Cronograma.pdf", "calendario")
    [r] = avaliar([doc], ws, LeitorFalso([_leitura(["2026-09-11", "2026-10-23"])]), tmp_path / "rascunho")
    assert r.erro is None
    assert (r.provas_pct, r.aulas_pct, r.topicos_pct) == (100.0, 100.0, 100.0)
    assert (r.outras_materias, r.provas_inventadas) == (0, 0)
    assert r.custo_brl > 0 and r.segundos >= 0


def test_uma_prova_errada_em_duas_da_50(original, tmp_path):
    ws, nome = original
    doc = Documento(nome, "Cronograma.pdf", "calendario")
    [r] = avaliar([doc], ws, LeitorFalso([_leitura(["2026-09-11", "2026-10-30"])]), tmp_path / "rascunho")
    assert r.provas_pct == 50.0 and r.provas_inventadas == 1 and r.outras_materias == 0
    assert "faltaram: 2026-10-23" in r.detalhe and "extras: 2026-10-30" in r.detalhe


def test_documento_de_varias_materias_conta_as_sobras_como_outras(original, tmp_path):
    ws, nome = original
    doc = Documento(nome, "Cronograma.pdf", "calendario", varias_materias=True)
    [r] = avaliar([doc], ws, LeitorFalso([_leitura(["2026-09-11", "2026-10-23", "2026-09-15"])]), tmp_path / "rascunho")
    assert r.provas_pct == 100.0 and (r.outras_materias, r.provas_inventadas) == (1, 0)


def test_variante_texto_e_tabela(original, tmp_path):
    ws, nome = original
    doc = Documento(nome, "Cronograma.pdf", "calendario", variante="texto")
    leitor = LeitorFalso([_leitura(["2026-09-11", "2026-10-23"])])
    [r] = avaliar([doc], ws, leitor, tmp_path / "rascunho")
    [(_, partes, _)] = leitor.pedidos
    assert any("Aula 1" in p.get("text", "") for p in partes)   # foi o texto extraído do PDF, não o PDF
    linhas = tabela([r]).splitlines()
    assert linhas[0].startswith("| Documento") and "Cronograma.pdf (texto)" in linhas[2] and "100%" in linhas[2]


def test_arquivo_ausente_vira_erro_sem_parar(original, tmp_path):
    ws, nome = original
    [r] = avaliar([Documento(nome, "Nao existe.pdf", "calendario")], ws, LeitorFalso([]), tmp_path / "rascunho")
    assert r.erro and "não encontrado" in r.erro


def test_feriado_na_unidade_nao_conta_como_aula():
    from estudos.avaliacao.importacao_ia import ler_rascunhos
    cal = {"unidades": [{"numero": 1, "prova": None, "aulas": [
        {"tipo": "aula", "data": "2026-09-01"}, {"tipo": "feriado", "data": "2026-09-07"}]}], "eventos": []}
    assert ler_rascunhos([("calendario", cal)]).aulas == {"2026-09-01"}


def test_nome_materia_alternativo_no_pedido_e_rotulo(original, tmp_path):
    ws, nome = original
    doc = Documento(nome, "Cronograma.pdf", "calendario", nome_materia="ga")
    assert doc.rotulo == "Cronograma.pdf [ga]"
    leitor = LeitorFalso([_leitura(["2026-09-11", "2026-10-23"])])
    [r] = avaliar([doc], ws, leitor, tmp_path / "rascunho")
    assert r.documento == "Cronograma.pdf [ga]"
    assert '"ga"' in leitor.pedidos[0][0]
