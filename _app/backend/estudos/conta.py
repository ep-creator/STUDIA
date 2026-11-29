"""Conta pessoal do STUDIA: senha com scrypt, cookie assinado com HMAC e limite de tentativas.

Credenciais e segredo de sessão ficam em `_app/.conta.toml` (fora do Git), estruturado por usuário para permitir
contas por convite no futuro sem mudar o formato.
"""

import base64
import datetime
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import tomllib
from collections import deque
from pathlib import Path

from estudos.erros import Conflito, DadoInvalido

_ARQUIVO = ".conta.toml"
NOME_COOKIE = "studia_sessao"
TTL_SESSAO_S = 30 * 24 * 3600
_USUARIO_RE = re.compile(r"^[a-z0-9._-]{2,32}$")
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1


def _arquivo(app_dir: Path) -> Path:
    return app_dir / _ARQUIVO


def _ler(app_dir: Path) -> dict:
    caminho = _arquivo(app_dir)
    if not caminho.is_file():
        return {}
    return tomllib.loads(caminho.read_text(encoding="utf-8"))


def _escapar_toml(valor: str) -> str:
    return valor.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", "")


def _gravar(app_dir: Path, dados: dict) -> None:
    app_dir.mkdir(parents=True, exist_ok=True)
    linhas = [
        "# Conta do STUDIA (não vai para o Git)",
        f'segredo_sessao = "{_escapar_toml(dados["segredo_sessao"])}"',
        "",
    ]
    for usuario, info in dados.get("usuarios", {}).items():
        linhas += [
            f'[usuarios."{_escapar_toml(usuario)}"]',
            f'nome = "{_escapar_toml(info.get("nome", ""))}"',
            f'hash_senha = "{_escapar_toml(info["hash_senha"])}"',
            f'criado_em = "{_escapar_toml(info.get("criado_em", ""))}"',
            f'papel = "{_escapar_toml(info.get("papel", "dono"))}"',
            "",
        ]
    destino = _arquivo(app_dir)
    temp = destino.with_suffix(".toml.tmp")
    temp.write_text("\n".join(linhas), encoding="utf-8")
    temp.replace(destino)


def hashear_senha(senha: str) -> str:
    if not isinstance(senha, str) or len(senha) < 6:
        raise DadoInvalido("A senha precisa ter pelo menos 6 caracteres.")
    sal = secrets.token_bytes(16)
    dk = hashlib.scrypt(senha.encode("utf-8"), salt=sal, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P)
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${sal.hex()}${dk.hex()}"


def verificar_senha(senha: str, hash_salvo: str) -> bool:
    if not isinstance(senha, str) or not senha:
        return False
    try:
        alg, n_s, r_s, p_s, sal_hex, dk_hex = hash_salvo.split("$")
        if alg != "scrypt":
            return False
        dk = hashlib.scrypt(
            senha.encode("utf-8"), salt=bytes.fromhex(sal_hex), n=int(n_s), r=int(r_s), p=int(p_s),
        )
        return hmac.compare_digest(dk, bytes.fromhex(dk_hex))
    except (ValueError, TypeError):
        return False


def tem_conta(app_dir: Path) -> bool:
    return bool(_ler(app_dir).get("usuarios"))


def _normalizar_usuario(usuario: str) -> str:
    limpo = (usuario or "").strip().lower()
    if not _USUARIO_RE.match(limpo):
        raise DadoInvalido("Usuário deve ter de 2 a 32 caracteres (letras, números, ., _ ou -).")
    return limpo


def criar_conta(app_dir: Path, usuario: str, senha: str, nome: str = "") -> str:
    limpo = _normalizar_usuario(usuario)
    dados = _ler(app_dir)
    usuarios = dict(dados.get("usuarios", {}))
    if usuarios:
        raise Conflito("Já existe uma conta configurada neste computador.")
    segredo = dados.get("segredo_sessao") or secrets.token_hex(32)
    usuarios[limpo] = {
        "nome": (nome or limpo).strip() or limpo,
        "hash_senha": hashear_senha(senha),
        "criado_em": datetime.datetime.now().isoformat(timespec="seconds"),
        "papel": "dono",
    }
    _gravar(app_dir, {"segredo_sessao": segredo, "usuarios": usuarios})
    return limpo


