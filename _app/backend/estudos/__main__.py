"""Inicia o motor: `python -m estudos [--porta N] [--sem-navegador] [--remoto] [--host HOST] [--criar-conta]`."""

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
from estudos.main import create_app

APP_DIR_PADRAO = Path(__file__).resolve().parents[2]  # .../_app


def _criar_conta_interativa(app_dir: Path) -> int:
    if conta.tem_conta(app_dir):
        print("Já existe uma conta configurada em _app/.conta.toml.", file=sys.stderr)
        return 1
    usuario = input("Usuário (ex.: enzo): ").strip()
    nome = input("Nome de exibição (Enter para usar o usuário): ").strip()
    senha = getpass.getpass("Senha (mínimo 6 caracteres): ")
    confirma = getpass.getpass("Repita a senha: ")
    if senha != confirma:
        print("As senhas não conferem.", file=sys.stderr)
        return 1
    try:
        criado = conta.criar_conta(app_dir, usuario, senha, nome)
    except (DadoInvalido, Conflito) as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1
    print(f"Conta '{criado}' criada com sucesso.")
    return 0


def main(argv: list[str] | None = None, app_dir: Path | None = None) -> None:
    parser = argparse.ArgumentParser(prog="estudos", description="STUDIA — motor local")
    parser.add_argument("--porta", type=int, help="porta HTTP (padrão: config.toml)")
    parser.add_argument("--host", type=str, help="endereço de escuta (padrão: config.toml)")
    parser.add_argument("--sem-navegador", action="store_true", help="não abrir o navegador")
    parser.add_argument("--remoto", action="store_true", help="libera acesso em rede/túnel com login obrigatório fora do PC")
    parser.add_argument("--criar-conta", action="store_true", help="cria a conta pessoal do STUDIA e encerra")
    args = parser.parse_args(argv)

    pasta_app = app_dir or APP_DIR_PADRAO
    if args.criar_conta:
        sys.exit(_criar_conta_interativa(pasta_app))

    settings = carregar_settings(pasta_app)
    if args.porta:
        settings = dataclasses.replace(settings, porta=args.porta)
    if args.remoto:
        host = args.host or ("0.0.0.0" if settings.host == "127.0.0.1" else settings.host)
        settings = dataclasses.replace(settings, acesso_remoto=True, host=host)
    elif args.host:
        settings = dataclasses.replace(settings, host=args.host)

    if not args.sem_navegador:
        abrir_host = "127.0.0.1" if settings.host == "0.0.0.0" else settings.host
        url = f"http://{abrir_host}:{settings.porta}/"
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.porta)


if __name__ == "__main__":
    main()
