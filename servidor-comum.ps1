# Funções compartilhadas pelos scripts do servidor
# (start-server, atualizar, ver-endereco, instalar-atalhos).
# Não execute direto: é carregado pelos outros scripts.

$root = $PSScriptRoot
$logs = Join-Path $root "logs"
New-Item -ItemType Directory -Force $logs | Out-Null

$porta = if ($env:EXTRATOR_PORTA) { [int]$env:EXTRATOR_PORTA } else { 8000 }
$python = Join-Path $root ".venv\Scripts\python.exe"


function Write-Log {
    param([string]$Mensagem, [string]$Arquivo = "servidor.log")

    $linha = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Mensagem
    Add-Content -Path (Join-Path $logs $Arquivo) -Value $linha -Encoding utf8
    Write-Host $Mensagem
}


# Resposta do /health (com "busy" = extração em andamento),
# ou $null se o backend não estiver respondendo.
function Get-Health {
    try {
        Invoke-RestMethod "http://127.0.0.1:$porta/health" -TimeoutSec 5
    }
    catch {
        $null
    }
}


# Processos do backend desta porta (no Windows o Python do
# .venv abre um segundo processo; o filtro pega os dois).
function Get-BackendProcess {
    Get-CimInstance Win32_Process -Filter "name='python.exe'" |
        Where-Object { $_.CommandLine -like "*uvicorn*api:app*--port $porta*" }
}


function Stop-Backend {
    Get-BackendProcess | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }

    Start-Sleep -Seconds 2
}


function Test-Usuarios {
    $arquivo = Join-Path $root "usuarios.txt"

    if (-not (Test-Path $arquivo)) {
        return $false
    }

    $validos = @(
        Get-Content $arquivo -Encoding utf8 |
            Where-Object { $_ -match "^\s*[^#:\s][^:]*:.{12,}$" }
    )

    return $validos.Count -gt 0
}


# Liga o backend escondido e espera ele responder.
function Start-Backend {
    if (-not (Test-Usuarios)) {
        Write-Log "ERRO: crie o usuarios.txt com uma linha usuario:senha (senha com 12+ caracteres)."
        return $false
    }

    # Sem usuarios.txt o backend bloqueia tudo em vez de liberar.
    $env:REQUIRE_AUTH = "1"

    Start-Process -FilePath $python `
        -ArgumentList "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", "$porta" `
        -WorkingDirectory $root `
        -RedirectStandardOutput (Join-Path $logs "backend.log") `
        -RedirectStandardError (Join-Path $logs "backend-erros.log") `
        -WindowStyle Hidden

    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Seconds 1

        if (Get-Health) {
            return $true
        }
    }

    Write-Log "ERRO: o backend não respondeu. Veja logs\backend-erros.log"
    return $false
}


# Quick Tunnel (endereço trycloudflare que muda). O túnel
# fixo, instalado como serviço, não entra neste filtro.
function Get-QuickTunnelProcess {
    Get-CimInstance Win32_Process -Filter "name='cloudflared.exe'" |
        Where-Object { $_.CommandLine -like "*--url*:$porta*" }
}


function Stop-QuickTunnel {
    Get-QuickTunnelProcess | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
}


# Endereço fixo (domínio próprio ou Tailscale), se configurado
# no arquivo endereco-fixo.txt.
function Get-EnderecoFixo {
    $arquivo = Join-Path $root "endereco-fixo.txt"

    if (Test-Path $arquivo) {
        $endereco = (Get-Content $arquivo -Raw -Encoding utf8).Trim()

        if ($endereco) {
            return $endereco.TrimEnd("/")
        }
    }

    return $null
}


function Get-EnderecoAtual {
    $fixo = Get-EnderecoFixo

    if ($fixo) {
        return $fixo
    }

    $arquivo = Join-Path $logs "endereco.txt"

    if (Test-Path $arquivo) {
        return (Get-Content $arquivo -Raw -Encoding utf8).Trim()
    }

    return $null
}


function Wait-Tecla {
    Write-Host ""
    Read-Host "Pressione Enter para fechar"
}
