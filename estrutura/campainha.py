"""Campainha: aviso curto no Discord da agência com o link do lugar certo no painel.

Decisão de 27/11/2026: o painel é o único lugar de trabalho; o Discord só avisa
(webhook, sem bot, sem token sensível). Ninguém responde nem aprova pelo Discord.

Configuração: IAOPS_DISCORD_WEBHOOK (webhook do canal de avisos) e IAOPS_PAINEL_URL
(endereço do painel pelo túnel, ex.: https://painel.seudominio.com).
Sem webhook configurado, o aviso vai só para dados\\campainha.log.
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime
from pathlib import Path

LOG = Path(__file__).resolve().parent / "dados" / "campainha.log"


def tocar(texto: str, caminho_painel: str = "") -> bool:
    url = os.environ.get("IAOPS_PAINEL_URL", "").rstrip("/")
    if url and caminho_painel:
        texto = f"{texto}\n{url}/{caminho_painel.lstrip('/')}"
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} {texto}\n")
    webhook = os.environ.get("IAOPS_DISCORD_WEBHOOK", "")
    if not webhook:
        return False
    dados = json.dumps({"content": texto[:1900]}).encode("utf-8")
    req = urllib.request.Request(webhook, data=dados, headers={"Content-Type": "application/json", "User-Agent": "iaops-campainha"})
    try:
        urllib.request.urlopen(req, timeout=10)
        return True
    except OSError:
        return False


if __name__ == "__main__":
    import sys
    print("enviado" if tocar(" ".join(sys.argv[1:]) or "🔔 teste da campainha agência") else "sem webhook: gravado só no log")
