# Instalação, módulo por módulo

Ordem recomendada: base → painel → placar → carteiro (WhatsApp) → entrega (Google) → reunião → sistema. Cada módulo funciona sem os seguintes. Prefere ser guiado? Use o [INSTALAR-COM-CLAUDE.md](../INSTALAR-COM-CLAUDE.md).

## 0. Base
```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1            # sem transcrição
powershell -ExecutionPolicy Bypass -File .\instalar.ps1 -Transcricao
```
1. Abra `%USERPROFILE%\.iaops-segredos\segredos.env` e preencha pelo menos `ANTHROPIC_API_KEY` e `IAOPS_DISCORD_WEBHOOK`.
2. Rode o instalador de novo: ele carrega as variáveis e roda os testes.
3. Feche e abra o PowerShell (e o Claude Code) para as variáveis valerem.
4. **Conta do Claude para as tarefas automáticas** (recomendado): crie a pasta de `CLAUDE_CONFIG_DIR_SERVIDOR` e faça login uma vez:
   ```powershell
   $env:CLAUDE_CONFIG_DIR="$env:USERPROFILE\.claude-servidor"; claude
   # dentro do Claude Code: /login
   ```
5. Escreva o [`conhecimento/negocio.md`](../conhecimento/negocio.md) e ajuste o [`manual-vendas`](../conhecimento/manual-vendas/).
6. Aponte `IAOPS_PLANILHA` para o seu CRM em Excel (aba `Leads`, coluna `ID`) ou troque o `estrutura/crm.py` pelo seu CRM. Para testar sem dados reais, use `exemplos/leads-exemplo.xlsx`.

## 1. Painel
```powershell
.venv\Scripts\python.exe estrutura\painel\servidor.py --usuario Dono        # papel aprovador
.venv\Scripts\python.exe estrutura\painel\servidor.py --usuario Prospector  # papel membro
.venv\Scripts\python.exe estrutura\painel\servidor.py
```
Abra http://127.0.0.1:8765, entre e instale como aplicativo (ícone na barra de endereço).

**Acesso de outro PC ou do celular:** instale o Tailscale nos aparelhos, compartilhe esta máquina com a outra pessoa e ponha `IAOPS_PAINEL_HOST=0.0.0.0` e `IAOPS_PAINEL_URL=http://100.x.y.z:8765`. Depois, num PowerShell de administrador, libere a porta só para a faixa do Tailscale:
   ```powershell
   New-NetFirewallRule -DisplayName 'IAOPS Painel (Tailscale)' -Direction Inbound -Protocol TCP -LocalPort 8765 -RemoteAddress 100.64.0.0/10 -Action Allow
   ```
   Não exponha o painel na internet aberta.

## 2. Placar e auto-melhoria
1. Rode `.venv\Scripts\python.exe estrutura\placar\coletar.py` e confira as métricas no painel (aba Placar).
2. Ajuste as metas de referência em `estrutura/placar/auto_melhoria.py` (`METAS`).
3. Teste a revisão sem gravar nada: `.venv\Scripts\python.exe estrutura\placar\auto_melhoria.py semanal --seco`.
4. Copie as skills de `.claude/skills/` (já estão no lugar se você abrir o Claude Code na raiz do repositório). Proposta estrutural aprovada: no Claude Code, `/aplicar P-0001`.

## 3. Carteiro (WhatsApp)
1. **Perfis:** no Chrome, crie um perfil por número (foto > Adicionar > Continuar sem uma conta). Sem login do Google e sem outras extensões. Em cada um:
   - abra `web.whatsapp.com` e leia o QR Code;
   - silencie o site (botão direito na aba > Silenciar site);
   - `chrome://settings/performance` > "Sempre manter estes sites ativos" > `web.whatsapp.com`.
