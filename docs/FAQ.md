# Perguntas frequentes

**Quanto custa para rodar?**
O código é grátis. A IA usa primeiro a assinatura do Claude Code que você já paga; a API só entra como reserva, com teto mensal definido por você. Extensão, receptor, painel, transcrição local, Apps Script e scripts do Google Ads não têm custo.

**A IA manda mensagem no meu WhatsApp?**
Não. A extensão só lê. A resposta aparece pronta no painel, com o link `wa.me`, e quem envia é você.

**E se o WhatsApp mudar a página?**
A extensão para de achar os elementos e o Mapa da estrutura mostra "carteiro: erro" com o que cada seletor encontrou. Basta ajustar o objeto `SELETORES` no `extensao-carteiro/content.js`. Se precisar de algo garantido, a saída é a API oficial do WhatsApp Business; o resto do sistema não muda.

**Precisa de placa de vídeo?**
Só para transcrever rápido. Sem placa, use `IAOPS_WHISPER_DEVICE=cpu`.

**Funciona no Mac ou no Linux?**
O núcleo em Python, sim. Os scripts de agendamento, energia, backup e abertura do navegador são para Windows; troque por cron/launchd e ajuste os caminhos.

**Quantos tokens a auto-melhoria gasta?**
Ela roda uma vez por semana e uma por mês, lê só o elo mais fraco, tem teto semanal de tokens e nunca usa o plano B.

**Posso ter mais de uma pessoa usando?**
Sim. O painel tem usuários com senha e dois papéis: quem aprova (um só) e membros. Para acessar de fora, use uma VPN privada como o Tailscale.

**Meus dados vão para algum servidor de vocês?**
Não existe servidor "nosso". Os dados ficam no seu PC, no seu Drive e nas chamadas que você faz ao Claude com a sua conta.
