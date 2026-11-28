"""Confere anúncio responsivo de pesquisa (sem IA): limites de caracteres e frases de risco de política.

Uso: python checar_anuncio.py anuncio.json
anuncio.json: {"idioma": "pt|en", "nicho": "tax|seguros|...", "titulos": ["..."], "descricoes": ["..."], "caminhos": ["...", "..."]}
Saída: lista de problemas (vazia = ok) e um CSV pronto para importar no Google Ads Editor (--csv arquivo.csv).
"""
from __future__ import annotations

import csv
import json
import re
import sys

LIM = {"titulo": 30, "descricao": 90, "caminho": 15}
QTD = {"titulos": (3, 15), "descricoes": (2, 4)}
# Promessas que o Google costuma reprovar ou que a agência não faz (regra de 26/11/2026).
RISCO = [
    (r"reembolso garantido|guaranteed refund|maximum refund guaranteed", "tax: promessa de reembolso"),
    (r"economia garantida|guaranteed savings|save \d+% guaranteed", "seguros: economia garantida"),
    (r"\b(#?1|n[uú]mero 1|number one|melhor do mundo|best in the world)\b", "superlativo sem prova"),
    (r"garantimos (a )?(1[ªa]|primeira) posi[cç][aã]o|guaranteed (#?1|first) (place|position)", "garantia de posição"),
    (r"!{2,}|(?-i:[A-Z]{6,})", "pontuação ou maiúsculas excessivas (política editorial)"),
    (r"https?://|www\.", "endereço dentro do texto"),
]


def checar(a: dict) -> list[str]:
    p = []
    for campo, (mn, mx) in QTD.items():
        n = len(a.get(campo, []))
        if not mn <= n <= mx:
            p.append(f"{campo}: {n} (precisa de {mn} a {mx})")
    for t in a.get("titulos", []):
        if len(t) > LIM["titulo"]:
            p.append(f"título com {len(t)} caracteres (máx. 30): {t}")
    for d in a.get("descricoes", []):
        if len(d) > LIM["descricao"]:
            p.append(f"descrição com {len(d)} caracteres (máx. 90): {d}")
    for c in a.get("caminhos", []):
        if len(c) > LIM["caminho"]:
            p.append(f"caminho com {len(c)} caracteres (máx. 15): {c}")
    tit = [t.strip().lower() for t in a.get("titulos", [])]
    if len(set(tit)) != len(tit):
        p.append("títulos repetidos")
    for texto in a.get("titulos", []) + a.get("descricoes", []):
        for padrao, motivo in RISCO:
            if re.search(padrao, texto, re.I):
                p.append(f"risco de política ({motivo}): {texto}")
    return p


def csv_editor(a: dict, campanha: str, grupo: str, url: str, destino: str) -> None:
    cab = ["Campaign", "Ad group", "Ad type", "Final URL"] + [f"Headline {i}" for i in range(1, 16)] + \
          [f"Description {i}" for i in range(1, 5)] + ["Path 1", "Path 2"]
    linha = [campanha, grupo, "Responsive search ad", url] + (a["titulos"] + [""] * 15)[:15] + \
            (a["descricoes"] + [""] * 4)[:4] + (a.get("caminhos", []) + ["", ""])[:2]
    with open(destino, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cab)
        w.writerow(linha)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    anuncio = json.load(open(sys.argv[1], encoding="utf-8"))
    problemas = checar(anuncio)
    print(json.dumps({"ok": not problemas, "problemas": problemas}, ensure_ascii=False, indent=1))
    if "--csv" in sys.argv and not problemas:
        i = sys.argv.index("--csv")
        csv_editor(anuncio, anuncio.get("campanha", "Campanha"), anuncio.get("grupo", "Grupo"), anuncio.get("url", ""), sys.argv[i + 1])
        print("CSV gravado:", sys.argv[i + 1])