2. Veja a pasta de cada perfil em `chrome://version` ("Caminho do perfil") e ponha em `IAOPS_PERFIS_CHROME`.
3. **Extensão**, em cada perfil: `chrome://extensions` > Modo do desenvolvedor > Carregar sem compactação > pasta `extensao-carteiro`. Nas opções: o nome do número (P1, P2...), o `IAOPS_CARTEIRO_TOKEN`, o horário permitido e o modo **Diagnóstico**.
4. Suba o receptor (`.venv\Scripts\python.exe estrutura\carteiro\receptor.py`) e veja no console da página (F12) a linha `[IA Ops Carteiro] seletores encontrados`. Todos os contadores precisam ser maiores que zero. Se algum vier zero, o WhatsApp mudou a página: ajuste o `SELETORES` no `content.js`.
5. Troque para o modo **Normal**. Teste: mande "Oi, vou pensar" de outro celular para um número ligado a um lead de teste. Em até 5 min a resposta sugerida aparece em Hoje e a campainha toca.
6. **Carga inicial (opcional):** modo **Carga inicial** na extensão, depois `carga_inicial.py preparar`, leia `estrutura/dados/carga/relatorio-conferencia.md` e só então `carga_inicial.py aplicar`.

## 4. Entrega (Google)
1. **Google Ads:** na conta de administrador (MCC), Ferramentas > Scripts > novo script > cole `google/coleta-mcc.js`. Ponha o rótulo `IAOPS-Cliente` nas contas dos clientes. Rode em **Visualizar** primeiro; depois agende diariamente às 5h.
2. **Apps Script:** crie uma planilha "IAOPS · Vigia" > Extensões > Apps Script > cole `google/alarmes.gs`. Em Configurações do projeto > Propriedades do script: `DISCORD_WEBHOOK`, `PAINEL_URL`, `SEGREDO_PC` (= `IAOPS_VIGIA_SEGREDO`) e `EMAIL_DONO`. Acionadores: `checarAlarmes` diário às 6h, `checarPC` a cada 15 min, `checarFerramentas` diário às 8h, `exportarAgenda` a cada 15 min. Implante como aplicativo da web e ponha a URL em `IAOPS_VIGIA_URL`.
3. Aponte `IAOPS_DADOS_CLIENTES` para a pasta `IAOPS-Dados-Clientes` do Drive sincronizado.
4. Cliente novo: no Claude Code, `/cliente-novo [nome]` cria `clientes/[nome]/cerebro.md` a partir do modelo.

## 5. Reunião
1. Instale com `-Transcricao`. Sem placa NVIDIA: `IAOPS_WHISPER_DEVICE=cpu` (e, se ficar lento, `IAOPS_WHISPER_MODELO=small`).
2. **OBS:** Configurações > Saída > Gravação > formato **MKV**, faixas de áudio **1 e 2**. Em Áudio avançado: microfone só na faixa 1; captura do áudio do navegador só na faixa 2. Pasta de gravação = `IAOPS_GRAVACOES`.
3. O título do evento na agenda precisa ter o nome da empresa do lead. A agenda chega pelo `iaops-agenda.csv` do Apps Script (ou por `IAOPS_AGENDA_ICS`). **Não deixe a agenda pública.**
4. Teste: grave 1 minuto falando nas duas faixas e espere a tarefa "Gravação" (ou rode `processar_gravacao.py`).

## 6. Sistema (PC sempre ligado, backup, tarefas)
1. `powershell -ExecutionPolicy Bypass -File estrutura\sistema\pc-sempre-ligado.ps1` (energia e Windows Update fora do horário de trabalho).
2. Na BIOS, ligue "Restore on AC power loss" se quiser que o PC volte sozinho depois de uma queda de energia.
3. Ponha `IAOPS_BACKUP_DESTINO` numa pasta sincronizada (Google Drive, OneDrive).
4. Crie todas as tarefas: `.\instalar.ps1 -Tarefas`. Confira em Agendador de Tarefas > Biblioteca > IAOPS.
5. Reinicie o PC e veja o **Mapa da estrutura** no painel: tudo precisa estar "ok".
