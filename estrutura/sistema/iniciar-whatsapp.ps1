# IAOPS · abre os 3 WhatsApp Web, cada um no seu perfil do Chrome, quando o usuário entra no Windows.
# Os nomes das pastas de perfil ("Profile 1", "Profile 2"...) estão em chrome://version (campo "Caminho do perfil").
# Ajuste a lista abaixo na instalação. As abas ficam abertas 24 h; silencie o site em cada perfil.
$perfis = (($env:IAOPS_PERFIS_CHROME, 'Profile 2,Profile 3,Profile 4' | Where-Object { $_ } | Select-Object -First 1) -split ',') | ForEach-Object { $_.Trim() }
# Um perfil do Chrome por número, só para o WhatsApp (sem login Google, sem outras extensões).
$chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe") |
          Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $chrome) { Write-Error 'Chrome não encontrado'; exit 1 }
Start-Sleep -Seconds 20   # espera a rede subir depois do login
foreach ($p in $perfis) {
  Start-Process -FilePath $chrome -ArgumentList "--profile-directory=`"$p`"", 'https://web.whatsapp.com/'
  Start-Sleep -Seconds 8
}
