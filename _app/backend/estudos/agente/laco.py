"""Laço de uma resposta do assistente: teto do mês → contexto da tela → modelo ↔ ferramentas (até `max_rodadas`) →
mensagem guardada com tokens e custo. Cada passo vira um evento para a tela (`Saida`).
"""

import datetime
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from estudos.agente import conversas
from estudos.agente.gasto import Gasto
from estudos.agente.anexos import carregar_anexo
from estudos.agente.contexto import contexto_em_texto, montar_contexto
from estudos.agente.custo import custo_brl
from estudos.agente.ferramentas import FERRAMENTAS, Ambiente, declaracoes, executar
from estudos.agente.modelo import Anexo, Chamada, ErroModelo, Modelo, Texto, Turno, Uso
from estudos.agente.papeis import Papel

_HISTORICO = 20
_MAX_TURNOS_COM_IMAGEM = 2
_PAREI = "\n\n_(Parei aqui para não gastar demais com buscas. Peça para continuar, se precisar.)_"
# Na última rodada o modelo fica sem ferramentas e recebe esta ordem: responde com o que já juntou, em vez de buscar de
# novo e o app cortar sem resposta nenhuma.
_RESPONDA_AGORA = ("\n\n## Última rodada\n\nVocê já buscou o bastante. Responda agora, com o que já está no contexto e nos "
                   "resultados das ferramentas, sem pedir mais nada.")


@dataclass(frozen=True)
class Saida:
    tipo: str                 # texto, ferramenta, gravado, confirmar, erro, fim
    dados: dict = field(default_factory=dict)


def _carregar_anexos(raiz: Path, caminhos: list[str] | None) -> list[Anexo]:
    carregados: list[Anexo] = []
    for c in caminhos or []:
        anexo = carregar_anexo(raiz, c)
        if anexo is not None:
            carregados.append(anexo)
    return carregados


def _turnos(con, conversa_id: int, raiz: Path) -> list[Turno]:
    anteriores = [m for m in conversas.mensagens(con, conversa_id) if m.autor in ("voce", "agente")][-_HISTORICO:]
    # Só reidrata imagens das últimas mensagens com anexo para não inflar tokens de turnos antigos.
    com_imagem = [i for i, m in enumerate(anteriores) if m.autor == "voce" and m.anexos][-_MAX_TURNOS_COM_IMAGEM:]
    manter = set(com_imagem)
    return [
        Turno(
            "usuario" if m.autor == "voce" else "modelo",
            m.texto,
            anexos=_carregar_anexos(raiz, m.anexos) if i in manter else [],
        )
        for i, m in enumerate(anteriores)
    ]


