"""Coleta diária do placar (só script, zero token). Roda todo dia de manhã.

Lê a planilha mestre (cópia, nunca grava nela), o banco da estrutura e o registro de uso do
Claude, calcula os números de cada elo da corrente (janela de 7 dias e de 28 dias) e marca o
que saiu do normal. O painel e a auto-melhoria leem a tabela `metricas` e os eventos
`anomalia`.

Uso: python coletar.py [--planilha CAMINHO] [--dia AAAA-MM-DD]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import conectar, evento, vivo  # noqa: E402

from config import PLANILHA  # noqa: E402
USO = Path(__file__).resolve().parent.parent / "dados" / "uso_claude.jsonl"


def _data(v) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _sim(v) -> bool:
    return str(v or "").strip().lower() in ("sim", "s", "yes", "x", "true", "1")


def ler_planilha(caminho: Path) -> tuple[list[dict], list[dict]]:
    import openpyxl
    tmp = Path(tempfile.gettempdir()) / "iaops_placar_planilha.xlsx"
    shutil.copy2(caminho, tmp)
    wb = openpyxl.load_workbook(tmp, read_only=True, data_only=True)
    def aba(nome):
        if nome not in wb.sheetnames:
            return []
        linhas = list(wb[nome].iter_rows(values_only=True))
        if not linhas:
            return []
        cab = [str(c or "").strip() for c in linhas[0]]
        return [dict(zip(cab, l)) for l in linhas[1:] if any(l)]
    return aba("Leads"), aba("Rodadas")


def metricas_funil(leads: list[dict], ini: date, fim: date) -> dict:
    """Conta por coorte de envio da 1ª mensagem dentro da janela [ini, fim]."""
    coorte = [l for l in leads if (d := _data(l.get("Data 1ª msg"))) and ini <= d <= fim]
    n = len(coorte)
    def conta(f):
        return sum(1 for l in coorte if f(l))
    resp = conta(lambda l: _sim(l.get("Respondeu")))
    sim = conta(lambda l: _sim(l.get("Disse sim")))
    video = conta(lambda l: _data(l.get("Vídeo enviado")) or _sim(l.get("Vídeo enviado")))
    reun = conta(lambda l: str(l.get("Reunião") or "").strip() not in ("", "não", "nao"))
    comp = conta(lambda l: _sim(l.get("Compareceu")))
    fech = conta(lambda l: _sim(l.get("Fechou")))
    taxa = lambda a, b: round(a / b, 3) if b else None
    return {
        "1a_msg": {"enviadas": n, "taxa_resposta": taxa(resp, n), "taxa_sim": taxa(sim, n)},
        "video": {"enviados": video, "taxa_reuniao": taxa(reun, video)},
        "reuniao": {"marcadas": reun, "taxa_comparecimento": taxa(comp, reun), "taxa_fechamento": taxa(fech, comp)},
        "por_numero": dict(Counter(str(l.get("Número de envio") or "?") for l in coorte)),
        "por_template": dict(Counter(str(l.get("Template") or "?") for l in coorte)),
        "por_nicho": dict(Counter(str(l.get("Nicho") or "?") for l in coorte)),
    }


def metricas_prospeccao(rodadas: list[dict], ini: date, fim: date) -> dict:
    rs = [r for r in rodadas if (d := _data(r.get("Data"))) and ini <= d <= fim]
    a = [float(r.get("A") or 0) for r in rs]
    return {"rodadas": len(rs), "A_por_rodada": round(sum(a) / len(a), 2) if a else None,
            "A_total": sum(a), "descartados": sum(float(r.get("Descartados") or 0) for r in rs)}


def metricas_custo(ini: date, fim: date) -> dict:
    tot = {"assinatura": [0, 0], "api": [0, 0.0]}
    por_setor = Counter()
    if USO.exists():
        for linha in USO.read_text(encoding="utf-8").splitlines():
            try:
                u = json.loads(linha)
            except json.JSONDecodeError:
                continue
            d = _data(u.get("ts"))
            if not d or not (ini <= d <= fim):
                continue
            via = u.get("via", "assinatura")
            tot.setdefault(via, [0, 0.0])
            tot[via][0] += int(u.get("tokens_in", 0)) + int(u.get("tokens_out", 0))
            if via == "api":
                tot[via][1] += float(u.get("usd", 0))
            por_setor[u.get("setor", "geral")] += int(u.get("tokens_in", 0)) + int(u.get("tokens_out", 0))
    return {"tokens_assinatura": tot["assinatura"][0], "tokens_api": tot["api"][0],
            "usd_api": round(tot["api"][1], 2), "por_setor": dict(por_setor)}


def anomalias(atual: dict, base: dict, limite: float = 0.35) -> list[str]:
    """Queda relativa de mais de 35% numa taxa, com base mínima, vira alerta."""
    saida = []
    for elo, vals in atual.items():
        if not isinstance(vals, dict) or elo not in base:
            continue
        for k, v in vals.items():
            b = base[elo].get(k) if isinstance(base[elo], dict) else None
            if k.startswith("taxa") and isinstance(v, float) and isinstance(b, float) and b > 0:
                if (b - v) / b >= limite:
                    saida.append(f"{elo}.{k} caiu de {b:.0%} para {v:.0%}")
    return saida


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser()
    ap.add_argument("--planilha", default=str(PLANILHA))
    ap.add_argument("--dia", default=date.today().isoformat())
    a = ap.parse_args(argv)
    dia = date.fromisoformat(a.dia)
    j7, j28 = dia - timedelta(days=7), dia - timedelta(days=35)
    with conectar() as con:
        try:
            leads, rodadas = ler_planilha(Path(a.planilha))
        except Exception as erro:  # planilha aberta, Drive sincronizando...
            vivo(con, "placar-coleta", ok=False, detalhe=f"planilha: {erro}")
            raise
        atual = metricas_funil(leads, j7, dia)
        base = metricas_funil(leads, j28, j7 - timedelta(days=1))
        atual["prospeccao"] = metricas_prospeccao(rodadas, j7, dia)
        base["prospeccao"] = metricas_prospeccao(rodadas, j28, j7 - timedelta(days=1))
        atual["custos"] = metricas_custo(j7, dia)
        for elo, vals in atual.items():
            if isinstance(vals, dict):
                for k, v in vals.items():
                    if isinstance(v, (int, float)) and v is not None:
                        con.execute("INSERT OR REPLACE INTO metricas(dia,elo,metrica,valor,n) VALUES(?,?,?,?,?)",
                                    (dia.isoformat(), elo, k, float(v), None))
                    elif isinstance(v, dict):
                        con.execute("INSERT OR REPLACE INTO metricas(dia,elo,metrica,valor,n) VALUES(?,?,?,?,?)",
                                    (dia.isoformat(), elo, k + "_json", None, len(v)))
                        evento(con, "distribuicao", "placar", None, elo=elo, metrica=k, valores=v)
        alertas = anomalias(atual, base)
        for al in alertas:
            evento(con, "anomalia", "placar", None, texto=al)
        vivo(con, "placar-coleta", detalhe=f"{len(leads)} leads, {len(alertas)} alertas")
    return {"dia": dia.isoformat(), "atual": atual, "alertas": alertas}


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    print(json.dumps(main(), ensure_ascii=False, indent=1, default=str))
