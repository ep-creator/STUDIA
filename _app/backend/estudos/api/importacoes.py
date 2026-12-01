"""Rotas de importação: upload → proposta revisável → edição/troca de tipo → confirmar ou descartar."""

import datetime
import logging
import threading
import uuid
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from estudos.api.deps import Contexto, contexto_dep
from estudos.db.conexao import conectar
from estudos.agente.gasto import Gasto
from estudos.agente.modelo import ErroModelo, GeminiLeitor, LeitorIA
from estudos.agente.segredos import ler_chave
from estudos.api.respostas import EstimativaIA, ImportacaoSaida, LeituraIAEstado, Ok, ResumoImportacao
from estudos.erros import ArquivoGrande, Conflito, DadoInvalido
from estudos.importacao import formatos, ia, pipeline
from estudos.modelos import Importacao
from estudos.repos import importacoes, leituras_ia
from estudos.workspace import ARQUIVO_DB

router = APIRouter(prefix="/api/materias/{materia_uid}/importacoes", tags=["importação"])

_BLOCO = 1024 * 1024
# Chaves que a proposta precisa manter para cada tipo (o restante é livre para edição)
_ESTRUTURA = {"programa": ("unidades",), "calendario": ("unidades",), "livro": ("secoes",), "lista": ("listas", "modo")}


class TipoEntrada(BaseModel):
    tipo: str


def _saida(imp: Importacao, con) -> dict:
    saida = {**asdict(imp), "pendencias": pipeline.contar_pendencias(imp.proposta), "leitura_ia": None}
    if imp.leitura_ia_id is not None:
        leitura = leituras_ia.obter(con, imp.leitura_ia_id)
        saida["leitura_ia"] = {"modelo": leitura.modelo, "custo_brl": leitura.custo_brl, "lida_em": leitura.lida_em,
                               "observacoes": str(leitura.resultado.get("observacoes") or ""), "avisos": leitura.avisos}
    return saida


@router.post("", response_model=ImportacaoSaida)
def enviar(arquivo: UploadFile = File(...), ctx: Contexto = Depends(contexto_dep)) -> JSONResponse:
    # Rota síncrona de propósito: ler um livro leva segundos e o FastAPI a executa numa thread, sem travar o servidor
    limite = ctx.settings.limite_upload_mb * _BLOCO
    nome = arquivo.filename or "arquivo.pdf"
    temporario = ctx.materia.pasta / ".versoes" / "_upload" / f"{uuid.uuid4().hex}{Path(nome).suffix.lower() or '.pdf'}"
    temporario.parent.mkdir(parents=True, exist_ok=True)
    try:
        tamanho, inicio = 0, b""
        with temporario.open("wb") as destino:
            while bloco := arquivo.file.read(_BLOCO):
                tamanho += len(bloco)
                if tamanho > limite:
                    raise ArquivoGrande(f"O arquivo passa do limite de {ctx.settings.limite_upload_mb} MB.")
                inicio = inicio or bloco[:16]
                destino.write(bloco)
        formato = formatos.detectar(inicio, nome)
        if formato == "texto":
            formatos.ler_texto(temporario)   # recusa binário disfarçado de .txt antes de guardar
        antes = {i.id for i in importacoes.listar(ctx.con)}
        imp = pipeline.receber_arquivo(ctx.con, ctx.materia.pasta, temporario, nome, ctx.settings, formato)
    finally:
        temporario.unlink(missing_ok=True)
    imp = pipeline.para_leitura(ctx.con, imp, ctx.settings)  # reenvio de arquivo igual devolve a proposta atual
    return JSONResponse(_saida(imp, ctx.con), status_code=200 if imp.id in antes else 201)


@router.get("")
def listar(estado: str | None = None, ctx: Contexto = Depends(contexto_dep)) -> list[ImportacaoSaida]:
    return [_saida(pipeline.para_leitura(ctx.con, i, ctx.settings), ctx.con) for i in importacoes.listar(ctx.con, estado)]


@router.get("/{importacao_id}")
def obter(importacao_id: int, ctx: Contexto = Depends(contexto_dep)) -> ImportacaoSaida:
    return _saida(pipeline.para_leitura(ctx.con, importacoes.obter(ctx.con, importacao_id), ctx.settings), ctx.con)


@router.put("/{importacao_id}")
def editar(importacao_id: int, proposta: dict, ctx: Contexto = Depends(contexto_dep)) -> ImportacaoSaida:
    imp = importacoes.obter(ctx.con, importacao_id)
    faltando = [c for c in _ESTRUTURA.get(imp.tipo, ()) if c not in proposta]
    if faltando:
        raise DadoInvalido(f"Proposta de '{imp.tipo}' sem: {', '.join(faltando)}")
    # já devolve recalculado (ex.: renomear um tópico muda as seções ligadas), para a tela não esperar reabrir
    return _saida(pipeline.para_leitura(ctx.con, pipeline.editar(ctx.con, importacao_id, proposta), ctx.settings), ctx.con)


@router.post("/{importacao_id}/tipo")
def trocar_tipo(importacao_id: int, corpo: TipoEntrada, ctx: Contexto = Depends(contexto_dep)) -> ImportacaoSaida:
    return _saida(pipeline.reprocessar(ctx.con, ctx.materia.pasta, importacao_id, corpo.tipo, ctx.settings), ctx.con)


@router.post("/{importacao_id}/confirmar")
def confirmar(importacao_id: int, ctx: Contexto = Depends(contexto_dep)) -> ResumoImportacao:
    return pipeline.confirmar(ctx.con, ctx.materia.pasta, importacao_id, ctx.settings)


