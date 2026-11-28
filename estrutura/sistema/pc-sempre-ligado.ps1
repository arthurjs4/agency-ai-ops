# IAOPS · deixa o PC-servidor sempre pronto (decisão de 27/11/2026: o PC do dono fica sempre ligado).
# Rode UMA vez, no PowerShell como ADMINISTRADOR. Mostra o que mudou. Nada aqui desliga segurança.
$ErrorActionPreference = 'Stop'
Write-Host 'Energia: nunca suspender nem hibernar na tomada (a tela pode apagar).'
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /change monitor-timeout-ac 15
powercfg /hibernate off
Write-Host 'Atualizações do Windows: horário ativo das 8h às 2h (o Windows só reinicia fora dele, de madrugada).'
$k = 'HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings'
if (-not (Test-Path $k)) { New-Item -Path $k -Force | Out-Null }
Set-ItemProperty -Path $k -Name ActiveHoursStart -Value 8 -Type DWord
Set-ItemProperty -Path $k -Name ActiveHoursEnd -Value 2 -Type DWord
Write-Host ''
Write-Host 'Faça à mão (uma vez):'
Write-Host ' 1. Na configuração da placa-mãe (BIOS/UEFI, tecla Del ao ligar): "Restore on AC Power Loss" = Power On.'
Write-Host '    Assim o PC volta a ligar sozinho depois de uma queda de luz.'
Write-Host ' 2. Windows > Contas > Opções de entrada: deixe o PC bloquear a tela, mas NÃO sair da conta: os WhatsApp Web e o carteiro'
Write-Host '    rodam na sua sessão. Depois de um reinício, entre na conta uma vez (o vigia avisa se o PC sumir).'
Write-Host ' 3. Opcional: nobreak para quedas curtas de luz.'
powercfg /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE | Select-String 'Corrente|Current'
