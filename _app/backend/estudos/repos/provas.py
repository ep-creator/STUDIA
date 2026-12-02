"""Repositório do Banco de Provas: provas antigas, vínculos questão→tópico e resoluções associadas."""

import dataclasses
import datetime
import json
import sqlite3

from estudos.erros import DadoInvalido, NaoEncontrado
from estudos.historico import Operacao
from estudos.repos import _base
from estudos.repos.documentos import _COM_SECAO, _documento


def _topicos_da_questao(con: sqlite3.Connection, questao_id: int) -> list[dict]:
    return [
        {
            "id": l["id"], "titulo": l["titulo"], "unidade": l["unidade"],
            "origem": l["origem"], "confianca": l["confianca"],
        }
        for l in con.execute(
            "SELECT t.id, t.titulo, u.numero AS unidade, qt.origem, qt.confianca "
            "FROM questao_topico qt JOIN topico t ON t.id = qt.topico_id "
            "JOIN unidade u ON u.id = t.unidade_id "
            "WHERE qt.questao_id = ? ORDER BY u.numero, t.ordem, t.id",
            (questao_id,),
        )
    ]


def _serializar_questao(q: sqlite3.Row, topicos_por_q: dict[int, list[dict]]) -> dict:
    return {
        "id": q["id"],
        "rotulo": q["rotulo"],
        "ordem": q["ordem"],
        "enunciado_md": q["enunciado_md"],
        "pagina_pdf": q["pagina_pdf"],
        "topicos": topicos_por_q.get(q["id"], []),
        "fora_ementa": bool(q["fora_ementa"]),
        "classificada": q["topicos_classificados_em"] is not None,
    }


def _secao_do_topico(con: sqlite3.Connection, topico_id: int) -> dict | None:
    linha = con.execute(
        "SELECT s.id AS secao_id, s.codigo, s.titulo, s.livro_id AS fonte_id, f.caminho, s.pagina_pdf_ini "
        "FROM topico_secao ts JOIN secao_livro s ON s.id = ts.secao_id JOIN fonte f ON f.id = s.livro_id "
        "WHERE ts.topico_id = ? ORDER BY ts.confirmado DESC, ts.confianca DESC, s.pagina_pdf_ini LIMIT 1",
        (topico_id,),
    ).fetchone()
    return dict(linha) if linha else None


def listar(con: sqlite3.Connection) -> dict:
    """Todas as provas antigas da matéria (mais recentes primeiro), tópicos atuais e resoluções de prova."""
    topicos_por_q: dict[int, list[dict]] = {}
    for l in con.execute(
        "SELECT qt.questao_id, t.id, t.titulo, u.numero AS unidade, qt.origem, qt.confianca "
        "FROM questao_topico qt JOIN topico t ON t.id = qt.topico_id "
        "JOIN unidade u ON u.id = t.unidade_id "
        "JOIN questao q ON q.id = qt.questao_id JOIN lista li ON li.id = q.lista_id "
        "WHERE li.tipo = 'prova' ORDER BY u.numero, t.ordem, t.id"
    ):
        topicos_por_q.setdefault(l["questao_id"], []).append({
            "id": l["id"], "titulo": l["titulo"], "unidade": l["unidade"],
            "origem": l["origem"], "confianca": l["confianca"],
        })

    provas_lista = []
    por_prova: dict[int, dict] = {}
    for l in con.execute(
        "SELECT id, codigo, titulo, semestre, fonte_id FROM lista WHERE tipo = 'prova' "
        "ORDER BY coalesce(semestre, '') DESC, codigo, id"
    ):
        item = {"id": l["id"], "codigo": l["codigo"], "titulo": l["titulo"],
                "semestre": l["semestre"], "fonte_id": l["fonte_id"], "questoes": []}
        provas_lista.append(item)
        por_prova[l["id"]] = item

    pendentes = 0
    total = 0
    for q in con.execute(
        "SELECT q.* FROM questao q JOIN lista l ON l.id = q.lista_id "
        "WHERE l.tipo = 'prova' ORDER BY q.lista_id, q.ordem, q.id"
    ):
        total += 1
        if q["topicos_classificados_em"] is None:
            pendentes += 1
        por_prova[q["lista_id"]]["questoes"].append(_serializar_questao(q, topicos_por_q))

    topicos_curso = [
        {
            "id": l["id"], "titulo": l["titulo"], "unidade": l["unidade"],
            "secao": _secao_do_topico(con, l["id"]),
        }
        for l in con.execute(
            "SELECT t.id, t.titulo, u.numero AS unidade FROM topico t JOIN unidade u ON u.id = t.unidade_id "
            "ORDER BY u.numero, t.ordem, t.id"
        )
    ]

    resolucoes = {}
    for l in con.execute(
        f"SELECT doc.* FROM ({_COM_SECAO}) doc JOIN questao q ON q.id = doc.questao_id "
        "JOIN lista l ON l.id = q.lista_id WHERE doc.tipo = 'resolucao' AND l.tipo = 'prova' "
        "ORDER BY doc.atualizado_em DESC, doc.id DESC"
    ):
        doc = _documento(l)
        resolucoes.setdefault(str(doc.questao_id), dataclasses.asdict(doc))

    return {
        "provas": provas_lista,
        "topicos": topicos_curso,
        "resolucoes": resolucoes,
        "pendentes_classificacao": pendentes,
        "total_questoes": total,
    }


