<div align="center">

<img src="docs/img/capa.png" alt="Agency AI Ops" width="100%">

# Agency AI Ops

**Um sistema operacional com IA para agências pequenas: lê o WhatsApp, escreve cada resposta, vigia as contas de anúncio dos clientes, transcreve as reuniões de venda e se melhora toda semana. Tudo o que sai passa por uma pessoa.**

![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Claude](https://img.shields.io/badge/Claude-Haiku%20%C2%B7%20Sonnet%20%C2%B7%20Opus-D97757)
![Plataforma](https://img.shields.io/badge/plataforma-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![Testes](https://img.shields.io/badge/testes-26%20passando-2EA44F)
![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-blue)

[English](README.md) · [Arquitetura](docs/ARQUITETURA.md) · [Instalação](docs/INSTALACAO.md) · [Adaptar ao seu negócio](docs/ADAPTAR.md)

</div>

---

## Por que existe

Uma agência de duas pessoas perdia horas por dia no mesmo ciclo: abrir o WhatsApp, ler 40 conversas, descobrir quem é robô, quem disse sim, quem perguntou o preço, escrever a resposta, atualizar a planilha, lembrar do follow-up, olhar o Google Ads do cliente, escrever o relatório de segunda e anotar a reunião de venda.

O Agency AI Ops roda esse ciclo num PC sempre ligado. Ele **lê** tudo, **decide o que importa**, **escreve** a próxima mensagem com o histórico inteiro e põe num painel com um botão. O dono lê, ajusta se precisar e envia. A IA nunca envia nada sozinha.

É uma **base pronta (shell)**: o código, o instalador e o motor de auto-melhoria são genéricos. A sua oferta, o seu funil, o seu manual de vendas e as suas regras ficam em arquivos Markdown que você escreve.

## O que ele faz

| Módulo | O que faz | Roda em |
|---|---|---|
| **Painel** (`estrutura/painel`) | O único lugar de trabalho: *Hoje* (respostas prontas, follow-ups do dia), *Aprovações*, *Leads*, *Placar*, *Perguntar ao Claude*, chat privado da equipe e o mapa de saúde de cada peça. Instala como aplicativo (PWA), com login e papéis. | Servidor HTTP da biblioteca padrão do Python |
| **Carteiro** (`extensao-carteiro` + `estrutura/carteiro`) | Uma extensão do Chrome **só de leitura** lê o WhatsApp Web (um perfil do navegador por número). Um receptor local grava cada mensagem. A cada minuto: transcreve áudios, reconhece robôs e menus, respostas automáticas, pedidos de "pare" e aceites por 👍, espera 3 minutos para juntar mensagens seguidas e faz **uma** chamada ao Claude por lead. | Chrome MV3 + Python |
| **Plano B** (`plano_b_failover.py`) | Porta única para toda chamada de IA. Usa primeiro a assinatura do Claude Code (`claude -p`); se ela travar no limite ou cair, passa para a API da Anthropic com teto mensal e aviso no Discord. | Claude Code + SDK da Anthropic |
| **Placar e auto-melhoria** (`estrutura/placar`) | Coleta as métricas do funil, acha o elo mais fraco, roda testes campeã/desafiante (70/30) julgados por Monte Carlo com distribuição Beta e amostra mínima, aprende "instintos" com as correções humanas e abre no máximo 3 propostas por semana. **Só o dono aprova.** | Python + Claude (semanal e mensal) |
| **Entrega aos clientes** (`google/` + `estrutura/entrega`) | Script na conta de administrador (MCC) do Google Ads exporta cada conta (GAQL) para o Drive e aplica ações da fila com trava de ±10% na verba. Alarmes no Apps Script (14+ regras), vigia do PC, exportação da agenda, checador de anúncios (limites de RSA, riscos de política, CSV do Ads Editor), níveis de autonomia por cliente e rascunho do relatório de segunda. | Google Ads Scripts, Apps Script, Python |
| **Gravação de reunião** (`estrutura/reuniao`) | O OBS grava a call com 2 faixas de áudio (você e o lead). O `faster-whisper` transcreve na placa de vídeo, identifica quem fala pela faixa, acha o lead pela agenda e escreve notas, objeções e o follow-up. | OBS + faster-whisper (CUDA ou CPU) |
| **Ajuda na prospecção** (`prospeccao`) | Nota de 0 a 100, sem custo, da chance de uma empresa pertencer a uma comunidade-alvo, pelo idioma das avaliações e pela origem dos sobrenomes. Vem com um exemplo pronto (comunidade brasileira no exterior, grafia portuguesa x espanhola). | Python puro |
| **Sistema** (`estrutura/sistema`) | Mantém o PC ligado, cria todas as tarefas agendadas, faz espelho e ZIP diário do backup numa pasta sincronizada do Drive com 30 dias de retenção e avisa um vigia externo que o PC está vivo. | PowerShell + Python |

## Arquitetura

O diagrama completo está no [README em inglês](README.md#architecture) e em [docs/ARQUITETURA.md](docs/ARQUITETURA.md).

Em uma frase: o WhatsApp Web e o Google mandam dados para um banco SQLite local; scripts curtos decidem o que precisa de IA; uma porta única chama o Claude (assinatura primeiro, API como reserva); tudo chega pronto ao painel, onde uma pessoa aprova.

## Princípios

- **Quem envia é a pessoa.** A IA lê, classifica e escreve. Toda mensagem, mudança de verba e mudança de regra passa por alguém. Leitura com pouca confiança chega marcada "CONFIRA".
- **Token só onde precisa de julgamento.** Robôs, menus, respostas automáticas, reações e "pare" são tratados por regra, com custo zero. Follow-ups já escritos são reaproveitados. As respostas saem em lote por lead.
- **Auto-melhoria com freio.** Mudança só com dado (amostra mínima), com correções humanas repetidas ou com um "isso é regra" do dono. Mudança pequena entra dentro da autonomia; estrutural espera o dono.
- **Privacidade por padrão.** A tabela do chat da equipe nunca é lida por código que monta contexto para IA. Os segredos ficam fora do repositório. O painel só escuta no próprio PC ou numa VPN privada (Tailscale).
- **Código simples e testado.** Biblioteca padrão do Python primeiro (http.server, sqlite3), um arquivo por tarefa, 26 testes automáticos que rodam sem WhatsApp, sem placa de vídeo e sem API.

## Começo rápido

```powershell
git clone https://github.com/arthurjs4/agency-ai-ops.git
cd agency-ai-ops
powershell -ExecutionPolicy Bypass -File .\instalar.ps1
```

O instalador cria o ambiente Python, instala as dependências, cria o seu arquivo de segredos **fora** do repositório (`%USERPROFILE%\.iaops-segredos\segredos.env`) com tokens aleatórios, carrega esse arquivo e roda os testes. Depois:

1. Preencha o `segredos.env` (chave da Anthropic, webhook do Discord, caminhos). Veja o [`.env.example`](.env.example).
2. Descreva o seu negócio em [`conhecimento/negocio.md`](conhecimento/negocio.md) e o seu manual de vendas em [`conhecimento/manual-vendas/`](conhecimento/manual-vendas/).
3. Siga o [docs/INSTALACAO.md](docs/INSTALACAO.md) módulo por módulo, ou abra o Claude Code na pasta e cole a mensagem do [INSTALAR-COM-CLAUDE.md](INSTALAR-COM-CLAUDE.md): ele instala e testa cada módulo com você.

## Requisitos

- Windows 10 ou 11 (agendador, backup e navegador são scripts PowerShell; o núcleo em Python roda em qualquer sistema).
- Python 3.12, Google Chrome, ffmpeg.
- Assinatura do Claude Code e/ou chave da API da Anthropic.
- Opcional: placa NVIDIA para transcrever rápido (`IAOPS_WHISPER_DEVICE=cpu` funciona sem ela, mais devagar), OBS Studio, conta de administrador do Google Ads (MCC), Tailscale, um servidor no Discord.

## Testes

```powershell
.venv\Scripts\python.exe -m unittest discover -s estrutura\testes -v
```

## Avisos importantes

- **WhatsApp.** Ler o seu próprio WhatsApp Web por uma extensão não é uma integração oficial e pode quebrar quando o WhatsApp mudar a página. A extensão só lê: nunca envia, nunca clica em enviar e nunca automatiza conversa. Para envio garantido ou em escala, use a plataforma oficial do WhatsApp Business. Você é responsável por seguir os termos do WhatsApp e as leis de privacidade (como a LGPD) que valem para os seus contatos.
- **Google Ads.** Rode o script da MCC primeiro em modo de visualização. As ações da fila mudam no máximo 10% de uma verba por vez; campanha, oferta e verba total ficam sempre com uma pessoa.
- **Sem vínculo** com Anthropic, Meta, Google, OBS ou Tailscale.

## Contribuir

Issues e pull requests são bem-vindos. Leia o [CONTRIBUTING.md](CONTRIBUTING.md) e o [Código de Conduta](CODE_OF_CONDUCT.md). Falhas de segurança: veja o [SECURITY.md](SECURITY.md).

## Licença

[MIT](LICENSE).
