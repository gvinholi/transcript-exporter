' Executa um script PowerShell do extrator sem abrir nenhuma janela.
' Usado pela inicialização do Windows e pela atualização automática.
'
' Uso: wscript.exe oculto.vbs <script.ps1> [argumentos...]

Set shell = CreateObject("WScript.Shell")

comando = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & WScript.Arguments(0) & """"

For i = 1 To WScript.Arguments.Count - 1
    comando = comando & " " & WScript.Arguments(i)
Next

' 0 = janela oculta; False = não esperar terminar.
shell.Run comando, 0, False
