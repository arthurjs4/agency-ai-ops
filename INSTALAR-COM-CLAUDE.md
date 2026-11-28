# Instalar com o Claude Code

Você pode instalar tudo sozinho pelo [docs/INSTALACAO.md](docs/INSTALACAO.md). Este arquivo é o caminho guiado: o Claude Code lê os guias, instala um módulo por vez, roda os testes e só segue com o seu "pode".

## Antes
1. Rode `.\instalar.ps1` uma vez e preencha o `segredos.env` que ele criar.
2. Escreva o [`conhecimento/negocio.md`](conhecimento/negocio.md). O Claude usa esse arquivo para entender a sua oferta e o seu funil.

## A mensagem para colar no Claude Code (aberto na pasta do repositório)

> Leia `README.pt-BR.md`, `docs/ARQUITETURA.md`, `docs/INSTALACAO.md` e `conhecimento/negocio.md`. Instale o Agency AI Ops **um módulo por vez**, na ordem do `docs/INSTALACAO.md`. Para cada módulo: me diga em 5 linhas o que vai fazer e o que vai precisar de mim, espere o meu "pode", faça, rode os testes e me mostre o resultado antes de seguir. Regras: nunca mostre o valor de uma chave ou token na conversa (fale só os nomes das variáveis); nunca envie mensagem no WhatsApp; no Google Ads, rode tudo primeiro em modo de visualização; não crie conta em serviço nenhum e não aceite termos por mim; se um teste falhar, pare e me explique. No fim, escreva `RESULTADO-INSTALACAO.md` com o que foi feito, o que ficou pendente e o resultado dos testes.

## O que ele vai pedir para você fazer com as próprias mãos
- Ler os QR Codes do WhatsApp em cada perfil do Chrome.
- Autorizar o script na sua conta de administrador do Google Ads e o Apps Script na sua conta Google.
- Criar as senhas do painel (`python estrutura\painel\servidor.py --usuario Dono`).
- Fazer `/login` uma vez na conta do Claude Code que roda as tarefas automáticas.
- Ligar o "voltar a ligar após queda de energia" na BIOS, se quiser o PC sempre de pé.
