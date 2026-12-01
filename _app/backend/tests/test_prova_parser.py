from pathlib import Path

import pymupdf
import pytest

from estudos.config import carregar_settings
from estudos.historico import operacao
from estudos.importacao import pipeline
from estudos.importacao.classificador import classificar
from estudos.importacao.parsers.prova import extrair_prova
from estudos.importacao.pdf import abrir_pdf
from estudos.repos import marcacoes, provas, topicos, unidades

WORKSPACE = Path(__file__).resolve().parents[3]
PASTA_GA = WORKSPACE / "_dev-provas" / "geometria-analitica"


def _criar_pdf_prova(caminho: Path, *, texto_topo: list[str], questoes: list[tuple[float, float, str]]) -> Path:
    doc = pymupdf.open()
    p = doc.new_page()
    y = 50
    for linha in texto_topo:
        p.insert_text((56, y), linha, fontsize=11)
        y += 16
    for x, qy, texto in questoes:
        p.insert_text((x, qy), texto, fontsize=11)
    doc.save(caminho)
    doc.close()
    return caminho


def test_classificar_e_extrair_prova_ufpe_sintetica(tmp_path):
    pdf = _criar_pdf_prova(
        tmp_path / "EE1 26.1.pdf",
        texto_topo=[
            "UFPE - Geometria Analitica",
            "1o Exercicio de verificacao de Aprendizagem - 6 de abril de 2026",
            "Aluno(a): _______________________ Turma: ______",
        ],
        questoes=[
            (56, 130, "1) Determine os vetores ortogonais ao plano."),
            (56, 190, "2. (2,5 pts) Mostre que os vetores sao L.I."),
            (56, 250, "3) Calcule a area do triangulo formado."),
        ],
    )
    doc = abrir_pdf(pdf)
    c = classificar(doc, pdf.name)
    assert c.tipo == "prova"
    assert c.confianca >= 0.75

    extraida = extrair_prova(doc, pdf.name, pdf_path=pdf)
    assert extraida.semestre == "2026.1"
    assert extraida.codigo == "EE1 26.1"
    assert [q.rotulo for q in extraida.questoes] == ["1", "2", "3"]
    assert "vetores ortogonais" in extraida.questoes[0].enunciado_md


def test_lista_de_exercicios_nao_vira_prova(tmp_path):
    pdf = _criar_pdf_prova(
        tmp_path / "Lista 1.pdf",
        texto_topo=["Lista de Exercicios 1 - Geometria Analitica", "Conteudos: Vetores, Produto escalar."],
        questoes=[
            (56, 130, "1. Calcule o modulo do vetor u = (1, 2, 3)."),
            (56, 170, "2. Determine o angulo entre u e v."),
            (56, 210, "3. Ache a projecao ortogonal."),
        ],
    )
    doc = abrir_pdf(pdf)
    assert classificar(doc, pdf.name).tipo == "lista"


def test_wrapfigure_q1_com_desenho_a_esquerda(tmp_path):
    pdf = tmp_path / "EE2 21.1 (A).pdf"
    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_text((56, 50), "2o Exercicio Escolar - Geometria Analitica", fontsize=11)
    p.insert_text((56, 70), "Aluno(a): Maria Turma: E2", fontsize=11)
    # Desenho do prisma à esquerda e enunciado da Q1 deslocado para a direita
    p.draw_rect(pymupdf.Rect(50, 110, 175, 220))
    p.insert_text((195, 125), "1)(2,5) Na figura ao lado, considere o cubo.", fontsize=11)
    p.insert_text((56, 260), "2) Calcule o volume do tetraedro.", fontsize=11)
    p.insert_text((56, 310), "3) Prove a identidade vetorial.", fontsize=11)
    doc.save(pdf)
    doc.close()

    extraida = extrair_prova(abrir_pdf(pdf), pdf.name, pdf_path=pdf)
    assert extraida.semestre == "2021.1"
    assert [q.rotulo for q in extraida.questoes] == ["1", "2", "3"]


