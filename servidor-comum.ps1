# Funções compartilhadas pelos scripts do servidor
# (start-server, atualizar, painel, instalar-servidor).
# Não execute direto: é carregado pelos outros scripts.

$root = $PSScriptRoot
$logs = Join-Path $root "logs"
New-Item -ItemType Directory -Force $logs | Out-Null

$porta = if ($env:EXTRATOR_PORTA) { [int]$env:EXTRATOR_PORTA } else { 8000 }
$python = Join-Path $root ".venv\Scripts\python.exe"

# O PowerShell 5.1 pode tentar TLS antigo; Cloudflare exige 1.2+.
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12


function Write-Log {
    param([string]$Mensagem, [string]$Arquivo = "servidor.log")

    $linha = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Mensagem
    Add-Content -Path (Join-Path $logs $Arquivo) -Value $linha -Encoding utf8
    Write-Host $Mensagem
}


# Resposta do /health (com "busy" = extração em andamento),
# ou $null se o backend não estiver respondendo.
function Get-Health {
    param([int]$Timeout = 5)

    try {
        Invoke-RestMethod "http://127.0.0.1:$porta/health" -TimeoutSec $Timeout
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


# Porteiro (Cloudflare Worker com endereço fixo que repassa para o
# Quick Tunnel atual). porteiro.txt tem 2 linhas: o endereço fixo e
# a chave de aviso. Não guarda nenhum login da conta Cloudflare.
function Get-Porteiro {
    $arquivo = Join-Path $root "porteiro.txt"

    if (-not (Test-Path $arquivo)) {
        return $null
    }

    $linhas = @(
        Get-Content $arquivo -Encoding utf8 |
            ForEach-Object { $_.Trim() } |
            Where-Object { $_ -and -not $_.StartsWith("#") }
    )

    if ($linhas.Count -lt 2) {
        return $null
    }

    [pscustomobject]@{
        Endereco = $linhas[0].TrimEnd("/")
        Chave    = $linhas[1]
    }
}


# Avisa o porteiro do endereço atual do túnel (com novas tentativas).
function Send-EnderecoPorteiro {
    param([string]$Tunel, [switch]$Silencioso)

    $porteiro = Get-Porteiro

    if (-not $porteiro -or -not $Tunel) {
        return
    }

    for ($tentativa = 1; $tentativa -le 5; $tentativa++) {
        try {
            Invoke-RestMethod -Method Post -Uri "$($porteiro.Endereco)/__endereco" `
                -Headers @{ "x-chave" = $porteiro.Chave } `
                -Body $Tunel -ContentType "text/plain" -TimeoutSec 15 | Out-Null

            if (-not $Silencioso) {
                Write-Log "Porteiro avisado: $($porteiro.Endereco) -> $Tunel"
            }

            return
        }
        catch {
            # Chave ou endereço recusados: tentar de novo não adianta.
            $status = $null

            if ($_.Exception.Response) {
                $status = [int]$_.Exception.Response.StatusCode
            }

            if ($status -in 400, 401, 403, 405) {
                Write-Log "ERRO: o porteiro recusou o aviso (HTTP $status). Confira a chave no porteiro.txt."
                return
            }

            Start-Sleep -Seconds (5 * $tentativa)
        }
    }

    Write-Log "ERRO: não foi possível avisar o porteiro ($($porteiro.Endereco)). Confira o porteiro.txt."
}


function Get-EnderecoFunnel {
    if (-not (Get-Command tailscale -ErrorAction SilentlyContinue)) {
        return $null
    }

    $funnel = (& tailscale funnel status 2>$null) -join "`n"

    if ($funnel -match "Funnel on" -and $funnel -match "(https://[a-z0-9.-]+\.ts\.net)") {
        return $Matches[1]
    }

    return $null
}


# Liga o Quick Tunnel e devolve o endereço trycloudflare (ou $null).
function Start-QuickTunnel {
    Stop-QuickTunnel

    $tunnelLog = Join-Path $logs "tunel.log"
    Remove-Item $tunnelLog -ErrorAction SilentlyContinue

    Start-Process -FilePath "cloudflared" `
        -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:$porta" `
        -RedirectStandardOutput (Join-Path $logs "tunel-saida.log") `
        -RedirectStandardError $tunnelLog `
        -WindowStyle Hidden

    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Seconds 1

        if (Test-Path $tunnelLog) {
            $match = Select-String -Path $tunnelLog -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" |
                Select-Object -First 1

            if ($match) {
                $tunel = $match.Matches[0].Value
                Set-Content -Path (Join-Path $logs "tunel-atual.txt") -Value $tunel -Encoding utf8
                return $tunel
            }
        }
    }

    Write-Log "AVISO: o túnel não informou o endereço. Veja logs\tunel.log"
    return $null
}


function Get-TunelAtual {
    $arquivo = Join-Path $logs "tunel-atual.txt"

    if (Test-Path $arquivo) {
        return (Get-Content $arquivo -Raw -Encoding utf8).Trim()
    }

    return $null
}


# Endereço que a equipe usa: fixo > porteiro > túnel atual.
function Get-EnderecoAtual {
    $fixo = Get-EnderecoFixo

    if ($fixo) {
        return $fixo
    }

    $porteiro = Get-Porteiro

    if ($porteiro) {
        return $porteiro.Endereco
    }

    $funnel = Get-EnderecoFunnel

    if ($funnel) {
        return $funnel
    }

    return Get-TunelAtual
}


# Garante o acesso externo. Com Quick Tunnel: religa se o processo
# caiu ou se o endereço parou de responder, e avisa o porteiro.
function Repair-Acesso {
    param([switch]$Silencioso)

    if ((Get-EnderecoFixo) -or (Get-EnderecoFunnel)) {
        return
    }

    $tunel = Get-TunelAtual
    $funciona = $false

    if ($tunel -and (Get-QuickTunnelProcess)) {
        for ($tentativa = 1; $tentativa -le 2 -and -not $funciona; $tentativa++) {
            try {
                Invoke-RestMethod "$tunel/health" -TimeoutSec 15 | Out-Null
                $funciona = $true
            }
            catch {
                Start-Sleep -Seconds 5
            }
        }
    }

    if (-not $funciona) {
        Write-Log "Túnel fora do ar; ligando um novo."
        $tunel = Start-QuickTunnel
        $Silencioso = $false
    }

    # Reavisar sempre: corrige um aviso anterior que tenha falhado.
    Send-EnderecoPorteiro -Tunel $tunel -Silencioso:$Silencioso
}


function Wait-Tecla {
    Write-Host ""
    Read-Host "Pressione Enter para fechar"
}
