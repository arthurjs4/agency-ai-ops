---
name: relatorio-segunda
description: "Escreve o relatório de segunda de cada cliente da agência (cerca de 10 linhas para WhatsApp, em português), com os números calculados por script e 3 linhas de interpretação, terminando com 'quantos viraram cliente?'. O dono revisa e envia. Use toda segunda de manhã ou quando o dono pedir o relatório de um cliente."
---

# /relatorio-segunda · relatório semanal do cliente

Pasta de trabalho: a raiz do repositório. Português do Brasil, sem travessão. O Claude escreve; o dono revisa em até 5 minutos e envia pelo número **principal** (D7).

Para cada cliente em `clientes\*\cerebro.md` (ou só o pedido):
1. **Números (script, sem IA):** `venv\Scripts\python.exe -I estrutura\entrega\relatorio_numeros.py [conta]`. Se vier `"sem_dados": true`, avise e pare para esse cliente.
2. **Leia** do cérebro: o porquê do número de clientes (palavras dele), o custo por contato máximo e o registro de aprendizados. Do banco: as ações da semana (`acao_automatica`, ações aplicadas) pela Central de alertas ou por `estrutura\dados\iaops.db`.
3. **Escreva** a mensagem, com cerca de 10 linhas:
   - linha 1: "[Nome], seu resumo da semana ([período])";
   - contatos que o anúncio trouxe (ligações, WhatsApp, formulários) e o custo por contato, contra a semana anterior;
   - "O que a IA viu": 1 linha;
   - "O que fizemos": 1 a 2 linhas, inclusive as pequenas decisões automáticas;
   - "O que vem esta semana": 1 linha;
   - **semana ruim é dita sem rodeio**, com o que muda;
   - última linha, sempre: "Dos [N] contatos da semana, quantos viraram cliente?".
4. **Regras:**
   - só números do script; nada inventado;
   - sem sigla (custo por contato, não CPA);
   - sem promessa de posição;
   - cite o porquê dele quando couber.
5. **Gravar** como sugestão no painel, para o dono revisar e enviar: `venv\Scripts\python.exe -I estrutura\entrega\sugerir.py "[conta ou nome]" "[texto]"`. Se esse script não existir ainda, entregue o texto na conversa.
6. **Quando o cliente responder "quantos viraram cliente"**, registre a resposta no cérebro, no registro de aprendizados (data, contatos, clientes). Com o tempo, isso volta ao Google como conversão offline, e o anúncio passa a otimizar por cliente real.
