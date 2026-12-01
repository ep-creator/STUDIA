"""Lista importada: código e título saem legíveis do arquivo e podem ser corrigidos na revisão antes de confirmar."""

import pytest

from estudos.config import carregar_settings
from estudos.erros import DadoInvalido
from estudos.importacao import pipeline
from estudos.repos import listas, unidades
from pdfs_sinteticos import criar_pdf

# Geometria Analítica: começa pelo nome da disciplina e por partes em romanos, sem cabeçalho "Lista de Exercícios"
_TEXTO = ("Geometria Analítica:\nI. Mínimos quadrados\n1. Resolva o sistema.\n"
          "2. Os vetores v1, v2\npertencem a R4. Encontre uma sublista maximal de vetores L.I.\n3. Calcule a área.")
_NOME = "Geometria_Analitica_Terceira_Lista_de_Exercicios.pdf"


@pytest.fixture
def settings(tmp_path):
    return carregar_settings(tmp_path / "_app", tmp_path)


def _importar(con, materia, settings, tmp_path, nome=_NOME):
    caminho = criar_pdf(tmp_path / nome, [_TEXTO])
    imp = pipeline.receber_arquivo(con, materia.pasta, caminho, nome, settings)
    return pipeline.reprocessar(con, materia.pasta, imp.id, "lista", settings)


def test_lista_com_nome_de_arquivo_vira_l3(con, materia, settings, tmp_path):
    [item] = _importar(con, materia, settings, tmp_path).proposta["listas"]
    assert (item["codigo"], item["titulo"]) == ("L3", "Lista 3")


def test_codigo_e_titulo_corrigidos_na_revisao_chegam_ao_confirmar(con, materia, settings, tmp_path):
    imp = _importar(con, materia, settings, tmp_path)
    proposta = imp.proposta
    proposta["listas"][0]["unidade"]["numero"] = 3   # a unidade escolhida…
    pipeline.editar(con, imp.id, proposta)
    proposta = pipeline.para_leitura(con, pipeline.importacoes.obter(con, imp.id), settings).proposta
    proposta["listas"][0].update(codigo="GA3", titulo="Terceira lista: mínimos quadrados")
    pipeline.editar(con, imp.id, proposta)
    # …continua escolhida depois de renomear (as decisões acompanham a lista, não o código)
    salvo = pipeline.para_leitura(con, pipeline.importacoes.obter(con, imp.id), settings).proposta["listas"][0]
    assert salvo["unidade"]["numero"] == 3 and salvo["unidade"].get("manual") is True
    pipeline.confirmar(con, materia.pasta, imp.id, settings)
    u3 = next(u for u in unidades.listar(con) if u.numero == 3)
    [lista] = listas.listar(con, u3.id)
    assert (lista.codigo, lista.titulo) == ("GA3", "Terceira lista: mínimos quadrados")


@pytest.mark.parametrize("campo, valor, erro", [
    ("codigo", "  ", "código"),
    ("titulo", "", "título"),
])
def test_codigo_ou_titulo_vazio_nao_confirma(con, materia, settings, tmp_path, campo, valor, erro):
    imp = _importar(con, materia, settings, tmp_path)
    proposta = imp.proposta
    proposta["listas"][0]["unidade"]["numero"] = 3
    proposta["listas"][0][campo] = valor
    pipeline.editar(con, imp.id, proposta)
    with pytest.raises(DadoInvalido, match=erro):
        pipeline.confirmar(con, materia.pasta, imp.id, settings)
