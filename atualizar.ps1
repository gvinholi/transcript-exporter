# Atualiza o extrator a partir do GitHub e reinicia só o backend
# (o túnel e o endereço continuam os mesmos).
#
# - Nunca reinicia no meio de uma extração: espera ela terminar.
# - Se o backend tiver caído, liga de novo mesmo sem novidades.
# - Se o Quick Tunnel tiver caído, liga outro e avisa o porteiro.
# - -Automatico: modo da tarefa agendada (sem mensagens na tela).
#
# Uso: powershell -ExecutionPolicy Bypass -File atualizar.ps1 [-Automatico]

param([switch]$Automatico)

. (Join-Path $PSScriptRoot "servidor-comum.ps1")

Set-Location $root

$log = "atualizacao.log"

function Exit-Atualizacao([int]$Codigo = 0) {
    if (-not $Automatico) { Wait-Tecla }
    exit $Codigo
}

# Um único atualizador por vez.
$trava = Join-Path $logs "atualizando.lock"

if ((Test-Path $trava) -and ((Get-Item $trava).LastWriteTime -gt (Get-Date).AddMinutes(-60))) {
    if (-not $Automatico) { Write-Host "Já existe uma atualização em andamento." }
    Exit-Atualizacao
}

Set-Content $trava (Get-Date) -Encoding utf8

try {
    if (-not $Automatico) { Write-Host "Procurando atualizações..." }

    git fetch --quiet origin

    if ($LASTEXITCODE -ne 0) {
        Write-Log "ERRO: não foi possível acessar o GitHub (git fetch)." $log
        Exit-Atualizacao 1
    }

    $local = (git rev-parse HEAD).Trim()
    $remoto = (git rev-parse origin/main).Trim()
    $rodando = [bool](Get-Health)

    if ($local -eq $remoto) {
        if ($rodando) {
            Repair-Acesso -Silencioso
            if (-not $Automatico) { Write-Host "O extrator já está na versão mais recente." }
            Exit-Atualizacao
        }

        Write-Log "Backend parado; ligando de novo." $log
    }
    else {
        # Esperar terminar uma extração em andamento.
        $limite = (Get-Date).AddMinutes(30)

        while ($true) {
            $saude = Get-Health

            if (-not $saude -or -not $saude.busy) {
                break
            }

            if ((Get-Date) -gt $limite) {
                Write-Log "Extração em andamento há mais de 30 min; atualização adiada." $log
                Exit-Atualizacao
            }

            if (-not $Automatico) { Write-Host "Aguardando terminar a extração em andamento..." }
            Start-Sleep -Seconds 10
        }

        $mudancas = @(git diff --name-only HEAD origin/main)

        git reset --hard --quiet origin/main

        if ($LASTEXITCODE -ne 0) {
            Write-Log "ERRO: falha ao aplicar a versão nova (git reset)." $log
            Exit-Atualizacao 1
        }

        Write-Log ("Código atualizado: {0} -> {1}" -f $local.Substring(0, 7), $remoto.Substring(0, 7)) $log

        if ($mudancas -contains "requirements.txt") {
            Write-Log "Instalando dependências do Python..." $log
            & $python -m pip install --quiet -r requirements.txt

            if ($LASTEXITCODE -ne 0) { Write-Log "ERRO: falha no pip install." $log }
        }

        if ($mudancas | Where-Object { $_ -like "frontend/*" }) {
            Write-Log "Gerando o site (frontend)..." $log
            Push-Location (Join-Path $root "frontend")

            npm.cmd ci --no-audit --no-fund --loglevel=error

            if ($LASTEXITCODE -eq 0) { npm.cmd run build }

            if ($LASTEXITCODE -ne 0) { Write-Log "ERRO: falha ao gerar o frontend." $log }

            Pop-Location
        }
    }

    Stop-Backend

    if (Start-Backend) {
        Write-Log ("Backend no ar (versão {0})." -f (git rev-parse --short HEAD)) $log
        Repair-Acesso -Silencioso
    }
    else {
        Write-Log "ERRO: o backend não voltou. Veja logs\backend-erros.log" $log
        Exit-Atualizacao 1
    }

    Exit-Atualizacao
}
finally {
    Remove-Item $trava -ErrorAction SilentlyContinue
}
