"""Leitura com IA de um documento de planejamento ("Ler com IA" na revisão da importação).

Um pedido ao Gemini em modo JSON com o arquivo original (PDF ou foto) ou o texto; a resposta é conferida
(`ia_rascunhos.validar`), convertida nos rascunhos das regras e gravada como rascunho do tipo escolhido (ou do mais
rico) mais irmãos para os outros tipos. Nada vai para a matéria antes do Confirmar. O custo é sempre registrado.
"""

import base64
import datetime
from dataclasses import dataclass
from pathlib import Path

from estudos.agente.custo import custo_brl
from estudos.agente.gasto import Gasto
from estudos.agente.modelo import ErroModelo, LeitorIA
from estudos.agente.segredos import ler_chave
from estudos.config import Settings
from estudos.erros import Conflito, DadoInvalido
from estudos.historico import operacao
from estudos.importacao import formatos, pipeline
from estudos.importacao.ia_rascunhos import ContextoLeitura, mais_rica, para_rascunhos, validar
from estudos.modelos import Importacao
from estudos.repos import _base, importacoes, leituras_ia, materia
from estudos.seguranca import caminho_seguro

NADA_ENCONTRADO = "A IA não encontrou planejamento desta disciplina neste arquivo."
POUCAS_DATAS = "Poucas datas encontradas; confira o documento original e, se faltou algo, tente ler de novo."
_PROMPT = Path(__file__).parent / "prompts" / "planejamento.md"
_TOKENS_POR_PAGINA = 800
_TOKENS_PROMPT = 1500
_TOKENS_SAIDA = 6000   # resposta + raciocínio: o gemini-4-neon sem teto de raciocínio gastou 4 500–6 500 (2026-12-01)


def _texto(nulo: bool = False) -> dict:
    return {"type": "STRING", "nullable": True} if nulo else {"type": "STRING"}


def _inteiro(nulo: bool = False) -> dict:
    return {"type": "INTEGER", "nullable": True} if nulo else {"type": "INTEGER"}


def _lista(item: dict) -> dict:
    return {"type": "ARRAY", "items": item}


def _objeto(propriedades: dict, obrigatorias: tuple[str, ...] = ()) -> dict:
    return {"type": "OBJECT", "properties": propriedades, "required": list(obrigatorias)}


def _parte(propriedades: dict) -> dict:
    """Uma parte do planejamento com todos os campos obrigatórios (listas vazias quando o documento não tem): com
    partes opcionais, o Gemini deixava de fora o calendário e o programa e mandava só a turma."""
    return _objeto(propriedades, tuple(propriedades))


_CERTEZA = {"type": "STRING", "enum": ["alta", "baixa"]}
_EVENTO = {"data": _texto(), "hora_inicio": _texto(True), "hora_fim": _texto(True), "certeza": _CERTEZA}

_ORDEM = ("tipos_encontrados", "programa", "calendario", "turma", "observacoes")
ESQUEMA = _objeto({
    "tipos_encontrados": _lista({"type": "STRING", "enum": ["programa", "calendario", "turma"]}),
    "programa": _parte({"unidades": _lista(_objeto({
        "numero": _inteiro(), "titulo": _texto(),
        "topicos": _lista(_objeto({"titulo": _texto(), "certeza": _CERTEZA, "subtopicos": _lista(_texto())}, ("titulo",))),
    }, ("numero", "topicos")))}),
    "calendario": _parte({
        "aulas": _lista(_objeto({**_EVENTO, "unidade": _inteiro(True), "descricao": _texto()}, ("data",))),
        "provas": _lista(_objeto({**_EVENTO, "unidade": _inteiro()}, ("data", "unidade"))),
        "outros_eventos": _lista(_objeto({
            **_EVENTO, "tipo": {"type": "STRING", "enum": ["segunda_chamada", "exame_final", "extra", "feriado"]},
            "unidade": _inteiro(True), "descricao": _texto()}, ("tipo", "data"))),
    }),
    "turma": _parte({
        "professor": _texto(True), "email": _texto(True),
        "horarios": _lista(_objeto({"dia": _inteiro(), "inicio": _texto(), "fim": _texto()}, ("dia", "inicio", "fim"))),
        "referencias": _lista(_objeto({"texto": _texto(), "papel": {"type": "STRING", "enum": ["principal", "complementar"]}},
                                      ("texto",))),
        "criterios": _lista(_texto()),
    }),
    "observacoes": _texto(),
}, _ORDEM)


