import datetime

import pytest

from estudos.agente.gasto import Gasto
from estudos.agente.modelo import LeitorFalso, Uso
from estudos.agente.segredos import gravar_chave
from estudos.config import carregar_settings
from estudos.historico import operacao
from estudos.modelos import QuestaoEntrada
from estudos.provas import classificar
from estudos.repos import listas, provas, topicos, unidades


def _montar_materia(con, pasta, n_questoes: int = 3):
    with operacao(con, "base", pasta) as op:
        u1 = unidades.criar(op, 1, "Vetores")
        t1 = topicos.criar(op, u1, "Produto vetorial")
        t2 = topicos.criar(op, u1, "Produto misto")
        pid = listas.criar(op, "EE1 26.1", "EE1 26.1", None, liberacao="aberta", origem="importado", tipo="prova", semestre="2026.1")
        q_ids = listas.sincronizar_questoes(
            op, pid,
            [QuestaoEntrada(str(i), enunciado_md=f"Questao {i} vetores", pagina_pdf=1) for i in range(1, n_questoes + 1)],
        )
    return u1, [t1, t2], [q_ids[str(i)] for i in range(1, n_questoes + 1)]


def test_config_valida_modelo_de_provas(tmp_path):
    (tmp_path / "_app").mkdir()
    (tmp_path / "_app/config.toml").write_text('[provas]\nia_modelo = "desconhecido"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="preço"):
        carregar_settings(tmp_path / "_app", tmp_path)


def test_classificar_em_lotes_60_questoes_texto_puro(con, materia, tmp_path):
    app_dir = tmp_path / "_app"
    app_dir.mkdir()
    gravar_chave(app_dir, "chave-teste")
    settings = carregar_settings(app_dir, materia.pasta.parent)
    _, tids, qids = _montar_materia(con, materia.pasta, n_questoes=60)

    # Respostas para 3 lotes (25 + 25 + 10)
    respostas = [
        {
            "classificacoes": [
                {"questao_id": qid, "topico_ids": [tids[0]], "fora_ementa": False, "confianca": "alta"}
                for qid in qids[i : i + 25]
            ]
        }
        for i in range(0, 60, 25)
    ]
    leitor = LeitorFalso(respostas, uso=Uso(1000, 400))
    progresso_log = []
    res = classificar.classificar_em_lotes(
        con, settings, leitor, materia_uid=materia.uid,
        ao_progresso=lambda l_at, tot_l, cl, tot_q, c: progresso_log.append((l_at, tot_l, cl, tot_q)),
    )

    assert len(leitor.pedidos) == 3
    # Apenas texto, nunca PDF inlineData
    assert all("inlineData" not in p for _, partes, _ in leitor.pedidos for p in partes)
    assert res.lotes_concluidos == 3 and res.total_lotes == 3
    assert res.classificadas == 60
    assert res.motivo is None
    assert progresso_log == [(1, 3, 25, 60), (2, 3, 50, 60), (3, 3, 60, 60)]
    assert Gasto(settings.estado_dir, settings.workspace).total_do_mes(datetime.date.today()) > 0
    assert provas.listar(con)["pendentes_classificacao"] == 0


def test_ids_invalidos_fora_ementa_vazio_e_protecao_manual(con, materia, tmp_path):
    app_dir = tmp_path / "_app"
    app_dir.mkdir()
    gravar_chave(app_dir, "chave-teste")
    settings = carregar_settings(app_dir, materia.pasta.parent)
    _, tids, qids = _montar_materia(con, materia.pasta, n_questoes=4)

    # Marca Q1 como manual antes: reclassificar=True não deve enviá-la
    with operacao(con, "manual", materia.pasta) as op:
        provas.definir_topicos_manual(op, qids[0], [tids[1]], False)

    leitor = LeitorFalso([
        {
            "classificacoes": [
                {"questao_id": 99999, "topico_ids": [tids[0]], "fora_ementa": False, "confianca": "alta"},
                {"questao_id": qids[1], "topico_ids": [tids[0], 88888], "fora_ementa": False, "confianca": "alta"},
                {"questao_id": qids[2], "topico_ids": [], "fora_ementa": True, "confianca": "alta"},
                {"questao_id": qids[3], "topico_ids": [88888], "fora_ementa": False, "confianca": "baixa"},
            ]
        }
    ])
    res = classificar.classificar_em_lotes(con, settings, leitor, materia_uid=materia.uid, reclassificar=True)
    assert len(res.avisos) >= 1

    # Q1 segue manual em tids[1]
    assert [t["id"] for t in provas.obter_questao(con, qids[0])["topicos"]] == [tids[1]]
    # Q2 recebeu apenas tids[0] (88888 descartado)
    assert [t["id"] for t in provas.obter_questao(con, qids[1])["topicos"]] == [tids[0]]
    # Q3 ficou fora_ementa=True
    q3 = provas.obter_questao(con, qids[2])
    assert q3["classificada"] is True and q3["fora_ementa"] is True
    # Q4 ficou sem nenhum tópico válido e fora_ementa=False → continua pendente
    q4 = provas.obter_questao(con, qids[3])
    assert q4["classificada"] is False


def test_teto_rigido_para_entre_lotes_e_portoes_nao_gastam(con, materia, tmp_path):
    app_dir = tmp_path / "_app"
    app_dir.mkdir()
    settings_sem_chave = carregar_settings(app_dir, materia.pasta.parent)
    _, tids, qids = _montar_materia(con, materia.pasta, n_questoes=30)

    # Sem chave → bloqueia no portão
    assert classificar.conferir(con, settings_sem_chave).motivo == "sem_chave"

    gravar_chave(app_dir, "chave-teste")
    # Teto que cabe na estimativa inicial, mas o gasto real do 1º lote ultrapassa antes do 2º lote
    estimado = classificar.estimar(con, carregar_settings(app_dir, materia.pasta.parent)).custo_estimado_brl
    (app_dir / "config.toml").write_text(
        f"[agente]\nteto_mensal_brl = {estimado + 0.01:.2f}\nteto_rigido = true\n[provas]\nia_lote = 25\n",
        encoding="utf-8",
    )
    settings_teto = carregar_settings(app_dir, materia.pasta.parent)
    leitor = LeitorFalso(
        [{"classificacoes": [{"questao_id": qid, "topico_ids": [tids[0]], "fora_ementa": False, "confianca": "alta"} for qid in qids[:25]]}],
        uso=Uso(200000, 50000),  # gasto real do 1º lote bem acima da estimativa
    )
    res = classificar.classificar_em_lotes(con, settings_teto, leitor, materia_uid=materia.uid)
    assert res.lotes_concluidos == 1
    assert res.classificadas == 25
    assert res.motivo == "teto_atingido"
    # Portão confirmar quando teto_rigido = False
    (app_dir / "config.toml").write_text("[agente]\nteto_mensal_brl = 0.10\nteto_rigido = false\n", encoding="utf-8")
    settings_confirm = carregar_settings(app_dir, materia.pasta.parent)
    assert classificar.conferir(con, settings_confirm, confirmado=False).motivo == "confirmar"
    assert classificar.conferir(con, settings_confirm, confirmado=True) is None


def test_estimativa_conta_o_raciocinio_do_modelo(con, materia, tmp_path):
    """O gemini-4-neon pensa sem teto fixo: na leitura com IA gastou de 4 500 a 6 500 tokens de saída por pedido.
    Um lote de 25 questões precisa reservar pelo menos ~4 000 tokens de raciocínio além das respostas."""
    from estudos.agente.custo import custo_brl
    app_dir = tmp_path / "_app"
    app_dir.mkdir()
    settings = carregar_settings(app_dir, materia.pasta.parent)
    _montar_materia(con, materia.pasta, n_questoes=25)
    est = classificar.estimar(con, settings)
    assert est.lotes == 1
    minimo = custo_brl(settings, settings.provas_ia_modelo, 900 + 25 * 120, 4000 + 25 * 60)
    assert est.custo_estimado_brl >= minimo


def test_padrao_e_o_flash_com_folga_de_tempo(tmp_path):
    """Avaliação de 2026-12-01 (24 questões de GA): flash e neon acertaram 23/23 + 1/1; o flash custou 1/5 e levou 66 s
    por lote — por isso o padrão é o flash, com o mesmo limite folgado da leitura com IA."""
    (tmp_path / "_app").mkdir()
    s = carregar_settings(tmp_path / "_app", tmp_path)
    assert s.provas_ia_modelo == "gemini-3.8-flash"
    assert s.provas_ia_tempo_limite_s >= 150
