"""Rotas de importação: upload → proposta revisável → edição/troca de tipo → confirmar ou descartar."""

import uuid
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from estudos.api.deps import Contexto, contexto_dep
from estudos.api.respostas import ImportacaoSaida, Ok, ResumoImportacao
from estudos.erros import ArquivoGrande, DadoInvalido
from estudos.importacao import formatos, pipeline
from estudos.modelos import Importacao
from estudos.repos import importacoes, leituras_ia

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
    return _saida(pipeline.editar(ctx.con, importacao_id, proposta), ctx.con)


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
