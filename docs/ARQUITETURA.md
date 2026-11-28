# Arquitetura

## Visão geral

Tudo roda num PC com Windows que fica ligado. O Google (Ads e Apps Script) grava dados numa pasta do Drive que o PC sincroniza. Um banco SQLite local (`estrutura/dados/iaops.db`) junta o que chega. Scripts curtos, agendados no Windows, decidem o que precisa de IA e chamam o Claude por uma porta única. O resultado aparece no painel, onde uma pessoa aprova, ajusta e envia.

```mermaid
flowchart TB
    subgraph Entradas
        WA["WhatsApp Web<br/>(extensão só de leitura)"]
        GADS["Google Ads<br/>(script na MCC)"]
        CAL["Google Agenda<br/>(Apps Script)"]
        OBS["OBS<br/>(gravação da call)"]
        CRM["Planilha / CRM"]
    end
    subgraph Núcleo["Núcleo (PC)"]
        REC["receptor.py"] --> DB[("iaops.db")]
        PROC["processar.py<br/>triagem + 1 chamada por lead"]
        VIG["vigia_eventos.py<br/>autonomia por cliente"]
        REU["processar_gravacao.py"]
        PLA["placar: coletar, auto_melhoria, nucleo"]
        GW{{"plano_b_failover.pedir()"}}
    end
    subgraph Saídas
        PAINEL["Painel (PWA)"]
        DIS["Campainha (Discord)"]
        BKP["Backup no Drive"]
    end
    WA --> REC
    DB --> PROC --> GW
    GADS --> DRIVE[("Drive")] --> VIG --> GW
    CAL --> DRIVE --> REU
    OBS --> REU --> GW
    CRM <--> PROC
    CRM --> PLA --> GW
    PROC & VIG & REU & PLA --> DB --> PAINEL
    PROC & VIG & PLA -.-> DIS
```

## As peças

### Porta única da IA: `estrutura/plano_b_failover.py`
Toda chamada passa por `pedir(nivel, system, prompt, setor, ...)`.

| Nível | Modelo | Para quê |
|---|---|---|
| `classificar` | Haiku | triagem, resumo curto, extração |
| `escrever` | Sonnet | resposta a lead, notas da reunião, relatório |
| `estrategia` | Opus | auto-melhoria semanal e mensal |

1. Primeiro tenta o Claude Code da assinatura (`claude -p --output-format json --model ...`), com a pasta de configuração da conta do servidor (`CLAUDE_CONFIG_DIR_SERVIDOR`).
2. Se a assinatura bater no limite ou falhar, usa a API da Anthropic, até o teto mensal (`IAOPS_PLANO_B_TETO_USD`). Liga e desliga o plano B com aviso no Discord.
3. Registra cada uso em `uso_claude.jsonl` (setor, nível, tokens, custo), que alimenta o placar.

Tarefas que não podem gastar API (como a auto-melhoria) passam `permitir_plano_b=False`.

### Carteiro (WhatsApp)
1. **Extensão** (`extensao-carteiro/`, Chrome MV3): lê a tela do WhatsApp Web a cada 20 s. Abre conversas não lidas só no horário permitido; fora dele, manda só a prévia. Toca o áudio (aba silenciada) só para o navegador carregar o arquivo. Tem os modos Normal, Diagnóstico (mostra o que cada seletor achou) e Carga inicial. Os seletores ficam no objeto `SELETORES`, no começo do `content.js`.
2. **Receptor** (`receptor.py`): escuta só em 127.0.0.1, exige o token e não grava a mesma mensagem duas vezes (hash).
3. **Processador** (`processar.py`, a cada 1 min), só com o que chegou nos últimos 2 dias:
   - áudio → transcrição;
   - robô ou menu → pausa o lead com custo zero até alguém marcar "Passei do robô";
   - resposta automática → não conta como resposta; agenda um reforço para as 10h do próximo dia útil no fuso do lead;
   - 👍/❤️ na pergunta-convite → aceite por reação;
   - "pare de mandar" → encerra no CRM, sem sugestão;
   - humano → espera 3 min, junta as mensagens e faz **uma** chamada ao Claude com o histórico, o perfil e o manual de vendas.
4. **Follow-ups do dia** (`followups_do_dia.py`, às 8h): usa o texto já escrito para cada lead; só chama a IA se ele não existir.
5. **Carga inicial** (`carga_inicial.py preparar|aplicar`): lê os últimos 60 dias, gera um relatório de conferência e só grava no CRM depois do "ok" humano.

### Placar e auto-melhoria (`estrutura/placar`)
- `coletar.py`: métricas do funil em janelas de 7 e 28 dias; uma queda de 35% vira anomalia.
- `nucleo.py`: propostas, decisões, correções, experimentos e instintos.
  - **Correções:** 3 em 60 dias (2 se for grave, 1 se o dono disser "isso é regra") disparam uma proposta. O prospector corrige fatos; tom, estratégia e regra só valem com o dono.
  - **Experimentos:** variante fixa por lead, 70% campeã e 30% desafiante; o veredito usa Monte Carlo com distribuição Beta e amostra mínima, e a desafiante para sozinha se estiver pior.
  - **Instintos:** confiança = (acertos + 1) / (usos + 2).