@dataclass(frozen=True)
class Estimativa:
    paginas: int
    custo_estimado_brl: float


@dataclass(frozen=True)
class ResultadoLeitura:
    importacao: Importacao | None
    irmas: list[int]
    custo_brl: float
    avisos: list[str]
    motivo: str | None = None       # sem_chave, teto_atingido ou confirmar: nada foi enviado nem gasto
    total_mes: float | None = None
    teto: float | None = None


def _arquivo(con, raiz: Path, imp: Importacao) -> tuple[dict, Path]:
    fonte = _base.obter(con, "fonte", {"id": imp.fonte_id})
    return fonte, caminho_seguro(raiz, fonte["caminho"])


def estimar(con, raiz: Path, imp: Importacao, settings: Settings) -> Estimativa:
    """Custo provável de ler este arquivo (o real aparece depois): páginas × 800 tokens + o pedido, 6 000 de saída."""
    fonte, caminho = _arquivo(con, raiz, imp)
    paginas = max(1, int(fonte["paginas"] or 1))
    if caminho.suffix.lower() == ".txt":
        entrada = len(formatos.ler_texto(caminho)) // 4 + _TOKENS_PROMPT
    else:
        entrada = paginas * _TOKENS_POR_PAGINA + _TOKENS_PROMPT
    return Estimativa(paginas, custo_brl(settings, settings.importacao_ia_modelo, entrada, _TOKENS_SAIDA))


def conferir_tamanho(con, raiz: Path, imp: Importacao, settings: Settings) -> None:
    fonte, caminho = _arquivo(con, raiz, imp)
    if (fonte["paginas"] or 1) > settings.importacao_ia_max_paginas or \
            caminho.stat().st_size > settings.importacao_ia_max_mb * 1024 * 1024:
        raise DadoInvalido(f"Arquivo grande demais para a leitura com IA (máx. {settings.importacao_ia_max_paginas} "
                           f"páginas / {settings.importacao_ia_max_mb} MB).")


def _contexto(con, nome_arquivo: str) -> ContextoLeitura:
    m = materia.obter(con)
    unidades = [(l["numero"], l["titulo"]) for l in con.execute("SELECT numero, titulo FROM unidade ORDER BY numero")]
    return ContextoLeitura(m.nome, m.periodo, pipeline._ano_padrao(con, nome_arquivo), unidades)


def _sistema(ctx: ContextoLeitura) -> str:
    unidades = "; ".join(f"{n}: {t or 'sem título'}" for n, t in ctx.unidades) or "nenhuma ainda"
    return _PROMPT.read_text(encoding="utf-8").format(nome_materia=ctx.nome_materia, ano_padrao=ctx.ano_padrao,
                                                      unidades=unidades)


def _pedido(ctx: ContextoLeitura) -> str:
    return (
        f'Extraia todo o planejamento da disciplina "{ctx.nome_materia}" em todas as páginas e tabelas do documento '
        '(incluindo provas de todas as unidades, segunda chamada e exame final, se houver).'
    )


def _partes(caminho: Path, pedido: str) -> list[dict]:
    if caminho.suffix.lower() == ".txt":
        conteudo = {"text": formatos.ler_texto(caminho)}
    else:
        conteudo = {"inlineData": {"mimeType": formatos.mime(caminho),
                                   "data": base64.b64encode(caminho.read_bytes()).decode("ascii")}}
    return [conteudo, {"text": pedido}]


def parte_da_leitura(con, imp: Importacao, tipo: str) -> dict | None:
    """O rascunho de `tipo` que a leitura com IA desta importação trouxe (sem chamar o modelo de novo)."""
    return pipeline.parte_da_leitura(con, imp, tipo)


def _aviso_curto(rascunhos: dict[str, dict]) -> str | None:
    """Avisa quando o calendário veio suspeitamente vazio (ex.: só 1 prova em documento de várias tabelas)."""
    cal = rascunhos.get("calendario")
    if not cal:
        return None
    eventos = cal.get("eventos", [])
    aulas = sum(len(u.get("aulas", [])) for u in cal.get("unidades", [])) + sum(
        1 for e in eventos if e.get("tipo") == "aula"
    )
    provas_e_outros = sum(1 for u in cal.get("unidades", []) if u.get("prova") is not None) + sum(
        1 for e in eventos if e.get("tipo") != "aula"
    )
    if aulas == 0 and provas_e_outros <= 1:
        return POUCAS_DATAS
    return None


