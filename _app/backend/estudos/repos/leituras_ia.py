"""Leituras com IA dos documentos de planejamento: o que o modelo devolveu (validado), quanto custou e quando.

Escrita direta, fora do histórico, como os rascunhos de importação.
"""

import datetime
import json
import sqlite3

from estudos.erros import NaoEncontrado
from estudos.modelos import LeituraIA


def registrar(con: sqlite3.Connection, fonte_id: int, modelo: str, tokens_entrada: int, tokens_saida: int,
              custo_brl: float, resultado: dict, avisos: list[str]) -> int:
    return con.execute(
        "INSERT INTO leitura_ia (fonte_id, modelo, tokens_entrada, tokens_saida, custo_brl, resultado_json, avisos_json, lida_em) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (fonte_id, modelo, tokens_entrada, tokens_saida, custo_brl, json.dumps(resultado, ensure_ascii=False),
         json.dumps(avisos, ensure_ascii=False), datetime.datetime.now().isoformat(timespec="seconds")),
    ).lastrowid


def obter(con: sqlite3.Connection, leitura_id: int) -> LeituraIA:
    linha = con.execute("SELECT * FROM leitura_ia WHERE id = ?", (leitura_id,)).fetchone()
    if linha is None:
        raise NaoEncontrado(f"Leitura {leitura_id} não encontrada")
    dados = dict(linha)
    return LeituraIA(resultado=json.loads(dados.pop("resultado_json")), avisos=json.loads(dados.pop("avisos_json")), **dados)
