<#
.SYNOPSIS
  Copia o repositório de backup do notebook (/var/backups/studia-restic) para este PC. Roda toda semana pela tarefa
  agendada "STUDIA - copia do backup".

.DESCRIPTION
  É o segundo lugar do backup: se o SSD do notebook morrer, as matérias saem daqui. A cópia é a do restic, toda
  criptografada: sem a senha do backup (gerenciador de senhas) ela não abre, então pode ficar no disco do Windows.

  Baixa numa pasta nova e só troca pela anterior quando chegou inteira (com o arquivo config do restic): uma cópia
  interrompida nunca apaga a última boa. Registra cada execução em %USERPROFILE%\.studia\copia-backup.log.

  Para restaurar a partir desta cópia: restaurar-dev-local.ps1 (sem credenciais, ele usa esta pasta e pede a senha).
#>
param(
    [string]$Servidor = "enzo@192.168.0.9",
    [string]$Origem = "/var/backups/studia-restic",
    [string]$Destino = (Join-Path $env:USERPROFILE "STUDIA-backup-restic")
)
$ErrorActionPreference = "Stop"
$pastaLog = Join-Path $env:USERPROFILE ".studia"
New-Item -ItemType Directory -Force -Path $pastaLog | Out-Null
$log = Join-Path $pastaLog "copia-backup.log"
function Registrar([string]$texto) {
    $linha = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $texto"
    Add-Content -LiteralPath $log -Value $linha -Encoding UTF8
    Write-Host $linha
}

$novo = "$Destino.novo"
try {
    if (Test-Path -LiteralPath $novo) { Remove-Item -LiteralPath $novo -Recurse -Force }
    & scp -q -r -o BatchMode=yes -o ConnectTimeout=20 "${Servidor}:$Origem" $novo
    if ($LASTEXITCODE -ne 0) { throw "scp falhou (código $LASTEXITCODE): notebook desligado, fora da rede ou sem a chave SSH?" }
    if (-not (Test-Path -LiteralPath (Join-Path $novo "config"))) { throw "a cópia chegou sem o arquivo config do restic" }
    $snapshots = (Get-ChildItem -LiteralPath (Join-Path $novo "snapshots") -File -ErrorAction SilentlyContinue).Count
    if ($snapshots -lt 1) { throw "a cópia não tem nenhum snapshot" }

    if (Test-Path -LiteralPath $Destino) { Remove-Item -LiteralPath $Destino -Recurse -Force }
    Rename-Item -LiteralPath $novo -NewName (Split-Path $Destino -Leaf)
    $mb = [math]::Round(((Get-ChildItem -LiteralPath $Destino -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB, 1)
    Registrar "ok: $snapshots snapshot(s), $mb MB em $Destino"
}
catch {
    Registrar "FALHOU: $($_.Exception.Message)"
    exit 1
}