def responder(
    ambiente: Ambiente, modelo: Modelo, papel: Papel, texto: str, confirmado: bool, workspace: Path, hoje: datetime.date,
    anexos: list[str] | None = None,
) -> Iterator[Saida]:
    ajustes = ambiente.settings
    gasto = Gasto(ajustes.estado_dir, workspace)
    # Com teto_rigido, `confirmado` não libera nada. Duas respostas começando juntas passam as duas pela conferência:
    # o mês pode passar do teto por uma resposta (centavos). Aceito de propósito; o alerta de orçamento do projeto do
    # Google cobre o resto.
    if ajustes.teto_rigido or not confirmado:
        total = gasto.total_do_mes(hoje)
        if total + gasto.estimativa() > ajustes.teto_mensal_brl:
            if ajustes.teto_rigido:
                yield Saida("erro", {"motivo": "teto_atingido", "total_mes": total, "teto": ajustes.teto_mensal_brl,
                                     "detalhe": f"O limite de R$ {ajustes.teto_mensal_brl:.2f} deste mês foi atingido."})
            else:
                yield Saida("confirmar", {"total_mes": total, "teto": ajustes.teto_mensal_brl})
            return
    con = ambiente.con
    linha_uid = con.execute("SELECT uid FROM materia").fetchone()
    materia_uid = linha_uid[0] if linha_uid else None
    conversa = conversas.conversa_ativa(con, ambiente.alvo, papel.nome)
    caminhos = list(anexos or [])
    turnos = _turnos(con, conversa.id, ambiente.raiz) + [
        Turno("usuario", texto, anexos=_carregar_anexos(ambiente.raiz, caminhos))
    ]
    pergunta = conversas.adicionar(con, conversa.id, "voce", texto, anexos=caminhos)
    try:
        contexto = contexto_em_texto(montar_contexto(con, ambiente.raiz, ambiente.alvo, papel.nome))
    except ValueError as e:
        conversas.remover(con, pergunta)
        yield Saida("erro", {"motivo": "alvo", "detalhe": str(e)})
        return
    sistema = f"{papel.instrucoes}\n\n## Contexto da tela (do app, com os rótulos para citar)\n\n{contexto}"
    ferramentas = declaracoes(papel.ferramentas)
    resposta: list[str] = []
    entrada = saida = 0
    guardada = False

    def guardar() -> float:
        """Guarda a resposta (ou o pedaço que chegou) com o custo, uma vez só."""
        nonlocal guardada
        custo = custo_brl(ajustes, modelo.nome, entrada, saida)
        if not guardada and (resposta or entrada or saida):
            conversas.adicionar(con, conversa.id, "agente", "".join(resposta), entrada, saida, custo, modelo.nome)
            if entrada or saida or custo:
                gasto.registrar(materia_uid, modelo.nome, entrada, saida, custo)
        guardada = True
        return custo

    def sem_resposta() -> None:
        """Falhou antes de chegar qualquer coisa (chave errada, tempo esgotado): a pergunta sai, senão a próxima
        tentativa manda duas perguntas seguidas ao modelo."""
        if not (resposta or entrada or saida):
            conversas.remover(con, pergunta)

    try:
        for rodada in range(ajustes.max_rodadas + 1):
            texto_rodada: list[str] = []
            chamadas: list[Chamada] = []
            ultima = rodada == ajustes.max_rodadas
            for evento in modelo.responder(sistema + _RESPONDA_AGORA if ultima else sistema, turnos, [] if ultima else ferramentas):
                if isinstance(evento, Texto):
                    texto_rodada.append(evento.texto)
                    resposta.append(evento.texto)
                    yield Saida("texto", {"texto": evento.texto})
                elif isinstance(evento, Chamada):
                    chamadas.append(evento)
                elif isinstance(evento, Uso):
                    entrada, saida = entrada + evento.entrada, saida + evento.saida
            if not chamadas:
                break
            if ultima:  # sem ferramentas o modelo não deveria chamar nenhuma; se chamar, avisa em vez de cortar mudo
                resposta.append(_PAREI)
                yield Saida("texto", {"texto": _PAREI})
                break
            resultados = []
            for c in chamadas:
                ferramenta = FERRAMENTAS.get(c.nome)
                yield Saida("ferramenta", {"nome": c.nome, "aviso": ferramenta.aviso if ferramenta else c.nome})
                resultado = executar(ambiente, papel.ferramentas, c.nome, c.argumentos)
                if "gravado" in resultado:
                    gravado = resultado["gravado"]
                    conversas.adicionar(con, conversa.id, "ferramenta", f"Gravado: {gravado['titulo']}")
                    yield Saida("gravado", gravado)
                resultados.append((c.nome, resultado))
            turnos = turnos + [Turno("modelo", "".join(texto_rodada) or None, chamadas), Turno("ferramenta", resultados=resultados)]
    except ErroModelo as e:
        if e.uso is not None:  # tokens que o modelo já contou antes de cair também custam
            entrada, saida = entrada + e.uso.entrada, saida + e.uso.saida
        guardar()
        sem_resposta()
        yield Saida("erro", {"motivo": e.motivo, "detalhe": e.detalhe})
        return
    except Exception as e:  # erro inesperado: a tela recebe `erro` em vez de um corte mudo, e o custo fica
        guardar()
        sem_resposta()
        yield Saida("erro", {"motivo": "interno", "detalhe": f"{type(e).__name__}: {e}"[:300]})
        return
    finally:  # página recarregada no meio (o gerador é fechado): o que chegou fica guardado com o custo
        if not guardada:
            guardar()
    custo = guardar()
    yield Saida("fim", {"custo_brl": custo, "total_mes": gasto.total_do_mes(hoje),
                        "tokens_entrada": entrada, "tokens_saida": saida})
