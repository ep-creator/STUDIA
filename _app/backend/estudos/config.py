"""Configuração do motor: defaults num único lugar, sobrescritos em camadas.

Ordem (a última vence): defaults daqui → `_app/config.toml` → `<estado_dir>/config.toml` (ajustes da instância no
servidor) → variáveis de ambiente `STUDIA_*` (Docker) → argumentos da linha de comando (`__main__`).

`app_dir` é o código (config.toml, frontend/dist: só leitura no contêiner); `estado_dir` é o que o servidor grava
fora das matérias (.conta.toml, .segredos.toml, .modelos/, gasto_ia.db). No PC os dois são `_app/`.
"""

import dataclasses
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# Seção do config.toml -> {chave no arquivo: campo de Settings}
_MAPA_TOML = {
    "servidor": {"host": "host", "porta": "porta", "acesso_remoto": "acesso_remoto", "hosts_permitidos": "hosts_permitidos",
                 "proxies_confiaveis": "proxies_confiaveis"},
    "importacao": {"limiar_confianca": "limiar_confianca", "limiar_vinculo": "limiar_vinculo",
                   "limite_upload_mb": "limite_upload_mb", "ia_modelo": "importacao_ia_modelo",
                   "ia_tempo_limite_s": "importacao_ia_tempo_limite_s", "ia_max_paginas": "importacao_ia_max_paginas",
                   "ia_max_mb": "importacao_ia_max_mb"},
    "historico": {"max_grupos": "historico_max_grupos"},
    "inteligencia": {"embeddings": "embeddings", "modelo": "modelo", "busca": "busca",
                     "vinculos_com_embeddings": "vinculos_com_embeddings", "peso_sentido_vinculo": "peso_sentido_vinculo"},
    "agente": {"modelo": "agente_modelo", "teto_mensal_brl": "teto_mensal_brl", "cotacao_dolar": "cotacao_dolar",
               "max_rodadas": "max_rodadas", "tempo_limite_s": "tempo_limite_s", "precos": "agente_precos",
               "teto_rigido": "teto_rigido", "chave_bloqueada": "chave_bloqueada"},
    "provas": {"ia_modelo": "provas_ia_modelo", "ia_lote": "provas_ia_lote", "ia_tempo_limite_s": "provas_ia_tempo_limite_s"},
}

# Variável de ambiente -> campo de Settings (workspace e estado_dir são resolvidos à parte, antes de ler os arquivos)
_MAPA_AMBIENTE = {
    "STUDIA_HOST": "host",
    "STUDIA_PORTA": "porta",
    "STUDIA_ACESSO_REMOTO": "acesso_remoto",
    "STUDIA_HOSTS_PERMITIDOS": "hosts_permitidos",
    "STUDIA_PROXIES_CONFIAVEIS": "proxies_confiaveis",
    "STUDIA_LIMITE_UPLOAD_MB": "limite_upload_mb",
    "STUDIA_TETO_MENSAL_BRL": "teto_mensal_brl",
    "STUDIA_TETO_RIGIDO": "teto_rigido",
    "STUDIA_CHAVE_BLOQUEADA": "chave_bloqueada",
}
_LISTAS = ("hosts_permitidos", "proxies_confiaveis")


