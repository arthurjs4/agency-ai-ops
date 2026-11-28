"""Configuração única da estrutura. Tudo que é do seu negócio vem de variáveis de ambiente (ou do .env).

Copie `.env.example` para o seu arquivo de segredos e ajuste. Nenhum caminho, nome ou chave fica no código.
"""
from __future__ import annotations

import os
from pathlib import Path

ESTRUTURA = Path(__file__).resolve().parent
PROJETO = Path(os.environ.get("IAOPS_PROJETO", ESTRUTURA.parent))           # raiz do repositório
BASE = Path(os.environ.get("IAOPS_BASE", PROJETO))                          # pasta de onde saem os caminhos relativos ("Pasta do lead")
PLANILHA = Path(os.environ.get("IAOPS_PLANILHA", PROJETO / "exemplos" / "leads-exemplo.xlsx"))  # CRM em Excel, aba "Leads"
LEADS_DIR = Path(os.environ.get("IAOPS_LEADS_DIR", BASE / "leads"))         # uma pasta por lead (conversa, perfil, notas)
MANUAL = Path(os.environ.get("IAOPS_MANUAL", PROJETO / "conhecimento" / "manual-vendas"))
DADOS_CLIENTES = Path(os.environ.get("IAOPS_DADOS_CLIENTES", PROJETO / "dados-clientes"))  # CSVs que o Google grava no Drive sincronizado
BACKUP_PLANILHA_DIR = Path(os.environ.get("IAOPS_BACKUP_PLANILHA_DIR", BASE / "backups-planilha"))
PYTHON = os.environ.get("IAOPS_PYTHON", str(PROJETO / ".venv" / "Scripts" / "python.exe"))
WHISPER_PY = os.environ.get("IAOPS_WHISPER_PY", PYTHON)                     # Python com faster-whisper (CUDA opcional)
GRAVACOES = Path(os.environ.get("IAOPS_GRAVACOES", BASE / "reunioes" / "gravacoes"))
APROVADOR = os.environ.get("IAOPS_APROVADOR", "Dono")                       # único usuário que aprova propostas
DIARIO_INCLUI = [Path(p) for p in os.environ.get("IAOPS_BACKUP_DIARIO", "").split(";") if p.strip()] or \
    [PROJETO / "clientes", ESTRUTURA / "propostas", LEADS_DIR]