def conferir(con, raiz: Path, importacao_id: int, settings: Settings, confirmado: bool = False,
             hoje: datetime.date | None = None) -> ResultadoLeitura | None:
    """Os portões rápidos, antes de qualquer gasto: estado e tamanho levantam erro; sem chave ou acima do teto devolvem
    o resultado com `motivo`. None: pode ler."""
    imp = importacoes.obter(con, importacao_id)
    if imp.estado != "proposta":
        raise Conflito(f"A importação {importacao_id} já está '{imp.estado}'.")
    conferir_tamanho(con, raiz, imp, settings)
    if not ler_chave(settings.estado_dir):
        return ResultadoLeitura(None, [], 0.0, [], motivo="sem_chave")
    total = Gasto(settings.estado_dir, settings.workspace).total_do_mes(hoje or datetime.date.today())
    if (settings.teto_rigido or not confirmado) and \
            total + estimar(con, raiz, imp, settings).custo_estimado_brl > settings.teto_mensal_brl:
        motivo = "teto_atingido" if settings.teto_rigido else "confirmar"
        return ResultadoLeitura(None, [], 0.0, [], motivo=motivo, total_mes=total, teto=settings.teto_mensal_brl)
    return None


def ler_com_ia(con, raiz: Path, importacao_id: int, settings: Settings, cliente: LeitorIA, tipo: str | None = None,
               confirmado: bool = False, hoje: datetime.date | None = None) -> ResultadoLeitura:
    if (parada := conferir(con, raiz, importacao_id, settings, confirmado, hoje)) is not None:
        return parada
    imp = importacoes.obter(con, importacao_id)
    gasto = Gasto(settings.estado_dir, settings.workspace)
    fonte, caminho = _arquivo(con, raiz, imp)
    ctx = _contexto(con, caminho.name)
    uid = materia.obter(con).uid

    def registrar(uso) -> float:
        custo = custo_brl(settings, cliente.nome, uso.entrada, uso.saida)
        gasto.registrar(uid, cliente.nome, uso.entrada, uso.saida, custo)
        return custo

    try:
        saida, uso = cliente.ler_json(_sistema(ctx), _partes(caminho, _pedido(ctx)), ESQUEMA)
    except ErroModelo as e:
        if e.uso is not None:   # os tokens já contados também custam
            registrar(e.uso)
        raise
    custo = registrar(uso)
    validada, avisos = validar(saida, ctx)
    rascunhos = para_rascunhos(validada)

    if importacoes.obter(con, importacao_id).estado != "proposta":   # confirmada ou descartada noutra aba durante a leitura
        raise Conflito(f"A importação {importacao_id} mudou de estado durante a leitura.")
    if not rascunhos:
        avisos.append(NADA_ENCONTRADO)
    elif aviso_curto := _aviso_curto(rascunhos):
        avisos.append(aviso_curto)
    leitura = leituras_ia.registrar(con, imp.fonte_id, cliente.nome, uso.entrada, uso.saida, custo, validada, avisos)
    if not rascunhos:
        importacoes.vincular_leitura(con, importacao_id, leitura)
        return ResultadoLeitura(importacoes.obter(con, importacao_id), [], custo, avisos)

    if tipo is not None and tipo not in rascunhos:
        avisos.append(f"O arquivo não tem {tipo}; ficou o que foi encontrado.")
    atual = tipo if tipo in rascunhos else mais_rica(rascunhos)
    proposta = pipeline.derivar(con, atual, {"classificacao": pipeline.classificacao_manual(atual), **rascunhos[atual]},
                                settings, imp.fonte_id)
    if fonte["tipo"] != atual:
        with operacao(con, f"Marcar {caminho.name} como {atual}", raiz) as op:
            _base.atualizar(op, "fonte", {"id": imp.fonte_id}, {"tipo": atual})
    importacoes.atualizar_proposta(con, importacao_id, proposta, atual)
    importacoes.vincular_leitura(con, importacao_id, leitura)

    irmas = []
    for outro, rascunho in rascunhos.items():
        if outro == atual:
            continue
        derivado = pipeline.derivar(con, outro, {"classificacao": pipeline.classificacao_manual(outro), **rascunho},
                                    settings, imp.fonte_id)
        irmas.append(pipeline.criar_ou_atualizar_irma(con, imp.fonte_id, outro, derivado, leitura, ignorar=importacao_id))
    return ResultadoLeitura(importacoes.obter(con, importacao_id), irmas, custo, avisos)
