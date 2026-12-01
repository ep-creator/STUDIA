"""Validação da saída da IA e conversão para os rascunhos que a revisão e o confirmar já entendem."""

import datetime
from contextlib import closing

import pytest

from estudos.config import Settings
from estudos.db.conexao import conectar
from estudos.historico import operacao
from estudos.importacao import pipeline
from estudos.importacao.ia_rascunhos import ContextoLeitura, janela_semestre, mais_rica, para_rascunhos, validar
from estudos.repos import fontes, importacoes

D = datetime.date
CTX = ContextoLeitura("Cálculo 2", "2026.2", 2026, [])


def _aula(data, unidade=1, **extra):
    return {"data": data, "unidade": unidade, "descricao": "Aula", "hora_inicio": None, "hora_fim": None,
            "certeza": "alta", **extra}


def _cal(aulas=(), provas=(), outros=()):
    return {"calendario": {"aulas": list(aulas), "provas": list(provas), "outros_eventos": list(outros)}}


def _aulas_validas(saida):
    return validar(saida, CTX)[0]["calendario"]["aulas"]


def test_janela():
    assert janela_semestre("2026.2", 2026) == (D(2026, 4, 1), D(2027, 10, 1))
    assert janela_semestre("2026.1", 2026) == (D(2025, 10, 1), D(2027, 4, 1))
    assert janela_semestre(None, 2026) == (D(2026, 1, 1), D(2027, 7, 1))


def test_data_fora_da_janela_fica_para_conferir():
    saida, avisos = validar(_cal([_aula("2028-01-10")]), CTX)
    [aula] = saida["calendario"]["aulas"]
    assert aula["revisar"] is True and any("2028-01-10" in a for a in avisos)


def test_data_absurda_sai():
    saida, avisos = validar(_cal([_aula("2029-03-01")]), CTX)
    assert saida["calendario"]["aulas"] == [] and any("2029-03-01" in a for a in avisos)


def test_semestre_2_dezembro_janeiro():
    aulas = _aulas_validas(_cal([_aula("2026-12-15"), _aula("2027-01-20")]))
    assert [(a["data"], a["revisar"]) for a in aulas] == [("2026-12-15", False), ("2027-01-20", False)]


def test_descartes():
    saida = {
        **_cal([_aula("2026-09-01", unidade=0), _aula("2026-09-02", unidade=13), _aula("2026-02-30")],
               outros=[{"tipo": "palestra", "data": "2026-09-03", "unidade": None, "descricao": "x", "certeza": "alta"}]),
        "programa": {"unidades": [{"numero": 1, "titulo": "U1", "topicos": [
            {"titulo": "   ", "certeza": "alta", "subtopicos": []}, {"titulo": "Vetores", "certeza": "alta", "subtopicos": []}]}]},
        "turma": {"professor": "Ana", "email": None, "horarios": [], "referencias": [], "criterios": "tudo junto"},
    }
    validada, avisos = validar(saida, CTX)
    assert validada["calendario"]["aulas"] == [] and validada["calendario"]["outros_eventos"] == []
    assert [t["titulo"] for t in validada["programa"]["unidades"][0]["topicos"]] == ["Vetores"]
    assert validada["turma"]["criterios"] == []
    assert len(avisos) >= 5


def test_duplicados():
    assert len(_aulas_validas(_cal([_aula("2026-09-01"), _aula("2026-09-01")]))) == 1


def test_horarios():
    [a, b] = _aulas_validas(_cal([_aula("2026-09-01", hora_inicio="8h"), _aula("2026-09-02", hora_inicio="08:00")]))
    assert a["hora_inicio"] is None and b["hora_inicio"] == "08:00"


def test_certeza():
    [a, b] = _aulas_validas(_cal([_aula("2026-09-01", certeza="baixa"), _aula("2026-09-02")]))
    assert a["revisar"] is True and b["revisar"] is False


def test_colocacao():
    saida = _cal(
        [_aula("2026-09-08", unidade=2), _aula("2026-09-01", unidade=None)],
        [{"unidade": 3, "data": "2026-11-20", "hora_inicio": "08:00", "hora_fim": "10:00", "certeza": "alta"}],
        [{"tipo": "feriado", "data": "2026-09-07", "unidade": 1, "descricao": "Independência", "certeza": "alta"},
         {"tipo": "segunda_chamada", "data": "2026-12-01", "unidade": None, "descricao": "", "certeza": "alta"}],
    )
    cal = para_rascunhos(validar(saida, CTX)[0])["calendario"]
    unidades = {u["numero"]: u for u in cal["unidades"]}
    assert [a["data"] for a in unidades[2]["aulas"]] == ["2026-09-08"]
    assert [(a["tipo"], a["data"]) for a in unidades[1]["aulas"]] == [("feriado", "2026-09-07")]
    assert unidades[3]["prova"]["data"] == "2026-11-20" and unidades[3]["prova"]["tipo"] == "prova"
    assert sorted((e["tipo"], e["data"]) for e in cal["eventos"]) == [("aula", "2026-09-01"), ("segunda_chamada", "2026-12-01")]
    assert cal["ano"] == 2026


