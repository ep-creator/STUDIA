"""Leitura local de provas da UFPE: metadados (código, título, semestre) e divisão em questões 1..N."""

import re
from dataclasses import dataclass, field
from pathlib import Path, PurePath

import pymupdf

from estudos.importacao.idioma import normalizar
from estudos.importacao.pdf import DocumentoPdf, limpar_texto

_SEMESTRE_ARQUIVO = re.compile(r"(?:20(\d{2})|(?<!\d)(2[0-9]))[._-]([12])\b")
_SEMESTRE_TEXTO = re.compile(r"\b(20\d{2})[._/]([12])\b")
_MESES = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
}
_DATA_EXTENSO = re.compile(
    r"\b\d{1,2}\s+de\s+(" + "|".join(_MESES) + r")\s+de\s+(20\d{2})\b", re.I
)
_Q_INICIO = re.compile(r"^\s*(?:quest[ãa]o\s+)?(\d{1,2})\s*[.)](?!\d)\s*(.*)$", re.I)
_NUMERO_SOLTO = re.compile(r"^\d+$")
_ITEM = re.compile(r"^[a-z]\)\s|^[a-z]\.\s|^\([a-z]\)\s", re.I)
_LIMITE_X_Q1 = 290.0   # wrapfigure ao lado da Q1 empurra o início dela até ~265 pt
_LIMITE_X_RESTO = 150.0
_DESPEDIDA = re.compile(r"^boa (?:avaliacao|prova|sorte)\b")


def _sem_rodape(pagina: int, textos: list[str]) -> list[str]:
    """Tira da página o "Boa Avaliação!" e o número da página no fim, que grudariam na última questão."""
    textos = [t for t in textos if not _DESPEDIDA.match(normalizar(t))]
    if textos and textos[-1] == str(pagina):
        textos.pop()
    return textos


@dataclass
class QuestaoProva:
    rotulo: str
    pagina_pdf: int
    enunciado_md: str = ""


@dataclass
class ProvaExtraida:
    codigo: str
    titulo: str
    semestre: str | None
    questoes: list[QuestaoProva] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def _extrair_semestre(nome_arquivo: str, texto_topo: str) -> str | None:
    stem = PurePath(nome_arquivo).stem if nome_arquivo else ""
    if m := _SEMESTRE_ARQUIVO.search(stem):
        ano = f"20{m.group(1) or m.group(2)}"
        return f"{ano}.{m.group(3)}"
    if m := _SEMESTRE_TEXTO.search(texto_topo):
        return f"{m.group(1)}.{m.group(2)}"
    norm = normalizar(texto_topo)
    if m := _DATA_EXTENSO.search(norm):
        mes = _MESES[m.group(1).lower()]
        return f"{m.group(2)}.{1 if mes <= 7 else 2}"
    return None


def _codigo_e_titulo(nome_arquivo: str) -> tuple[str, str]:
    stem = re.sub(r"\s+", " ", PurePath(nome_arquivo or "Prova").stem.replace("_", " ")).strip()
    codigo = stem or "Prova"
    return codigo, codigo


def _linhas_ordenadas(doc: DocumentoPdf, pdf_path: Path | None) -> list[tuple[int, float, str]]:
    """Devolve (pagina_1_based, x0, texto_limpo) ordenadas visualmente por (pagina, y0, x0)."""
    if pdf_path and pdf_path.is_file():
        linhas: list[tuple[int, float, str]] = []
        with pymupdf.open(pdf_path) as pdf:
            for idx, pagina in enumerate(pdf, start=1):
                altura = pagina.rect.height
                brutas = []
                for bloco in pagina.get_text("dict")["blocks"]:
                    for linha in bloco.get("lines", []):
                        x0, y0 = linha["bbox"][0], linha["bbox"][1]
                        if y0 >= altura - 38.0:  # ignora número de página / rodapé
                            continue
                        texto = limpar_texto("".join(s["text"] for s in linha["spans"])).strip()
                        if texto:
                            brutas.append((round(y0, 1), round(x0, 1), x0, texto))
                brutas.sort(key=lambda it: (it[0], it[1]))
                brutas = [b for b in brutas if not _DESPEDIDA.match(normalizar(b[3]))]
                if brutas and brutas[-1][3] == str(idx):   # número da página no fim
                    brutas.pop()
                for _, _, x0, texto in brutas:
                    linhas.append((idx, x0, texto))
        return linhas
    return [
        (p.indice, 0.0, l)
        for p in doc.paginas
        for l in _sem_rodape(p.indice, [t.strip() for t in limpar_texto(p.texto).split("\n") if t.strip()])
    ]


def extrair_prova(doc: DocumentoPdf, nome_arquivo: str = "", *, pdf_path: Path | None = None) -> ProvaExtraida:
    topo = doc.texto(1, 1)
    semestre = _extrair_semestre(nome_arquivo, topo)
    codigo, titulo = _codigo_e_titulo(nome_arquivo)
    linhas = _linhas_ordenadas(doc, pdf_path)

    questoes: list[QuestaoProva] = []
    esperado = 1
    suspeita: int | None = None
    anterior = (None, "")
    for i, (pagina, x0, linha) in enumerate(linhas):
        m = _Q_INICIO.match(linha)
        if m and int(m.group(1)) == esperado:
            limite_x = _LIMITE_X_Q1 if esperado == 1 else _LIMITE_X_RESTO
            if x0 <= limite_x:
                suspeita = i if anterior[0] == pagina and _NUMERO_SOLTO.match(anterior[1]) else None
                questoes.append(QuestaoProva(m.group(1), pagina, m.group(2).strip()))
                esperado += 1
                anterior = (pagina, linha)
                continue
        if m and int(m.group(1)) == esperado - 1 and suspeita is not None and len(questoes) >= 2 and i - suspeita <= 4:
            falsa = questoes.pop()
            ant = questoes[-1]
            ant.enunciado_md = f"{ant.enunciado_md} {falsa.rotulo}. {falsa.enunciado_md}".strip()
            questoes.append(QuestaoProva(m.group(1), pagina, m.group(2).strip()))
            suspeita = None
            anterior = (pagina, linha)
            continue
        anterior = (pagina, linha)
        if not questoes:
            continue
        q = questoes[-1]
        sep = "\n" if _ITEM.match(linha) else " "
        q.enunciado_md = f"{q.enunciado_md}{sep}{linha}".strip()

    avisos = []
    if not questoes:
        avisos.append("Nenhuma questão numerada (1., 2., …) foi reconhecida nesta prova.")
    if semestre is None:
        avisos.append("Não foi possível identificar o semestre (ex.: 2026.1) automaticamente.")
    return ProvaExtraida(codigo=codigo, titulo=titulo, semestre=semestre, questoes=questoes, avisos=avisos)