def obter_questao(con: sqlite3.Connection, questao_id: int) -> dict:
    q = con.execute(
        "SELECT q.* FROM questao q JOIN lista l ON l.id = q.lista_id WHERE q.id = ? AND l.tipo = 'prova'",
        (questao_id,),
    ).fetchone()
    if q is None:
        raise NaoEncontrado(f"Questão de prova {questao_id} não encontrada")
    return _serializar_questao(q, {questao_id: _topicos_da_questao(con, questao_id)})


def definir_topicos_manual(op: Operacao, questao_id: int, topico_ids: list[int], fora_ementa: bool) -> dict:
    q = op.con.execute(
        "SELECT q.id, q.topicos_classificados_em FROM questao q JOIN lista l ON l.id = q.lista_id "
        "WHERE q.id = ? AND l.tipo = 'prova'",
        (questao_id,),
    ).fetchone()
    if q is None:
        raise NaoEncontrado(f"Questão de prova {questao_id} não encontrada")
    unicos = list(dict.fromkeys(topico_ids))
    for tid in unicos:
        if _base.obter(op.con, "topico", {"id": tid}) is None:
            raise DadoInvalido(f"Tópico {tid} não encontrado nesta matéria")
    for linha in op.con.execute("SELECT topico_id FROM questao_topico WHERE questao_id = ?", (questao_id,)).fetchall():
        _base.remover(op, "questao_topico", {"questao_id": questao_id, "topico_id": linha["topico_id"]})
    for tid in unicos:
        _base.inserir(op, "questao_topico", {
            "questao_id": questao_id, "topico_id": tid, "confianca": 1.0, "origem": "manual",
        })
    campos: dict = {"fora_ementa": 1 if (fora_ementa and not unicos) else 0, "classificacao_origem": "manual"}
    if not unicos and not fora_ementa:   # limpar tudo devolve a questão à IA
        campos["topicos_classificados_em"] = None
        campos["classificacao_origem"] = None
    elif q["topicos_classificados_em"] is None:
        campos["topicos_classificados_em"] = datetime.datetime.now().isoformat(timespec="seconds")
    _base.atualizar(op, "questao", {"id": questao_id}, campos)
    return obter_questao(op.con, questao_id)


def questoes_para_classificar(con: sqlite3.Connection, reclassificar: bool = False) -> list[dict]:
    """Questões de prova elegíveis para a IA, sempre poupando as editadas à mão (`origem = 'manual'`)."""
    filtro = "" if reclassificar else " AND q.topicos_classificados_em IS NULL"
    return [
        {
            "questao_id": l["id"],
            "prova": l["codigo"],
            "rotulo": l["rotulo"],
            "enunciado_md": l["enunciado_md"] or "",
        }
        for l in con.execute(
            "SELECT q.id, q.rotulo, q.enunciado_md, l.codigo FROM questao q JOIN lista l ON l.id = q.lista_id "
            f"WHERE l.tipo = 'prova'{filtro} "
            "AND coalesce(q.classificacao_origem, '') <> 'manual' "
            "AND NOT EXISTS (SELECT 1 FROM questao_topico qt WHERE qt.questao_id = q.id AND qt.origem = 'manual') "
            "ORDER BY coalesce(l.semestre, '') DESC, l.codigo, q.ordem, q.id"
        )
    ]


