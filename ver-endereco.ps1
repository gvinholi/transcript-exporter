# Mostra o endereço atual do extrator, copia para a área de
# transferência e confere se ele está respondendo.

. (Join-Path $PSScriptRoot "servidor-comum.ps1")

$endereco = Get-EnderecoAtual

if (-not $endereco) {
    Write-Host "Endereço não encontrado. Use o atalho 'Reiniciar extrator'." -ForegroundColor Yellow
    Wait-Tecla
    exit 1
}

Write-Host ""
Write-Host "  $endereco" -ForegroundColor Green
Write-Host ""

Set-Clipboard -Value $endereco
Write-Host "Copiado para a área de transferência (Ctrl+V para colar)."

try {
    Invoke-RestMethod "$endereco/health" -TimeoutSec 15 | Out-Null
    Write-Host "Situação: no ar." -ForegroundColor Green
}
catch {
    Write-Host "Situação: NÃO está respondendo. Use o atalho 'Reiniciar extrator'." -ForegroundColor Red
}

Wait-Tecla
