"""Proteções do servidor: caminhos confinados à matéria, origem e autenticação no acesso remoto."""

import fnmatch
import ipaddress
import json
from http.cookies import SimpleCookie
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import urlsplit

from estudos import conta
from estudos.config import Settings

HOSTS_LOCAIS = frozenset({"127.0.0.1", "localhost", "::1"})
METODOS_ESCRITA = frozenset({"POST", "PUT", "PATCH", "DELETE"})
TIPOS_CORPO_PERMITIDOS = ("application/json", "multipart/form-data")
_CABECALHOS_PROXY = (b"x-forwarded-for", b"cf-connecting-ip", b"x-forwarded-host")
_REDE_CGNAT = ipaddress.ip_network("100.64.0.0/10")
# Abertas sem sessão: o login em si e a saúde (Docker healthcheck e monitor externo; não devolve dado nenhum)
_ROTAS_AUTH = ("/api/auth/estado", "/api/auth/entrar", "/api/auth/sair", "/api/auth/registrar", "/api/saude")


class CaminhoInvalido(ValueError):
    pass


def caminho_seguro(base: Path, relativo: str) -> Path:
    """Resolve `relativo` dentro de `base`; qualquer caminho absoluto ou que escape de `base` é rejeitado."""
    janela = PureWindowsPath(relativo)
    if janela.is_absolute() or janela.drive or janela.root or PurePosixPath(relativo).is_absolute():
        raise CaminhoInvalido(f"Caminho absoluto não é permitido: {relativo}")
    raiz = base.resolve()
    alvo = (raiz / relativo.replace("\\", "/")).resolve()
    if not alvo.is_relative_to(raiz):
        raise CaminhoInvalido(f"Caminho fora da matéria: {relativo}")
    return alvo


def cabecalho(scope, nome: bytes) -> str:
    for chave, valor in scope.get("headers", []):
        if chave == nome:
            return valor.decode("latin-1")
    return ""


def _host_sem_porta(bruto: str) -> str:
    texto = (bruto or "").strip().lower()
    if texto.startswith("[") and "]" in texto:
        return texto[1:texto.index("]")]
    if texto.count(":") > 1:   # IPv6 já sem colchetes (ex.: "::1"): não tem porta para tirar
        return texto
    return texto.rsplit(":", 1)[0]


def _ip(endereco: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """O IP de um endereço TCP, com ::ffff:a.b.c.d virando a.b.c.d e sem o sufixo de zona (%eth0)."""
    try:
        ip = ipaddress.ip_address((endereco or "").split("%", 1)[0])
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def eh_loopback(endereco: str | None) -> bool:
    """O endereço TCP é do próprio computador (127.0.0.0/8, ::1 ou ::ffff:127.x)."""
    ip = _ip(endereco)
    return ip is not None and ip.is_loopback


def peer_confiavel(scope, proxies_confiaveis: tuple[str, ...]) -> bool:
    """Quem abriu a conexão TCP é um dos proxies confiáveis (o túnel): só dele se aceitam CF-Connecting-IP e
    X-Forwarded-*. Entradas inválidas na configuração são ignoradas."""
    cliente = scope.get("client")
    ip = _ip(cliente[0]) if cliente else None
    if ip is None:
        return False
    for faixa in proxies_confiaveis:
        try:
            if ip in ipaddress.ip_network(faixa, strict=False):
                return True
        except ValueError:
            continue
    return False


def eh_requisicao_local(scope) -> bool:
    """Só é local quando a conexão saiu do próprio PC, para 127.0.0.1/localhost, sem cabeçalhos de túnel/proxy.

    O Host sozinho não basta: com --remoto o servidor escuta em 0.0.0.0 e qualquer aparelho do Wi-Fi pode mandar
    "Host: localhost". E a conexão de loopback sozinha também não: o cloudflared do PC conecta de 127.0.0.1, mas manda
    o domínio público e o IP do visitante."""
    cliente = scope.get("client")
    if not cliente or not eh_loopback(cliente[0]):
        return False
    host = _host_sem_porta(cabecalho(scope, b"host"))
    if host not in HOSTS_LOCAIS:
        return False
    return not any(cabecalho(scope, h) for h in _CABECALHOS_PROXY)


def host_permitido(host: str, acesso_remoto: bool, hosts_permitidos: tuple[str, ...] = ()) -> bool:
    limpo = _host_sem_porta(host)
    if limpo in HOSTS_LOCAIS:
        return True
    if not acesso_remoto or not limpo:
        return False
    for padrao in hosts_permitidos:
        if fnmatch.fnmatch(limpo, padrao.lower()):
            return True
    if limpo.endswith((".trycloudflare.com", ".ts.net", ".local")):
        return True
    try:
        ip = ipaddress.ip_address(limpo)
        return ip.is_private or (ip.version == 4 and ip in _REDE_CGNAT)
    except ValueError:
        return False


def _cookie_sessao(scope) -> str | None:
    bruto = cabecalho(scope, b"cookie")
    if not bruto:
        return None
    jar = SimpleCookie()
    try:
        jar.load(bruto)
    except Exception:
        return None
    morsel = jar.get(conta.NOME_COOKIE)
    return morsel.value if morsel else None


async def _erro_json(send, status: int, mensagem: str) -> None:
    corpo = json.dumps({"erro": mensagem}, ensure_ascii=False).encode("utf-8")
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(corpo)).encode())],
    })
    await send({"type": "http.response.body", "body": corpo})


