from pathlib import Path

import pymupdf
import pytest

from estudos.importacao.parsers.prova import extrair_prova
from estudos.importacao.pdf import abrir_pdf
from estudos.recorte import ZOOM, recortar

WORKSPACE = Path(__file__).resolve().parents[3]
PASTA_GA = WORKSPACE / "_dev-provas" / "geometria-analitica"


def test_recorte_prova_wrapfigure_e_figura(tmp_path):
    pdf = tmp_path / "EE2 21.1.pdf"
    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_text((56, 50), "2o Exercicio Escolar", fontsize=11)
    # Desenho vetorial à esquerda e enunciado 1) deslocado para a direita (x=200)
    p.draw_rect(pymupdf.Rect(50, 100, 170, 210))
    p.insert_text((200, 115), "1) Na figura ao lado, calcule a area do prisma.", fontsize=11)
    p.insert_text((56, 250), "2)(2,5) Mostre que u e v sao ortogonais.", fontsize=11)
    doc.save(pdf)
    doc.close()

    # Modo livro padrão exige negrito e 'N.': não recorta prova não-negrito
    assert recortar(pdf, 1, 1) is None

    # Modo prova recorta Q1 incluindo o desenho à esquerda e recorta Q2 (2)(2,5))
    png1 = recortar(pdf, 1, 1, modo_prova=True)
    assert png1 is not None and png1.startswith(b"\x89PNG")
    pix1 = pymupdf.Pixmap(png1)
    largura_pt = pix1.width / ZOOM
    assert largura_pt >= 380  # inclui de x=50 (desenho) até > x=430 (texto)

    png2 = recortar(pdf, 1, 2, modo_prova=True)
    assert png2 is not None and png2.startswith(b"\x89PNG")


@pytest.mark.skipif(not PASTA_GA.is_dir(), reason="Dataset real de GA ausente")
def test_recorte_outliers_reais_ga():
    for nome in ("EE1 26.1.pdf", "EE1 21.1 (A).pdf", "EE1 21.2.pdf", "Final 23.2.pdf"):
        pdf = PASTA_GA / nome
        extraida = extrair_prova(abrir_pdf(pdf), nome, pdf_path=pdf)
        for q in extraida.questoes:
            png = recortar(pdf, q.pagina_pdf, int(q.rotulo), q.enunciado_md, modo_prova=True)
            assert png is not None and png.startswith(b"\x89PNG"), f"{nome} Q{q.rotulo} p.{q.pagina_pdf} falhou no recorte"