def test_prova_sem_unidade_vai_para_os_gerais_para_conferir():
    """O esquema pede a unidade da prova, mas o modelo pode mandar null: não pode quebrar depois de gastar."""
    saida = _cal([_aula("2026-09-01")],
                 [{"unidade": None, "data": "2026-10-19", "hora_inicio": None, "hora_fim": None, "certeza": "alta"},
                  {"unidade": 1, "data": "2026-09-14", "hora_inicio": None, "hora_fim": None, "certeza": "alta"}])
    cal = para_rascunhos(validar(saida, CTX)[0])["calendario"]
    assert [u["numero"] for u in cal["unidades"]] == [1] and cal["unidades"][0]["prova"]["data"] == "2026-09-14"
    [geral] = cal["eventos"]
    assert (geral["tipo"], geral["data"], geral["revisar"]) == ("prova", "2026-10-19", True)


def test_turma():
    saida = {"turma": {"professor": " Ana Lima ", "email": "ana@ufpe.br",
                       "horarios": [{"dia": 0, "inicio": "08:00", "fim": "10:00"}, {"dia": 7, "inicio": "08:00", "fim": "10:00"}],
                       "referencias": [{"texto": "Stewart, Cálculo vol. 2", "papel": "principal"}], "criterios": ["a", "b"]}}
    turma = para_rascunhos(validar(saida, CTX)[0])["turma"]
    assert turma["professor"] == "Ana Lima" and turma["email"] == "ana@ufpe.br"
    assert turma["horarios"] == [[0, "08:00", "10:00"]] and turma["criterios"] == ["a", "b"]
    assert turma["referencias"] == [{"texto": "Stewart, Cálculo vol. 2", "papel": "principal"}]


def test_parte_vazia_nao_entra():
    rascunhos = para_rascunhos(validar({**_cal(), "programa": {"unidades": [
        {"numero": 1, "titulo": "U1", "topicos": [{"titulo": "Vetores", "certeza": "alta", "subtopicos": ["Soma"]}]}]}}, CTX)[0])
    assert set(rascunhos) == {"programa"}
    assert rascunhos["programa"]["unidades"][0]["topicos"][0]["filhos"] == [{"titulo": "Soma", "filhos": []}]


def test_mais_rica():
    dez_datas = {"calendario": {"unidades": [{"numero": 1, "aulas": [{"data": f"2026-09-{d:02d}"} for d in range(1, 11)],
                                              "prova": None}], "eventos": []}}
    seis_topicos = {"programa": {"unidades": [{"numero": 1, "topicos": [{"titulo": str(i), "filhos": []} for i in range(6)]}]}}
    assert mais_rica({**dez_datas, **seis_topicos}) == "calendario"
    tres_datas = {"calendario": {"unidades": [{"numero": 1, "aulas": [{"data": "2026-09-01"}] * 3, "prova": None}], "eventos": []}}
    tres_topicos = {"programa": {"unidades": [{"numero": 1, "topicos": [{"titulo": "a", "filhos": []}] * 3}]}}
    assert mais_rica({**tres_topicos, **tres_datas}) == "calendario"
    assert mais_rica(seis_topicos) == "programa"


def _confirmar(con, materia, tipo, rascunho):
    arquivo = materia.pasta / f"fontes/documentos/{tipo}.pdf"
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_bytes(f"%PDF-1.4 {tipo}".encode())
    with operacao(con, "fonte", materia.pasta) as op:
        fid = fontes.registrar(op, tipo, f"fontes/documentos/{tipo}.pdf", tipo, 1, origem="importado")
    settings = Settings(workspace=materia.pasta.parent, app_dir=materia.pasta.parent / "_app")
    proposta = pipeline.derivar(con, tipo, {"classificacao": {"tipo": tipo, "confianca": 1.0, "sinais": {}, "revisar": False},
                                            **rascunho}, settings, fid)
    imp = importacoes.criar(con, fid, tipo, proposta)
    return pipeline.confirmar(con, materia.pasta, imp, settings)


def test_rascunhos_confirmam(con, materia):
    saida = {
        "programa": {"unidades": [{"numero": 1, "titulo": "Vetores", "topicos": [
            {"titulo": "Produto escalar", "certeza": "alta", "subtopicos": ["Ângulo"]}]}]},
        **_cal([_aula("2026-09-01"), _aula("2026-09-03")],
               [{"unidade": 1, "data": "2026-09-30", "hora_inicio": None, "hora_fim": None, "certeza": "alta"}]),
        "turma": {"professor": "Ana", "email": None, "horarios": [], "referencias": [], "criterios": ["Clareza", "Contas"]},
    }
    rascunhos = para_rascunhos(validar(saida, CTX)[0])
    _confirmar(con, materia, "programa", rascunhos["programa"])
    _confirmar(con, materia, "calendario", rascunhos["calendario"])
    _confirmar(con, materia, "turma", rascunhos["turma"])
    assert [r[0] for r in con.execute("SELECT titulo FROM topico ORDER BY id")] == ["Produto escalar", "Ângulo"]
    assert con.execute("SELECT count(*) FROM evento").fetchone()[0] == 3
    assert con.execute("SELECT count(*) FROM criterio_correcao").fetchone()[0] == 2


def test_duas_unidades(con, materia):
    saida = {"programa": {"unidades": [
        {"numero": n, "titulo": f"U{n}", "topicos": [{"titulo": f"T{n}", "certeza": "alta", "subtopicos": []}]} for n in (1, 2)]}}
    _confirmar(con, materia, "programa", para_rascunhos(validar(saida, CTX)[0])["programa"])
    assert con.execute("SELECT count(*) FROM unidade").fetchone()[0] == 2