@router.post("/{importacao_id}/descartar")
def descartar(importacao_id: int, ctx: Contexto = Depends(contexto_dep)) -> Ok:
    pipeline.descartar(ctx.con, importacao_id)
    return {"ok": True}


# ---- leitura com IA -------------------------------------------------------------------------------------------------

# (matéria, importação) → como está a leitura: os ids se repetem entre matérias. Some quando o motor reinicia; a
# leitura que terminou já está no rascunho (`leitura_ia`), então a tela só perde o andamento de uma que estava no meio.
_leituras: dict[tuple[str, int], dict] = {}
_trava_leitura = threading.Lock()
_log = logging.getLogger(__name__)


class LerComIAEntrada(BaseModel):
    tipo: str | None = None
    confirmado: bool = False


def _leitor(request: Request, settings) -> LeitorIA:
    falso = getattr(request.app.state, "leitor_ia", None)   # testes
    if falso is not None:
        return falso
    return GeminiLeitor(ler_chave(settings.estado_dir) or "", settings.importacao_ia_modelo,
                        settings.importacao_ia_tempo_limite_s)


def _estado(estado: str, resultado: dict | None = None, erro: str | None = None, motivo: str | None = None) -> dict:
    return {"estado": estado, "resultado": resultado, "erro": erro, "motivo": motivo}


def _resultado(r: ia.ResultadoLeitura, con) -> dict:
    irmas = [{"id": i, "tipo": importacoes.obter(con, i).tipo} for i in r.irmas]
    return {"importacao": _saida(r.importacao, con) if r.importacao else None, "irmas": irmas,
            "custo_brl": r.custo_brl, "avisos": r.avisos, "motivo": r.motivo, "total_mes": r.total_mes, "teto": r.teto}


def _ler_em_segundo_plano(chave: tuple[str, int], banco: Path, raiz: Path, importacao_id: int, settings,
                          leitor: LeitorIA, tipo: str | None, confirmado: bool) -> None:
    con = conectar(banco)   # a conexão da requisição fecha quando ela responde
    try:
        fim = _estado("pronto", _resultado(ia.ler_com_ia(con, raiz, importacao_id, settings, leitor, tipo, confirmado), con))
    except ErroModelo as e:
        fim = _estado("erro", erro=e.detalhe or e.motivo, motivo=e.motivo)
    except DadoInvalido as e:   # Conflito incluso: confirmada ou descartada noutra aba durante a leitura
        fim = _estado("erro", erro=str(e), motivo="conflito")
    except Exception:
        _log.exception("leitura com IA da importação %s falhou", importacao_id)
        fim = _estado("erro", erro="A leitura com IA falhou por um erro inesperado.", motivo="falha")
    finally:
        con.close()
    with _trava_leitura:
        _leituras[chave] = fim


@router.post("/{importacao_id}/ler-com-ia", responses={202: {"model": LeituraIAEstado}, 409: {}, 422: {}})
def ler_com_ia(importacao_id: int, corpo: LerComIAEntrada, request: Request,
               ctx: Contexto = Depends(contexto_dep)) -> LeituraIAEstado:
    """Começa a ler o arquivo com a IA e responde na hora (202, `lendo`): a chamada ao modelo leva de 25 s a mais de
    1 min e roda numa thread, fora do limite de 100 s da Cloudflare e do celular que bloqueia a tela. A tela consulta o
    GET. Os portões rápidos (estado, tamanho, chave, teto) respondem aqui mesmo, sem gastar."""
    chave = (ctx.materia.uid, importacao_id)
    with _trava_leitura:
        if _leituras.get(chave, {}).get("estado") == "lendo":
            raise Conflito("Esta importação já está lendo com a IA; espere terminar.")
        parada = ia.conferir(ctx.con, ctx.materia.pasta, importacao_id, ctx.settings, corpo.confirmado)
        if parada is not None:
            return _estado("pronto", _resultado(parada, ctx.con))
        _leituras[chave] = _estado("lendo")
    threading.Thread(target=_ler_em_segundo_plano, name=f"leitura-ia-{importacao_id}", daemon=True, args=(
        chave, ctx.materia.pasta / ARQUIVO_DB, ctx.materia.pasta, importacao_id, ctx.settings,
        _leitor(request, ctx.settings), corpo.tipo, corpo.confirmado)).start()
    return JSONResponse(_estado("lendo"), status_code=202)


@router.get("/{importacao_id}/ler-com-ia")
def estado_da_leitura(importacao_id: int, ctx: Contexto = Depends(contexto_dep)) -> LeituraIAEstado:
    with _trava_leitura:
        return _leituras.get((ctx.materia.uid, importacao_id)) or _estado("nenhuma")


@router.get("/{importacao_id}/estimativa-ia")
def estimativa_ia(importacao_id: int, ctx: Contexto = Depends(contexto_dep)) -> EstimativaIA:
    imp = importacoes.obter(ctx.con, importacao_id)
    estimativa = ia.estimar(ctx.con, ctx.materia.pasta, imp, ctx.settings)
    motivo = None
    try:
        ia.conferir_tamanho(ctx.con, ctx.materia.pasta, imp, ctx.settings)
    except DadoInvalido:
        motivo = "grande_demais"
    if motivo is None and not ler_chave(ctx.settings.estado_dir):
        motivo = "sem_chave"
    if motivo is None and ctx.settings.teto_rigido:
        total = Gasto(ctx.settings.estado_dir, ctx.settings.workspace).total_do_mes(datetime.date.today())
        if total + estimativa.custo_estimado_brl > ctx.settings.teto_mensal_brl:
            motivo = "teto_atingido"
    return {"paginas": estimativa.paginas, "custo_estimado_brl": estimativa.custo_estimado_brl, "pode": motivo is None,
            "motivo": motivo}