class OrigemLocalMiddleware:
    """Bloqueia Host não autorizado, escritas vindas de outra origem e corpos que um site externo enviaria sem preflight."""

    def __init__(self, app, porta: int, acesso_remoto: bool = False, hosts_permitidos: tuple[str, ...] = ()) -> None:
        self.app = app
        self.origens = {f"http://{h}:{porta}" for h in HOSTS_LOCAIS}
        self.acesso_remoto = acesso_remoto
        self.hosts_permitidos = hosts_permitidos

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not self._permitido(scope):
            await _erro_json(send, 403, "requisição não permitida")
            return
        await self.app(scope, receive, send)

    def _permitido(self, scope) -> bool:
        host_bruto = cabecalho(scope, b"host")
        host = _host_sem_porta(host_bruto)
        if not host_permitido(host, self.acesso_remoto, self.hosts_permitidos):
            return False
        if scope["method"] not in METODOS_ESCRITA:
            return True
        origem = cabecalho(scope, b"origin")
        if origem:
            if not self.acesso_remoto:
                if origem not in self.origens:
                    return False
            else:
                origem_host = (urlsplit(origem).hostname or "").lower()
                if origem_host != host and origem not in self.origens:
                    return False
        tipo = cabecalho(scope, b"content-type").lower()
        tem_corpo = cabecalho(scope, b"content-length") not in ("", "0") or bool(cabecalho(scope, b"transfer-encoding"))
        return not tem_corpo or tipo.startswith(TIPOS_CORPO_PERMITIDOS)


class AutenticacaoMiddleware:
    """Quando acesso_remoto está ligado, protege /api/* e /arquivos/* fora do computador local com sessão assinada."""

    def __init__(self, app, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not self.settings.acesso_remoto:
            await self.app(scope, receive, send)
            return
        caminho = scope.get("path", "")
        protegido = caminho == "/api" or caminho.startswith(("/api/", "/arquivos/"))
        if not protegido or caminho in _ROTAS_AUTH or eh_requisicao_local(scope):
            await self.app(scope, receive, send)
            return
        if not conta.tem_conta(self.settings.estado_dir):
            await _erro_json(send, 403, "Crie sua conta do STUDIA no computador antes de acessar de fora.")
            return
        token = _cookie_sessao(scope)
        if not token or conta.validar_token(self.settings.estado_dir, token) is None:
            await _erro_json(send, 401, "Faça login para continuar.")
            return
        await self.app(scope, receive, send)
