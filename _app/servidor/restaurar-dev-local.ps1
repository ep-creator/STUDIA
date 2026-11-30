<#
.SYNOPSIS
  Traz o último backup para _dev-dados\ no Windows, para testar mudanças com as matérias reais.

.DESCRIPTION
  - Só leitura do backup: nada volta para o servidor. _dev-dados\ é descartável e fica fora do Git e da imagem.
  - Por padrão NÃO traz _estado\ (conta, chave do Gemini, gasto_ia.db): experimentos locais não gastam com a chave real.
    Use -ComEstado quando precisar mesmo.
  - Confere cada banco com PRAGMA integrity_check. Rodar este script também é o teste de restauração "de outra máquina".

  Precisa do restic (winget install restic.restic). De onde vem o backup:
  - padrão: a cópia semanal deste PC (%USERPROFILE%\STUDIA-backup-restic, feita por copiar-backup-para-pc.ps1);
    o restic pede a senha do backup na hora (ela fica no gerenciador de senhas, não num arquivo);
  - com um arquivo de credenciais no formato do /etc/studia/backup.env (ex.: R2 no futuro), passe -Credenciais.

.EXAMPLE
  .\_app\servidor\restaurar-dev-local.ps1
  cd _app\backend; .venv\Scripts\python.exe -m estudos --workspace ..\..\_dev-dados
#>
param(
    [string]$Credenciais = "",
    [string]$Repositorio = (Join-Path $env:USERPROFILE "STUDIA-backup-restic"),
    [string]$Snapshot = "latest",
    [switch]$ComEstado
)
$ErrorActionPreference = "Stop"

$Raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Destino = Join-Path $Raiz "_dev-dados"
$Marca = Join-Path $Destino ".dev-dados-studia"
$Python = Join-Path $Raiz "_app\backend\.venv\Scripts\python.exe"

if (-not (Get-Command restic -ErrorAction SilentlyContinue)) {
    throw "restic não encontrado. Instale com: winget install restic.restic (e abra um terminal novo)."
}
if ($Credenciais) {
    if (-not (Test-Path -LiteralPath $Credenciais)) { throw "Credenciais não encontradas em $Credenciais." }
    # Variáveis só para este processo: nada fica salvo no Windows
    foreach ($linha in Get-Content -LiteralPath $Credenciais -Encoding UTF8) {
        if ($linha -match '^\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*)$') {
            [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2].Trim().Trim('"'), "Process")
        }
    }
    if (-not $env:AWS_DEFAULT_REGION) { $env:AWS_DEFAULT_REGION = "auto" }
} else {
    if (-not (Test-Path -LiteralPath (Join-Path $Repositorio "config"))) {
        throw "Não há cópia do backup em $Repositorio. Rode antes: .\_app\servidor\copiar-backup-para-pc.ps1"
    }
    $env:RESTIC_REPOSITORY = $Repositorio
    Remove-Item Env:RESTIC_PASSWORD -ErrorAction SilentlyContinue   # o restic pede a senha
}

# Só esvazia uma pasta que este script criou: um caminho errado não apaga nada
if (Test-Path -LiteralPath $Destino) {
    if (-not (Test-Path -LiteralPath $Marca)) {
        throw "$Destino existe e não foi criada por este script. Confira e apague à mão se for o caso."
    }
    Remove-Item -LiteralPath $Destino -Recurse -Force
}
New-Item -ItemType Directory -Path $Destino | Out-Null
Set-Content -LiteralPath $Marca -Value "Cópia descartável do backup do STUDIA (refeita por restaurar-dev-local.ps1)." -Encoding UTF8

# O snapshot guarda /var/backups/studia-staging/<instância>/; a sintaxe snapshot:pasta restaura só o conteúdo dela
$argumentos = @("restore", "${Snapshot}:/var/backups/studia-staging/studia", "--target", $Destino)
if (-not $ComEstado) { $argumentos += @("--exclude", "_estado") }
Write-Host "Restaurando $Snapshot em $Destino ..."
& restic @argumentos
if ($LASTEXITCODE -ne 0) { throw "restic restore falhou (código $LASTEXITCODE)." }

# Confere os bancos
$falhas = 0
$bancos = Get-ChildItem -LiteralPath $Destino -Recurse -Filter "*.db" -File | Where-Object { $_.FullName -notmatch '\\\.indice\\' }
foreach ($banco in $bancos) {
    $resultado = & $Python -c "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('pragma integrity_check').fetchone()[0])" $banco.FullName
    $rel = $banco.FullName.Substring($Destino.Length + 1)
    if ($resultado -eq "ok") { Write-Host "  ok  $rel" } else { Write-Host "  FALHOU  $rel -> $resultado" -ForegroundColor Red; $falhas++ }
}
$pdfs = (Get-ChildItem -LiteralPath $Destino -Recurse -Filter "*.pdf" -File).Count
Write-Host "$($bancos.Count) banco(s), $pdfs PDF(s) restaurados."
if ($falhas -gt 0) { throw "$falhas banco(s) com problema na restauração." }
Write-Host "Pronto. Para abrir com estes dados: cd _app\backend; .venv\Scripts\python.exe -m estudos --workspace ..\..\_dev-dados"
