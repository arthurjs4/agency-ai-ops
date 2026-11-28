"""Carga inicial: as conversas dos últimos 2 meses (lidas pela extensão no modo "varredura") viram
histórico, planilha atualizada e linha de base do placar, com conferência do dono antes.

  python carga_inicial.py preparar   → lê tudo, pede ao Claude (Sonnet, em lotes) o estado de cada lead
                                       e grava estrutura\\dados\\carga\\relatorio-conferencia.md + propostas.json.
                                       NADA vai para a planilha nesta etapa.
  python carga_inicial.py aplicar    → (só depois do ok do dono) cópia de segurança da planilha,
                                       grava os campos aprovados, os 04-conversa.md e marca as mensagens
                                       como histórico (não geram sugestão).
Linhas que o dono não quiser aplicar: apague do propostas.json antes de "aplicar".
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))
from db import conectar, evento, vivo  # noqa: E402
from leads import PLANILHA, linhas  # noqa: E402
from processar import IAOPS, PROJETO, conversa_md, planilha  # noqa: E402

PASTA = AQUI.parent / "dados" / "carga"
CAMPOS = ["Respondeu", "Disse sim", "Aceite por", "Quem respondeu", "Como respondeu", "Bot no caminho", "Temperatura",
          "Vídeo enviado", "Respondeu vídeo", "Reunião", "Status", "Nome do porteiro", "Decisor alcançado"]
LOTE = 8


def conversas(con) -> tuple[dict, list[str]]:
    por_lead, sem_lead = {}, set()
    for m in con.execute("SELECT * FROM mensagens WHERE processada=0 ORDER BY chat_nome, ts"):
        if not m["lead_id"]:
            sem_lead.add(m["chat_nome"])
            continue
        txt = m["transcricao"] or m["texto"]
        por_lead.setdefault(m["lead_id"], []).append(
            f"{m['ts']} · {'IAOPS' if m['direcao']=='out' else 'lead'}({m['numero']}) · {m['tipo']} · {txt}" + (f" · reação {m['reacao']}" if m["reacao"] else ""))
    return por_lead, sorted(sem_lead)


def preparar() -> int:
    from plano_b_failover import pedir
    base = {str(l.get("ID")): l for l in linhas()}
    PASTA.mkdir(parents=True, exist_ok=True)
    with conectar() as con:
        por_lead, sem_lead = conversas(con)
    ids = list(por_lead)
    propostas, contradicoes = {}, []
    for i in range(0, len(ids), LOTE):
        lote = ids[i:i + LOTE]
        bloco = "\n\n".join(f"### {lid} · {base.get(lid, {}).get('Empresa')}\nPlanilha hoje: "
                            + json.dumps({c: base.get(lid, {}).get(c) for c in CAMPOS}, ensure_ascii=False, default=str)
                            + "\nConversa:\n" + "\n".join(por_lead[lid][-60:]) for lid in lote)
        r = pedir("escrever", "Analista de vendas da agência. Português do Brasil.",
                  "Para cada lead abaixo, leia a conversa real do WhatsApp e diga o estado certo dos campos da planilha. "
                  "Reação 👍/❤️ à pergunta 'posso mandar?' = aceite por reação. Robô/menu = 'Bot no caminho: sim'. "
                  "Resposta automática não é resposta. Só preencha o que a conversa prova; na dúvida, null.\n"
                  f"Campos: {CAMPOS}.\nResponda SÓ um JSON: {{\"ID\": {{\"campo\": \"valor\", ..., \"resumo\": \"1 linha\", \"proximo_passo\": \"1 linha\"}}}}\n\n" + bloco,
                  setor="carga-inicial", timeout=1800)
        m = re.search(r"\{.*\}", r, re.S)
        if not m:
            continue
        for lid, campos in json.loads(m.group(0)).items():
            atual = base.get(lid, {})
            mudar = {c: v for c, v in campos.items() if c in CAMPOS and v not in (None, "") and str(atual.get(c) or "") != str(v)}
            propostas[lid] = {"empresa": atual.get("Empresa"), "mudar": mudar, "resumo": campos.get("resumo"), "proximo_passo": campos.get("proximo_passo")}
            for c, v in mudar.items():
                if atual.get(c) not in (None, ""):
                    contradicoes.append(f"{lid} {atual.get('Empresa')}: {c} está '{atual.get(c)}' na planilha, a conversa mostra '{v}'")
    (PASTA / "propostas.json").write_text(json.dumps(propostas, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    linhas_rel = [f"# Carga inicial · relatório de conferência · {date.today():%d/%m/%Y}", "",
                  f"Leads com conversa: {len(propostas)} · Conversas sem lead na planilha: {len(sem_lead)}", "",
                  "## Contradições (olhe primeiro)", *([f"- {c}" for c in contradicoes] or ["- nenhuma"]), "",
                  "## Conversas que não batem com nenhum lead (quem é? pode ser um dos 7 que sumiram da planilha)",
                  *([f"- {s}" for s in sem_lead] or ["- nenhuma"]), "", "## O que vai mudar em cada lead"]
    for lid, p in propostas.items():
        linhas_rel.append(f"- **{lid} · {p['empresa']}**: {p['resumo']} · próximo passo: {p['proximo_passo']}")
        for c, v in p["mudar"].items():
            linhas_rel.append(f"  - {c} → {v}")
    linhas_rel += ["", "Para aplicar: aprove este relatório e rode `carga_inicial.py aplicar`. Antes, apague do propostas.json o que não quiser."]
    (PASTA / "relatorio-conferencia.md").write_text("\n".join(linhas_rel), encoding="utf-8")
    with conectar() as con:
        vivo(con, "carga-inicial", detalhe=f"relatório pronto: {len(propostas)} leads, {len(contradicoes)} contradições")
    try:
        from campainha import tocar
        tocar(f"📋 Carga inicial: relatório de conferência pronto ({len(propostas)} leads, {len(contradicoes)} contradições). Nada foi gravado na planilha ainda.", "alertas")
    except Exception:
        pass
    print(PASTA / "relatorio-conferencia.md")
    return 0


def aplicar() -> int:
    propostas = json.loads((PASTA / "propostas.json").read_text(encoding="utf-8"))
    from config import BACKUP_PLANILHA_DIR
    copia = BACKUP_PLANILHA_DIR / f"planilha-antes-da-carga-{date.today():%Y-%m-%d}.xlsx"
    copia.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(PLANILHA, copia)
    base = {str(l.get("ID")): l for l in linhas()}
    ok = 0
    with conectar() as con:
        por_lead, _ = conversas(con)
        for lid, p in propostas.items():
            try:
                if p.get("mudar"):
                    planilha(lid, p["mudar"])
                conversa_md(base.get(lid, {}), por_lead.get(lid, []))
                con.execute("UPDATE mensagens SET processada=1, classe='historico' WHERE lead_id=? AND processada=0", (lid,))
                evento(con, "carga_aplicada", "carga-inicial", lid, campos=p.get("mudar"))
                ok += 1
            except Exception as erro:
                evento(con, "erro", "carga-inicial", lid, texto=str(erro))
        con.execute("UPDATE mensagens SET processada=1, classe='historico' WHERE lead_id IS NULL AND processada=0")
        vivo(con, "carga-inicial", detalhe=f"aplicada em {ok} lead(s); cópia em {copia.name}")
    print(f"aplicada em {ok} lead(s); cópia de segurança: {copia}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("preparar", "aplicar"):
        sys.exit(__doc__)
    sys.exit(preparar() if sys.argv[1] == "preparar" else aplicar())
