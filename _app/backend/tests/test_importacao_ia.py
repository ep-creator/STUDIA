"""Leitura com IA de um documento de planejamento: portões (chave, teto, tamanho), pedido, rascunhos, irmãos, custo."""

import base64
import dataclasses
import datetime
from contextlib import closing

import pytest

from estudos.agente.custo import custo_brl
from estudos.agente.gasto import Gasto
from estudos.agente.modelo import ErroModelo, LeitorFalso, Uso
from estudos.agente.segredos import gravar_chave
from estudos.config import Settings
from estudos.db.conexao import conectar
from estudos.erros import Conflito, DadoInvalido
from estudos.importacao import ia, pipeline
from estudos.importacao.ia_rascunhos import ContextoLeitura, para_rascunhos, validar
from estudos.repos import importacoes, leituras_ia
from estudos.workspace import criar_materia
from pdfs_sinteticos import criar_pdf


def _aula(data, unidade=1):
    return {"data": data, "unidade": unidade, "descricao": "Aula", "hora_inicio": None, "hora_fim": None, "certeza": "alta"}


CAL = {"calendario": {"aulas": [_aula("2026-09-01"), _aula("2026-09-03")],
                      "provas": [{"unidade": 1, "data": "2026-09-30", "hora_inicio": None, "hora_fim": None, "certeza": "alta"}],
                      "outros_eventos": []}}
PROG = {"programa": {"unidades": [{"numero": 1, "titulo": "Vetores",
                                   "topicos": [{"titulo": "Produto escalar", "certeza": "alta", "subtopicos": []}]}]}}
TURMA = {"turma": {"professor": "Ana", "email": None, "horarios": [], "referencias": [], "criterios": ["Clareza"]}}
TUDO = {**CAL, **PROG, **TURMA, "observacoes": "nota do modelo"}
CTX = ContextoLeitura("Cálculo 2", "2026.2", 2026, [])


@pytest.fixture
def amb(tmp_path, monkeypatch):
    monkeypatch.delenv("STUDIA_GEMINI_API_KEY", raising=False)
    materia = criar_materia(tmp_path, "Cálculo 2", "2026.2")
    settings = Settings(workspace=tmp_path, app_dir=tmp_path / "_app")
    gravar_chave(settings.estado_dir, "chave")
    con = conectar(materia.db)
    pdf = criar_pdf(tmp_path / "plano.pdf", ["Planejamento\nAula 1: Vetores"])
    imp = pipeline.receber_arquivo(con, materia.pasta, pdf, "plano.pdf", settings)
    yield dataclasses.make_dataclass("Amb", ["con", "materia", "settings", "imp", "pdf"])(con, materia, settings, imp, pdf)
    con.close()


def _ler(amb, leitor, **extra):
    return ia.ler_com_ia(amb.con, amb.materia.pasta, amb.imp.id, extra.pop("settings", amb.settings), leitor, **extra)


def _gasto(amb):
    return Gasto(amb.settings.estado_dir, amb.settings.workspace).total_do_mes(datetime.date.today())


# ---- portões: nada é chamado ----------------------------------------------------------------------------------------

def test_sem_chave(amb):
    (amb.settings.estado_dir / ".segredos.toml").unlink()
    leitor = LeitorFalso([TUDO])
    r = _ler(amb, leitor)
    assert r.motivo == "sem_chave" and r.importacao is None and leitor.pedidos == []


def test_teto_rigido(amb):
    s = dataclasses.replace(amb.settings, teto_mensal_brl=0.0, teto_rigido=True)
    leitor = LeitorFalso([TUDO])
    r = _ler(amb, leitor, settings=s, confirmado=True)
    assert r.motivo == "teto_atingido" and r.teto == 0.0 and leitor.pedidos == []


def test_confirmar(amb):
    s = dataclasses.replace(amb.settings, teto_mensal_brl=0.0)
    leitor = LeitorFalso([TUDO])
    assert _ler(amb, leitor, settings=s).motivo == "confirmar" and leitor.pedidos == []
    assert _ler(amb, leitor, settings=s, confirmado=True).motivo is None and len(leitor.pedidos) == 1


def test_estimativa_no_teto(amb):
    uid = amb.con.execute("SELECT uid FROM materia").fetchone()[0]
    Gasto(amb.settings.estado_dir, amb.settings.workspace).registrar(uid, "gemini-4-neon", 1, 1, 5.0)
    estimado = ia.estimar(amb.con, amb.materia.pasta, amb.imp, amb.settings).custo_estimado_brl
    s = dataclasses.replace(amb.settings, teto_mensal_brl=round(5.0 + estimado + 0.01, 2))   # cabe esta leitura, não a do tutor
    leitor = LeitorFalso([TUDO])
    assert _ler(amb, leitor, settings=s).motivo is None and len(leitor.pedidos) == 1


