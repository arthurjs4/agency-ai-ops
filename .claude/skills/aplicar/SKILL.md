---
name: aplicar
description: "Aplica propostas aprovadas da auto-melhoria da agência (P-0001, P-0002...) na sessão do dono: lê o arquivo da proposta, faz cópia de segurança, aplica, roda os testes, marca como aplicada e, se mexeu em guia, agente, skill ou kit-tools, gera o ZIP do prospector. Use quando o dono digitar /aplicar P-00xx, 'aplicar P-00xx' ou 'aplicar as aprovadas'."
---

# /aplicar · aplicar propostas aprovadas

Pasta de trabalho: a raiz do repositório. Português do Brasil, sem travessão. Só aplique proposta com status **aprovada** (o dono aprovou no painel). Status diferente: diga qual é e pare.

1. **Achar:**
   - "aplicar as aprovadas": `venv\Scripts\python.exe -I estrutura\placar\cli.py aprovadas` lista as aprovadas.
   - Senão, use só a proposta citada.
   - Leia o arquivo de cada uma (`estrutura\propostas\P-00xx.md`).
2. **Conferir antes de mexer.** Para cada proposta, confirme três coisas:
   - os arquivos citados existem;
   - a mudança não contradiz as regras de `conhecimento\manual-vendas\00-regras-negocio.md` nem as decisões em `estrutura\dados\diario-de-decisoes.md`;
   - os títulos que os agentes usam (`.claude\titulos-que-os-agentes-usam.md`) continuam existindo depois da mudança.

   Se houver conflito, explique ao dono em 3 linhas e pergunte. Não aplique.
3. **Cópia de segurança:** copie cada arquivo que vai mudar para `[base]\_arquivo\propostas\P-00xx\` (nunca dentro de `bases\`). Se houver histórico de versões (git local da estrutura), faça um commit antes, com a mensagem "antes de P-00xx".
4. **Aplicar** a mudança como descrita: com Edit, mudança mínima e exatamente o que foi aprovado. Se a proposta disser "a IA redige a regra" (vinda de correções), redija a regra a partir das correções listadas no arquivo, mostre ao dono e só grave com o ok dele.
5. **Testar:**
   - o teste descrito na proposta;
   - `venv\Scripts\python.exe -m unittest discover -s estrutura\testes` quando mexer em `estrutura\`;
   - para agente ou skill, o teste do módulo correspondente em `8-pacote-instalacao\0x-...\INSTALAR.md`.

   Falhou: volte a cópia do passo 3, avise e pare.
6. **Registrar:** `venv\Scripts\python.exe -I estrutura\placar\cli.py aplicada P-00xx` e uma linha em `estrutura\dados\diario-de-decisoes.md` ("AAAA-MM-DD: aplicada P-00xx, [o que mudou em 1 linha]").
7. **Prospector:** se mudou guia, base, `kit-tools`, agente ou skill, rode `venv\Scripts\python.exe -I [script de pacote do time, se houver]` e avise que o ZIP está pronto.
8. **Responder** em até 5 linhas: o que foi aplicado, o resultado dos testes, o ZIP (se houver) e o que o placar vai medir a partir de agora.
