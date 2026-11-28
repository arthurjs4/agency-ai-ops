# Contributing / Como contribuir

Thanks for your interest! Issues and pull requests are welcome, in English or Portuguese.
Obrigado pelo interesse! Issues e pull requests são bem-vindos, em português ou inglês.

## Before you open a pull request / Antes do pull request
1. Open an issue first for anything bigger than a small fix, so we can agree on the approach.
2. Keep the principles: **the AI never sends a message on its own**, structural changes need a human approval, the team chat table is never read by AI context code, and secrets never live in the repository.
3. Prefer the Python standard library. A new dependency needs a reason in the PR description.
4. One file per job. Keep functions small and named in plain words.
5. Add or update a test in `estrutura/testes/`. Tests must run without WhatsApp, GPU, network or API keys (mock them).
6. Run the suite:
   ```powershell
   .venv\Scripts\python.exe -m unittest discover -s estrutura\testes -v
   ```
7. Never commit real data: leads, client names, phone numbers, spreadsheets, recordings, keys. The `.gitignore` helps, but check your diff.

## Style / Estilo
- Code, comments and prompts are in Brazilian Portuguese today. New code may follow the language of the file you are editing.
- User-facing texts: short sentences, plain words.
- Commits: imperative mood, one subject per commit (`carteiro: reconhece menu numérico como robô`).

## Good first issues / Boas primeiras contribuições
- A `crm.py` adapter for Google Sheets, HubSpot or Pipedrive.
- A `campainha.py` adapter for Slack or Telegram.
- Linux/macOS versions of the scheduler and backup scripts.
- English translations of the prompts in `estrutura/placar/prompts/`.
