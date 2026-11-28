"""Backup da agência na conta Google institucional (decisão de 27/11/2026). Roda todo dia às 3h45.

Duas camadas, porque o espelho sozinho é perigoso (se algo for apagado ou estragado aqui, o espelho
apaga ou estraga lá também):
1. ESPELHO (robocopy /MIR) das pastas de trabalho para `IAOPS-Backup\\espelho` no Drive institucional.
2. CÓPIA DIÁRIA com histórico de 30 dias (`IAOPS-Backup\\diario\\AAAA-MM-DD.zip`) do que é mais valioso
   e muda todo dia: banco da estrutura (cópia consistente pela API do SQLite), clientes, conversas e
   pastas dos leads, propostas e dados do placar.

Fica de fora: senhas e chaves, a pasta `garimpo` (já é o Drive compartilhado), o que se recria
(dependências, ambientes Python, modelo local, vídeos renderizados, mídias baixadas) e gravações
de reunião em vídeo (as transcrições e notas entram).
Variável: IAOPS_BACKUP_DESTINO (ex.: H:\\Meu Drive\\IAOPS-Backup, na conta institucional).
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from db import DB, conectar, vivo  # noqa: E402

from config import BASE as IAOPS, DIARIO_INCLUI  # noqa: E402
DESTINO = Path(os.environ.get("IAOPS_BACKUP_DESTINO", ""))
EXCLUIR_PASTAS = ["node_modules", "venv", ".venv", ".venv-transcricao", "__pycache__", ".git", "garimpo", ".tmp.driveupload",
                  ".tmp.drivedownload", "out", "renders", "legendas", "audios", "gravacoes", "_trabalho", "modelos-locais"]
EXCLUIR_ARQ = ["*.mp4", "*.mkv", "*.mov", "*.m4a", "*.wav", "*.ogg", "*.webm", ".painel_segredo", ".env", "*.key",
               "iaops.db", "iaops.db-wal", "iaops.db-shm", "plano_b_estado.json"]


def espelho() -> int:
    alvo = DESTINO / "espelho"
    alvo.mkdir(parents=True, exist_ok=True)
    cmd = ["robocopy", str(IAOPS), str(alvo), "/MIR", "/XJ", "/R:2", "/W:5", "/NP", "/NFL", "/NDL",
           "/XD", *EXCLUIR_PASTAS, "/XF", *EXCLUIR_ARQ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="cp850", errors="replace")
    return r.returncode  # robocopy: 0 a 7 = ok; 8 ou mais = falha


def diario() -> Path:
    pasta = DESTINO / "diario"
    pasta.mkdir(parents=True, exist_ok=True)
    zipf = pasta / f"{date.today():%Y-%m-%d}.zip"
    copia_db = AQUI.parent / "dados" / "iaops-backup.db"
    if DB.exists():
        with sqlite3.connect(DB) as origem, sqlite3.connect(copia_db) as dest:
            origem.backup(dest)  # cópia consistente mesmo com o painel e o carteiro gravando
    with zipfile.ZipFile(zipf, "w", zipfile.ZIP_DEFLATED) as z:
        if copia_db.exists():
            z.write(copia_db, "estrutura/dados/iaops.db")
        for base in DIARIO_INCLUI:
            if not base.exists():
                continue
            for arq in base.rglob("*"):
                if arq.is_file() and arq.suffix.lower() not in (".mp4", ".mkv", ".mov", ".m4a", ".wav", ".ogg", ".webm") \
                        and not any(p in arq.parts for p in ("node_modules", "video")):
                    z.write(arq, str(arq.relative_to(IAOPS)))
    copia_db.unlink(missing_ok=True)
    limite = date.today() - timedelta(days=30)
    for velho in pasta.glob("*.zip"):
        try:
            if date.fromisoformat(velho.stem) < limite:
                velho.unlink()
        except ValueError:
            pass
    return zipf


def main() -> int:
    if not str(DESTINO) or not DESTINO.parent.exists():
        with conectar() as con:
            vivo(con, "backup", ok=False, detalhe=f"destino não configurado ou Drive desconectado: '{DESTINO}'")
        return 1
    rc = espelho()
    try:
        z = diario()
        detalhe = f"espelho rc={rc}; cópia {z.name} ({z.stat().st_size // 1_000_000} MB)"
        ok = rc < 8
    except Exception as erro:
        detalhe, ok = f"cópia diária falhou: {erro}", False
    with conectar() as con:
        vivo(con, "backup", ok=ok, detalhe=detalhe)
    if not ok:
        try:
            from campainha import tocar
            tocar(f"🔴 Backup da agência falhou: {detalhe}", "estrutura")
        except Exception:
            pass
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
