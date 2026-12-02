"""Classifica um PDF pelo conteúdo das primeiras páginas e pela forma do documento. Cada sinal soma pontos."""

import re
from dataclasses import dataclass
from pathlib import PurePath

from estudos.importacao.idioma import normalizar
from estudos.importacao.parsers.calendario import dia_mes
from estudos.importacao.pdf import DocumentoPdf

TIPOS = ("programa", "calendario", "turma", "livro", "lista", "slides", "prova", "anotacao", "outro")
_PAGINAS_ANALISADAS = 2
_CONFIANCA_MINIMA = 0.2
_DATA = re.compile(r"\b\d{1,2}/\d{1,2}\b|\b\d{1,2}-(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)\b", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_CABECALHO_UNIDADE = re.compile(r"^(?:\w+ unidade|unidade [\divx]+)$")
_MARCADOR = re.compile(r"^[○◦•▪‣]")
_NUMERADA = re.compile(r"^\d{1,3}\s*[.)]")
_SECAO = re.compile(r"^secao \d+ \d+")
_TITULO_PROVA = re.compile(r"\b(prova|exame|avaliacao)\b")
_CABECALHO_PROVA_UFPE = re.compile(
    r"\b(?:exercicio(?: escolar| de verificacao)?|(?:segunda|2[ao]?)\s*chamada|(?:exame\s+)?final(?:\s+de\b|\s*$))"
)
_NOME_ARQUIVO_PROVA = re.compile(
    r"^(?:ee\d+|p\d+|2ch|final|\d+ava|\d+a?\s*exercicio|prova|exame|segunda\s+chamada)\b"
)
_SUMARIO_NUMERADO = re.compile(r"^\d+(\.\d+)*\s*[-–.]?\s+\S")
_QUESTAO_PROVA = re.compile(r"^\d+\s*[oa]?\s*(problema|questao)\b")
_PONTUACAO = re.compile(r"\(\s*\d+(?:[.,]\d+)?\s*pts?\s*\)")


@dataclass(frozen=True)
class Classificacao:
    tipo: str
    confianca: float
    sinais: dict[str, float]


def _pontuar(doc: DocumentoPdf, nome_arquivo: str = "") -> dict[str, float]:
    texto = doc.texto(1, _PAGINAS_ANALISADAS)
    linhas = [l.strip() for l in texto.split("\n") if l.strip()]
    norm = [normalizar(l) for l in linhas]
    unidas = " ".join(norm)
    total = doc.total_paginas
    pontos = dict.fromkeys(TIPOS, 0.0)

    if any(n in ("programa", "ementa", "conteudo programatico") for n in norm):
        pontos["programa"] += 3
    if sum(1 for n in norm if _CABECALHO_UNIDADE.match(n)) >= 2:
        pontos["programa"] += 2
    if sum(1 for l in linhas if _MARCADOR.match(l)) >= 3:
        pontos["programa"] += 1

    if any(n.startswith("calendario") and len(n) < 40 for n in norm):  # "Calendário das provas"
        pontos["calendario"] += 3
    # datas também nas tabelas, onde aparecem como "08.09 (3ª feira)"; cada linha conta uma vez
    linhas_tabela = [l for t in doc.tabelas(1, _PAGINAS_ANALISADAS) for l in t.linhas]
    datas_tabela = sum(1 for l in linhas_tabela if any(dia_mes(c.texto) for c in l))
    if len(_DATA.findall(texto)) >= 6 or datas_tabela >= 6:
        pontos["calendario"] += 2
    if any(("exame" in n or "prova" in n) and _DATA.search(l) for l, n in zip(linhas, norm)) or any(
            dia_mes(l[0].texto) and any(_TITULO_PROVA.search(normalizar(c.texto)) for c in l[1:]) for l in linhas_tabela):
        pontos["calendario"] += 1

    for titulo in ("objetivo", "metodologia", "avaliacao", "referencia", "horario"):
        if any(n.startswith(titulo) and len(n) < 40 for n in norm):
            pontos["turma"] += 1
    if _EMAIL.search(texto) and pontos["turma"]:
        pontos["turma"] += 1

    if "lista de exercicios" in unidas or re.search(r"exercicios d[ao] \w+ unidade", unidas):
        pontos["lista"] += 3
    if sum(1 for n in norm if _SECAO.match(n)) >= 3:
        pontos["lista"] += 2
    numeradas = sum(1 for l in linhas if _NUMERADA.match(l))
    if numeradas >= 3:
        pontos["lista"] += 1

    if total >= 100:
        pontos["livro"] += 4
    if sum(1 for e in doc.sumario if _SUMARIO_NUMERADO.match(e.titulo)) >= 10:
        pontos["livro"] += 3

    if doc.paginas and sum(1 for p in doc.paginas if p.largura > p.altura) / len(doc.paginas) >= 0.8:
        pontos["slides"] += 4

    # Prova: título UFPE/exame no topo, campo aluno+turma, nome do arquivo, poucas páginas e questões numeradas.
    questoes = numeradas + sum(1 for n in norm if _QUESTAO_PROVA.match(n)) + len(_PONTUACAO.findall(texto))
    topo = " ".join(norm[:12])
    tem_cabecalho_prova = any((_TITULO_PROVA.search(n) or _CABECALHO_PROVA_UFPE.search(n)) for n in norm[:10])
    tem_identificacao = "aluno" in topo and ("turma" in topo or "cpf" in topo or "matricula" in topo)
    stem_norm = normalizar(PurePath(nome_arquivo).stem.replace("_", " ").replace("-", " ")) if nome_arquivo else ""
    nome_prova = bool(stem_norm and _NOME_ARQUIVO_PROVA.match(stem_norm))
    if total < 10 and (questoes >= 3 or (nome_prova and (tem_cabecalho_prova or tem_identificacao))):
        if tem_cabecalho_prova:
            pontos["prova"] += 3
        if tem_identificacao:
            pontos["prova"] += 1
        if "gabarito" in unidas or "solucao" in unidas or _PONTUACAO.search(texto):
            pontos["prova"] += 1
        if nome_prova:
            pontos["prova"] += 2
    return pontos


def classificar(doc: DocumentoPdf, nome_arquivo: str = "") -> Classificacao:
    pontos = _pontuar(doc, nome_arquivo)
    ordenados = sorted(pontos.items(), key=lambda kv: kv[1], reverse=True)
    (melhor, p1), (_, p2) = ordenados[0], ordenados[1]
    if p1 == 0:
        return Classificacao("outro", _CONFIANCA_MINIMA, pontos)
    return Classificacao(melhor, max(_CONFIANCA_MINIMA, round((p1 - p2) / p1, 2)), pontos)
