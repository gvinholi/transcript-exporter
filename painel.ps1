# Painel do extrator na bandeja do Windows (setinha perto do relógio).
#
# Ícone colorido com o estado do serviço; clique para abrir a janela com
# endereço, versão, últimos eventos e os botões Atualizar / Reiniciar.
# Inicia sozinho com o Windows (instalar-servidor.ps1).
#
# Uso: wscript.exe oculto.vbs painel.ps1

param([string]$Captura)

. (Join-Path $PSScriptRoot "servidor-comum.ps1")

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

# Só um painel por vez.
$novo = $false
$mutex = New-Object System.Threading.Mutex($true, "ExtratorTranscricoesPainel", [ref]$novo)

if (-not $novo -and -not $Captura) {
    exit
}


# ---------- Ícones (bolinhas coloridas) ----------

function New-Bolinha([int]$R, [int]$G, [int]$B) {
    $bitmap = New-Object System.Drawing.Bitmap 16, 16
    $grafico = [System.Drawing.Graphics]::FromImage($bitmap)
    $grafico.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $grafico.FillEllipse((New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb($R, $G, $B))), 2, 2, 12, 12)
    $grafico.DrawEllipse((New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(110, 0, 0, 0))), 2, 2, 12, 12)
    $grafico.Dispose()
    [System.Drawing.Icon]::FromHandle($bitmap.GetHicon())
}

$estados = @{
    ok          = @{ Icone = New-Bolinha 34 197 94;  Cor = [System.Drawing.Color]::FromArgb(22, 163, 74);  Texto = "No ar" }
    ocupado     = @{ Icone = New-Bolinha 59 130 246; Cor = [System.Drawing.Color]::FromArgb(37, 99, 235);  Texto = "No ar — extração em andamento" }
    trabalhando = @{ Icone = New-Bolinha 245 158 11; Cor = [System.Drawing.Color]::FromArgb(217, 119, 6); Texto = "" }
    erro        = @{ Icone = New-Bolinha 239 68 68;  Cor = [System.Drawing.Color]::FromArgb(220, 38, 38);  Texto = "Fora do ar" }
}


# ---------- Janela ----------

$fonte = New-Object System.Drawing.Font("Segoe UI", 9)
$fonteTitulo = New-Object System.Drawing.Font("Segoe UI Semibold", 13)

$form = New-Object System.Windows.Forms.Form
$form.Text = "Extrator de transcrições"
$form.ClientSize = New-Object System.Drawing.Size(440, 390)
$form.FormBorderStyle = "FixedSingle"
$form.MaximizeBox = $false
$form.MinimizeBox = $false
$form.ShowInTaskbar = $false
$form.Font = $fonte
$form.BackColor = [System.Drawing.Color]::White
$form.StartPosition = "Manual"
$area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$form.Location = New-Object System.Drawing.Point(($area.Right - $form.Width - 12), ($area.Bottom - $form.Height - 12))
$form.Icon = $estados.ok.Icone

function New-Rotulo([int]$X, [int]$Y, [int]$Largura, [string]$Texto = "") {
    $rotulo = New-Object System.Windows.Forms.Label
    $rotulo.Location = New-Object System.Drawing.Point($X, $Y)
    $rotulo.Size = New-Object System.Drawing.Size($Largura, 20)
    $rotulo.Text = $Texto
    $form.Controls.Add($rotulo)
    $rotulo
}

function New-Botao([int]$X, [int]$Y, [int]$Largura, [string]$Texto) {
    $botao = New-Object System.Windows.Forms.Button
    $botao.Location = New-Object System.Drawing.Point($X, $Y)
    $botao.Size = New-Object System.Drawing.Size($Largura, 30)
    $botao.Text = $Texto
    $botao.FlatStyle = "System"
    $form.Controls.Add($botao)
    $botao
}

$lblEstado = New-Rotulo 16 14 410
$lblEstado.Font = $fonteTitulo
$lblEstado.Height = 28

New-Rotulo 16 52 70 "Endereço:" | Out-Null
$lnkEndereco = New-Object System.Windows.Forms.LinkLabel
$lnkEndereco.Location = New-Object System.Drawing.Point(86, 52)
$lnkEndereco.Size = New-Object System.Drawing.Size(340, 20)
$lnkEndereco.AutoEllipsis = $true
$form.Controls.Add($lnkEndereco)

New-Rotulo 16 76 70 "Acesso:" | Out-Null
$lblAcesso = New-Rotulo 86 76 340

New-Rotulo 16 100 70 "Versão:" | Out-Null
$lblVersao = New-Rotulo 86 100 340

$btnCopiar = New-Botao 16 132 200 "Copiar endereço"
$btnAbrir = New-Botao 224 132 200 "Abrir no navegador"
$btnAtualizar = New-Botao 16 168 132 "Atualizar"
$btnReiniciar = New-Botao 154 168 132 "Reiniciar"
$btnLogs = New-Botao 292 168 132 "Ver logs"