def aplicar_classificacao_ia(
    con: sqlite3.Connection,
    questao_id: int,
    topico_ids: list[int],
    fora_ementa: bool,
    confianca: float,
    agora: str,
) -> None:
    """Grava os vínculos sugeridos pela IA fora do histórico de desfazer, preservando edições manuais."""
    if con.execute(
        "SELECT 1 FROM questao WHERE id = ? AND classificacao_origem = 'manual' UNION ALL "
        "SELECT 1 FROM questao_topico WHERE questao_id = ? AND origem = 'manual' LIMIT 1", (questao_id, questao_id)
    ).fetchone():
        return
    unicos = list(dict.fromkeys(topico_ids))
    con.execute("DELETE FROM questao_topico WHERE questao_id = ? AND origem = 'agente'", (questao_id,))
    if not unicos and not fora_ementa:
        con.execute("UPDATE questao SET fora_ementa = 0, topicos_classificados_em = NULL, classificacao_origem = NULL "
                    "WHERE id = ?", (questao_id,))
        return
    for tid in unicos:
        con.execute(
            "INSERT INTO questao_topico (questao_id, topico_id, confianca, origem) VALUES (?, ?, ?, 'agente')",
            (questao_id, tid, confianca),
        )
    con.execute(
        "UPDATE questao SET fora_ementa = ?, topicos_classificados_em = ?, classificacao_origem = 'agente' WHERE id = ?",
        (1 if (fora_ementa and not unicos) else 0, agora, questao_id),
    )


# ---------- simulados feitos

def _simulado(l: sqlite3.Row) -> dict:
    return {
        "id": l["id"], "titulo": l["titulo"], "feito_em": l["feito_em"], "duracao_s": l["duracao_s"],
        "questoes": l["questoes"], "acertos": l["acertos"], "erros": l["erros"], "duvidas": l["duvidas"],
        "nota": l["nota"], "questao_ids": json.loads(l["questao_ids"]),
    }


def listar_simulados(con: sqlite3.Connection, limite: int = 10) -> list[dict]:
    """Os simulados feitos, do mais recente para o mais antigo."""
    return [_simulado(l) for l in con.execute("SELECT * FROM simulado ORDER BY feito_em DESC, id DESC LIMIT ?", (limite,))]


def registrar_simulado(op: Operacao, titulo: str, duracao_s: int, questao_ids: list[int], acertos: int, erros: int,
                       duvidas: int, nota: float | None) -> dict:
    """Guarda um simulado terminado (vai para o histórico: Desfazer tira)."""
    titulo = titulo.strip()
    if not titulo:
        raise DadoInvalido("O simulado precisa de um título")
    ids = list(dict.fromkeys(questao_ids))
    if not ids:
        raise DadoInvalido("O simulado precisa de pelo menos uma questão")
    if duracao_s < 0 or min(acertos, erros, duvidas) < 0 or acertos + erros + duvidas > len(ids):
        raise DadoInvalido("Contagens do simulado inválidas")
    if nota is not None and not 0 <= nota <= 10:
        raise DadoInvalido("A nota do simulado vai de 0 a 10")
    marcas = ",".join("?" * len(ids))
    achadas = op.con.execute(
        f"SELECT count(*) FROM questao q JOIN lista l ON l.id = q.lista_id WHERE l.tipo = 'prova' AND q.id IN ({marcas})", ids,
    ).fetchone()[0]
    if achadas != len(ids):
        raise DadoInvalido("O simulado tem questões que não são de provas antigas desta matéria")
    sid = _base.inserir(op, "simulado", {
        "titulo": titulo, "feito_em": datetime.datetime.now().isoformat(timespec="seconds"), "duracao_s": duracao_s,
        "questoes": len(ids), "acertos": acertos, "erros": erros, "duvidas": duvidas,
        "nota": None if nota is None else round(nota, 1), "questao_ids": json.dumps(ids),
    })
    return _simulado(op.con.execute("SELECT * FROM simulado WHERE id = ?", (sid,)).fetchone())
