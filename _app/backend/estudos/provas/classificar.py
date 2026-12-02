"""Classificação automática de questões de provas antigas em lotes de texto puro (via LeitorIA)."""

import datetime
import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from estudos.agente.custo import custo_brl
from estudos.agente.gasto import Gasto
from estudos.agente.modelo import ErroModelo, LeitorIA
from estudos.agente.segredos import ler_chave
from estudos.config import Settings
from estudos.db.conexao import transacao
from estudos.repos import materia, provas

_PROMPT = Path(__file__).parent / "prompts" / "classificar_provas.md"
_TOKENS_SISTEMA = 900
_TOKENS_POR_QUESTAO_IN = 120
_TOKENS_SAIDA_BASE = 4000   # raciocínio sem teto fixo; avaliação 2026-12-01: estimado 0,55/0,14 contra real 0,49/0,10 (neon/flash)
_TOKENS_POR_QUESTAO_OUT = 60

ESQUEMA = {
    "type": "OBJECT",
    "properties": {
        "classificacoes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "questao_id": {"type": "INTEGER"},
                    "topico_ids": {"type": "ARRAY", "items": {"type": "INTEGER"}},
                    "fora_ementa": {"type": "BOOLEAN"},
                    "confianca": {"type": "STRING", "enum": ["alta", "baixa"]},
                },
                "required": ["questao_id", "topico_ids", "fora_ementa", "confianca"],
            },
        }
    },
    "required": ["classificacoes"],
}


@dataclass(frozen=True)
class EstimativaClassificacao:
    questoes: int
    lotes: int
    custo_estimado_brl: float
    pode: bool
    motivo: str | None = None   # sem_topicos, nada_para_classificar, sem_chave, teto_atingido


@dataclass(frozen=True)
class ParadaClassificacao:
    motivo: str                 # sem_topicos, nada_para_classificar, sem_chave, teto_atingido, confirmar
    total_mes: float | None = None
    teto: float | None = None


@dataclass
class ResultadoClassificacao:
    lotes_concluidos: int = 0
    total_lotes: int = 0
    classificadas: int = 0
    total_questoes: int = 0
    custo_brl: float = 0.0
    avisos: list[str] = field(default_factory=list)
    motivo: str | None = None
    total_mes: float | None = None
    teto: float | None = None


def _topicos_do_curso(con: sqlite3.Connection) -> list[dict]:
    return [
        dict(l) for l in con.execute(
            "SELECT t.id, u.numero AS unidade, u.titulo AS unidade_titulo, t.titulo "
            "FROM topico t JOIN unidade u ON u.id = t.unidade_id ORDER BY u.numero, t.ordem, t.id"
        )
    ]


def _sistema(con: sqlite3.Connection, topicos_curso: list[dict]) -> str:
    nome_materia = materia.obter(con).nome
    linhas = "\n".join(
        f"{t['id']} | Unidade {t['unidade']}" + (f" ({t['unidade_titulo']})" if t["unidade_titulo"] else "") + f" | {t['titulo']}"
        for t in topicos_curso
    )
    return _PROMPT.read_text(encoding="utf-8").format(nome_materia=nome_materia, lista_topicos=linhas)