New-Rotulo 16 210 300 "Últimos eventos:" | Out-Null
$txtEventos = New-Object System.Windows.Forms.TextBox
$txtEventos.Location = New-Object System.Drawing.Point(16, 232)
$txtEventos.Size = New-Object System.Drawing.Size(408, 142)
$txtEventos.Multiline = $true
$txtEventos.ReadOnly = $true
$txtEventos.ScrollBars = "Vertical"
$txtEventos.BackColor = [System.Drawing.Color]::FromArgb(248, 250, 252)
$txtEventos.Font = New-Object System.Drawing.Font("Consolas", 8.5)
$form.Controls.Add($txtEventos)


# ---------- Ícone da bandeja ----------

$menu = New-Object System.Windows.Forms.ContextMenuStrip
$itemAbrir = $menu.Items.Add("Abrir painel")
$itemAbrir.Font = New-Object System.Drawing.Font($itemAbrir.Font, [System.Drawing.FontStyle]::Bold)
$itemCopiar = $menu.Items.Add("Copiar endereço")
$menu.Items.Add("-") | Out-Null
$itemAtualizar = $menu.Items.Add("Atualizar")
$itemReiniciar = $menu.Items.Add("Reiniciar")
$menu.Items.Add("-") | Out-Null
$itemFechar = $menu.Items.Add("Fechar o painel (o extrator continua)")

$bandeja = New-Object System.Windows.Forms.NotifyIcon
$bandeja.ContextMenuStrip = $menu
$bandeja.Icon = $estados.ok.Icone
$bandeja.Text = "Extrator de transcrições"


# ---------- Estado ----------

$script:acao = $null
$script:acaoNome = ""
$script:versaoAntes = ""
$script:estadoAnterior = ""

function Get-Versao {
    (git -C $root log -1 --format="%h · %cd" --date=format:"%d/%m/%Y %H:%M" 2>$null) -join ""
}

function Get-Eventos {
    $linhas = foreach ($nome in "servidor.log", "atualizacao.log") {
        $arquivo = Join-Path $logs $nome

        if (Test-Path $arquivo) {
            Get-Content $arquivo -Tail 15 -Encoding utf8
        }
    }

    # As linhas começam com "aaaa-mm-dd hh:mm:ss": ordem de texto = ordem de tempo.
    @($linhas | Where-Object { $_ } | Sort-Object | Select-Object -Last 12) -join "`r`n"
}

function Get-DescricaoAcesso {
    if (Get-EnderecoFixo) {
        return "Endereço fixo (túnel instalado como serviço)"
    }

    $tunelAtivo = [bool](Get-QuickTunnelProcess)
    $situacao = if ($tunelAtivo) { "túnel ativo" } else { "túnel PARADO" }

    if (Get-Porteiro) {
        return "Link fixo pelo porteiro — $situacao"
    }

    return "Quick Tunnel (endereço muda ao reiniciar) — $situacao"
}

function Update-Painel {
    $trabalhando = $script:acao -and -not $script:acao.HasExited

    # Ação terminou: avisar o resultado.
    if ($script:acao -and -not $trabalhando) {
        $versao = Get-Versao
        $mensagem = if ($script:acaoNome -eq "Atualizando") {
            if ($versao -ne $script:versaoAntes) { "Atualizado para a versão $versao." } else { "Já estava na versão mais recente." }
        }
        else {
            "Extrator reiniciado."
        }

        $bandeja.ShowBalloonTip(4000, "Extrator de transcrições", $mensagem, "Info")
        $script:acao = $null
    }

    $saude = if ($trabalhando) { $null } else { Get-Health -Timeout 2 }

    if ($trabalhando) {
        $chave = "trabalhando"
        $texto = "$($script:acaoNome)..."
    }
    elseif (-not $saude) {
        $chave = "erro"
        $texto = $estados.erro.Texto
    }
    elseif ($saude.busy) {
        $chave = "ocupado"
        $texto = $estados.ocupado.Texto
    }
    else {
        $chave = "ok"
        $texto = $estados.ok.Texto
    }

    $estado = $estados[$chave]

    $lblEstado.Text = "● $texto"
    $lblEstado.ForeColor = $estado.Cor
    $bandeja.Icon = $estado.Icone
    $form.Icon = $estado.Icone

    $dica = "Extrator: $texto"
    $bandeja.Text = if ($dica.Length -gt 63) { $dica.Substring(0, 63) } else { $dica }

    # Avisar quando o extrator cair.
    if ($chave -eq "erro" -and $script:estadoAnterior -and $script:estadoAnterior -ne "erro") {
        $bandeja.ShowBalloonTip(6000, "Extrator fora do ar", "Use Reiniciar no painel.", "Warning")
    }

    $script:estadoAnterior = $chave

    $endereco = Get-EnderecoAtual
    $lnkEndereco.Text = if ($endereco) { $endereco } else { "(sem endereço — use Reiniciar)" }
    $lblAcesso.Text = Get-DescricaoAcesso
    $lblVersao.Text = Get-Versao
    $txtEventos.Text = Get-Eventos
    $txtEventos.SelectionStart = $txtEventos.TextLength
    $txtEventos.ScrollToCaret()

    foreach ($botao in $btnAtualizar, $btnReiniciar) {
        $botao.Enabled = -not $trabalhando
    }

    $itemAtualizar.Enabled = -not $trabalhando
    $itemReiniciar.Enabled = -not $trabalhando
}


