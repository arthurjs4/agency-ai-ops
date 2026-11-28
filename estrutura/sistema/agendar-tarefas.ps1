# IAOPS · cria (ou recria) todas as tarefas automáticas da estrutura no Agendador do Windows.
# Rode no PowerShell do usuário do PC-servidor (não precisa de administrador). Pode rodar de novo sem duplicar.
# Todas rodam só com o usuário conectado (a tela pode ficar bloqueada), porque os WhatsApp Web vivem na sessão dele.
$ErrorActionPreference = 'Stop'
$P = Split-Path (Split-Path $PSScriptRoot)   # raiz do repositório
$PY = "$P\.venv\Scripts\python.exe"
$PYW = "$P\.venv\Scripts\pythonw.exe"
$E = "$P\estrutura"
$usuario = "$env:USERDOMAIN\$env:USERNAME"

function Tarefa($nome, $exe, $argumentos, $gatilho, [int]$limiteMin = 60) {
  $acao = New-ScheduledTaskAction -Execute $exe -Argument $argumentos -WorkingDirectory $P
  $cfg = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries `
         -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes $limiteMin)
  $principal = New-ScheduledTaskPrincipal -UserId $usuario -LogonType Interactive -RunLevel Limited
  Register-ScheduledTask -TaskName "IAOPS\$nome" -Action $acao -Trigger $gatilho -Settings $cfg -Principal $principal -Force | Out-Null
  Write-Host "ok  IAOPS\$nome"
}
function ACada($min) { New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes $min) }

# Serviços que ficam no ar (sobem quando o usuário entra no Windows)
Tarefa 'Painel'        $PYW "`"$E\painel\servidor.py`""        (New-ScheduledTaskTrigger -AtLogOn -User $usuario) 0
Tarefa 'Receptor'      $PYW "`"$E\carteiro\receptor.py`""      (New-ScheduledTaskTrigger -AtLogOn -User $usuario) 0
Tarefa 'WhatsApp'      'powershell.exe' "-NoProfile -WindowStyle Hidden -File `"$E\sistema\iniciar-whatsapp.ps1`"" (New-ScheduledTaskTrigger -AtLogOn -User $usuario) 5

# Ciclos curtos
Tarefa 'Carteiro'      $PYW "`"$E\carteiro\processar.py`""     (ACada 1) 15
Tarefa 'Gravacao'      $PYW "`"$E\reuniao\processar_gravacao.py`"" (ACada 5) 120
Tarefa 'Vigia-clientes' $PYW "`"$E\entrega\vigia_eventos.py`"" (ACada 30) 20
Tarefa 'Ping-vigia'    $PYW "`"$E\sistema\ping_vigia.py`""     (ACada 10) 2

# Diárias, semanais e mensais
Tarefa 'Placar-coleta' $PYW "`"$E\placar\coletar.py`""         (New-ScheduledTaskTrigger -Daily -At 6:00am) 20
Tarefa 'Followups'     $PYW "`"$E\carteiro\followups_do_dia.py`"" (New-ScheduledTaskTrigger -Daily -At 8:00am) 60
Tarefa 'Backup'        $PYW "`"$E\sistema\backup.py`""         (New-ScheduledTaskTrigger -Daily -At 3:45am) 120
Tarefa 'Relatorio-segunda' $PYW "`"$E\sistema\rodar_skill.py`" relatorio-segunda" (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 8:00am) 120
Tarefa 'Auto-melhoria-semanal' $PYW "`"$E\placar\auto_melhoria.py`" semanal" (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At 1:30am) 120
# Mensal: dia 1 à 1h30 (o Agendador não tem gatilho mensal no PowerShell; usa o schtasks)
schtasks /Create /F /TN "IAOPS\Auto-melhoria-mensal" /SC MONTHLY /D 1 /ST 01:30 /TR "`"$PYW`" `"$E\placar\auto_melhoria.py`" mensal" | Out-Null
Write-Host 'ok  IAOPS\Auto-melhoria-mensal'

Write-Host ''
Write-Host 'Pronto. Confira em: Agendador de Tarefas > Biblioteca > IAOPS.'
Get-ScheduledTask -TaskPath '\IAOPS\' | Select-Object TaskName, State | Format-Table -AutoSize
