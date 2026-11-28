# Security policy / Política de segurança

## Reporting a vulnerability / Como relatar uma falha
Please **do not** open a public issue for security problems. Use GitHub's private reporting instead: **Security > Report a vulnerability** on this repository. Include what you found, how to reproduce it and the impact. You will get an answer within 7 days.

Por favor, **não** abra issue pública para falhas de segurança. Use o relato privado do GitHub: **Security > Report a vulnerability** neste repositório.

## Supported versions / Versões com suporte
Only the latest release on the `main` branch receives fixes.

## How the project protects your data / Como o projeto protege os seus dados
- Secrets live in `%USERPROFILE%\.iaops-segredos\segredos.env`, outside the repository, with the folder restricted to your Windows user. The loader prints variable names, never values.
- The WhatsApp receiver listens on `127.0.0.1` only and requires a random token on every request.
- The panel uses PBKDF2 password hashes and HMAC-signed, `HttpOnly`, `SameSite=Strict` cookies. It listens on localhost by default; remote access is meant to go through a private VPN (Tailscale) with a firewall rule limited to its address range.
- The panel serves static files only from its own folder (path traversal is tested).
- The team chat table is never read by code that builds AI context (tested).
- The browser extension only reads. It has no code path that types or sends messages.
- Google Ads actions are capped at ±10% of a budget per change and respect preview mode.

## Your responsibility / A sua parte
- Never commit `segredos.env`, spreadsheets with leads, recordings or client data.
- Rotate the tokens (`IAOPS_CARTEIRO_TOKEN`, `IAOPS_PAINEL_SEGREDO`, `IAOPS_VIGIA_SEGREDO`) if you think they leaked.
- Follow WhatsApp's terms and the privacy laws that apply to your contacts (LGPD, GDPR, CCPA).