# ---------- Ações ----------

function Start-Acao([string]$Nome, [string]$Script, [string[]]$Argumentos) {
    if ($script:acao -and -not $script:acao.HasExited) {
        return
    }

    $script:versaoAntes = Get-Versao
    $script:acaoNome = $Nome

    $lista = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", "`"$(Join-Path $root $Script)`"") + $Argumentos
    $script:acao = Start-Process powershell.exe -ArgumentList $lista -WindowStyle Hidden -PassThru

    Update-Painel
}

function Copy-Endereco {
    $endereco = Get-EnderecoAtual

    if ($endereco) {
        [System.Windows.Forms.Clipboard]::SetText($endereco)
        $bandeja.ShowBalloonTip(2500, "Endereço copiado", $endereco, "Info")
    }
}

function Invoke-Atualizar {
    Start-Acao "Atualizando" "atualizar.ps1" @("-Automatico")
}

function Invoke-Reiniciar {
    $saude = Get-Health -Timeout 2
    $aviso = "Reiniciar desliga o extrator por alguns segundos."

    if ($saude -and $saude.busy) {
        $aviso = "ATENÇÃO: há uma extração em andamento e ela será interrompida.`n`n$aviso"
    }

    if (-not (Get-EnderecoFixo) -and -not (Get-Porteiro)) {
        $aviso += "`nO endereço do Quick Tunnel vai mudar."
    }

    $resposta = [System.Windows.Forms.MessageBox]::Show($aviso + "`n`nContinuar?", "Reiniciar o extrator", "YesNo", "Question")

    if ($resposta -eq "Yes") {
        Start-Acao "Reiniciando" "start-server.ps1" @()
    }
}

function Show-Painel {
    Update-Painel
    $form.Show()
    $form.WindowState = "Normal"
    $form.Activate()
}

$btnCopiar.Add_Click({ Copy-Endereco })
$btnAbrir.Add_Click({ $e = Get-EnderecoAtual; if ($e) { Start-Process $e } })
$lnkEndereco.Add_LinkClicked({ $e = Get-EnderecoAtual; if ($e) { Start-Process $e } })
$btnAtualizar.Add_Click({ Invoke-Atualizar })
$btnReiniciar.Add_Click({ Invoke-Reiniciar })
$btnLogs.Add_Click({ Start-Process explorer.exe $logs })

$itemAbrir.Add_Click({ Show-Painel })
$itemCopiar.Add_Click({ Copy-Endereco })
$itemAtualizar.Add_Click({ Invoke-Atualizar })
$itemReiniciar.Add_Click({ Invoke-Reiniciar })
$itemFechar.Add_Click({
    $script:saindo = $true
    $bandeja.Visible = $false
    $form.Close()
    [System.Windows.Forms.Application]::Exit()
})

$bandeja.Add_MouseClick({
    if ($_.Button -eq [System.Windows.Forms.MouseButtons]::Left) {
        if ($form.Visible) { $form.Hide() } else { Show-Painel }
    }
})

# Fechar no X só esconde a janela; o ícone continua na bandeja.
$form.Add_FormClosing({
    if (-not $script:saindo) {
        $_.Cancel = $true
        $form.Hide()
    }
})

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 5000
$timer.Add_Tick({ Update-Painel })


# ---------- Início ----------

if ($Captura) {
    # Modo de teste: desenha a janela em uma imagem e sai.
    Update-Painel
    $form.Show()
    [System.Windows.Forms.Application]::DoEvents()
    $imagem = New-Object System.Drawing.Bitmap $form.Width, $form.Height
    $form.DrawToBitmap($imagem, (New-Object System.Drawing.Rectangle 0, 0, $form.Width, $form.Height))
    $imagem.Save($Captura, [System.Drawing.Imaging.ImageFormat]::Png)
    $script:saindo = $true
    $form.Close()
    exit
}

$bandeja.Visible = $true
Update-Painel
$timer.Start()

[System.Windows.Forms.Application]::Run()

$timer.Stop()
$bandeja.Dispose()
$mutex.ReleaseMutex()
