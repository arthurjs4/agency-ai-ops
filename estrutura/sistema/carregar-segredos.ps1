# IAOPS · carrega os segredos e configurações da estrutura nas variáveis de ambiente do usuário do Windows.
# Lê C:\Users\<usuário>\.iaops-segredos\segredos.env (fora do Drive). Nunca mostra os valores, só os nomes.
# Uso (PowerShell normal):  powershell -ExecutionPolicy Bypass -File carregar-segredos.ps1
$arq = Join-Path $env:USERPROFILE '.iaops-segredos\segredos.env'
if (-not (Test-Path $arq)) { Write-Error "Não achei $arq"; exit 1 }
$obrigatorios = 'ANTHROPIC_API_KEY','IAOPS_DISCORD_WEBHOOK','IAOPS_CARTEIRO_TOKEN','IAOPS_VIGIA_SEGREDO','IAOPS_PAINEL_SEGREDO'
$faltam = @()
foreach ($linha in Get-Content $arq -Encoding UTF8) {
  if ($linha -match '^\s*#' -or $linha -notmatch '=') { continue }
  $nome, $valor = $linha -split '=', 2
  $nome = $nome.Trim(); $valor = $valor.Trim()
  if (-not $valor) { if ($obrigatorios -contains $nome) { $faltam += $nome }; Write-Host "vazio   $nome"; continue }
  [Environment]::SetEnvironmentVariable($nome, $valor, 'User')
  Write-Host "ok      $nome"
}
# O Agendador da estrutura usa a conta do Claude do servidor (assento premium) numa pasta de configuração própria.
$cfg = [Environment]::GetEnvironmentVariable('CLAUDE_CONFIG_DIR_SERVIDOR', 'User')
if ($cfg) { New-Item -ItemType Directory -Force $cfg | Out-Null }
if ($faltam) { Write-Warning ("Faltam: " + ($faltam -join ', ')); exit 2 }
Write-Host 'Pronto. Feche e abra o PowerShell (e o Claude Code) para as variáveis valerem.'
