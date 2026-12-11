# Liga (ou religa) o extrator: backend + acesso externo.
#
# Acesso externo, nesta ordem:
#   1. endereco-fixo.txt  -> túnel fixo (domínio eu.org) já roda
#                            como serviço do Windows; nada a ligar.
#   2. Tailscale Funnel   -> se estiver ativo.
#   3. Quick Tunnel       -> endereço trycloudflare (muda a cada início);
#                            com porteiro.txt, o Worker recebe o endereço
#                            novo e a equipe usa sempre o link fixo dele.
#
# Uso: powershell -ExecutionPolicy Bypass -File start-server.ps1 [-Pausar]

param([switch]$Pausar)

. (Join-Path $PSScriptRoot "servidor-comum.ps1")

Set-Location $root

if (-not (Test-Path (Join-Path $root "frontend\out\index.html"))) {
    Write-Log "ERRO: gere o frontend antes: cd frontend; npm.cmd ci; npm.cmd run build"
    if ($Pausar) { Wait-Tecla }
    exit 1
}

# Parar o que estiver rodando, para não duplicar processos.
Stop-Backend
Stop-QuickTunnel

Write-Host "Ligando o extrator..."

if (-not (Start-Backend)) {
    if ($Pausar) { Wait-Tecla }
    exit 1
}

$address = Get-EnderecoFixo

if (-not $address) {
    $address = Get-EnderecoFunnel
}

if (-not $address) {
    $tunel = Start-QuickTunnel

    if ($tunel) {
        # Com porteiro, a equipe usa o endereço fixo dele.
        Send-EnderecoPorteiro -Tunel $tunel
        $porteiro = Get-Porteiro
        $address = if ($porteiro) { $porteiro.Endereco } else { $tunel }
    }
}

if ($address) {
    Set-Content -Path (Join-Path $logs "endereco.txt") -Value $address -Encoding utf8
    Write-Log "Extrator no ar em: $address"
}
else {
    Write-Log "AVISO: sem endereço público. Veja logs\tunel.log"
}

if ($Pausar) { Wait-Tecla }
