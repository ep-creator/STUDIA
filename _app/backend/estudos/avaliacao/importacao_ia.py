"""Avaliação da leitura com IA em documentos reais (spec §6.2).

Para cada documento: cria uma matéria de rascunho com o mesmo nome e período da original, envia o arquivo, lê com a IA
e compara os rascunhos com o que já foi **confirmado** na matéria original (provas, aulas, tópicos). A original só é
lida (SQLite em modo somente leitura); tudo o que a leitura grava fica na pasta de rascunho.
"""

import re
import shutil
import sqlite3
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient

from estudos.agente.modelo import LeitorIA
from estudos.agente.segredos import gravar_chave
from estudos.config import carregar_settings
from estudos.main import create_app
from estudos.workspace import ARQUIVO_DB

TIPOS_PROVA = ("prova", "segunda_chamada", "exame_final")
TODAS = ("provas", "aulas", "topicos")


@dataclass(frozen=True)
class Documento:
    materia: str                      # pasta da matéria original, relativa ao workspace (onde está o confirmado)
    arquivo: str                      # nome do arquivo em fontes/** da matéria original
    tipo: str | None                  # tipo pedido à IA (None: a IA decide)
    variante: str = "pdf"             # pdf | imagem (1ª página como PNG) | texto (texto extraído, como se colado)
    varias_materias: bool = False     # documento de várias disciplinas: prova a mais = linha de outra matéria
    mede: tuple[str, ...] = TODAS     # o que este documento deveria trazer
    nome_materia: str | None = None   # nome diferente para a matéria temporária (ex.: sigla "ga")

    @property
    def rotulo(self) -> str:
        base = self.arquivo if self.variante == "pdf" else f"{self.arquivo} ({self.variante})"
        return f"{base} [{self.nome_materia}]" if self.nome_materia else base


@dataclass
class Datas:
    provas: set[str] = field(default_factory=set)
    aulas: set[str] = field(default_factory=set)
    topicos: set[str] = field(default_factory=set)


@dataclass
class Resultado:
    documento: str
    provas_pct: float | None = None
    aulas_pct: float | None = None
    topicos_pct: float | None = None
    outras_materias: int = 0
    provas_inventadas: int = 0
    lidos: str = ""                   # quanto a IA trouxe, para conferir de olho quando não há o que comparar
    custo_brl: float = 0.0
    segundos: float = 0.0
    erro: str | None = None
    detalhe: str = ""


# Os documentos do §6.2: o que existe hoje no PC (matérias arquivadas e a lixeira)
DOCUMENTOS = [
    Documento("_arquivado-Calculo 2", "Calendario.pdf", "calendario", mede=("provas", "aulas")),
    Documento("_arquivado-Calculo 2", "Programa.pdf", "programa", mede=("topicos",)),
    Documento("_arquivado-Calculo 2", "info_S3.pdf", "turma", mede=()),
    Documento("_arquivado-Geometria Analítica", "Calendário de Provas da Área II 2026.2  APROVADA PELO COLEGIADO_atualizado (1).pdf",
              "calendario", varias_materias=True, mede=("provas",)),
    Documento("_arquivado-Geometria Analítica", "Cronograma de aulas.pdf", "calendario", mede=("aulas", "topicos")),
    Documento("_lixeira/Sistemas Digitais (2026-11-27 17-51-57)", "PlanejamentoAulas_SD_ProfAbel_2026_2.pdf", None, mede=()),
    Documento("_arquivado-Calculo 2", "Calendario.pdf", "calendario", variante="imagem", mede=("provas", "aulas")),
    Documento("_arquivado-Calculo 2", "Calendario.pdf", "calendario", variante="texto", mede=("provas", "aulas")),
    Documento("_arquivado-Geometria Analítica", "Calendário de Provas da Área II 2026.2  APROVADA PELO COLEGIADO_atualizado (1).pdf",
              "calendario", varias_materias=True, mede=("provas",), nome_materia="ga"),
]


