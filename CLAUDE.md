# Agency AI Ops · instruções para o Claude Code

Responda em português do Brasil, com frases curtas.

- Antes de mudar qualquer coisa, leia `docs/ARQUITETURA.md` e o `conhecimento/negocio.md` do usuário.
- **A IA nunca envia mensagem** no WhatsApp nem em outro canal. Ela escreve; uma pessoa envia.
- **Nunca leia a tabela `chat`** do banco nem use conversas da equipe como contexto.
- Nunca mostre o valor de chaves ou tokens; fale só o nome da variável. Segredos ficam em `%USERPROFILE%\.iaops-segredos\segredos.env`.
- Toda chamada de IA no código passa por `estrutura/plano_b_failover.py` (`pedir()`), nunca direto pelo SDK.
- Caminhos e nomes do negócio vêm de `estrutura/config.py` (variáveis `IAOPS_*`). Não escreva caminho fixo no código.
- Mudança estrutural só com proposta aprovada pelo aprovador (skill `/aplicar`).
- Google Ads: sempre em modo de visualização primeiro; nunca mais de 10% de uma verba por mudança.
- Depois de mudar código, rode `.venv\Scripts\python.exe -m unittest discover -s estrutura\testes`.
