"""Avaliação manual (`python -m estudos.avaliacao provas-ia`) comparando modelos na classificação de provas."""

import dataclasses
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

from estudos.agente.modelo import LeitorIA
from estudos.agente.segredos import gravar_chave
from estudos.config import carregar_settings
from estudos.db.conexao import aplicar_migracoes, conectar
from estudos.historico import operacao
from estudos.importacao.parsers.prova import extrair_prova
from estudos.importacao.pdf import abrir_pdf
from estudos.modelos import QuestaoEntrada
from estudos.provas import classificar
from estudos.repos import listas, provas, topicos, unidades
from estudos.workspace import ARQUIVO_DB, criar_materia


@dataclass(frozen=True)
class TopicoGabarito:
    unidade: int
    titulo: str


@dataclass(frozen=True)
class CasoProva:
    arquivo: str
    rotulo: str
    enunciado_md: str
    aceitos: tuple[str, ...]
    fora_ementa: bool


@dataclass(frozen=True)
class ResultadoModelo:
    modelo: str
    na_ementa_ok: int
    na_ementa_total: int
    fora_ementa_ok: int
    fora_ementa_total: int
    falso_positivo_ementa: int
    custo_brl: float
    segundos: float
    estimado_brl: float = 0.0   # o que o app teria mostrado antes, no preço deste modelo

    @property
    def recall_topico(self) -> float:
        return self.na_ementa_ok / self.na_ementa_total if self.na_ementa_total else 1.0

    @property
    def fora_ementa_recall(self) -> float:
        return self.fora_ementa_ok / self.fora_ementa_total if self.fora_ementa_total else 1.0


def carregar_gabarito(arquivo: Path, workspace: Path) -> tuple[list[TopicoGabarito], list[CasoProva]]:
    dados = tomllib.loads(arquivo.read_text(encoding="utf-8"))
    pasta = workspace / dados["pasta"]
    extraidos: dict[str, dict[str, str]] = {}
    for c in dados["casos"]:
        nome = c["arquivo"]
        if nome not in extraidos:
            pdf = pasta / nome
            ex = extrair_prova(abrir_pdf(pdf), nome, pdf_path=pdf)
            extraidos[nome] = {q.rotulo: q.enunciado_md for q in ex.questoes}
    tops = [TopicoGabarito(t["unidade"], t["titulo"]) for t in dados["topicos"]]
    casos = [
        CasoProva(
            c["arquivo"], str(c["rotulo"]), extraidos[c["arquivo"]][str(c["rotulo"])],
            tuple(c.get("aceitos", ())), bool(c.get("fora_ementa", False)),
        )
        for c in dados["casos"]
    ]
    return tops, casos


def avaliar_modelo(casos: list[CasoProva], lista_topicos: list[TopicoGabarito], leitor: LeitorIA,
                   workdir: Path, app_dir: Path | None = None) -> ResultadoModelo:
    ws = workdir / f"ws_{leitor.nome.replace('.', '_')}"
    ws.mkdir(parents=True, exist_ok=True)
    estado = workdir / f"est_{leitor.nome.replace('.', '_')}"
    estado.mkdir(parents=True, exist_ok=True)
    gravar_chave(estado, "chave-eval")
    raiz_app = app_dir or Path(__file__).resolve().parents[3]
    settings = dataclasses.replace(carregar_settings(raiz_app, ws, estado), provas_ia_modelo=leitor.nome)

    ref = criar_materia(ws, "Geometria Analítica")
    con = conectar(ref.pasta / ARQUIVO_DB)
    aplicar_migracoes(con)
    try:
        mapa_q: list[tuple[int, CasoProva]] = []
        with operacao(con, "gabarito", ref.pasta) as op:
            u_ids: dict[int, int] = {}
            for t in lista_topicos:
                if t.unidade not in u_ids:
                    u_ids[t.unidade] = unidades.criar(op, t.unidade, f"{t.unidade}ª unidade")
                topicos.criar(op, u_ids[t.unidade], t.titulo)
            por_arquivo: dict[str, list[CasoProva]] = {}
            for c in casos:
                por_arquivo.setdefault(c.arquivo, []).append(c)
            for idx, (arq, grupo) in enumerate(por_arquivo.items(), start=1):
                lid = listas.criar(op, f"P{idx}", arq, None, liberacao="aberta", tipo="prova", semestre="2026.1")
                ids = listas.sincronizar_questoes(
                    op, lid,
                    [QuestaoEntrada(c.rotulo, enunciado_md=c.enunciado_md, pagina_pdf=1) for c in grupo],
                )
                for c in grupo:
                    mapa_q.append((ids[c.rotulo], c))

        estimado = classificar.estimar(con, settings).custo_estimado_brl
        t0 = time.monotonic()
        res = classificar.classificar_em_lotes(con, settings, leitor, materia_uid=ref.uid, confirmado=True)
        dt = round(time.monotonic() - t0, 2)

        na_ok = na_tot = fe_ok = fe_tot = fp = 0
        for qid, caso in mapa_q:
            q = provas.obter_questao(con, qid)
            titulos = [t["titulo"].lower() for t in q["topicos"]]
            if caso.fora_ementa:
                fe_tot += 1
                if q["fora_ementa"] and not titulos:
                    fe_ok += 1
                elif titulos:
                    fp += 1
            else:
                na_tot += 1
                if not q["fora_ementa"] and any(a.lower() in tit for a in caso.aceitos for tit in titulos):
                    na_ok += 1
        return ResultadoModelo(
            modelo=leitor.nome, na_ementa_ok=na_ok, na_ementa_total=na_tot,
            fora_ementa_ok=fe_ok, fora_ementa_total=fe_tot,
            falso_positivo_ementa=fp, custo_brl=res.custo_brl, segundos=dt, estimado_brl=estimado,
        )
    finally:
        con.close()


def tabela_provas(resultados: list[ResultadoModelo]) -> str:
    linhas = [
        "| Modelo | Acerto na ementa | Fora da ementa | Falso vínculo | Custo (R$) | Estimado (R$) | Tempo (s) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in resultados:
        pct_na = f"{round(r.recall_topico * 100)}%"
        pct_fe = f"{round(r.fora_ementa_recall * 100)}%"
        custo = f"{r.custo_brl:.2f}".replace(".", ",")
        linhas.append(
            f"| `{r.modelo}` | {r.na_ementa_ok}/{r.na_ementa_total} ({pct_na}) | "
            f"{r.fora_ementa_ok}/{r.fora_ementa_total} ({pct_fe}) | {r.falso_positivo_ementa} | R$ {custo} | R$ {f"{r.estimado_brl:.2f}".replace(".", ",")} | {r.segundos:.1f} |"
        )
    return "\n".join(linhas)
