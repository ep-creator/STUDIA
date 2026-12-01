"""O que a IA devolveu → conferido aqui (nada inventado ou absurdo passa) → os rascunhos que a revisão já mostra.

`validar` mantém o formato do esquema e marca `revisar` no que pede conferência; `para_rascunhos` converte para os
mesmos dicionários que `_propor_programa`, `_propor_calendario` e `_propor_turma` produzem, então `derivar`,
`editar` e `confirmar` não mudam.
"""

import datetime
import re
from dataclasses import dataclass

D = datetime.date
_TIPOS_OUTROS = ("segunda_chamada", "exame_final", "extra", "feriado")
_HORA = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
_MAX_TITULO = 200
_MAX_DESCRICAO = 300
_DIAS_ABSURDO = 730   # mais de 2 anos do ano do semestre: erro de leitura, não calendário longo


@dataclass(frozen=True)
class ContextoLeitura:
    nome_materia: str
    periodo: str | None
    ano_padrao: int
    unidades: list[tuple[int, str]]


def _somar_meses(d: D, meses: int) -> D:
    total = d.year * 12 + d.month - 1 + meses
    return D(total // 12, total % 12 + 1, 1)


def janela_semestre(periodo: str | None, ano_padrao: int) -> tuple[D, D]:
    """Do meio do semestre: 6 meses para trás e 12 para frente (calendários que atrasam, greves)."""
    if periodo and periodo[:4].isdigit() and periodo.rstrip().endswith((".1", ".2")):
        ancora = D(int(periodo[:4]), 4 if periodo.rstrip().endswith(".1") else 10, 1)
    else:
        ancora = D(ano_padrao, 7, 1)
    return _somar_meses(ancora, -6), _somar_meses(ancora, 12)


class _Conferencia:
    def __init__(self, ctx: ContextoLeitura) -> None:
        self.ctx = ctx
        self.janela = janela_semestre(ctx.periodo, ctx.ano_padrao)
        self.centro = D(ctx.ano_padrao, 7, 1)
        self.avisos: list[str] = []

    def data(self, bruta, o_que: str) -> tuple[str | None, bool]:
        """(data ISO ou None se descartada, fora da janela → conferir)."""
        try:
            d = D.fromisoformat(str(bruta))
        except ValueError:
            self.avisos.append(f"{o_que}: data inválida ({bruta}); ignorada.")
            return None, False
        if abs((d - self.centro).days) > _DIAS_ABSURDO:
            self.avisos.append(f"{o_que}: data {d.isoformat()} longe demais do semestre; ignorada.")
            return None, False
        fora = not (self.janela[0] <= d <= self.janela[1])
        if fora:
            self.avisos.append(f"{o_que}: data {d.isoformat()} fora do semestre; confira.")
        return d.isoformat(), fora

    def unidade(self, bruta, o_que: str, opcional: bool) -> tuple[int | None, bool]:
        """(número, válido). `None` só vale quando opcional."""
        if bruta is None and opcional:
            return None, True
        if isinstance(bruta, int) and not isinstance(bruta, bool) and 1 <= bruta <= 12:
            return bruta, True
        self.avisos.append(f"{o_que}: unidade inválida ({bruta}); ignorado.")
        return None, False


def _texto(valor, limite: int) -> str:
    return str(valor or "").strip()[:limite]


def _hora(valor) -> str | None:
    return valor if isinstance(valor, str) and _HORA.match(valor) else None


def _incerto(item: dict) -> bool:
    return item.get("certeza") == "baixa"


def _validar_programa(parte: dict, c: _Conferencia) -> dict:
    unidades = []
    for u in parte.get("unidades") or []:
        numero, ok = c.unidade(u.get("numero"), "Programa", opcional=False)
        if not ok:
            continue
        topicos = []
        for t in u.get("topicos") or []:
            titulo = _texto(t.get("titulo"), _MAX_TITULO)
            if not titulo:
                c.avisos.append(f"Programa, unidade {numero}: tópico sem título; ignorado.")
                continue
            subtopicos = [s for s in (_texto(x, _MAX_TITULO) for x in t.get("subtopicos") or []) if s]
            topicos.append({"titulo": titulo, "subtopicos": subtopicos, "revisar": _incerto(t)})
        unidades.append({"numero": numero, "titulo": _texto(u.get("titulo"), _MAX_TITULO), "topicos": topicos})
    return {"unidades": unidades}


def _evento(item: dict, tipo: str, c: _Conferencia, o_que: str, unidade_opcional: bool = True) -> dict | None:
    data, fora = c.data(item.get("data"), o_que)
    if data is None:
        return None
    unidade, ok = c.unidade(item.get("unidade"), o_que, opcional=unidade_opcional)
    if not ok:
        return None
    return {"tipo": tipo, "data": data, "unidade": unidade, "hora_inicio": _hora(item.get("hora_inicio")),
            "hora_fim": _hora(item.get("hora_fim")), "descricao": _texto(item.get("descricao"), _MAX_DESCRICAO),
            "revisar": fora or _incerto(item)}


def _sem_repetir(eventos: list[dict]) -> list[dict]:
    vistos, unicos = set(), []
    for e in eventos:
        chave = (e["tipo"], e["data"], e["unidade"])
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(e)
    return unicos


def _validar_calendario(parte: dict, c: _Conferencia) -> dict:
    aulas = [e for a in parte.get("aulas") or [] if (e := _evento(a, "aula", c, "Aula"))]
    provas = [e for p in parte.get("provas") or [] if (e := _evento(p, "prova", c, "Prova"))]
    outros = []
    for o in parte.get("outros_eventos") or []:
        if o.get("tipo") not in _TIPOS_OUTROS:
            c.avisos.append(f"Evento de tipo desconhecido ({o.get('tipo')}); ignorado.")
            continue
        if e := _evento(o, o["tipo"], c, "Evento"):
            outros.append(e)
    return {"aulas": _sem_repetir(aulas), "provas": _sem_repetir(provas), "outros_eventos": _sem_repetir(outros)}


def _validar_turma(parte: dict, c: _Conferencia) -> dict:
    horarios = []
    for h in parte.get("horarios") or []:
        dia, ini, fim = h.get("dia"), _hora(h.get("inicio")), _hora(h.get("fim"))
        if isinstance(dia, int) and not isinstance(dia, bool) and 0 <= dia <= 6 and ini and fim:
            horarios.append({"dia": dia, "inicio": ini, "fim": fim})
        else:
            c.avisos.append(f"Horário inválido ({h}); ignorado.")
    referencias = [{"texto": _texto(r.get("texto"), _MAX_DESCRICAO),
                    "papel": r.get("papel") if r.get("papel") in ("principal", "complementar") else "complementar"}
                   for r in parte.get("referencias") or [] if _texto(r.get("texto"), _MAX_DESCRICAO)]
    criterios = parte.get("criterios") or []
    if not isinstance(criterios, list):
        c.avisos.append("Critérios de correção em formato inesperado; ignorados.")
        criterios = []
    email = _texto(parte.get("email"), _MAX_TITULO)
    return {"professor": _texto(parte.get("professor"), _MAX_TITULO) or None, "email": email if "@" in email else None,
            "horarios": horarios, "referencias": referencias,
            "criterios": [t for t in (_texto(x, _MAX_DESCRICAO) for x in criterios if isinstance(x, str)) if t]}


def validar(saida: dict, ctx: ContextoLeitura) -> tuple[dict, list[str]]:
    c = _Conferencia(ctx)
    validada = {"observacoes": _texto(saida.get("observacoes"), 1000)}
    if isinstance(saida.get("programa"), dict):
        validada["programa"] = _validar_programa(saida["programa"], c)
    if isinstance(saida.get("calendario"), dict):
        validada["calendario"] = _validar_calendario(saida["calendario"], c)
    if isinstance(saida.get("turma"), dict):
        validada["turma"] = _validar_turma(saida["turma"], c)
    return validada, c.avisos


# ---- conversão para os rascunhos das regras -------------------------------------------------------------------------

def _rascunho_programa(parte: dict) -> dict | None:
    unidades = [{"numero": u["numero"], "titulo": u["titulo"],
                 "topicos": [{"titulo": t["titulo"], "filhos": [{"titulo": s, "filhos": []} for s in t["subtopicos"]],
                              "revisar": t["revisar"]} for t in u["topicos"]]}
                for u in sorted(parte.get("unidades", []), key=lambda u: u["numero"]) if u["topicos"]]
    return {"unidades": unidades, "revisar": False} if unidades else None


def _sem_unidade(e: dict) -> dict:
    return {k: v for k, v in e.items() if k != "unidade"}


def _rascunho_calendario(parte: dict) -> dict | None:
    unidades: dict[int, dict] = {}
    eventos: list[dict] = []

    def da_unidade(n: int) -> dict:
        return unidades.setdefault(n, {"numero": n, "aulas": [], "prova": None})

    for e in parte.get("aulas", []) + parte.get("outros_eventos", []):
        (da_unidade(e["unidade"])["aulas"] if e["unidade"] is not None else eventos).append(_sem_unidade(e))
    for p in parte.get("provas", []):
        if p["unidade"] is None:   # o esquema pede a unidade, mas o modelo pode mandar null: fica nos gerais, para conferir
            eventos.append({**_sem_unidade(p), "revisar": True})
            continue
        u = da_unidade(p["unidade"])
        if u["prova"] is None:
            u["prova"] = _sem_unidade(p)
        else:
            eventos.append(_sem_unidade(p))   # segunda prova da mesma unidade: fica nos gerais para conferir
    datas = sorted(e["data"] for u in unidades.values() for e in u["aulas"] + ([u["prova"]] if u["prova"] else [])) + \
        sorted(e["data"] for e in eventos)
    if not datas:
        return None
    for u in unidades.values():
        u["aulas"].sort(key=lambda e: e["data"])
    return {"ano": int(min(datas)[:4]), "unidades": [unidades[n] for n in sorted(unidades)],
            "eventos": sorted(eventos, key=lambda e: e["data"]), "revisar": False}


def _rascunho_turma(parte: dict) -> dict | None:
    if not (parte.get("professor") or parte.get("email") or parte.get("horarios") or parte.get("referencias")
            or parte.get("criterios")):
        return None
    return {"professor": parte["professor"], "email": parte["email"],
            "horarios": [[h["dia"], h["inicio"], h["fim"]] for h in parte["horarios"]],
            "referencias": [dict(r) for r in parte["referencias"]], "criterios": list(parte["criterios"]), "revisar": False}


def para_rascunhos(saida: dict) -> dict[str, dict]:
    conversores = {"programa": _rascunho_programa, "calendario": _rascunho_calendario, "turma": _rascunho_turma}
    rascunhos = {}
    for tipo, converter in conversores.items():
        if isinstance(saida.get(tipo), dict) and (rascunho := converter(saida[tipo])) is not None:
            rascunhos[tipo] = rascunho
    return rascunhos


def _contar_topicos(topicos: list[dict]) -> int:
    return sum(1 + _contar_topicos(t.get("filhos", [])) for t in topicos)


def mais_rica(rascunhos: dict[str, dict]) -> str:
    """O tipo com mais conteúdo (datas + tópicos); empate: calendário, programa, turma."""
    def peso(tipo: str) -> int:
        r = rascunhos[tipo]
        if tipo == "calendario":
            return sum(len(u["aulas"]) + (u.get("prova") is not None) for u in r["unidades"]) + len(r.get("eventos", []))
        if tipo == "programa":
            return sum(_contar_topicos(u["topicos"]) for u in r["unidades"])
        return len(r.get("horarios", [])) + len(r.get("referencias", [])) + len(r.get("criterios", []))
    return max((t for t in ("calendario", "programa", "turma") if t in rascunhos), key=peso)
