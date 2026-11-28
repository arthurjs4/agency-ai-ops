<div align="center">

<img src="docs/img/capa.png" alt="Agency AI Ops" width="100%">

# Agency AI Ops

**An AI operating system for a small agency: it reads WhatsApp, drafts every reply, watches client ad accounts, transcribes sales calls and improves itself every week. A human approves everything that leaves.**

![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Claude](https://img.shields.io/badge/Claude-Haiku%20%C2%B7%20Sonnet%20%C2%B7%20Opus-D97757)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![Tests](https://img.shields.io/badge/tests-26%20passing-2EA44F)
![License](https://img.shields.io/badge/license-MIT-blue)

[Português](README.pt-BR.md) · [Architecture](docs/ARQUITETURA.md) · [Install](docs/INSTALACAO.md) · [Adapt it to your business](docs/ADAPTAR.md)

</div>

---

## Why this exists

A two-person agency was losing hours every day on the same loop: open WhatsApp, read 40 conversations, figure out who is a bot, who said yes, who asked for the price, write a reply, update the spreadsheet, remember the follow-up, check the client's Google Ads, write the Monday report, take notes after the sales call.

Agency AI Ops runs that loop on a single always-on PC. It **reads** everything, **decides what matters**, **drafts** the next message with the full history, and puts it in one panel with a button. The owner reads, edits if needed and sends. The AI never sends a message on its own.

It is a **shell**: the code, the installer and the self-improvement engine are generic. Your offer, your funnel, your sales manual and your rules live in plain Markdown files that you write.

## What it does

| Module | What it does | Runs on |
|---|---|---|
| **Panel** (`estrutura/painel`) | The single place to work: *Today* (replies ready to send, follow-ups due), *Approvals*, *Leads*, *Scoreboard*, *Ask Claude*, a private team chat and a live health map of every component. Installable as an app (PWA), with logins and roles. | Python stdlib HTTP server |
| **Mail carrier** (`extensao-carteiro` + `estrutura/carteiro`) | A **read-only** Chrome extension reads WhatsApp Web (one browser profile per number). A local receiver stores every message. Every minute it transcribes voice notes, detects bots and phone menus, auto-replies, "stop" requests and 👍 acceptances, waits 3 minutes to group messages, and makes **one** Claude call per lead. | Chrome MV3 + Python |
| **Plan B failover** (`plano_b_failover.py`) | One gateway for every AI call. Uses the Claude Code subscription first (`claude -p`); if it is rate limited or down, falls back to the Anthropic API with a monthly cap and a Discord alert. | Claude Code CLI + Anthropic SDK |
| **Scoreboard and self-improvement** (`estrutura/placar`) | Collects funnel metrics, finds the weakest link, runs champion/challenger tests (70/30) judged with a Beta Monte Carlo verdict and a minimum sample, learns "instincts" from human corrections and opens at most 3 proposals per week. **Only the owner approves.** | Python + Claude (weekly/monthly) |
| **Client delivery** (`google/` + `estrutura/entrega`) | A Google Ads MCC script exports every client account (GAQL) to Drive and applies queued actions with a ±10% budget guard. Apps Script alarms (14+ rules), a PC watchdog, a calendar export, an ad copy checker (RSA limits, policy risks, Ads Editor CSV), autonomy levels per client and a Monday report draft. | Google Ads Scripts, Apps Script, Python |
| **Sales call recorder** (`estrutura/reuniao`) | OBS records the call with 2 audio tracks (you and the lead). `faster-whisper` transcribes on the GPU, labels the speaker by track, finds the lead from the calendar and writes notes, objections and a follow-up draft. | OBS + faster-whisper (CUDA or CPU) |
| **Prospecting helper** (`prospeccao`) | A zero-cost score (0 to 100) of how likely a business belongs to a target community, from review language and surname origin. Ships with a working example (Brazilian community abroad, Portuguese vs Spanish spelling). | Pure Python |
| **System** (`estrutura/sistema`) | Keeps the PC on, creates every scheduled task, mirrors and zips backups to a synced Drive folder with 30-day retention, and pings an external watchdog. | PowerShell + Python |

## Architecture

```mermaid
flowchart LR
    subgraph PC["Always-on PC (Windows)"]
        WA["WhatsApp Web<br/>3 Chrome profiles<br/>+ read-only extension"] -->|messages| REC["Receiver<br/>127.0.0.1 + token"]
        REC --> DB[("SQLite<br/>iaops.db")]
        DB --> PROC["Processor<br/>every 1 min"]
        PROC -->|1 call per lead| GW{{"AI gateway<br/>Plan B failover"}}
        GW -->|1st| CC["Claude Code<br/>subscription"]
        GW -->|fallback| API["Anthropic API<br/>monthly cap"]
        PROC --> DB
        DB --> PANEL["Panel<br/>PWA + logins"]
        OBS["OBS<br/>2-track recording"] --> WHI["faster-whisper"] --> GW
        SCORE["Scoreboard<br/>+ self-improvement"] --> DB
        SCORE --> GW
    end
    subgraph Google
        ADS["Google Ads MCC script"] --> DRIVE[("Drive folder<br/>CSV")]
        APPS["Apps Script<br/>alarms + calendar"] --> DRIVE
    end
    DRIVE <-->|sync| PC
    PANEL -->|"approve / edit / send"| OWNER(("Owner"))
    PROC -.->|bell| DISCORD["Discord webhook"]
    APPS -.->|"PC is down"| DISCORD
```

More detail in [docs/ARQUITETURA.md](docs/ARQUITETURA.md).

## Design principles

- **The human sends.** The AI reads, classifies and drafts. Every outgoing message, budget change and rule change goes through a person. Low-confidence reads come flagged "CHECK".
- **Tokens only where judgment is needed.** Bots, menus, auto-replies, reactions and "stop" requests are handled by rules at zero cost. Pre-written follow-ups are reused. Replies are batched per lead.
- **Self-improvement with brakes.** Changes need data (minimum sample), a human correction count, or an explicit "this is a rule". Small changes apply inside an autonomy budget; structural ones wait for the owner.
- **Privacy by default.** The team chat table is never read by any code that builds AI context. Secrets live outside the repository. The panel listens on localhost or a private VPN (Tailscale) only.
- **Boring, testable code.** Python standard library first (http.server, sqlite3), one file per job, 26 automated tests that run without WhatsApp, GPU or API.

## Quick start

```powershell
git clone https://github.com/arthurjs4/agency-ai-ops.git
cd agency-ai-ops
powershell -ExecutionPolicy Bypass -File .\instalar.ps1
```

The installer creates the virtual environment, installs the dependencies, creates your secrets file **outside** the repository (`%USERPROFILE%\.iaops-segredos\segredos.env`) with random tokens, loads it and runs the tests. Then:

1. Fill in `segredos.env` (Anthropic key, Discord webhook, paths). See [`.env.example`](.env.example).
2. Describe your business in [`conhecimento/negocio.md`](conhecimento/negocio.md) and your sales manual in [`conhecimento/manual-vendas/`](conhecimento/manual-vendas/).
3. Follow [docs/INSTALACAO.md](docs/INSTALACAO.md) module by module, or open Claude Code in the folder and paste the prompt from [INSTALAR-COM-CLAUDE.md](INSTALAR-COM-CLAUDE.md) so it installs and tests each module with you.

## Requirements

- Windows 10 or 11 (the scheduler, backup and browser scripts are PowerShell; the Python core is cross-platform).
- Python 3.12, Google Chrome, ffmpeg.
- A Claude Code subscription and/or an Anthropic API key.
- Optional: an NVIDIA GPU for fast transcription (`IAOPS_WHISPER_DEVICE=cpu` works without one, slower), OBS Studio, a Google Ads manager account (MCC), Tailscale, a Discord server.

## Run the tests

```powershell
.venv\Scripts\python.exe -m unittest discover -s estrutura\testes -v
```

They cover the full WhatsApp flow (bot, auto-reply, reaction, human, with exactly one AI call), the receiver token, the panel (login, roles, path traversal, the private chat never reaching the AI), the scoreboard (correction thresholds, experiments, approvals) and the call recorder.

## Project layout

```
agency-ai-ops/
├── estrutura/            Python core: db, config, AI gateway, panel, carrier, scoreboard, delivery, recorder, system
├── extensao-carteiro/    Chrome MV3 extension (read-only WhatsApp Web reader)
├── google/               Google Ads MCC script and Apps Script (alarms, watchdog, calendar export)
├── prospeccao/           Community affinity score (example: Brazilian community abroad)
├── conhecimento/         YOUR business description and sales manual (templates)
├── clientes/_modelo/     Template of a client "brain" file
├── .claude/skills/       Claude Code skills: apply proposal, new client, Monday report, ad writer
├── exemplos/             Fictitious spreadsheet to try everything locally
└── docs/                 Architecture, install, modules, adapting, FAQ
```

The code, comments and prompts are in Brazilian Portuguese, because that is the language of the team that built it. The structure is language-agnostic: translate the prompts in `estrutura/placar/prompts/`, `conhecimento/` and the `SISTEMA` strings to run it in any language.

## Important notes

- **WhatsApp.** Reading your own WhatsApp Web through a browser extension is not an official integration and may break when WhatsApp changes its page. The extension only reads; it never sends, clicks "send" or automates conversations. If you need guaranteed delivery or sending at scale, use the official WhatsApp Business Platform. You are responsible for following WhatsApp's terms and the privacy laws that apply to your contacts.
- **Google Ads.** Run the MCC script in preview first. Queued actions are limited to ±10% of a budget per change, and campaign, offer and total budget decisions always stay with a person.
- **Not affiliated** with Anthropic, Meta, Google, OBS or Tailscale.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). Security problems: see [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE).