def normalizar(titulo: str) -> str:
    """Sem acento, minúsculo, só letras e números; tira a numeração do começo ("2.1 Vetores" → "vetores")."""
    s = "".join(c for c in unicodedata.normalize("NFD", titulo.lower()) if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"^(\d+ )+", "", s)


def ler_confirmado(db: Path) -> Datas:
    con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    try:
        eventos = con.execute("SELECT tipo, data FROM evento").fetchall()
        topicos = con.execute("SELECT titulo FROM topico").fetchall()
    finally:
        con.close()
    return Datas({d for t, d in eventos if t in TIPOS_PROVA}, {d for t, d in eventos if t == "aula"},
                 {normalizar(t) for (t,) in topicos} - {""})


def _topicos(lista: list[dict]) -> set[str]:
    return {normalizar(t["titulo"]) for t in lista} | {n for t in lista for n in _topicos(t.get("filhos", []))}


def ler_rascunhos(rascunhos: list[tuple[str, dict]]) -> Datas:
    lido = Datas()
    for tipo, p in rascunhos:
        if tipo == "calendario":
            for u in p.get("unidades", []):
                lido.aulas |= {a["data"] for a in u.get("aulas", []) if a.get("tipo", "aula") == "aula"}
                if u.get("prova"):
                    lido.provas.add(u["prova"]["data"])
            for e in p.get("eventos", []):
                if e["tipo"] in TIPOS_PROVA:
                    lido.provas.add(e["data"])
                elif e["tipo"] == "aula":
                    lido.aulas.add(e["data"])
        elif tipo == "programa":
            for u in p.get("unidades", []):
                lido.topicos |= _topicos(u.get("topicos", []))
    lido.topicos.discard("")
    return lido


def _pct(certos: set, total: set) -> float | None:
    return round(100 * len(certos & total) / len(total), 1) if total else None


def comparar(doc: Documento, confirmado: Datas, lido: Datas, r: Resultado) -> Resultado:
    if "provas" in doc.mede:
        r.provas_pct = _pct(lido.provas, confirmado.provas)
        sobra = len(lido.provas - confirmado.provas)
        if doc.varias_materias:
            r.outras_materias = sobra
        else:
            r.provas_inventadas = sobra
    if "aulas" in doc.mede:
        r.aulas_pct = _pct(lido.aulas, confirmado.aulas)
    if "topicos" in doc.mede:
        r.topicos_pct = _pct(lido.topicos, confirmado.topicos)
    r.lidos = f"{len(lido.provas)} provas, {len(lido.aulas)} aulas, {len(lido.topicos)} tópicos"
    return r


def _preparar(original: Path, variante: str, destino: Path) -> Path:
    """O arquivo a enviar: o PDF, a 1ª página como PNG (o "print") ou o texto extraído (o "colado")."""
    destino.mkdir(parents=True, exist_ok=True)
    if variante == "pdf":
        return Path(shutil.copy(original, destino / original.name))
    with pymupdf.open(original) as pdf:
        if variante == "imagem":
            caminho = destino / f"{original.stem}.png"
            pdf[0].get_pixmap(dpi=150).save(caminho)
        else:
            caminho = destino / f"{original.stem}.txt"
            caminho.write_text("\n".join(p.get_text() for p in pdf), encoding="utf-8")
    return caminho


def _materia(db: Path) -> tuple[str, str | None]:
    con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True)
    try:
        nome, periodo = con.execute("SELECT nome, periodo FROM materia").fetchone()
    finally:
        con.close()
    return nome, periodo


