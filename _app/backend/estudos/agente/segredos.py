"""Chave do Gemini: `STUDIA_GEMINI_API_KEY` (instância no servidor, vinda do stack.env) ou `.segredos.toml` na pasta de
estado (fora do Git: o repositório é público). Nenhuma rota a devolve."""

import os
import tomllib
from pathlib import Path

_ARQUIVO = ".segredos.toml"
VARIAVEL = "STUDIA_GEMINI_API_KEY"


def ler_chave(estado_dir: Path) -> str | None:
    """A variável de ambiente vence o arquivo: na instância patrocinada a chave não sai do stack.env."""
    do_ambiente = os.environ.get(VARIAVEL, "").strip()
    if do_ambiente:
        return do_ambiente
    arquivo = estado_dir / _ARQUIVO
    if not arquivo.is_file():
        return None
    chave = tomllib.loads(arquivo.read_text(encoding="utf-8")).get("gemini", "").strip()
    return chave or None


def gravar_chave(estado_dir: Path, chave: str) -> None:
    estado_dir.mkdir(parents=True, exist_ok=True)
    limpa = chave.strip().replace("\\", "").replace('"', "")
    destino = estado_dir / _ARQUIVO
    temp = destino.with_suffix(".toml.tmp")   # troca atômica: nunca fica meio arquivo se o processo cair
    temp.write_text(f'# Chave da API do Gemini (não vai para o Git)\ngemini = "{limpa}"\n', encoding="utf-8")
    temp.replace(destino)
