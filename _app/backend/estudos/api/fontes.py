"""Arquivos da matéria (livros, listas, PDFs), o sumário de cada livro e renderização de página em PNG."""

from dataclasses import asdict

import pymupdf
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from estudos.api.deps import Contexto, contexto_dep
from estudos.api.respostas import FonteResumo, SecaoLivro
from estudos.erros import DadoInvalido, NaoEncontrado
from estudos.repos import _base, fontes, livros
from estudos.seguranca import caminho_seguro

router = APIRouter(prefix="/api/materias/{materia_uid}/fontes", tags=["fontes"])


@router.get("")
def listar(tipo: str | None = None, ctx: Contexto = Depends(contexto_dep)) -> list[FonteResumo]:
    return [
        {"id": f.id, "tipo": f.tipo, "titulo": f.titulo, "caminho": f.caminho, "paginas": f.paginas}
        for f in fontes.listar(ctx.con, tipo)
    ]


@router.get("/{fonte_id}/secoes")
def secoes(fonte_id: int, ctx: Contexto = Depends(contexto_dep)) -> list[SecaoLivro]:
    if _base.obter(ctx.con, "livro", {"fonte_id": fonte_id}) is None:
        raise NaoEncontrado(f"A fonte {fonte_id} não é um livro cadastrado")
    return [asdict(s) for s in livros.listar_secoes(ctx.con, fonte_id)]


@router.get("/{fonte_id}/pagina/{pagina}", response_class=Response)
def pagina_em_png(
    fonte_id: int,
    pagina: int,
    zoom: float = Query(2.0, ge=1.0, le=3.0),
    ctx: Contexto = Depends(contexto_dep),
) -> Response:
    """Renderiza uma página do PDF como PNG (para navegadores móveis que não exibem PDF em <iframe>)."""
    linha = ctx.con.execute("SELECT caminho FROM fonte WHERE id = ?", (fonte_id,)).fetchone()
    if linha is None:
        raise NaoEncontrado(f"Arquivo {fonte_id} não encontrado")
    pdf = caminho_seguro(ctx.materia.pasta, linha["caminho"])
    if pdf.suffix.lower() != ".pdf":
        raise DadoInvalido("Esta fonte não é um PDF.")
    if not pdf.is_file():
        raise NaoEncontrado(f"Arquivo não encontrado: {linha['caminho']}")
    with pymupdf.open(pdf) as doc:
        if not 1 <= pagina <= doc.page_count:
            raise NaoEncontrado(f"Página {pagina} fora do PDF (1–{doc.page_count})")
        png = doc[pagina - 1].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})