def alterar_senha(app_dir: Path, usuario: str, senha_atual: str, nova_senha: str) -> None:
    dados = _ler(app_dir)
    usuarios = dict(dados.get("usuarios", {}))
    info = usuarios.get(usuario)
    if info is None or not verificar_senha(senha_atual, info.get("hash_senha", "")):
        raise DadoInvalido("Senha atual incorreta.")
    usuarios[usuario] = {**info, "hash_senha": hashear_senha(nova_senha)}
    _gravar(app_dir, {"segredo_sessao": dados["segredo_sessao"], "usuarios": usuarios})


def autenticar(app_dir: Path, usuario: str, senha: str) -> dict | None:
    limpo = (usuario or "").strip().lower()
    if not limpo:
        return None
    dados = _ler(app_dir)
    info = dados.get("usuarios", {}).get(limpo)
    if info is None or not verificar_senha(senha, info.get("hash_senha", "")):
        return None
    return {"usuario": limpo, "nome": info.get("nome") or limpo, "papel": info.get("papel", "dono")}


def _b64u_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_decode(texto: str) -> bytes:
    pad = "=" * (-len(texto) % 4)
    return base64.urlsafe_b64decode(texto + pad)


def _assinar(segredo: str, payload: str) -> str:
    mac = hmac.new(segredo.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
    return _b64u_encode(mac)


def emitir_token(app_dir: Path, usuario: str, agora: int | None = None) -> str:
    dados = _ler(app_dir)
    segredo = dados.get("segredo_sessao")
    if not segredo or usuario not in dados.get("usuarios", {}):
        raise DadoInvalido("Conta não encontrada.")
    ts = int(time.time()) if agora is None else agora
    carga = _b64u_encode(json.dumps({"u": usuario, "exp": ts + TTL_SESSAO_S}, separators=(",", ":")).encode("utf-8"))
    return f"{carga}.{_assinar(segredo, carga)}"


def validar_token(app_dir: Path, token: str, agora: int | None = None) -> dict | None:
    if not token or "." not in token:
        return None
    try:
        carga, assinatura = token.split(".", 1)
    except ValueError:
        return None
    dados = _ler(app_dir)
    segredo = dados.get("segredo_sessao")
    if not segredo:
        return None
    esperada = _assinar(segredo, carga)
    if not hmac.compare_digest(assinatura, esperada):
        return None
    try:
        objeto = json.loads(_b64u_decode(carga).decode("utf-8"))
        usuario = objeto.get("u")
        exp = int(objeto.get("exp", 0))
    except (ValueError, TypeError, KeyError):
        return None
    ts = int(time.time()) if agora is None else agora
    if ts >= exp or not isinstance(usuario, str):
        return None
    info = dados.get("usuarios", {}).get(usuario)
    if info is None:
        return None
    return {"usuario": usuario, "nome": info.get("nome") or usuario, "papel": info.get("papel", "dono")}


class LimitadorLogin:
    """Limita falhas seguidas de login por IP numa janela deslizante."""

    def __init__(self, max_tentativas: int = 10, janela_s: int = 300) -> None:
        self._max = max_tentativas
        self._janela = janela_s
        self._falhas: dict[str, deque[float]] = {}
        self._trava = threading.Lock()

    def _limpar(self, ip: str, agora: float) -> deque[float]:
        fila = self._falhas.setdefault(ip, deque())
        corte = agora - self._janela
        while fila and fila[0] <= corte:
            fila.popleft()
        return fila

    def bloqueado(self, ip: str, agora: float | None = None) -> bool:
        ts = time.monotonic() if agora is None else agora
        with self._trava:
            return len(self._limpar(ip, ts)) >= self._max

    def registrar_falha(self, ip: str, agora: float | None = None) -> None:
        ts = time.monotonic() if agora is None else agora
        with self._trava:
            self._limpar(ip, ts).append(ts)

    def limpar(self, ip: str) -> None:
        with self._trava:
            self._falhas.pop(ip, None)
