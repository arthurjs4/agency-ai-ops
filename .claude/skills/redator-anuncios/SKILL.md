---
name: redator-anuncios
description: "Escreve anúncios responsivos de pesquisa do Google para um cliente da agência (15 títulos de até 30 caracteres, 4 descrições de até 90, caminhos, extensões, palavras negativas e o texto da página de destino), em português, inglês ou nos dois, conforme o cérebro; confere limites e riscos de política por script e gera o CSV do Google Ads Editor. Use para anúncio novo, teste A/B ou quando o vigia apontar força do anúncio 'ruim'."
---

# /redator-anuncios · anúncios e testes

Pasta de trabalho: a raiz do repositório. Português do Brasil na conversa, sem travessão.

1. **Ler:** `clientes\[cliente]\cerebro.md` (serviços, diferenciais com prova, o que não pode ser prometido, idioma dos anúncios, tom), os termos de busca que trouxeram contato (`estrutura\entrega\relatorio_numeros.py [conta]`) e o que os concorrentes rodam (Central de Transparência na ficha do lead). Do manual de vendas, só `conhecimento\manual-vendas\00-regras-negocio.md`: clareza, especificidade, prova vence promessa.
2. **Escrever** por grupo de anúncios (um por serviço e idioma):
   - 15 títulos, com o serviço, a cidade, o diferencial com prova, a chamada para ação e, em português, "atendimento em português";
   - 4 descrições;
   - 2 caminhos;
   - frases de destaque;
   - links de site;
   - extensão de ligação;
   - de 10 a 20 palavras negativas.

   Grupos em português e em inglês são separados: quem busca "contador brasileiro" é exatamente o público.
3. **Conferir por script:** grave o anúncio em JSON e rode `venv\Scripts\python.exe -I estrutura\entrega\checar_anuncio.py [arquivo.json] --csv [saida.csv]`. Corrija até dar `"ok": true`.
4. **Testes honestos com verba pequena:**
   - uma mudança grande por vez (o ângulo da oferta, não uma vírgula);
   - use os "Experimentos" do Google;
   - veredito só com dado mínimo: 4 semanas ou 30 contatos.

   Diga isso ao dono quando ele pedir um teste.
5. **Entregar:**
   - o CSV para o Google Ads Editor;
   - o resumo de 5 linhas: grupos, idioma, o ângulo de cada um e o que será medido;
   - a nota da autonomia: anúncio novo é decisão estrutural, então o dono importa no Editor e publica. A IA não sobe anúncio sozinha.
6. **Registrar** no cérebro, no registro de aprendizados: data, o que foi testado e por quê.
