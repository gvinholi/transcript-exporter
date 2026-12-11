# Instala, para o usuário atual do servidor (tudo sem janelas e sem
# atalhos na área de trabalho):
# - início automático do extrator ao entrar no Windows;
# - painel na bandeja do Windows (setinha perto do relógio);
# - atualização automática a cada 30 minutos.
#
# Rode uma vez (PowerShell normal, sem administrador):
#   powershell -ExecutionPolicy Bypass -File C:\transcript\instalar-servidor.ps1

. (Join-Path $PSScriptRoot "servidor-comum.ps1")

$wscript = Join-Path $env:SystemRoot "System32\wscript.exe"
$oculto = Join-Path $root "oculto.vbs"
$shell = New-Object -ComObject WScript.Shell

# Remover atalhos e arquivos de versões anteriores.
$desktop = [Environment]::GetFolderPath("Desktop")
$startup = [Environment]::GetFolderPath("Startup")

foreach ($antigo in "Atualizar extrator.lnk", "Reiniciar extrator.lnk", "Ver endereço do extrator.lnk") {
    Remove-Item (Join-Path $desktop $antigo) -ErrorAction SilentlyContinue
}

Remove-Item (Join-Path $startup "extrator-transcricoes.cmd") -ErrorAction SilentlyContinue

function New-Inicializacao([string]$Nome, [string]$Script) {
    $atalho = $shell.CreateShortcut((Join-Path $startup "$Nome.lnk"))
    $atalho.TargetPath = $wscript
    $atalho.Arguments = "`"$oculto`" `"$(Join-Path $root $Script)`""
    $atalho.WorkingDirectory = $root
    $atalho.Save()
}

New-Inicializacao "Extrator de transcricoes" "start-server.ps1"
New-Inicializacao "Extrator de transcricoes - painel" "painel.ps1"
Write-Host "Início automático (extrator e painel) ao entrar no Windows: configurado."

# Atualização automática a cada 30 minutos, enquanto este usuário
# estiver logado (precisa da sessão aberta para a janela de login
# do tl;dv aparecer quando a sessão expirar).
$nomeTarefa = "Extrator de transcricoes - atualizacao automatica"

$acao = New-ScheduledTaskAction -Execute $wscript `
    -Argument "`"$oculto`" `"$(Join-Path $root 'atualizar.ps1')`" -Automatico" `
    -WorkingDirectory $root

$gatilho = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) `
    -RepetitionInterval (New-TimeSpan -Minutes 30) `
    -RepetitionDuration (New-TimeSpan -Days 3650)

$config = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)

$usuario = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive

Register-ScheduledTask -TaskName $nomeTarefa -Action $acao -Trigger $gatilho `
    -Settings $config -Principal $usuario -Force | Out-Null

Write-Host "Atualização automática a cada 30 minutos: configurada."

# Abrir o painel agora (se já estiver aberto, não duplica).
Start-Process $wscript -ArgumentList "`"$oculto`" `"$(Join-Path $root 'painel.ps1')`""

Write-Host ""
Write-Host "Pronto! O painel está na bandeja do Windows (setinha perto do relógio)."
Write-Host "Dica: arraste o ícone da setinha para a barra se quiser ele sempre visível."

Wait-Tecla
