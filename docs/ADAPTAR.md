# Adaptar ao seu negócio

O Agency AI Ops nasceu numa agência de marketing que prospecta pelo WhatsApp, manda um vídeo personalizado e fecha numa reunião. O código não depende disso. Você muda o comportamento por arquivos de texto, quase sempre sem mexer no Python.

## O que você muda sem programar

| Arquivo | O que define |
|---|---|
| `conhecimento/negocio.md` | o que você vende, para quem, o funil, as regras e as táticas proibidas. Todos os prompts leem este arquivo. |
| `conhecimento/manual-vendas/` | como responder em cada situação (preço, "vou pensar", "manda por e-mail", sumiu...). Um arquivo por situação, com um índice. |
| `clientes/_modelo/cerebro.md` | o modelo do "cérebro" de cada cliente: serviços, provas, o que não pode prometer, tom, autonomia. |
| `estrutura/placar/prompts/semanal.md` e `mensal.md` | o que a auto-melhoria pode e não pode propor. |
| `.claude/skills/*/SKILL.md` | o passo a passo de cada skill (relatório, anúncios, cliente novo, aplicar proposta). |
| `segredos.env` | caminhos, horários, teto de gasto, quem aprova. |

## O que você muda com pouco código

| Quero... | Mexa em |
|---|---|
| usar HubSpot, Pipedrive, Notion ou Google Sheets em vez de Excel | `estrutura/crm.py` (duas funções: `linhas()` e `atualizar()`) e `estrutura/carteiro/leads.py` |
| outro canal de aviso (Slack, Telegram, e-mail) | `estrutura/campainha.py` (uma função: `tocar()`) |
| outras métricas no placar | `estrutura/placar/coletar.py` e `METAS` em `auto_melhoria.py` |
| outros sinais de robô, resposta automática ou "pare" | regexes `ROBO`, `AUTOMATICA` e `PARE` em `estrutura/carteiro/processar.py` |
| outra comunidade-alvo na prospecção | listas de sobrenomes, nomes e palavras em `prospeccao/afinidade_comunidade.py` |
| outro idioma | os textos `SISTEMA` dos scripts, os prompts e o `conhecimento/` |
| outros fusos | `FUSO_UF` em `processar.py` |
| outra rede de anúncios | troque `google/coleta-mcc.js` por um exportador que grave os mesmos CSVs |

## Exemplos de uso fora de agência
- **Clínica ou consultório:** o carteiro separa confirmação de consulta, remarcação e dúvida; o manual de vendas vira o manual de atendimento.
- **Corretor de seguros ou imóveis:** lead que respondeu ganha resposta pronta com o histórico; a reunião gravada vira proposta.
- **Infoprodutor:** o placar mede o funil de mensagens e testa duas versões da abordagem com amostra mínima.

## Regras que valem a pena manter
1. A IA não envia nada sozinha.
2. Toda mudança estrutural passa por uma pessoa.
3. O chat da equipe nunca vira contexto de IA.
4. Segredo fora do repositório.
