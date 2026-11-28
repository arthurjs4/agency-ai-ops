"""Follow-ups do dia: todo dia às 8h põe na tela "Hoje" os follow-ups que vencem, já escritos, com o link.

Gasta o mínimo de token: usa primeiro os textos que já foram escritos para o lead (Dia 3 e Dia 5 no
`01-primeira-mensagem.md`; Dia +1, +4, +7 e +10 no `03-perfil-decisor.md`). Só chama o Claude (Sonnet,
com o manual de vendas) quando o texto pronto não existe.
Também sincroniza: sugestão de follow-up marcada "Enviei" no painel vira a data na coluna da planilha.
"""
from __future__ import annotations

import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))
from db import conectar, evento, vivo  # noqa: E402
from leads import linhas  # noqa: E402
from processar import IAOPS, PROJETO, link_wa, planilha  # noqa: E402

ENCERRADOS = ("encerrado", "não contatar", "nao contatar", "reunião marcada", "proposta enviada", "fechou", "cliente")
# (coluna da planilha, dias depois da data-base, arquivo do texto pronto, título procurado)
REGUA_1A = [("Dia 3", 3, "01-primeira-mensagem.md", r"Dia 3"), ("Dia 5", 5, "01-primeira-mensagem.md", r"Dia 5")]
REGUA_VIDEO = [("Dia +1", 1, "03-perfil-decisor.md", r"Dia \+1"), ("Dia +4 isca", 4, "03-perfil-decisor.md", r"Dia \+4"),
               ("Dia +7", 7, "03-perfil-decisor.md", r"Dia \+7"), ("Dia +10", 10, "03-perfil-decisor.md", r"Dia \+10")]


def _data(v):
    if not v:
        return None
    if hasattr(v, "date"):
        return v.date() if isinstance(v, datetime) else v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def _sim(v) -> bool:
    return str(v or "").strip().lower() in ("sim", "s", "x", "yes")


def texto_pronto(pasta: Path, arquivo: str, titulo: str) -> str:
    arq = pasta / arquivo
    if not arq.exists():
        return ""
    t = arq.read_text(encoding="utf-8")
    m = re.search(rf"(?im)^[^\n]*{titulo}\b[^\n]*\n+(?:```(?:text)?\n([\s\S]*?)```|([\s\S]*?))(?=\n\s*#|\n\s*\*\*Dia|\Z)", t)
    if not m:
        return ""
    return (m.group(1) or m.group(2) or "").strip()


def escrever(lead: dict, coluna: str) -> str:
    from plano_b_failover import pedir
    pasta = IAOPS / str(lead.get("Pasta do lead") or "")
    return pedir("escrever", "Assistente de vendas da agência. Português do Brasil, sem travessão. Você não envia nada.",
                 f"Escreva o follow-up '{coluna}' para o lead {lead.get('Empresa')} ({lead.get('ID')}). Leia, se existirem, "
                 f"{pasta / '01-primeira-mensagem.md'}, {pasta / '03-perfil-decisor.md'} e {pasta / '04-conversa.md'}, e o manual "
                 r"conhecimento\manual-vendas\03-follow-up.md e as regras de conhecimento\negocio.md. Regras: algo útil e novo antes de pedir, "
                 "o achado específico, UM pedido, sem preço. Responda só com o texto.",
                 setor="followups", ferramentas="Read Grep Glob", pasta=str(PROJETO)).strip()


def sincronizar_enviadas(con) -> None:
    for s in con.execute("SELECT * FROM sugestoes WHERE status IN ('enviada','editada') AND principio LIKE 'follow-up %' "
                         "AND id NOT IN (SELECT CAST(json_extract(dados,'$.sugestao') AS INTEGER) FROM eventos WHERE tipo='followup_registrado')").fetchall():
        coluna = s["principio"].replace("follow-up ", "", 1)
        try:
            planilha(s["lead_id"], {coluna: date.today().isoformat()})
            evento(con, "followup_registrado", "followups", s["lead_id"], sugestao=s["id"], coluna=coluna)
        except Exception as erro:
            evento(con, "erro", "followups", s["lead_id"], texto=str(erro))


def vencidos(hoje: date, base: list[dict]) -> list[tuple[dict, str, str, str]]:
    saida = []
    for l in base:
        if any(e in str(l.get("Status") or "").lower() for e in ENCERRADOS):
            continue
        d1, dv = _data(l.get("Data 1ª msg")), _data(l.get("Vídeo enviado"))
        if dv and not _sim(l.get("Respondeu vídeo")):
            regua, d0 = REGUA_VIDEO, dv
        elif d1 and not dv and not _sim(l.get("Respondeu")):
            regua, d0 = REGUA_1A, d1
        else:
            continue
        for coluna, dias, arquivo, titulo in regua:
            if l.get(coluna):
                continue
            if hoje >= d0 + timedelta(days=dias):
                saida.append((l, coluna, arquivo, titulo))
            break  # um degrau por vez, na ordem
    return saida


def main(hoje: date | None = None) -> int:
    hoje = hoje or date.today()
    from entrega.sugerir import sugerir
    with conectar() as con:
        sincronizar_enviadas(con)
        ja = {(r["lead_id"], r["principio"]) for r in con.execute("SELECT lead_id, principio FROM sugestoes WHERE principio LIKE 'follow-up %'")}
        feitos = 0
        for lead, coluna, arquivo, titulo in vencidos(hoje, linhas()):
            if (str(lead.get("ID")), f"follow-up {coluna}") in ja:
                continue
            pasta = IAOPS / str(lead.get("Pasta do lead") or "")
            txt = texto_pronto(pasta, arquivo, titulo) if lead.get("Pasta do lead") else ""
            origem = "texto pronto do lead"
            if not txt:
                txt, origem = escrever(lead, coluna), "escrito agora pelo Claude"
            aviso = " ⚠️ Preencha [IMAGEM]/[ACHADO] antes de enviar." if "[" in txt else ""
            sugerir(str(lead.get("ID")), f"{txt}\n\n({coluna} · {origem}.{aviso})",
                    link=link_wa(lead.get("WhatsApp") or lead.get("Telefone"), txt), principio=f"follow-up {coluna}", con=con)
            feitos += 1
        vivo(con, "followups", detalhe=f"{feitos} follow-up(s) para hoje")
    return 0


if __name__ == "__main__":
    sys.exit(main())