def test_pipeline_importar_prova_e_reimportar_preserva_marcacoes_e_tags(con, materia, tmp_path):
    settings = carregar_settings(tmp_path / "_app", tmp_path)
    with operacao(con, "programa", materia.pasta) as op:
        u1 = unidades.criar(op, 1, "Vetores")
        t1 = topicos.criar(op, u1, "Produto misto")

    pdf = _criar_pdf_prova(
        tmp_path / "EE1 26.1.pdf",
        texto_topo=["1o Exercicio Escolar - 6 de abril de 2026", "Aluno(a): Joao Turma: E1"],
        questoes=[
            (56, 130, "1. Calcule o volume do paralelepipedo."),
            (56, 180, "2. Ache o angulo."),
            (56, 230, "3. Determine a reta."),
        ],
    )
    imp = pipeline.receber_arquivo(con, materia.pasta, pdf, pdf.name, settings)
    assert imp.tipo == "prova"
    assert pipeline.contar_pendencias(imp.proposta) == 0

    resumo = pipeline.confirmar(con, materia.pasta, imp.id, settings)
    assert resumo["listas"] == 1 and resumo["questoes"] == 3

    estado = provas.listar(con)
    q1_id = estado["provas"][0]["questoes"][0]["id"]
    with operacao(con, "marcar e classificar", materia.pasta) as op:
        marcacoes.definir(op, q1_id, "ok")
        provas.definir_topicos_manual(op, q1_id, [t1], False)

    # Reimporta mesmo código com conteúdo atualizado: preserva questao.id, marcação e tag manual
    pdf2 = _criar_pdf_prova(
        tmp_path / "EE1 26.1 alt.pdf",
        texto_topo=["1o Exercicio Escolar - 6 de abril de 2026", "Aluno(a): Joao Turma: E1"],
        questoes=[
            (56, 130, "1. Calcule o volume atualizado."),
            (56, 180, "2. Ache o angulo."),
            (56, 230, "3. Determine a reta."),
        ],
    )
    imp2 = pipeline.receber_arquivo(con, materia.pasta, pdf2, "EE1 26.1.pdf", settings)
    pipeline.confirmar(con, materia.pasta, imp2.id, settings)
    estado2 = provas.listar(con)
    assert len(estado2["provas"]) == 1
    q1_depois = estado2["provas"][0]["questoes"][0]
    assert q1_depois["id"] == q1_id
    assert [t["id"] for t in q1_depois["topicos"]] == [t1]
    assert con.execute("SELECT estado FROM marcacao WHERE questao_id = ?", (q1_id,)).fetchone()[0] == "ok"


def test_prova_escaneada_sem_questoes_pede_revisao(tmp_path):
    settings = carregar_settings(tmp_path / "_app", tmp_path)
    pdf = _criar_pdf_prova(
        tmp_path / "EE1 26.1.pdf",
        texto_topo=["Escaneada"],
        questoes=[],
    )
    doc = abrir_pdf(pdf)
    proposta = pipeline.propor(con=None, doc=doc, tipo="prova", nome=pdf.name, settings=settings, classificacao=None, fonte_id=1, pdf_path=pdf)
    assert proposta["questoes"] == []
    assert proposta["revisar"] is True


@pytest.mark.skipif(not PASTA_GA.is_dir(), reason="Dataset real de GA ausente")
def test_58_provas_ga_reais(tmp_path):
    settings = carregar_settings(tmp_path / "_app", tmp_path)
    pdfs = sorted(PASTA_GA.glob("*.pdf"))
    assert len(pdfs) == 58
    codigos = []
    for pdf in pdfs:
        doc = abrir_pdf(pdf)
        c = classificar(doc, pdf.name)
        assert c.tipo == "prova", f"{pdf.name} classificou como {c.tipo} ({c.sinais})"
        assert c.confianca >= 0.75, f"{pdf.name} confiança {c.confianca} < 0.75 ({c.sinais})"
        proposta = pipeline.propor(None, doc, "prova", pdf.name, settings, c, 1, pdf_path=pdf)
        assert proposta["semestre"] is not None, f"{pdf.name} sem semestre"
        assert "2021.1" <= proposta["semestre"] <= "2026.2", f"{pdf.name} semestre inesperado: {proposta['semestre']}"
        assert len(proposta["questoes"]) >= 3, f"{pdf.name} só achou {len(proposta['questoes'])} questões"
        assert pipeline.contar_pendencias(proposta) == 0, f"{pdf.name} tem pendências: {proposta}"
        codigos.append(proposta["codigo"])
    assert len(set(codigos)) == 58


@pytest.mark.parametrize("com_caminho", [True, False])
def test_rodape_boa_avaliacao_e_numero_da_pagina_nao_entram_na_ultima_questao(tmp_path, com_caminho):
    pdf = _criar_pdf_prova(
        tmp_path / "EE2 26.1.pdf",
        texto_topo=["Segundo Exercicio Escolar - Geometria Analitica", "Aluno(a): ____ Turma: ____"],
        questoes=[
            (56, 130, "1) Calcule a distancia entre as retas."),
            (56, 190, "2) Encontre a equacao do plano tangente."),
            (250, 700, "Boa Avaliacao!"),
            (300, 760, "1"),
        ],
    )
    extraida = extrair_prova(abrir_pdf(pdf), pdf.name, pdf_path=pdf if com_caminho else None)
    assert extraida.questoes[-1].enunciado_md == "Encontre a equacao do plano tangente."