- `auto_melhoria.py semanal|mensal`: acha o elo mais fraco, lê só o necessário, pesquisa até 10 vezes na web com fonte e abre de 1 a 3 propostas. Teto de tokens semanal, sem plano B.
- Mudança **pequena** o servidor aplica dentro da autonomia. Mudança **estrutural** o dono aplica pela skill `/aplicar` no Claude Code.

### Entrega (`google/` + `estrutura/entrega`)
- `coleta-mcc.js`: roda às 5h em todas as contas com o rótulo `IAOPS-Cliente`; exporta para planilha e CSV; aplica as ações do `iaops-acoes.csv` com trava de ±10% por mudança; respeita o modo de visualização.
- `alarmes.gs`: mais de 14 regras de alarme às 6h, vigia do PC (`doGet` recebe o ping; alerta depois de 25 min sem sinal), vencimento de ferramentas e exportação da agenda (`exportarAgenda`, a cada 15 min, para `iaops-agenda.csv`).
- `vigia_eventos.py`: lê os CSVs e decide pelo nível de autonomia do cliente (0 = só propõe; 1 = pequenas decisões sozinha).
- `checar_anuncio.py`: limites de títulos e descrições de RSA, riscos de política e exportação para o Ads Editor.
- `relatorio_numeros.py` + skill `relatorio-segunda`: números da semana e rascunho do relatório.

### Reunião (`estrutura/reuniao`)
O OBS grava um MKV com 2 faixas (microfone e áudio do navegador). `transcrever.py` decodifica cada faixa com o ffmpeg e transcreve com `faster-whisper` (modelo `turbo`, lote 16, CUDA float16 ou CPU int8). `processar_gravacao.py` renomeia o arquivo com o nome do lead (da agenda), escreve as notas, as objeções com o minuto e o follow-up.

### Painel (`estrutura/painel`)
`ThreadingHTTPServer` da biblioteca padrão. Senhas com PBKDF2, cookie assinado com HMAC, papéis `aprovador` e `membro`. Telas: Hoje, Aprovações, Leads, Placar, Perguntas (o Claude responde em segundo plano, com o nível escolhido pelo assunto), Conhecimento, Chat e Mapa da estrutura. Escuta em 127.0.0.1 ou, com `IAOPS_PAINEL_HOST=0.0.0.0`, na rede; nesse caso, a regra do firewall do Windows libera a porta só para a faixa do Tailscale (100.64.0.0/10).

### Sistema (`estrutura/sistema`)
`pc-sempre-ligado.ps1` (energia e horário ativo do Windows Update), `agendar-tarefas.ps1` (todas as tarefas na pasta `IAOPS\` do Agendador), `backup.py` (espelho com robocopy e ZIP diário com 30 dias de retenção, sem segredos nem arquivos que se regeneram), `ping_vigia.py`, `iniciar-whatsapp.ps1` e `rodar_skill.py` (roda uma skill do Claude Code sem ninguém olhando).

## Pasta de cada lead
A coluna `Pasta do lead` do CRM aponta para uma pasta (relativa a `IAOPS_BASE`). Os scripts leem estes arquivos quando existem; nenhum é obrigatório:

| Arquivo | Quem escreve | Quem lê |
|---|---|---|
| `01-primeira-mensagem.md` | você ou o seu agente de prospecção (com os textos de Dia 3 e Dia 5) | carteiro, follow-ups |
| `03-perfil-decisor.md` | você ou um agente de perfil (seção "Mensagens" com **Dia +1**, **Dia +4**...) | carteiro, follow-ups |
| `04-conversa.md` | o carteiro (histórico do WhatsApp) | carteiro, auto-melhoria |
| `07-reuniao.md` | a gravação de reunião (notas, objeções, follow-up) | você, auto-melhoria |

## Banco de dados
Um arquivo SQLite. Tabelas: `eventos`, `mensagens`, `sugestoes`, `correcoes`, `propostas`, `experimentos`, `atribuicoes`, `instintos`, `metricas`, `saude`, `custos`, `perguntas`, `chat`, `notas_ia`, `usuarios`.

**Regra de privacidade:** a tabela `chat` só é lida pelo painel, para mostrar às pessoas. Nenhum código que monta contexto para a IA lê essa tabela. Há um teste automático para isso.

## Agenda das tarefas

| Tarefa | Quando |
|---|---|
| Painel, Receptor, WhatsApp | ao entrar no Windows |
| Carteiro | a cada 1 min |
| Gravação | a cada 5 min |
| Vigia dos clientes | a cada 30 min |
| Ping do vigia | a cada 10 min |
| Coleta do placar | 6h |
| Follow-ups do dia | 8h |
| Backup | 3h45 |
| Relatório de segunda | segunda, 8h |
| Auto-melhoria semanal | domingo, 1h30 |
| Auto-melhoria mensal | dia 1, 1h30 |
