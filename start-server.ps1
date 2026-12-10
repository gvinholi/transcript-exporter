# Liga o extrator (backend + site) e o Cloudflare Quick Tunnel.
#
# Uso: powershell -ExecutionPolicy Bypass -File start-server.ps1
#
# Requisitos: frontend gerado (cd frontend; npm run build),
# arquivo senha-acesso.txt com a senha da equipe e o
# cloudflared instalado (winget install --id Cloudflare.cloudflared).

$root = $PSScriptRoot
$logs = Join-Path $root "logs"
New-Item -ItemType Directory -Force $logs | Out-Null

# Senha de acesso da equipe.
$passwordFile = Join-Path $root "senha-acesso.txt"

if (-not (Test-Path $passwordFile)) {
    Write-Host "Crie o arquivo senha-acesso.txt com a senha da equipe." -ForegroundColor Red
    exit 1
}

$password = (Get-Content $passwordFile -Raw).Trim()

if ($password.Length -lt 12) {
    Write-Host "Use uma senha com pelo menos 12 caracteres." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path (Join-Path $root "frontend\out\index.html"))) {
    Write-Host "Gere o frontend antes: cd frontend; npm run build" -ForegroundColor Red
    exit 1
}

# Backend (somente local: o acesso externo vem pelo túnel).
$env:APP_PASSWORD = $password

Start-Process -FilePath (Join-Path $root ".venv\Scripts\python.exe") `
    -ArgumentList "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $root `
    -RedirectStandardOutput (Join-Path $logs "backend.log") `
    -RedirectStandardError (Join-Path $logs "backend-erros.log") `
    -WindowStyle Hidden

Remove-Item Env:\APP_PASSWORD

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
$address = $null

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

if ($address) {
    Set-Content -Path (Join-Path $logs "endereco.txt") -Value $address -Encoding utf8
    Write-Host "Extrator no ar em: $address" -ForegroundColor Green
    Write-Host "(endereço salvo em logs\endereco.txt)"
}
else {
    Write-Host "Túnel não informou o endereço. Veja logs\tunel.log" -ForegroundColor Yellow
}
