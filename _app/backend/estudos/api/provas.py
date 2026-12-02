"""Rotas do Banco de Provas: listagem, edição manual de tópicos e classificação em lotes com IA."""

import logging
import threading
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from estudos.agente.modelo import ErroModelo, GeminiLeitor, LeitorIA
from estudos.agente.segredos import ler_chave
from estudos.api.deps import Contexto, contexto_dep
from estudos.api.respostas import (
    ClassificacaoProvasEstado, EstimativaProvasSaida, ProvasSaida, QuestaoProvaSaida, SimuladoSaida,
)
from estudos.db.conexao import conectar
from estudos.erros import Conflito
from estudos.provas import classificar
from estudos.repos import provas
from estudos.workspace import ARQUIVO_DB

_log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/materias/{materia_uid}/provas", tags=["provas"])

_trava = threading.Lock()
_execucoes: dict[str, dict] = {}


class TopicosQuestaoEntrada(BaseModel):
    topico_ids: list[int]
    fora_ementa: bool = False


class SimuladoEntrada(BaseModel):
    titulo: str
    duracao_s: int
    questao_ids: list[int]
    acertos: int = 0
    erros: int = 0
    duvidas: int = 0
    nota: float | None = None


class ClassificarProvasEntrada(BaseModel):
    reclassificar: bool = False
    confirmado: bool = False


def _estado(
    estado: str,
    *,
    lote_atual: int = 0,
    total_lotes: int = 0,
    classificadas: int = 0,
    total_questoes: int = 0,
    custo_brl: float = 0.0,
    avisos: list[str] | None = None,
    erro: str | None = None,
    motivo: str | None = None,
    total_mes: float | None = None,
    teto: float | None = None,
) -> dict:
    return {
        "estado": estado,
        "lote_atual": lote_atual,
        "total_lotes": total_lotes,
        "classificadas": classificadas,
        "total_questoes": total_questoes,
        "custo_brl": custo_brl,
        "avisos": avisos or [],
        "erro": erro,
        "motivo": motivo,
        "total_mes": total_mes,
        "teto": teto,
    }


def _leitor(request: Request, settings) -> LeitorIA:
    falso = getattr(request.app.state, "leitor_ia", None)
    if falso is not None:
        return falso
    return GeminiLeitor(
        ler_chave(settings.estado_dir) or "",
        settings.provas_ia_modelo,
        settings.provas_ia_tempo_limite_s,
    )


def _executar_em_segundo_plano(uid: str, banco: Path, settings, leitor: LeitorIA,
                                reclassificar: bool, confirmado: bool) -> None:
    con = conectar(banco)
    try:
        def ao_progresso(lote_atual: int, total_lotes: int, classificadas: int, total_questoes: int, custo: float) -> None:
            with _trava:
                atual = _execucoes.get(uid)
                if atual and atual.get("estado") == "classificando":
                    _execucoes[uid] = _estado(
                        "classificando",
                        lote_atual=lote_atual, total_lotes=total_lotes,
                        classificadas=classificadas, total_questoes=total_questoes, custo_brl=custo,
                    )

        r = classificar.classificar_em_lotes(
            con, settings, leitor, materia_uid=uid, reclassificar=reclassificar,
            confirmado=confirmado, ao_progresso=ao_progresso,
        )
        fim = _estado(
            "pronto",
            lote_atual=r.lotes_concluidos, total_lotes=r.total_lotes,
            classificadas=r.classificadas, total_questoes=r.total_questoes,
            custo_brl=r.custo_brl, avisos=r.avisos, motivo=r.motivo,
            total_mes=r.total_mes, teto=r.teto,
        )
    except ErroModelo as e:
        fim = _estado("erro", erro=e.detalhe or e.motivo, motivo=e.motivo)
    except Exception:
        _log.exception("classificação de provas da matéria %s falhou", uid)
        fim = _estado("erro", erro="A classificação das provas falhou por um erro inesperado.", motivo="falha")
    finally:
        con.close()
    with _trava:
        _execucoes[uid] = fim


@router.get("")
def listar_provas(ctx: Contexto = Depends(contexto_dep)) -> ProvasSaida:
    return provas.listar(ctx.con)


@router.put("/questoes/{questao_id}/topicos")
def definir_topicos(questao_id: int, corpo: TopicosQuestaoEntrada,
                    ctx: Contexto = Depends(contexto_dep)) -> QuestaoProvaSaida:
    q = provas.obter_questao(ctx.con, questao_id)
    with ctx.acao(f"Editar tópicos da questão #{q['rotulo']}") as op:
        return provas.definir_topicos_manual(op, questao_id, corpo.topico_ids, corpo.fora_ementa)


@router.get("/classificacao/estimativa")
def estimativa_classificacao(reclassificar: bool = False,
                             ctx: Contexto = Depends(contexto_dep)) -> EstimativaProvasSaida:
    est = classificar.estimar(ctx.con, ctx.settings, reclassificar=reclassificar)
    return {
        "questoes": est.questoes,
        "lotes": est.lotes,
        "custo_estimado_brl": est.custo_estimado_brl,
        "pode": est.pode,
        "motivo": est.motivo,
    }


@router.post("/classificacao", responses={202: {"model": ClassificacaoProvasEstado}, 409: {}, 422: {}})
def iniciar_classificacao(corpo: ClassificarProvasEntrada, request: Request,
                          ctx: Contexto = Depends(contexto_dep)) -> ClassificacaoProvasEstado:
    uid = ctx.materia.uid
    with _trava:
        if _execucoes.get(uid, {}).get("estado") == "classificando":
            raise Conflito("Esta matéria já está classificando as provas com a IA; espere terminar.")
        parada = classificar.conferir(ctx.con, ctx.settings, reclassificar=corpo.reclassificar,
                                    confirmado=corpo.confirmado)
        if parada is not None:
            return _estado("pronto", motivo=parada.motivo, total_mes=parada.total_mes, teto=parada.teto)
        est = classificar.estimar(ctx.con, ctx.settings, reclassificar=corpo.reclassificar)
        inicial = _estado("classificando", total_lotes=est.lotes, total_questoes=est.questoes)
        _execucoes[uid] = inicial
    threading.Thread(
        target=_executar_em_segundo_plano,
        name=f"classificar-provas-{uid}",
        daemon=True,
        args=(uid, ctx.materia.pasta / ARQUIVO_DB, ctx.settings, _leitor(request, ctx.settings),
              corpo.reclassificar, corpo.confirmado),
    ).start()
    return JSONResponse(inicial, status_code=202)


@router.get("/classificacao")
def estado_classificacao(ctx: Contexto = Depends(contexto_dep)) -> ClassificacaoProvasEstado:
    with _trava:
        return _execucoes.get(ctx.materia.uid) or _estado("nenhuma")


@router.get("/simulados")
def listar_simulados(ctx: Contexto = Depends(contexto_dep)) -> list[SimuladoSaida]:
    return provas.listar_simulados(ctx.con)


@router.post("/simulados")
def registrar_simulado(corpo: SimuladoEntrada, ctx: Contexto = Depends(contexto_dep)) -> SimuladoSaida:
    with ctx.acao(f"Simulado {corpo.titulo.strip()}") as op:
        return provas.registrar_simulado(op, corpo.titulo, corpo.duracao_s, corpo.questao_ids, corpo.acertos,
                                         corpo.erros, corpo.duvidas, corpo.nota)
