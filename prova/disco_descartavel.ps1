# Cria ou remove um disco virtual de 1 GB, usado só pela prova da lixeira.
# Rode em um PowerShell aberto como administrador:
#   powershell -ExecutionPolicy Bypass -File disco_descartavel.ps1 criar
#   powershell -ExecutionPolicy Bypass -File disco_descartavel.ps1 remover
param([Parameter(Mandatory)][ValidateSet('criar', 'remover')][string]$acao)
$ErrorActionPreference = 'Stop'
$arquivo = Join-Path $env:LOCALAPPDATA 'Relicario\prova\disco-descartavel.vhdx'
if ($acao -eq 'criar') {
    if (Test-Path $arquivo) { throw "Ja existe: $arquivo" }
    if (Test-Path 'R:\') { throw 'A letra R: ja esta em uso' }
    New-Item -ItemType Directory -Force (Split-Path $arquivo) | Out-Null
    $passos = "create vdisk file=`"$arquivo`" maximum=1024 type=expandable", 'attach vdisk',
        'create partition primary', 'format fs=ntfs label=RELICARIO quick', 'assign letter=R'
} else {
    if (-not (Test-Path $arquivo)) { throw "Nao existe: $arquivo" }
    $passos = "select vdisk file=`"$arquivo`"", 'detach vdisk noerr'
}
$roteiro = New-TemporaryFile
Set-Content -LiteralPath $roteiro -Value $passos -Encoding Default
diskpart /s $roteiro   # com /s, para no primeiro erro
if ($LASTEXITCODE -ne 0) { throw 'O diskpart falhou' }
if ($acao -eq 'remover') { Remove-Item -LiteralPath $arquivo }
"Pronto: $acao"
