# Agency AI Ops · instalador da base (Windows, PowerShell normal, sem administrador)
#
#   powershell -ExecutionPolicy Bypass -File .\instalar.ps1 [-Transcricao] [-Tarefas]
#
# O que faz, na ordem (pode rodar de novo sem estragar nada):
#   1. confere Python 3.12, Chrome e ffmpeg;
#   2. cria o ambiente .venv e instala requirements.txt (e requirements-transcricao.txt com -Transcricao);
#   3. cria %USERPROFILE%\.iaops-segredos\segredos.env a partir do .env.example, com os 3 tokens aleatórios,
#      e fecha o acesso da pasta só para o seu usuário (nunca sobrescreve um arquivo que já existe);
#   4. carrega os segredos nas variáveis de ambiente do usuário;
#   5. roda os testes automáticos;
#   6. com -Tarefas, cria as tarefas no Agendador do Windows (faça isso só depois de configurar tudo).
param([switch]$Transcricao, [switch]$Tarefas)
$ErrorActionPreference = 'Stop'
$P = $PSScriptRoot
Set-Location $P

function Passo($t) { Write-Host ''; Write-Host "==> $t" -ForegroundColor Cyan }

Passo '1/6 Conferindo programas'
$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) { $pyExe = 'py'; $pyArgs = @('-3.12') } else { $pyExe = 'python'; $pyArgs = @() }
$ver = & $pyExe @pyArgs --version 2>&1
if ("$ver" -notmatch 'Python 3\.(1[2-9])') { throw "Preciso do Python 3.12 ou mais novo (python.org). Achei: $ver" }
Write-Host "ok  $ver"
$chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ }
if ($chrome) { Write-Host 'ok  Google Chrome' } else { Write-Warning 'Chrome não encontrado: o módulo do WhatsApp precisa dele.' }
if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { Write-Host 'ok  ffmpeg' } else { Write-Warning 'ffmpeg não encontrado: a transcrição precisa dele (winget install Gyan.FFmpeg).' }
if (Get-Command claude -ErrorAction SilentlyContinue) { Write-Host 'ok  Claude Code' } else { Write-Warning 'Claude Code não encontrado: sem ele, toda chamada vai direto para a API (plano B).' }

Passo '2/6 Ambiente Python'
if (-not (Test-Path "$P\.venv\Scripts\python.exe")) { & $pyExe @pyArgs -m venv "$P\.venv" }
$PYV = "$P\.venv\Scripts\python.exe"
& $PYV -m pip install --upgrade pip -q
& $PYV -m pip install -r "$P\requirements.txt" -q
if ($Transcricao) { & $PYV -m pip install -r "$P\requirements-transcricao.txt" -q }
Write-Host 'ok  dependências instaladas'

Passo '3/6 Arquivo de segredos (fora do repositório)'
$dir = Join-Path $env:USERPROFILE '.iaops-segredos'
$arq = Join-Path $dir 'segredos.env'
if (Test-Path $arq) {
  Write-Host "ok  já existe: $arq (não mexi)"
} else {
  New-Item -ItemType Directory -Force $dir | Out-Null
  function Token { -join ((1..48) | ForEach-Object { '{0:x}' -f (Get-Random -Maximum 16) }) }
  $t = Get-Content "$P\.env.example" -Raw -Encoding UTF8
  foreach ($nome in 'IAOPS_CARTEIRO_TOKEN', 'IAOPS_VIGIA_SEGREDO', 'IAOPS_PAINEL_SEGREDO') {
    $t = $t -replace "(?m)^$nome=\s*$", "$nome=$(Token)"
  }
  $t = $t.Replace('C:\Users\SEU_USUARIO', $env:USERPROFILE)
  [IO.File]::WriteAllText($arq, $t, (New-Object Text.UTF8Encoding $false))
  icacls $dir /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F" | Out-Null
  Write-Host "ok  criado: $arq"
  Write-Host '    Abra esse arquivo, preencha a chave da Anthropic, o webhook do Discord e os caminhos, e rode o instalador de novo.' -ForegroundColor Yellow
}

Passo '4/6 Carregando os segredos'
& powershell -NoProfile -ExecutionPolicy Bypass -File "$P\estrutura\sistema\carregar-segredos.ps1"
if ($LASTEXITCODE -eq 2) { Write-Warning 'Faltam valores obrigatórios no segredos.env (lista acima). O resto da instalação segue.' }

Passo '5/6 Testes automáticos'
& $PYV -W ignore -m unittest discover -s "$P\estrutura\testes"
if ($LASTEXITCODE -ne 0) { throw 'Algum teste falhou. Veja a saída acima antes de seguir.' }

Passo '6/6 Tarefas agendadas'
if ($Tarefas) {
  & powershell -NoProfile -ExecutionPolicy Bypass -File "$P\estrutura\sistema\agendar-tarefas.ps1"
} else {
  Write-Host 'Pulei. Quando os módulos estiverem configurados: .\instalar.ps1 -Tarefas'
}

Write-Host ''
Write-Host 'Base instalada. Próximo passo: docs\INSTALACAO.md (ou INSTALAR-COM-CLAUDE.md).' -ForegroundColor Green