@dataclass(frozen=True)
class Settings:
    workspace: Path
    app_dir: Path
    estado_dir: Path | None = None      # None = o próprio app_dir (uso no PC)
    host: str = "127.0.0.1"
    porta: int = 8790
    acesso_remoto: bool = False
    hosts_permitidos: tuple[str, ...] = ()
    # De quem aceitar CF-Connecting-IP / X-Forwarded-*: no PC o cloudflared conecta de 127.0.0.1; no Docker, do IP fixo
    # do contêiner cloudflared.
    proxies_confiaveis: tuple[str, ...] = ("127.0.0.1/32", "::1/128")
    limiar_confianca: float = 0.75
    limiar_vinculo: float = 0.35
    historico_max_grupos: int = 500
    limite_upload_mb: int = 95          # a Cloudflare grátis recusa requisições acima de 100 MB
    # Leitura de documentos de planejamento com o Gemini ("Ler com IA"): mesmo modelo forte do tutor (poucas
    # chamadas por semestre); o tamanho fica abaixo dos 20 MB do pedido inline depois do base64 (4/3)
    importacao_ia_modelo: str = "gemini-4-neon"
    importacao_ia_tempo_limite_s: int = 170   # em segundo plano: sem o limite de 100 s da Cloudflare
    importacao_ia_max_paginas: int = 20
    importacao_ia_max_mb: int = 12
    provas_ia_modelo: str = "gemini-3.8-flash"   # empatou com o neon a 1/5 do custo (avaliação 2026-12-01)
    provas_ia_lote: int = 25
    provas_ia_tempo_limite_s: int = 170   # roda em segundo plano; o flash levou 66 s num lote de 24
    # Inteligência (peça B da Fase 6): tudo desligado até a avaliação mandar ligar
    embeddings: bool = False
    modelo: str = "intfloat/multilingual-e5-small"
    busca: str = "texto"                 # "texto", "vetor" ou "hibrida"
    vinculos_com_embeddings: bool = False
    peso_sentido_vinculo: float = 0.5
    # Assistente (peça A da Fase 6): Gemini por REST; preços em US$ por milhão de tokens
    agente_modelo: str = "gemini-4-neon"
    teto_mensal_brl: float = 20.0
    teto_rigido: bool = False            # True: passar do teto bloqueia, sem "confirmar para continuar"
    chave_bloqueada: bool = False        # True: a tela não troca a chave do Gemini (instância patrocinada)
    cotacao_dolar: float = 5.89
    max_rodadas: int = 6
    tempo_limite_s: int = 60
    agente_precos: dict = field(default_factory=lambda: {  # da página de preços do Gemini em 25/11/2026
        "gemini-4-neon": {"entrada": 3.00, "saida": 15.00},
        "gemini-3.8-flash": {"entrada": 0.75, "saida": 3.75},  # dobra em 1/1/2027
    })

    def __post_init__(self) -> None:
        if self.estado_dir is None:
            object.__setattr__(self, "estado_dir", self.app_dir)


def _ler_toml(arquivo: Path) -> dict:
    valores = {}
    if arquivo.is_file():
        dados = tomllib.loads(arquivo.read_text(encoding="utf-8"))
        for secao, chaves in _MAPA_TOML.items():
            for chave, campo in chaves.items():
                if chave in dados.get(secao, {}):
                    valores[campo] = dados[secao][chave]
    return valores


def _converter(campo: str, bruto: str):
    tipo = next(f.type for f in dataclasses.fields(Settings) if f.name == campo)
    if campo in _LISTAS:
        return [p.strip() for p in bruto.split(",") if p.strip()]
    if tipo in (bool, "bool"):
        if bruto.strip().lower() in ("1", "true", "sim", "yes", "on"):
            return True
        if bruto.strip().lower() in ("0", "false", "nao", "não", "no", "off", ""):
            return False
        raise ValueError(f"valor inválido para {campo}: {bruto!r} (use 1 ou 0)")
    if tipo in (int, "int"):
        return int(bruto)
    if tipo in (float, "float"):
        return float(bruto)
    return bruto


def _do_ambiente(ambiente: dict[str, str]) -> dict:
    return {campo: _converter(campo, ambiente[var]) for var, campo in _MAPA_AMBIENTE.items() if var in ambiente}


def carregar_settings(app_dir: Path, workspace: Path | None = None, estado_dir: Path | None = None,
                      ambiente: dict[str, str] | None = None) -> Settings:
    """`workspace`/`estado_dir` vindos da linha de comando vencem `STUDIA_WORKSPACE`/`STUDIA_ESTADO_DIR`.
    `ambiente` é para os testes (padrão: os.environ)."""
    ambiente = os.environ if ambiente is None else ambiente
    workspace = workspace or (Path(ambiente["STUDIA_WORKSPACE"]) if ambiente.get("STUDIA_WORKSPACE") else app_dir.parent)
    estado_dir = estado_dir or (Path(ambiente["STUDIA_ESTADO_DIR"]) if ambiente.get("STUDIA_ESTADO_DIR") else app_dir)

    valores = _ler_toml(app_dir / "config.toml")
    if estado_dir.resolve() != app_dir.resolve():   # no PC é o mesmo arquivo: não lê duas vezes
        valores |= _ler_toml(estado_dir / "config.toml")
    valores |= _do_ambiente(ambiente)
    for campo in _LISTAS:
        if campo in valores:
            valores[campo] = tuple(str(h).strip().lower() for h in valores[campo] if str(h).strip())
    settings = Settings(workspace=workspace, app_dir=app_dir, estado_dir=estado_dir, **valores)
    if settings.importacao_ia_modelo not in settings.agente_precos:
        # Sem preço em [agente.precos], custo_brl usaria o preço do modelo do tutor sem avisar: melhor recusar
        raise ValueError(f"O modelo de leitura '{settings.importacao_ia_modelo}' não tem preço em [agente.precos] do "
                         "config.toml")
    if settings.provas_ia_modelo not in settings.agente_precos:
        raise ValueError(f"O modelo de classificação de provas '{settings.provas_ia_modelo}' não tem preço em "
                         "[agente.precos] do config.toml")
    return settings
