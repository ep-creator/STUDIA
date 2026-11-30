"""Inicia o motor: `python -m estudos [--porta N] [--sem-navegador] [--remoto] [--host HOST] [--workspace PASTA]
[--estado PASTA] [--criar-conta]`, ou copia os bancos: `python -m estudos backup --destino PASTA`."""

import argparse
import dataclasses
import getpass
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from estudos import conta
from estudos.config import carregar_settings
from estudos.erros import Conflito, DadoInvalido

APP_DIR_PADRAO = Path(__file__).resolve().parents[2]  # .../_app


def _criar_conta_interativa(estado_dir: Path) -> int:
    if conta.tem_conta(estado_dir):
        print(f"Já existe uma conta configurada em {estado_dir / '.conta.toml'}.", file=sys.stderr)
        return 1
    usuario = input("Usuário (ex.: enzo): ").strip()
    nome = input("Nome de exibição (Enter para usar o usuário): ").strip()
    senha = getpass.getpass("Senha (mínimo 6 caracteres): ")
    confirma = getpass.getpass("Repita a senha: ")
    if senha != confirma:
        print("As senhas não conferem.", file=sys.stderr)
        return 1
    try:
        criado = conta.criar_conta(estado_dir, usuario, senha, nome)
    except (DadoInvalido, Conflito) as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1
    print(f"Conta '{criado}' criada com sucesso.")
    return 0


def _backup(argv: list[str], pasta_app: Path) -> int:
    from estudos.backup import FalhaBackup, fazer_backup

    parser = argparse.ArgumentParser(prog="estudos backup",
                                     description="Copia todos os bancos (matérias, lixeira e estado) de forma consistente")
    parser.add_argument("--destino", type=Path, required=True, help="pasta de saída (é esvaziada antes)")
    parser.add_argument("--workspace", type=Path, help="pasta das matérias (padrão: STUDIA_WORKSPACE ou a pasta acima de _app)")
    parser.add_argument("--estado", type=Path, help="pasta do estado do servidor (padrão: STUDIA_ESTADO_DIR ou _app)")
    args = parser.parse_args(argv)
    settings = carregar_settings(pasta_app, args.workspace, args.estado)
    try:
        copiados = fazer_backup(settings.workspace, settings.estado_dir, args.destino)
    except FalhaBackup as e:
        print(f"Erro no backup: {e}", file=sys.stderr)
        return 1
    print(f"{len(copiados)} banco(s) copiado(s) para {args.destino}")
    return 0


def main(argv: list[str] | None = None, app_dir: Path | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    pasta_app = app_dir or APP_DIR_PADRAO
    if argv[:1] == ["backup"]:
        sys.exit(_backup(argv[1:], pasta_app))

    parser = argparse.ArgumentParser(prog="estudos", description="STUDIA — motor local")
    parser.add_argument("--porta", type=int, help="porta HTTP (padrão: config.toml)")
    parser.add_argument("--host", type=str, help="endereço de escuta (padrão: config.toml)")
    parser.add_argument("--workspace", type=Path, help="pasta das matérias (padrão: STUDIA_WORKSPACE ou a pasta acima de _app)")
    parser.add_argument("--estado", type=Path, help="pasta da conta, da chave e do gasto (padrão: STUDIA_ESTADO_DIR ou _app)")
    parser.add_argument("--sem-navegador", action="store_true", help="não abrir o navegador")
    parser.add_argument("--remoto", action="store_true", help="libera acesso em rede/túnel com login obrigatório fora do PC")
    parser.add_argument("--criar-conta", action="store_true", help="cria a conta pessoal do STUDIA e encerra")
    args = parser.parse_args(argv)

    settings = carregar_settings(pasta_app, args.workspace, args.estado)
    if args.criar_conta:
        sys.exit(_criar_conta_interativa(settings.estado_dir))

    if args.porta:
        settings = dataclasses.replace(settings, porta=args.porta)
    if args.remoto:
        host = args.host or ("0.0.0.0" if settings.host == "127.0.0.1" else settings.host)
        settings = dataclasses.replace(settings, acesso_remoto=True, host=host)
    elif args.host:
        settings = dataclasses.replace(settings, host=args.host)

    from estudos.main import create_app   # depois do parse: `--help` e `backup` não carregam o app inteiro

    if not args.sem_navegador:
        abrir_host = "127.0.0.1" if settings.host == "0.0.0.0" else settings.host
        url = f"http://{abrir_host}:{settings.porta}/"
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    # Um processo só (o uvicorn com o app em mãos não abre mais de um): a trava de login, as conversas ocupadas e o
    # indexador vivem na memória do processo. Nunca trocar por "estudos.main:app" com --workers.
    uvicorn.run(create_app(settings), host=settings.host, port=settings.porta)


if __name__ == "__main__":
    main()