def _custo_lote(lote: list[dict], sistema: str, settings: Settings) -> float:
    entrada = max(_TOKENS_SISTEMA, len(sistema) // 4) + sum(
        max(_TOKENS_POR_QUESTAO_IN, len(q["enunciado_md"]) // 4) for q in lote
    )
    saida = _TOKENS_SAIDA_BASE + _TOKENS_POR_QUESTAO_OUT * len(lote)
    return custo_brl(settings, settings.provas_ia_modelo, entrada, saida)


def estimar(con: sqlite3.Connection, settings: Settings, reclassificar: bool = False,
            hoje: datetime.date | None = None) -> EstimativaClassificacao:
    topicos_curso = _topicos_do_curso(con)
    if not topicos_curso:
        return EstimativaClassificacao(0, 0, 0.0, False, motivo="sem_topicos")
    pendentes = provas.questoes_para_classificar(con, reclassificar=reclassificar)
    if not pendentes:
        return EstimativaClassificacao(0, 0, 0.0, False, motivo="nada_para_classificar")

    tamanho = max(1, settings.provas_ia_lote)
    lotes = [pendentes[i : i + tamanho] for i in range(0, len(pendentes), tamanho)]
    sistema = _sistema(con, topicos_curso)
    est = round(sum(_custo_lote(lote, sistema, settings) for lote in lotes), 4)

    motivo = None
    if not ler_chave(settings.estado_dir):
        motivo = "sem_chave"
    elif settings.teto_rigido:
        total = Gasto(settings.estado_dir, settings.workspace).total_do_mes(hoje or datetime.date.today())
        if total + est > settings.teto_mensal_brl:
            motivo = "teto_atingido"
    return EstimativaClassificacao(len(pendentes), len(lotes), est, motivo is None, motivo=motivo)


def conferir(con: sqlite3.Connection, settings: Settings, reclassificar: bool = False, confirmado: bool = False,
             hoje: datetime.date | None = None) -> ParadaClassificacao | None:
    est = estimar(con, settings, reclassificar=reclassificar, hoje=hoje)
    if est.motivo in ("sem_topicos", "nada_para_classificar", "sem_chave"):
        return ParadaClassificacao(est.motivo)
    total = Gasto(settings.estado_dir, settings.workspace).total_do_mes(hoje or datetime.date.today())
    if (settings.teto_rigido or not confirmado) and total + est.custo_estimado_brl > settings.teto_mensal_brl:
        return ParadaClassificacao(
            "teto_atingido" if settings.teto_rigido else "confirmar",
            total_mes=total,
            teto=settings.teto_mensal_brl,
        )
    return None


def classificar_em_lotes(
    con: sqlite3.Connection,
    settings: Settings,
    leitor: LeitorIA,
    *,
    materia_uid: str | None = None,
    reclassificar: bool = False,
    confirmado: bool = False,
    hoje: datetime.date | None = None,
    ao_progresso=None,
) -> ResultadoClassificacao:
    parada = conferir(con, settings, reclassificar=reclassificar, confirmado=confirmado, hoje=hoje)
    if parada is not None:
        return ResultadoClassificacao(motivo=parada.motivo, total_mes=parada.total_mes, teto=parada.teto)

    topicos_curso = _topicos_do_curso(con)
    validos_topicos = {t["id"] for t in topicos_curso}
    pendentes = provas.questoes_para_classificar(con, reclassificar=reclassificar)
    if not pendentes or not topicos_curso:
        return ResultadoClassificacao(motivo="sem_topicos" if not topicos_curso else "nada_para_classificar")

    tamanho = max(1, settings.provas_ia_lote)
    lotes = [pendentes[i : i + tamanho] for i in range(0, len(pendentes), tamanho)]
    sistema = _sistema(con, topicos_curso)
    gasto = Gasto(settings.estado_dir, settings.workspace)
    dia = hoje or datetime.date.today()
    resultado = ResultadoClassificacao(total_lotes=len(lotes), total_questoes=len(pendentes))
    modelo = getattr(leitor, "nome", settings.provas_ia_modelo)

    for idx, lote in enumerate(lotes, start=1):
        est_lote = _custo_lote(lote, sistema, settings)
        total_mes = gasto.total_do_mes(dia)
        if settings.teto_rigido and total_mes + est_lote > settings.teto_mensal_brl:
            resultado.motivo = "teto_atingido"
            resultado.total_mes = total_mes
            resultado.teto = settings.teto_mensal_brl
            break

        pedido = [
            {
                "questao_id": q["questao_id"],
                "prova": q["prova"],
                "numero": q["rotulo"],
                "enunciado": q["enunciado_md"] or "(sem texto extraído)",
            }
            for q in lote
        ]
        try:
            saida, uso = leitor.ler_json(
                sistema, [{"text": json.dumps(pedido, ensure_ascii=False)}], ESQUEMA
            )
        except ErroModelo as e:
            if e.uso is not None:
                custo_erro = custo_brl(settings, modelo, e.uso.entrada, e.uso.saida)
                gasto.registrar(materia_uid, modelo, e.uso.entrada, e.uso.saida, custo_erro)
                resultado.custo_brl = round(resultado.custo_brl + custo_erro, 4)
            raise

        custo = custo_brl(settings, modelo, uso.entrada, uso.saida)
        gasto.registrar(materia_uid, modelo, uso.entrada, uso.saida, custo)
        resultado.custo_brl = round(resultado.custo_brl + custo, 4)

        ids_lote = {q["questao_id"] for q in lote}
        agora = datetime.datetime.now().isoformat(timespec="seconds")
        itens = saida.get("classificacoes") if isinstance(saida, dict) else None
        if not isinstance(itens, list):
            resultado.avisos.append(f"Lote {idx}: resposta da IA sem lista 'classificacoes'.")
            continue

        aplicadas_lote = 0
        with transacao(con):
            for item in itens:
                if not isinstance(item, dict):
                    continue
                qid = item.get("questao_id")
                if qid not in ids_lote:
                    resultado.avisos.append(f"Lote {idx}: questao_id desconhecido ({qid}) ignorado.")
                    continue
                brutos = item.get("topico_ids") or []
                filtrados = [tid for tid in brutos if tid in validos_topicos][:3]
                if len(filtrados) < len(brutos):
                    resultado.avisos.append(f"Questão {qid}: tópico(s) inexistente(s) descartado(s).")
                fora = bool(item.get("fora_ementa")) and not filtrados
                conf = 0.85 if item.get("confianca") == "alta" else 0.5
                provas.aplicar_classificacao_ia(con, qid, filtrados, fora, conf, agora)
                if filtrados or fora:
                    aplicadas_lote += 1
        resultado.lotes_concluidos = idx
        resultado.classificadas += aplicadas_lote
        if ao_progresso is not None:
            ao_progresso(idx, len(lotes), resultado.classificadas, len(pendentes), resultado.custo_brl)

    return resultado
