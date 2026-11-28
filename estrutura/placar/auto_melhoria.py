"""Auto-melhoria da agência: rodada semanal (domingo, 1h30) e mensal (dia 1, 1h30).

Roda no PC-servidor, no assento premium, de madrugada. Teto de ~300 mil tokens por semana
(entrada + saída) para a auto-melhoria; ela NÃO usa o plano B: sem cota, espera a próxima
noite. Escolhe o elo mais fraco, monta o contexto já calculado pelo placar (nunca a planilha
crua), chama o Claude (Opus) com busca na web limitada e transforma a resposta em propostas
(arquivo + banco) e experimentos. Avisa na campainha quando há proposta para aprovar.

Uso: python auto_melhoria.py semanal|mensal [--seco]   (--seco: monta o contexto e para, sem chamar o Claude)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))
from db import conectar, evento, vivo  # noqa: E402
import nucleo  # noqa: E402

from config import PROJETO  # noqa: E402
TETO_SEMANA = 300_000
USO = AQUI.parent / "dados" / "uso_claude.jsonl"
# Metas de referência para achar o elo mais fraco quando não há queda brusca (o dono ajusta).
METAS = {("1a_msg", "taxa_resposta"): 0.25, ("1a_msg", "taxa_sim"): 0.15, ("video", "taxa_reuniao"): 0.30,
         ("reuniao", "taxa_comparecimento"): 0.70, ("reuniao", "taxa_fechamento"): 0.30,
         ("prospeccao", "A_por_rodada"): 8.0}


def tokens_semana() -> int:
    if not USO.exists():
        return 0
    desde = (datetime.now() - timedelta(days=7)).isoformat()
    tot = 0
    for l in USO.read_text(encoding="utf-8").splitlines():
        try:
            u = json.loads(l)
        except json.JSONDecodeError:
            continue
        if u.get("setor") == "auto-melhoria" and u.get("ts", "") >= desde:
            tot += int(u.get("tokens_in", 0)) + int(u.get("tokens_out", 0))
    return tot


def elo_mais_fraco(con) -> tuple[str, str]:
    desde = (datetime.now() - timedelta(days=7)).isoformat()
    an = con.execute("SELECT dados FROM eventos WHERE tipo='anomalia' AND ts>=? ORDER BY ts DESC LIMIT 1", (desde,)).fetchone()
    if an:
        txt = json.loads(an["dados"]).get("texto", "")
        return txt.split(".")[0], f"queda brusca: {txt}"
    dia = con.execute("SELECT MAX(dia) FROM metricas").fetchone()[0]
    pior, motivo, menor = "1a_msg", "sem dados suficientes; começar pela 1ª mensagem", 9.9
    for (elo, met), meta in METAS.items():
        r = con.execute("SELECT valor FROM metricas WHERE dia=? AND elo=? AND metrica=?", (dia, elo, met)).fetchone()
        if r and r["valor"] is not None and meta:
            razao = r["valor"] / meta
            if razao < menor:
                pior, menor, motivo = elo, razao, f"{elo}.{met} = {r['valor']:.2f} contra meta {meta:.2f}"
    return pior, motivo


def contexto(con, modo: str) -> str:
    elo, motivo = elo_mais_fraco(con)
    dia = con.execute("SELECT MAX(dia) FROM metricas").fetchone()[0]
    placar = [dict(r) for r in con.execute("SELECT elo, metrica, valor FROM metricas WHERE dia=? AND valor IS NOT NULL", (dia,))]
    desde = (datetime.now() - timedelta(days=60)).isoformat()
    corr = [dict(r) for r in con.execute(
        "SELECT ts, quem, setor, tipo_erro, concluiu, certo, motivo FROM correcoes WHERE ts>=? ORDER BY ts DESC LIMIT 25", (desde,))]
    recus = [dict(r) for r in con.execute("SELECT id, titulo, motivo FROM propostas WHERE status='recusada' ORDER BY ts DESC LIMIT 20")]
    abertas = [dict(r) for r in con.execute("SELECT id, titulo, status FROM propostas WHERE status IN ('pendente','aprovada','ajustar')")]
    exps = [dict(r) for r in con.execute("SELECT nome, setor, campea, desafiante, status, veredito FROM experimentos ORDER BY id DESC LIMIT 10")]
    inst = [dict(r) for r in con.execute("SELECT texto, setor, sucessos, falhas, status FROM instintos ORDER BY atualizado DESC LIMIT 20")]
    partes = {"elo_mais_fraco": elo, "por_que": motivo, "placar_ultimos_7_dias": placar,
              "correcoes_60_dias": corr, "propostas_recusadas": recus, "propostas_abertas": abertas,
              "experimentos": exps, "instintos": inst,
              "onde_ler": {"conversas": r"[leads]\*\04-conversa.md",
                           "rodadas": "[pasta dos resumos das rodadas de prospecção]",
                           "manual": r"conhecimento\manual-vendas\00-INDICE.md",
                           "resumos_de_sessao": r"estrutura\dados\diario-de-decisoes.md"}}
    if modo == "mensal":
        tot = con.execute("SELECT COUNT(*) FROM propostas WHERE origem='auto-melhoria'").fetchone()[0]
        apr = con.execute("SELECT COUNT(*) FROM propostas WHERE origem='auto-melhoria' AND status IN ('aprovada','aplicada')").fetchone()[0]
        venc = con.execute("SELECT COUNT(*) FROM experimentos WHERE veredito='desafiante vence'").fetchone()[0]
        fim = con.execute("SELECT COUNT(*) FROM experimentos WHERE status='encerrado'").fetchone()[0]
        partes["nota_da_auto_melhoria"] = {"propostas": tot, "aprovadas": apr, "testes_encerrados": fim, "desafiante_venceu": venc}
        partes["regras_de_correcoes"] = [dict(r) for r in con.execute(
            "SELECT id, titulo, status FROM propostas WHERE origem='correcoes' ORDER BY ts DESC LIMIT 20")]
        partes["perguntas_do_painel"] = [dict(r) for r in con.execute(
            "SELECT assunto, COUNT(*) n FROM perguntas WHERE ts>=? GROUP BY assunto ORDER BY n DESC",
            ((datetime.now() - timedelta(days=30)).isoformat(),))]
        partes["uso_das_telas"] = [dict(r) for r in con.execute(
            "SELECT json_extract(dados,'$.tela') tela, COUNT(*) n FROM eventos WHERE tipo='tela_aberta' AND ts>=? GROUP BY tela ORDER BY n",
            ((datetime.now() - timedelta(days=30)).isoformat(),))]
    return json.dumps(partes, ensure_ascii=False, indent=1, default=str)


def _json_da_resposta(texto: str) -> dict:
    m = re.search(r"\{.*\}", texto, re.S)
    if not m:
        raise ValueError("a resposta não trouxe JSON")
    return json.loads(m.group(0))


def aplicar_resposta(con, r: dict) -> list[str]:
    criadas = []
    for p in r.get("propostas", [])[:5]:
        pid = nucleo.criar_proposta(
            con, titulo=p.get("titulo", "sem título"), tipo=p.get("tipo", "estrutural"), elo=r.get("elo", "?"),
            problema=p.get("problema", ""), causa=p.get("causa", ""), proposta=p.get("proposta", ""),
            arquivos=p.get("arquivos", []), fontes=p.get("fontes", []), teste=p.get("teste", ""),
            desfazer=p.get("desfazer", ""), custo_risco=p.get("custo_risco", "") + (f" · ganho estimado: {p['ganho_estimado']}" if p.get("ganho_estimado") else ""),
            origem="auto-melhoria", evidencias=p.get("evidencias", []))
        if not pid:
            break  # limite de 3 por semana
        criadas.append(pid)
        ex = p.get("experimento")
        if p.get("tipo") == "pequena" and ex and ex.get("nome"):
            try:
                nucleo.criar_experimento(con, ex.get("setor", r.get("elo", "?")), ex["nome"], ex.get("campea", "atual"),
                                         ex.get("desafiante", "nova"), ex.get("metrica", "?"), int(ex.get("amostra_min", 20)))
                nucleo.marcar_aplicada(con, pid, "auto-melhoria")
            except Exception as erro:  # nome repetido etc.: fica pendente para o dono
                evento(con, "erro", "auto-melhoria", None, texto=str(erro))
    for i in r.get("instintos", [])[:10]:
        if i.get("texto"):
            nucleo.evidencia_instinto(con, i["texto"], i.get("setor", r.get("elo", "?")), bool(i.get("sucesso", True)))
    return criadas


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("modo", choices=["semanal", "mensal"])
    ap.add_argument("--seco", action="store_true")
    a = ap.parse_args(argv)
    with conectar() as con:
        gasto = tokens_semana()
        if gasto >= TETO_SEMANA and not a.seco:
            vivo(con, "auto-melhoria", detalhe=f"teto semanal atingido ({gasto} tokens): fica para a próxima semana")
            return 0
        ctx = contexto(con, a.modo)
        prompt = (AQUI / "prompts" / f"{a.modo}.md").read_text(encoding="utf-8")
        if a.modo == "mensal":
            prompt += "\n" + (AQUI / "prompts" / "semanal.md").read_text(encoding="utf-8").split("PLACAR E CONTEXTO")[0]
        prompt += "\n" + ctx
        if a.seco:
            print(prompt[:4000])
            return 0
    from plano_b_failover import pedir, SemCota  # noqa: E402
    try:
        texto = pedir("estrategia", "", prompt, setor="auto-melhoria", timeout=3600,
                      ferramentas="Read Grep Glob WebSearch WebFetch", permitir_plano_b=False, pasta=str(PROJETO))
    except SemCota as aviso:
        with conectar() as con:
            vivo(con, "auto-melhoria", detalhe=f"sem cota na assinatura: {aviso}")
        return 0
    with conectar() as con:
        try:
            r = _json_da_resposta(texto)
        except (ValueError, json.JSONDecodeError) as erro:
            vivo(con, "auto-melhoria", ok=False, detalhe=f"resposta sem JSON válido: {erro}")
            (AQUI.parent / "dados" / f"auto-melhoria-erro-{datetime.now():%Y%m%d}.txt").write_text(texto, encoding="utf-8")
            return 1
        criadas = aplicar_resposta(con, r)
        resumo = AQUI.parent / "propostas" / f"{a.modo}-{datetime.now():%Y-%m-%d}.md"
        resumo.parent.mkdir(parents=True, exist_ok=True)
        resumo.write_text(f"# Auto-melhoria {a.modo} · {datetime.now():%d/%m/%Y}\n\n**Elo:** {r.get('elo')}\n\n"
                          f"**Diagnóstico:** {r.get('diagnostico','')}\n\n**Propostas:** {', '.join(criadas) or 'nenhuma'}\n\n"
                          + ("**Radar:**\n" + "\n".join(f"- {x}" for x in r.get("radar", [])) + "\n\n" if r.get("radar") else "")
                          + (f"**Nota da auto-melhoria:** {r['nota_auto_melhoria']}\n" if r.get("nota_auto_melhoria") else ""),
                          encoding="utf-8")
        vivo(con, "auto-melhoria", detalhe=f"{a.modo}: {len(criadas)} propostas")
    if criadas:
        try:
            from campainha import tocar
            tocar(f"📋 Auto-melhoria ({a.modo}): {len(criadas)} proposta(s) para olhar: {', '.join(criadas)}", "aprovacoes")
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    sys.exit(main())
