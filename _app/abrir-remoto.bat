@echo off
chcp 65001 >nul
title STUDIA — Acesso remoto
cd /d "%~dp0backend"

if not exist ".venv\Scripts\python.exe" (
  echo Criando ambiente Python do motor novo...
  py -3.13 -m venv .venv || (
    echo.
    echo Nao encontrei o Python 3.13. Instale em https://www.python.org/downloads/
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install -q -e . || (
    echo Falha ao instalar as dependencias.
    pause
    exit /b 1
  )
)

where node >nul 2>nul
if errorlevel 1 (
  echo.
  echo Aviso: Node.js nao encontrado. Instale em https://nodejs.org para compilar a interface.
  echo.
) else (
  pushd "%~dp0frontend"
  call node scripts\build-se-preciso.mjs || echo Falha ao preparar a interface.
  popd
)

echo.
echo ========================================================================
echo   STUDIA em modo remoto (Wi-Fi / tunel, com login fora do computador)
echo ========================================================================
echo   1. No PC (para criar conta / usar direto): http://127.0.0.1:8790
echo   2. Pelo seu dominio (com o servico do tunel Cloudflare ativo):
echo        https://studia.enzop.dev.br
echo   3. Ou tunel rapido em outro terminal:
echo        cloudflared tunnel --url http://127.0.0.1:8790
echo ========================================================================
echo.

".venv\Scripts\python.exe" -m estudos --remoto %*

echo.
echo O servidor foi encerrado. Pode fechar esta janela.
pause
