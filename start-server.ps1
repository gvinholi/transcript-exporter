# Liga o extrator (backend + site) e o acesso externo
# (Tailscale Funnel, se configurado; senão Cloudflare Quick Tunnel).
#
# Uso: powershell -ExecutionPolicy Bypass -File start-server.ps1
#
# Requisitos: frontend gerado (cd frontend; npm run build),
# arquivo usuarios.txt (um "usuario:senha" por linha) e o
# cloudflared instalado (winget install --id Cloudflare.cloudflared).

$root = $PSScriptRoot
$logs = Join-Path $root "logs"
New-Item -ItemType Directory -Force $logs | Out-Null

# Usuários autorizados (o backend lê o arquivo direto
# e recarrega sozinho quando ele muda).
$usersFile = Join-Path $root "usuarios.txt"

$validUsers = @()

if (Test-Path $usersFile) {
    $validUsers = Get-Content $usersFile -Encoding utf8 | Where-Object {
        $_ -match "^\s*[^#:\s][^:]*:.{12,}$"
    }
}

if ($validUsers.Count -eq 0) {
    Write-Host "Crie o arquivo usuarios.txt com uma linha usuario:senha por pessoa (senha com 12+ caracteres)." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path (Join-Path $root "frontend\out\index.html"))) {
    Write-Host "Gere o frontend antes: cd frontend; npm run build" -ForegroundColor Red
    exit 1
}

# Backend (somente local: o acesso externo vem pelo túnel).
# REQUIRE_AUTH: sem usuarios.txt, o backend bloqueia tudo.
$env:REQUIRE_AUTH = "1"

Start-Process -FilePath (Join-Path $root ".venv\Scripts\python.exe") `
    -ArgumentList "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $root `
    -RedirectStandardOutput (Join-Path $logs "backend.log") `
    -RedirectStandardError (Join-Path $logs "backend-erros.log") `
    -WindowStyle Hidden

# Endereço público.
#
# Se o Tailscale Funnel estiver ativo (endereço fixo
# https://<servidor>.<rede>.ts.net), ele já publica a
# porta 8000 sozinho, como serviço do Windows, e o
# Quick Tunnel não é usado.

$address = $null

$tailscale = Get-Command tailscale -ErrorAction SilentlyContinue

if ($tailscale) {
    $funnel = (& tailscale funnel status 2>$null) -join "`n"

    if ($funnel -match "Funnel on" -and $funnel -match "(https://[a-z0-9.-]+\.ts\.net)") {
        $address = $Matches[1]
        Write-Host "Tailscale Funnel ativo (endereço fixo)." -ForegroundColor Green
    }
}

if (-not $address) {
    # Quick Tunnel: gera um endereço https://....trycloudflare.com
    # novo a cada inicialização.
    $tunnelLog = Join-Path $logs "tunel.log"
    Remove-Item $tunnelLog -ErrorAction SilentlyContinue

    Start-Process -FilePath "cloudflared" `
        -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:8000" `
        -RedirectStandardOutput (Join-Path $logs "tunel-saida.log") `
        -RedirectStandardError $tunnelLog `
        -WindowStyle Hidden

    # Aguardar o endereço público aparecer no log.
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
    Write-Host "Extrator no ar em: $address" -ForegroundColor Green
    Write-Host "(endereço salvo em logs\endereco.txt)"
}
else {
    Write-Host "Túnel não informou o endereço. Veja logs\tunel.log" -ForegroundColor Yellow
}
