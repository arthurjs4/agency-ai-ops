---
name: cliente-novo
description: "Cria o cérebro de um cliente que acabou de fechar com a agência ('fechou a X', /cliente-novo [lead]): junta a ficha, o Mapa do Google, as notas da reunião e a proposta, pergunta só o que faltar, calcula o custo por contato máximo, monta o checklist de acessos e medição e a linha da aba Config do vigia. Use logo depois do fechamento."
---

# /cliente-novo · cérebro do cliente

Pasta de trabalho: a raiz do repositório. Português do Brasil, sem travessão. Nunca dado pessoal dos clientes do cliente.

1. **Ler**, numa resposta só, da pasta do lead (`[leads]\[lead]\`): `00-ficha.json`, `03-perfil-decisor.md`, `06-mapa-do-google\` (versão pós-reunião, se houver), `07-reuniao.md`, as notas da reunião (módulo 06), `05-agendamento.md` (formulário) e a proposta aceita. Leia também o modelo `clientes\_modelo\cerebro.md`.
2. **Criar** `clientes\[nome-curto]\cerebro.md` a partir do modelo, preenchendo tudo que os arquivos trazem (com a fonte entre parênteses). Comece com `autonomia: 0`.
3. **Perguntar ao dono só o que faltar**, numa mensagem: verba mensal combinada, serviços a priorizar, horário de atendimento, ID da conta do Google Ads (se já existir) e taxa de fechamento dele, se não apareceu na reunião.
4. **Custo por contato máximo:** valor do cliente × taxa de fechamento ÷ 1,3 (margem de segurança). Mostre a conta. Sem a taxa, deixe "a confirmar" e use 20% como hipótese marcada.
5. **Google Verified:** diga se é elegível (tax: sim; seguros: só FL e CA) e se entra no plano.
6. **Idioma dos anúncios (D6):** pelo volume de busca em português e em inglês na cidade (da ficha), pelo público que ele atende e pela equipe, decida pt, en ou pt+en, com o motivo. Revisão em 30 dias.
7. **Linha da aba Config** da planilha "IAOPS · Vigia": entregue pronta para colar (conta | cliente | custo_contato_max | verba_mensal | hora_inicio | hora_fim | idioma | autonomia | temporada | email_alerta).
8. **Painel:** `venv\Scripts\python.exe -I estrutura\placar\cli.py diario "cliente novo: [nome], verba [x], custo por contato máximo [y]"`.
9. **Responder** em até 8 linhas: o que foi preenchido, o que falta, o checklist de acessos e medição (o anúncio só sobe com medição testada) e o próximo passo: onboarding no dia seguinte e algo visível em 48 h.
