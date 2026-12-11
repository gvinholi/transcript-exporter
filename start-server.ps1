# Liga (ou religa) o extrator: backend + acesso externo.
#
# Acesso externo, nesta ordem:
#   1. endereco-fixo.txt  -> túnel fixo (domínio eu.org) já roda
#                            como serviço do Windows; nada a ligar.
#   2. Tailscale Funnel   -> se estiver ativo.
#   3. Quick Tunnel       -> endereço trycloudflare (muda a cada início).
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
    $tailscale = Get-Command tailscale -ErrorAction SilentlyContinue

    if ($tailscale) {
        $funnel = (& tailscale funnel status 2>$null) -join "`n"

        if ($funnel -match "Funnel on" -and $funnel -match "(https://[a-z0-9.-]+\.ts\.net)") {
            $address = $Matches[1]
        }
    }
}

if (-not $address) {
    $tunnelLog = Join-Path $logs "tunel.log"
    Remove-Item $tunnelLog -ErrorAction SilentlyContinue

    Start-Process -FilePath "cloudflared" `
        -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:$porta" `
        -RedirectStandardOutput (Join-Path $logs "tunel-saida.log") `
        -RedirectStandardError $tunnelLog `
        -WindowStyle Hidden

    for ($i = 0; $i -lt 60 -and -not $address; $i++) {
        Start-Sleep -Seconds 1

        if (Test-Path $tunnelLog) {
            $match = Select-String -Path $tunnelLog -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" |
                Select-Object -First 1

            if ($match) {
                $address = $match.Matches[0].Value
            }
        }
    }
}

if ($address) {
    Set-Content -Path (Join-Path $logs "endereco.txt") -Value $address -Encoding utf8
    Write-Log "Extrator no ar em: $address"
}
else {
    Write-Log "AVISO: o túnel não informou o endereço. Veja logs\tunel.log"
}

if ($Pausar) { Wait-Tecla }
