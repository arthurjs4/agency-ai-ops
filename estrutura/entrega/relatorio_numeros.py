"""Números da semana de um cliente para o relatório de segunda (sem IA, custo zero).

Lê os CSVs que o script da MCC grava no Drive (pasta IAOPS-Dados-Clientes, sincronizada no PC) e
devolve os números da semana passada contra a anterior. O Claude só escreve as 3 linhas de
interpretação em cima disto (D4).

Uso: python relatorio_numeros.py CONTA [--pasta CAMINHO_DOS_CSV] [--fim AAAA-MM-DD]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import DADOS_CLIENTES as PASTA  # noqa: E402


def _ler(pasta: Path, nome: str) -> list[dict]:
    arq = pasta / nome
    if not arq.exists():
        return []
    with arq.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _n(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def semana(conta: str, pasta: Path, fim: date) -> dict:
    conta = conta.replace("-", "")
    d = [l for l in _ler(pasta, "iaops-diario.csv") if l["conta"].replace("-", "") == conta]
    ini, ant = fim - timedelta(days=6), fim - timedelta(days=13)
    def janela(a, b):
        ls = [l for l in d if a.isoformat() <= l["dia"][:10] <= b.isoformat()]
        gasto, conv, cl = sum(_n(l["gasto"]) for l in ls), sum(_n(l["conversoes"]) for l in ls), sum(_n(l["cliques"]) for l in ls)
        return {"gasto": round(gasto, 2), "contatos": round(conv, 1), "cliques": int(cl),
                "custo_por_contato": round(gasto / conv, 2) if conv else None}
    atual, anterior = janela(ini, fim), janela(ant, ini - timedelta(days=1))
    conv = Counter()
    for l in _ler(pasta, "iaops-conversoes.csv"):
        if l["conta"].replace("-", "") == conta and ini.isoformat() <= l["dia"][:10] <= fim.isoformat():
            conv[l["acao"]] += _n(l["conversoes"])
    termos = sorted((l for l in _ler(pasta, "iaops-termos.csv") if l["conta"].replace("-", "") == conta),
                    key=lambda l: -_n(l["conversoes"]))[:3]
    return {"conta": conta, "periodo": f"{ini:%d/%m} a {fim:%d/%m}", "semana": atual, "semana_anterior": anterior,
            "contatos_por_tipo": dict(conv), "termos_que_trouxeram_contato": [l["termo"] for l in termos if _n(l["conversoes"]) > 0],
            "sem_dados": not d}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("conta")
    ap.add_argument("--pasta", default=str(PASTA))
    ap.add_argument("--fim", default=(date.today() - timedelta(days=1)).isoformat())
    a = ap.parse_args()
    print(json.dumps(semana(a.conta, Path(a.pasta), date.fromisoformat(a.fim)), ensure_ascii=False, indent=1))
