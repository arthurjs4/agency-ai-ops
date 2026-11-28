"""Vigia (lado do PC): transforma os alarmes do Google em eventos do painel e nas pequenas decisões.

Roda a cada 30 min. Lê `iaops-alarmes.csv` (gravado pelo Apps Script na pasta do Drive
IAOPS-Dados-Clientes, sincronizada no PC), registra cada alarme novo como evento (aparece em
"Hoje" e na Central de alertas) e, para o alarme "termo gastando sem contato", pede ao Claude
(Sonnet) um julgamento de relevância com o cérebro do cliente.

Autonomia (D3/D10, listas aprovadas em 27/11/2026), lida de clientes/<pasta>/cerebro.md
("autonomia: 0" ou "autonomia: 1"):
- 0 (primeiro mês): a IA só propõe; vira evento "acao_proposta" para o dono decidir.
- 1 (a partir do 2º mês): decide sozinha a lista fechada de pequenas decisões e grava no
  `iaops-acoes.csv` com status "aplicar"; o script da MCC aplica na madrugada e o relatório de
  segunda conta o que foi feito. Verba total, campanha e oferta: sempre com o dono.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from db import conectar, evento, vivo  # noqa: E402

from config import DADOS_CLIENTES as PASTA  # noqa: E402
CLIENTES = Path(os.environ.get("IAOPS_CLIENTES", AQUI.parent.parent / "clientes"))
ESTADO = AQUI.parent / "dados" / "vigia_estado.json"


def cerebro(conta: str) -> tuple[Path | None, str, int]:
    """Acha o cérebro pelo ID da conta (10 dígitos) e devolve (pasta, texto, autonomia)."""
    alvo = conta.replace("-", "")
    for c in CLIENTES.glob("*/cerebro.md"):
        t = c.read_text(encoding="utf-8")
        if alvo and alvo in t.replace("-", ""):
            m = re.search(r"autonomia:\s*(\d)", t)
            return c.parent, t, int(m.group(1)) if m else 0
    return None, "", 0


def acao_csv(linha: list[str]) -> None:
    arq = PASTA / "iaops-acoes.csv"
    novo = not arq.exists()
    with arq.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(["conta", "tipo", "campanha", "alvo", "valor", "status", "origem"])
        w.writerow(linha)


def julgar_termo(texto_cerebro: str, termo: str, detalhe: str) -> dict:
    from plano_b_failover import pedir
    prompt = (f"Cérebro do cliente (resumo):\n{texto_cerebro[:4000]}\n\nTermo de busca: \"{termo}\"\n{detalhe}\n\n"
              "Esse termo é claramente IRRELEVANTE para os serviços deste cliente (quem busca isso nunca seria cliente)? "
              "Na dúvida, responda manter. Responda SÓ um JSON: {\"acao\": \"negativar\"|\"manter\", \"motivo\": \"uma frase\"}")
    r = pedir("escrever", "Você é o gestor de anúncios da agência. Português do Brasil.", prompt, setor="vigia")
    m = re.search(r"\{.*\}", r, re.S)
    return json.loads(m.group(0)) if m else {"acao": "manter", "motivo": "resposta sem JSON"}


def main() -> int:
    arq = PASTA / "iaops-alarmes.csv"
    estado = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {"visto": ""}
    with conectar() as con:
        if not arq.exists():
            vivo(con, "vigia-clientes", ok=False, detalhe=f"sem {arq} (Drive sincronizado? Apps Script rodou?)")
            return 1
        linhas = list(csv.DictReader(arq.open(encoding="utf-8-sig")))
        novos = [l for l in linhas if l.get("data", "") > estado["visto"]]
        for l in novos:
            conta, tipo = l.get("conta", ""), l.get("tipo", "")
            evento(con, "alarme", "vigia", None, texto=f"{conta}: {l.get('detalhe')}", conta=conta, tipo_alarme=tipo,
                   gravidade=l.get("gravidade"), sugestao=l.get("sugestao"))
            m = re.match(r'Termo "(.+)" gastou', l.get("detalhe", ""))
            if tipo == "buscas" and m:
                pasta, txt, autonomia = cerebro(conta)
                if not pasta:
                    continue
                try:
                    j = julgar_termo(txt, m.group(1), l.get("detalhe", ""))
                except Exception as erro:
                    evento(con, "erro", "vigia", None, texto=str(erro))
                    continue
                evento(con, "leitura_ia", "vigia", None, setor="vigia", conta=conta, termo=m.group(1), decisao=j)
                if j.get("acao") == "negativar":
                    camp = re.search(r"campanha:\s*(.+)", l.get("sugestao", ""))
                    if autonomia >= 1:
                        acao_csv([conta, "negativar", camp.group(1) if camp else "", m.group(1), "", "aplicar", "IA (autonomia 1)"])
                        evento(con, "acao_automatica", "vigia", None, texto=f"Negativado \"{m.group(1)}\" em {conta}: {j.get('motivo')}")
                    else:
                        evento(con, "acao_proposta", "vigia", None, texto=f"Proposta: negativar \"{m.group(1)}\" em {conta}: {j.get('motivo')}")
        if novos:
            estado["visto"] = max(l.get("data", "") for l in novos)
            ESTADO.parent.mkdir(parents=True, exist_ok=True)
            ESTADO.write_text(json.dumps(estado), encoding="utf-8")
        vivo(con, "vigia-clientes", detalhe=f"{len(novos)} alarme(s) novo(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
