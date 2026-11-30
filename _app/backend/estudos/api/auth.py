"""Rotas da conta pessoal e sessão para acesso remoto."""

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from estudos import conta
from estudos.api.deps import obter_settings
from estudos.api.esquemas import AlterarSenha, ContaEntrar, ContaRegistrar
from estudos.api.respostas import EstadoAuth, Ok
from estudos.config import Settings
from estudos.erros import DadoInvalido
from estudos.seguranca import cabecalho, eh_requisicao_local, peer_confiavel

router = APIRouter(prefix="/api/auth", tags=["auth"])
_limitador = conta.LimitadorLogin()


def _ip_cliente(request: Request, settings: Settings) -> str:
    """O IP do visitante: o que o túnel informa, mas só quando quem conectou é o próprio túnel. Qualquer outro pode
    mandar CF-Connecting-IP inventado a cada tentativa e escapar do limite de login."""
    if settings.acesso_remoto and peer_confiavel(request.scope, settings.proxies_confiaveis):
        cf = cabecalho(request.scope, b"cf-connecting-ip").strip()
        if cf:
            return cf
        xff = cabecalho(request.scope, b"x-forwarded-for").split(",")[0].strip()
        if xff:
            return xff
    return request.client.host if request.client else "desconhecido"


def _eh_https(request: Request, settings: Settings) -> bool:
    if request.url.scheme == "https":
        return True
    proto = cabecalho(request.scope, b"x-forwarded-proto").lower()
    return proto == "https" and peer_confiavel(request.scope, settings.proxies_confiaveis)


def _sessao_atual(request: Request, settings: Settings) -> dict | None:
    token = request.cookies.get(conta.NOME_COOKIE)
    return conta.validar_token(settings.estado_dir, token) if token else None


def _estado(request: Request, settings: Settings, sessao: dict | None) -> EstadoAuth:
    local = eh_requisicao_local(request.scope)
    configurada = conta.tem_conta(settings.estado_dir)
    liberado = (not settings.acesso_remoto) or local or (sessao is not None)
    return {
        "remoto": settings.acesso_remoto,
        "conta_configurada": configurada,
        "autenticado": sessao is not None,
        "acesso_liberado": liberado,
        "local": local,
        "usuario": sessao["usuario"] if sessao else None,
        "nome": sessao["nome"] if sessao else None,
    }


def _gravar_cookie(response: Response, request: Request, settings: Settings, usuario: str) -> None:
    token = conta.emitir_token(settings.estado_dir, usuario)
    response.set_cookie(
        key=conta.NOME_COOKIE,
        value=token,
        max_age=conta.TTL_SESSAO_S,
        httponly=True,
        samesite="lax",
        path="/",
        secure=_eh_https(request, settings),
    )


@router.get("/estado")
def estado(request: Request, settings: Settings = Depends(obter_settings)) -> EstadoAuth:
    return _estado(request, settings, _sessao_atual(request, settings))


@router.post("/registrar")
def registrar(
    corpo: ContaRegistrar, request: Request, response: Response, settings: Settings = Depends(obter_settings),
) -> EstadoAuth:
    if not eh_requisicao_local(request.scope):
        return JSONResponse({"erro": "Crie a conta diretamente no computador."}, status_code=403)
    usuario = conta.criar_conta(settings.estado_dir, corpo.usuario, corpo.senha, corpo.nome)
    _gravar_cookie(response, request, settings, usuario)
    sessao = {"usuario": usuario, "nome": (corpo.nome or usuario).strip() or usuario, "papel": "dono"}
    return _estado(request, settings, sessao)


@router.post("/entrar")
def entrar(
    corpo: ContaEntrar, request: Request, response: Response, settings: Settings = Depends(obter_settings),
) -> EstadoAuth:
    ip = _ip_cliente(request, settings)
    if _limitador.bloqueado(ip):
        return JSONResponse({"erro": "Muitas tentativas seguidas; aguarde alguns minutos."}, status_code=429)
    usuario = conta.autenticar(settings.estado_dir, corpo.usuario, corpo.senha)
    if usuario is None:
        _limitador.registrar_falha(ip)
        return JSONResponse({"erro": "Usuário ou senha incorretos."}, status_code=401)
    _limitador.limpar(ip)
    _gravar_cookie(response, request, settings, usuario["usuario"])
    return _estado(request, settings, usuario)


@router.post("/sair")
def sair(response: Response) -> Ok:
    response.delete_cookie(key=conta.NOME_COOKIE, path="/")
    return {"ok": True}


@router.put("/senha")
def alterar_senha(
    corpo: AlterarSenha, request: Request, settings: Settings = Depends(obter_settings),
) -> Ok:
    sessao = _sessao_atual(request, settings)
    if sessao is None:
        raise DadoInvalido("Entre na conta antes de alterar a senha.")
    conta.alterar_senha(settings.estado_dir, sessao["usuario"], corpo.senha_atual, corpo.nova_senha)
    return {"ok": True}
