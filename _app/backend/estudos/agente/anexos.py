"""Anexos de imagem (fotos e prints de resoluções) enviados ao tutor."""

import base64
import datetime
import uuid
from pathlib import Path

from estudos.agente.modelo import Anexo
from estudos.erros import ArquivoGrande, DadoInvalido
from estudos.seguranca import CaminhoInvalido, caminho_seguro

PASTA_ANEXOS = "anexos_ia"
MAX_BYTES = 10 * 1024 * 1024
MAX_POR_MENSAGEM = 4


def detectar_imagem(dados: bytes) -> tuple[str, str] | None:
    if dados.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", ".jpg"
    if dados.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", ".png"
    if len(dados) >= 12 and dados[:4] == b"RIFF" and dados[8:12] == b"WEBP":
        return "image/webp", ".webp"
    return None


def salvar_anexo(raiz: Path, dados: bytes) -> dict:
    if not dados:
        raise DadoInvalido("Imagem vazia.")
    if len(dados) > MAX_BYTES:
        raise ArquivoGrande(f"A imagem passa do limite de {MAX_BYTES // (1024 * 1024)} MB.")
    detectado = detectar_imagem(dados)
    if detectado is None:
        raise DadoInvalido("Envie uma imagem JPG, PNG ou WebP.")
    mime, ext = detectado
    dia = datetime.date.today().strftime("%Y%m%d")
    rel = f"{PASTA_ANEXOS}/{dia}-{uuid.uuid4().hex[:12]}{ext}"
    destino = caminho_seguro(raiz, rel)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(dados)
    return {"caminho": rel, "mime": mime, "tamanho": len(dados)}


def validar_caminhos(raiz: Path, caminhos: list[str]) -> list[str]:
    if len(caminhos) > MAX_POR_MENSAGEM:
        raise DadoInvalido(f"Envie no máximo {MAX_POR_MENSAGEM} imagens por mensagem.")
    validos: list[str] = []
    for raw in caminhos:
        limpo = str(raw or "").replace("\\", "/").strip()
        if not limpo.startswith(f"{PASTA_ANEXOS}/"):
            raise DadoInvalido(f"Anexo inválido: {raw}")
        try:
            alvo = caminho_seguro(raiz, limpo)
        except CaminhoInvalido as e:
            raise DadoInvalido(str(e)) from None
        if not alvo.is_file():
            raise DadoInvalido(f"Anexo não encontrado: {limpo}")
        validos.append(limpo)
    return validos


def carregar_anexo(raiz: Path, caminho: str) -> Anexo | None:
    try:
        alvo = caminho_seguro(raiz, caminho)
    except CaminhoInvalido:
        return None
    if not alvo.is_file():
        return None
    dados = alvo.read_bytes()
    detectado = detectar_imagem(dados)
    if detectado is None:
        return None
    mime, _ = detectado
    return Anexo(mime=mime, dados_b64=base64.b64encode(dados).decode("ascii"))