def test_estimativa_conta_o_raciocinio(amb):
    """Sem teto de raciocínio, o gemini-4-neon gastou de 4 500 a 6 500 tokens de saída por documento (avaliação de
    2026-12-01); com 3 000 a estimativa ficava na metade do real e o teto do mês deixava passar leituras demais."""
    paginas = ia.estimar(amb.con, amb.materia.pasta, amb.imp, amb.settings).paginas
    medido = custo_brl(amb.settings, amb.settings.importacao_ia_modelo, paginas * 800 + 1500, 5500)
    assert ia.estimar(amb.con, amb.materia.pasta, amb.imp, amb.settings).custo_estimado_brl >= medido


def test_arquivo_grande(amb):
    for ajuste in ({"importacao_ia_max_paginas": 0}, {"importacao_ia_max_mb": 0}):
        leitor = LeitorFalso([TUDO])
        with pytest.raises(DadoInvalido) as e:
            _ler(amb, leitor, settings=dataclasses.replace(amb.settings, **ajuste))
        assert "Arquivo grande demais para a leitura com IA" in str(e.value) and leitor.pedidos == []


# ---- o pedido ------------------------------------------------------------------------------------------------------

def test_pedido_pdf(amb):
    with closing(conectar(amb.materia.db)) as c:
        c.execute("INSERT INTO unidade (numero, titulo, origem) VALUES (1, 'Vetores e retas', 'manual')")
        c.commit()
    leitor = LeitorFalso([TUDO])
    _ler(amb, leitor)
    [(sistema, partes, esquema)] = leitor.pedidos
    assert partes[0] == {"inlineData": {"mimeType": "application/pdf", "data": base64.b64encode(amb.pdf.read_bytes()).decode()}}
    assert "Cálculo 2" in partes[1]["text"] and "todas as páginas e tabelas" in partes[1]["text"]
    assert "Cálculo 2" in sistema and "2026" in sistema and "Vetores e retas" in sistema
    assert esquema == ia.ESQUEMA


def test_pedido_texto(amb, tmp_path):
    txt = tmp_path / "colado.txt"
    txt.write_text("Prova 1: 30/09", encoding="utf-8")
    imp = pipeline.receber_arquivo(amb.con, amb.materia.pasta, txt, "colado.txt", amb.settings, "texto")
    leitor = LeitorFalso([TUDO])
    ia.ler_com_ia(amb.con, amb.materia.pasta, imp.id, amb.settings, leitor)
    partes = leitor.pedidos[0][1]
    assert partes[0] == {"text": "Prova 1: 30/09"}
    assert "Cálculo 2" in partes[1]["text"] and "todas as páginas e tabelas" in partes[1]["text"]


# ---- o resultado ---------------------------------------------------------------------------------------------------

def test_le_e_preenche(amb):
    r = _ler(amb, LeitorFalso([CAL]), tipo="calendario")
    imp = importacoes.obter(amb.con, amb.imp.id)
    esperado = para_rascunhos(validar(CAL, CTX)[0])["calendario"]
    assert imp.tipo == "calendario" and imp.proposta["unidades"] == esperado["unidades"] and imp.leitura_ia_id
    assert amb.con.execute("SELECT count(*) FROM leitura_ia").fetchone()[0] == 1
    custo = custo_brl(amb.settings, "gemini-4-neon", 1000, 500)
    assert r.custo_brl == custo and _gasto(amb) == round(custo, 4) and r.irmas == []


def test_tipo_escolhido(amb):
    r = _ler(amb, LeitorFalso([{**CAL, **PROG}]), tipo="programa")
    assert importacoes.obter(amb.con, amb.imp.id).tipo == "programa"
    [irma] = r.irmas
    assert importacoes.obter(amb.con, irma).tipo == "calendario"


def test_irmas(amb):
    leitor = LeitorFalso([TUDO])
    r = _ler(amb, leitor)
    atual = importacoes.obter(amb.con, amb.imp.id)
    assert atual.tipo == "calendario" and len(r.irmas) == 2 and len(leitor.pedidos) == 1
    irmas = [importacoes.obter(amb.con, i) for i in r.irmas]
    assert sorted(i.tipo for i in irmas) == ["programa", "turma"]
    assert all(i.estado == "proposta" and i.leitura_ia_id == atual.leitura_ia_id for i in irmas)


