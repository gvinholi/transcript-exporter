# Instala, para o usuário atual do servidor:
# - atalhos na área de trabalho (Atualizar, Reiniciar, Ver endereço);
# - início automático do extrator ao entrar no Windows;
# - atualização automática a cada 30 minutos.
#
# Rode uma vez (PowerShell normal, sem administrador):
#   powershell -ExecutionPolicy Bypass -File C:\transcript\instalar-atalhos.ps1

. (Join-Path $PSScriptRoot "servidor-comum.ps1")

$powershell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$wscript = Join-Path $env:SystemRoot "System32\wscript.exe"
$oculto = Join-Path $root "oculto.vbs"
$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath("Desktop")

function New-Atalho([string]$Nome, [string]$Script, [string]$Extra, [string]$Descricao, [int]$Icone) {
    $atalho = $shell.CreateShortcut((Join-Path $desktop "$Nome.lnk"))
    $atalho.TargetPath = $powershell
    $atalho.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $root $Script)`" $Extra"
    $atalho.WorkingDirectory = $root
    $atalho.Description = $Descricao
    $atalho.IconLocation = "$env:SystemRoot\System32\shell32.dll,$Icone"
    $atalho.Save()
}

New-Atalho "Atualizar extrator" "atualizar.ps1" "" "Baixa a versão nova e reinicia (endereço não muda)" 238
New-Atalho "Reiniciar extrator" "start-server.ps1" "-Pausar" "Desliga e liga o extrator e o túnel" 24
New-Atalho "Ver endereço do extrator" "ver-endereco.ps1" "" "Mostra e copia o endereço atual" 13
Write-Host "Atalhos criados na área de trabalho."

# Início automático ao entrar no Windows, sem abrir janela
# (substitui o antigo .cmd, que abria uma janela preta).
$startup = [Environment]::GetFolderPath("Startup")
Remove-Item (Join-Path $startup "extrator-transcricoes.cmd") -ErrorAction SilentlyContinue

$inicio = $shell.CreateShortcut((Join-Path $startup "Extrator de transcricoes.lnk"))
$inicio.TargetPath = $wscript
$inicio.Arguments = "`"$oculto`" `"$(Join-Path $root 'start-server.ps1')`""
$inicio.WorkingDirectory = $root
$inicio.Save()
Write-Host "Início automático ao entrar no Windows: configurado."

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
Write-Host ""
Write-Host "Pronto! Histórico das atualizações em logs\atualizacao.log"

Wait-Tecla
