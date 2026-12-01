"""Formatos aceitos para importar: PDF (as regras leem), fotos e textos (só a leitura com IA lê).

O formato é conferido pela extensão **e** pelo conteúdo: um arquivo renomeado não entra.
"""

from pathlib import Path

from estudos.erros import DadoInvalido

_IMAGENS = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
_MIMES = {".pdf": "application/pdf", ".txt": "text/plain", **_IMAGENS}
_ACEITOS = "envie PDF, foto (JPG, PNG, WEBP) ou texto (.txt)"
_CONTROLE_PERMITIDO = {9, 10, 12, 13}   # tab, nova linha, quebra de página, retorno


def _assinatura_imagem(inicio: bytes, ext: str) -> bool:
    if ext in (".jpg", ".jpeg"):
        return inicio.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return inicio.startswith(b"\x89PNG\r\n\x1a\n")
    return inicio[:4] == b"RIFF" and inicio[8:12] == b"WEBP"


def detectar(inicio: bytes, nome: str) -> str:
    """"pdf", "imagem" ou "texto", pelos primeiros bytes (16 bastam) e pelo nome do arquivo."""
    ext = Path(nome).suffix.lower()
    if ext in (".heic", ".heif"):
        raise DadoInvalido("Fotos HEIC (iPhone) não são aceitas: envie em JPG ou PNG.")
    if inicio.startswith(b"%PDF") and ext in ("", ".pdf"):
        return "pdf"
    if ext not in _MIMES:
        raise DadoInvalido(f"Formato não aceito: {_ACEITOS}.")
    if ext == ".txt":
        return "texto"
    if ext in _IMAGENS and _assinatura_imagem(inicio, ext):
        return "imagem"
    raise DadoInvalido(f"O conteúdo do arquivo não confere com a extensão {ext}: {_ACEITOS}.")


def mime(caminho: Path) -> str:
    return _MIMES.get(caminho.suffix.lower(), "application/octet-stream")


def ler_texto(caminho: Path) -> str:
    """Texto em UTF-8 (com ou sem BOM) ou, salvo no Windows, em cp1252. Bytes de controle recusam o arquivo."""
    dados = caminho.read_bytes()
    if any(b < 32 and b not in _CONTROLE_PERMITIDO for b in dados):
        raise DadoInvalido("O texto tem caracteres que não são de texto.")
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("cp1252", errors="replace")
