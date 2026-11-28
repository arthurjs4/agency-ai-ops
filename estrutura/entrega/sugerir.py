"""Grava uma sugestão de mensagem na tela "Hoje" do painel (e toca a campainha).

Uso: python sugerir.py "LEAD_OU_CLIENTE" "texto da mensagem" [--link URL] [--principio NOME]
Quem envia é sempre o dono (ou o prospector, na 1ª mensagem): a IA nunca envia nada.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import agora, conectar  # noqa: E402


def sugerir(ref: str, texto: str, link: str = "", principio: str = "", modelo: str = "", con=None) -> int:
    """`con`: passe a conexão aberta quando chamar de dentro de outra transação (evita o banco travado)."""
    sql = "INSERT INTO sugestoes(ts,lead_id,texto,link,principio,modelo) VALUES(?,?,?,?,?,?)"
    if con is not None:
        sid = con.execute(sql, (agora(), ref, texto, link, principio, modelo)).lastrowid
    else:
        with conectar() as c:
            sid = c.execute(sql, (agora(), ref, texto, link, principio, modelo)).lastrowid
    try:
        from campainha import tocar
        tocar(f"🔔 Mensagem pronta para {ref}", "hoje")
    except Exception:
        pass
    return sid


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ref")
    ap.add_argument("texto")
    ap.add_argument("--link", default="")
    ap.add_argument("--principio", default="")
    a = ap.parse_args()
    print(sugerir(a.ref, a.texto, a.link, a.principio))