def avaliar_um(doc: Documento, workspace: Path, leitor: LeitorIA, pasta: Path, app_dir: Path | None,
               chave: str) -> Resultado:
    r = Resultado(doc.rotulo)
    original = workspace / doc.materia
    achados = sorted((original / "fontes").rglob(doc.arquivo)) if (original / "fontes").is_dir() else []
    if not (original / ARQUIVO_DB).is_file() or not achados:
        r.erro = f"não encontrado: {doc.materia}/fontes/**/{doc.arquivo}"
        return r
    arquivo = _preparar(achados[0], doc.variante, pasta / "envio")
    app_dir = app_dir or pasta / "_app"
    app_dir.mkdir(parents=True, exist_ok=True)
    settings = carregar_settings(app_dir, pasta / "ws", estado_dir=pasta / "estado", ambiente={})
    settings.workspace.mkdir(parents=True, exist_ok=True)
    gravar_chave(settings.estado_dir, chave)
    app = create_app(settings)
    app.state.leitor_ia = leitor
    with TestClient(app, base_url="http://127.0.0.1:8790") as cliente:
        nome, periodo = _materia(original / ARQUIVO_DB)
        uid = cliente.post("/api/materias", json={"nome": doc.nome_materia or nome, "periodo": periodo}).json()["uid"]
        base = f"/api/materias/{uid}/importacoes"
        envio = cliente.post(base, files={"arquivo": (arquivo.name, arquivo.read_bytes())})
        if envio.status_code != 201:
            r.erro = f"envio recusado: {envio.json().get('erro')}"
            return r
        inicio = time.monotonic()
        url = f"{base}/{envio.json()['id']}/ler-com-ia"
        resp = cliente.post(url, json={"tipo": doc.tipo})
        estado = resp.json()
        while resp.status_code == 202 and estado.get("estado") == "lendo":   # a leitura roda em segundo plano
            time.sleep(0.5)
            estado = cliente.get(url).json()
        r.segundos = round(time.monotonic() - inicio, 1)
        corpo = estado.get("resultado") or {}
        if estado.get("estado") != "pronto" or corpo.get("motivo"):
            r.erro = f"{estado.get('motivo') or resp.status_code}: {estado.get('erro') or corpo.get('motivo')}"
            return r
        r.custo_brl = corpo["custo_brl"]
        rascunhos = [corpo["importacao"]] + [cliente.get(f"{base}/{i['id']}").json() for i in corpo["irmas"]]
    confirmado = ler_confirmado(original / ARQUIVO_DB)
    lido = ler_rascunhos([(i["tipo"], i["proposta"]) for i in rascunhos])
    comparar(doc, confirmado, lido, r)
    leitura_info = (corpo.get("importacao") or {}).get("leitura_ia") or {}
    partes_detalhe = []
    if leitura_info.get("observacoes"):
        partes_detalhe.append(f"obs: {leitura_info['observacoes']}")
    if leitura_info.get("avisos"):
        partes_detalhe.append(f"avisos: {'; '.join(leitura_info['avisos'])}")
    if "provas" in doc.mede and lido.provas != confirmado.provas:
        if faltaram := sorted(confirmado.provas - lido.provas):
            partes_detalhe.append(f"faltaram: {', '.join(faltaram)}")
        if extras := sorted(lido.provas - confirmado.provas):
            partes_detalhe.append(f"extras: {', '.join(extras)}")
    r.detalhe = " | ".join(partes_detalhe)
    return r


def avaliar(documentos: list[Documento], workspace: Path, leitor: LeitorIA, rascunho: Path,
            app_dir: Path | None = None, chave: str = "falsa") -> list[Resultado]:
    """Um rascunho isolado por documento; um documento que falha vira uma linha com erro, sem parar os outros."""
    return [avaliar_um(doc, workspace, leitor, rascunho / str(n), app_dir, chave) for n, doc in enumerate(documentos)]


def _fmt_pct(v: float | None) -> str:
    return "—" if v is None else f"{v:g}%"


def tabela(resultados: list[Resultado]) -> str:
    linhas = ["| Documento | Provas | Aulas | Tópicos | Outras matérias | Provas inventadas | Lido | Custo | Segundos | Erro |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for r in resultados:
        linhas.append(f"| {r.documento} | {_fmt_pct(r.provas_pct)} | {_fmt_pct(r.aulas_pct)} | {_fmt_pct(r.topicos_pct)} | "
                      f"{r.outras_materias} | {r.provas_inventadas} | {r.lidos} | "
                      f"R$ {f'{r.custo_brl:.3f}'.replace('.', ',')} | {r.segundos:g} | {r.erro or ''} |")
    return "\n".join(linhas)