def test_ler_de_novo_atualiza_irma(amb):
    leitor = LeitorFalso([TUDO, TUDO])
    _ler(amb, leitor)
    r = _ler(amb, leitor)
    pendentes = importacoes.pendentes_da_fonte(amb.con, amb.imp.fonte_id)
    assert len(pendentes) == 3 and len(r.irmas) == 2
    assert amb.con.execute("SELECT count(*) FROM leitura_ia").fetchone()[0] == 2
    ultima = amb.con.execute("SELECT max(id) FROM leitura_ia").fetchone()[0]
    assert all(i.leitura_ia_id == ultima for i in pendentes)


def test_nada_encontrado(amb):
    antes = importacoes.obter(amb.con, amb.imp.id).proposta
    r = _ler(amb, LeitorFalso([{"observacoes": "Geometria Analítica não aparece neste calendário."}]))
    assert importacoes.obter(amb.con, amb.imp.id).proposta == antes and r.irmas == []
    assert "A IA não encontrou planejamento desta disciplina neste arquivo." in r.avisos
    assert r.custo_brl > 0 and _gasto(amb) > 0
    assert amb.con.execute("SELECT count(*) FROM leitura_ia").fetchone()[0] == 1


def test_aviso_poucas_datas(amb):
    uma_prova = {"calendario": {"aulas": [], "provas": [{"unidade": 1, "data": "2026-09-11", "hora_inicio": None,
                                                          "hora_fim": None, "certeza": "alta"}], "outros_eventos": []},
                 "observacoes": ""}
    r1 = _ler(amb, LeitorFalso([uma_prova]), tipo="calendario")
    assert ia.POUCAS_DATAS in r1.avisos
    varias = {"calendario": {"aulas": [], "provas": [
        {"unidade": 1, "data": "2026-09-11", "hora_inicio": None, "hora_fim": None, "certeza": "alta"},
        {"unidade": 2, "data": "2026-10-16", "hora_inicio": None, "hora_fim": None, "certeza": "alta"},
    ], "outros_eventos": []}, "observacoes": ""}
    r2 = _ler(amb, LeitorFalso([varias]), tipo="calendario")
    assert ia.POUCAS_DATAS not in r2.avisos
    r3 = _ler(amb, LeitorFalso([CAL]), tipo="calendario")
    assert ia.POUCAS_DATAS not in r3.avisos


# ---- erros ---------------------------------------------------------------------------------------------------------

def test_saida_invalida_registra_custo(amb):
    antes = importacoes.obter(amb.con, amb.imp.id).proposta
    with pytest.raises(ErroModelo):
        _ler(amb, LeitorFalso([ErroModelo("resposta_invalida", "x", Uso(800, 40))]))
    assert _gasto(amb) == round(custo_brl(amb.settings, "gemini-4-neon", 800, 40), 4)
    assert amb.con.execute("SELECT count(*) FROM leitura_ia").fetchone()[0] == 0
    assert importacoes.obter(amb.con, amb.imp.id).proposta == antes


def test_descartada_durante_a_chamada(amb):
    class Descarta(LeitorFalso):
        def ler_json(self, sistema, partes, esquema):
            importacoes.marcar(amb.con, amb.imp.id, "descartada")
            return super().ler_json(sistema, partes, esquema)

    with pytest.raises(Conflito):
        _ler(amb, Descarta([TUDO]))
    assert _gasto(amb) > 0 and amb.con.execute("SELECT count(*) FROM leitura_ia").fetchone()[0] == 0


def test_reprocessar_usa_a_leitura(amb):
    leitor = LeitorFalso([TUDO])
    _ler(amb, leitor)
    imp = pipeline.reprocessar(amb.con, amb.materia.pasta, amb.imp.id, "turma", amb.settings)
    assert imp.tipo == "turma" and imp.proposta["criterios"] == ["Clareza"] and imp.proposta["professor"] == "Ana"
    assert ia.parte_da_leitura(amb.con, imp, "turma")["criterios"] == ["Clareza"]
    assert len(leitor.pedidos) == 1


def test_esquema_pede_todas_as_partes():
    """Com as partes opcionais, o Gemini devolvia só "turma" de um cronograma (avaliação de 2026-12-01)."""
    from estudos.importacao.ia import ESQUEMA
    assert set(ESQUEMA["required"]) == {"tipos_encontrados", "programa", "calendario", "turma", "observacoes"}
    assert "propertyOrdering" not in ESQUEMA   # forçar a ordem (nota por último) piorou o calendário da Área II
    for parte in ("programa", "calendario", "turma"):
        assert set(ESQUEMA["properties"][parte]["required"]) == set(ESQUEMA["properties"][parte]["properties"])
