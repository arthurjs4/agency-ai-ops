"""Carteiro: transforma as mensagens lidas do WhatsApp em sugestões prontas no painel. Roda a cada 1 min.

Ordem (do mais barato ao mais caro):
1. Áudios novos → transcrição local na placa de vídeo (zero token).
2. Triagem por script (zero token): resposta automática, robô/menu, reação à pergunta "posso mandar?".
   - Robô: pausa o lead e toca a campainha ("assuma e avise 'passei'"). Zero token até o aviso.
   - Resposta automática: não conta como resposta; agenda um reforço para o meio da manhã do próximo
     dia útil do lead, se nenhum humano responder antes.
   - 👍 ou ❤️ na pergunta "posso mandar?": aceite por reação → "fazer o vídeo hoje".
3. Mensagem de humano: espera 3 min sem mensagem nova do lead (junta as seguidas) e chama o Claude
   (Sonnet) UMA vez por lead, com o histórico, o perfil e o manual de vendas. Sai: a resposta pronta com
   o link wa.me, o estado, a temperatura e o princípio usado. Confiança baixa vira "confira".
4. Atualiza a planilha (planilha_mestre.py) e o 04-conversa.md do lead. "Pare de me mandar" encerra
   na hora, sem sugestão.
A IA NUNCA envia nada: quem envia é o dono (ou o prospector, na 1ª mensagem).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ESTRUTURA = AQUI.parent
sys.path.insert(0, str(ESTRUTURA))
sys.path.insert(0, str(AQUI))
from db import agora, conectar, evento, vivo  # noqa: E402
from leads import linhas as linhas_planilha  # noqa: E402

from config import BASE as IAOPS, PROJETO, PYTHON as PY, WHISPER_PY  # noqa: E402
ESPERA_JUNTAR = timedelta(minutes=3)

AUTOMATICA = re.compile(
    r"thank you for (contacting|your message|reaching)|we('| a)re (currently )?unavailable|out of (the )?office|"
    r"will (get back|respond) (to you )?as soon|obrigad[oa] (por|pelo) (entrar em )?contat|no momento n[aã]o (podemos|estamos)|"
    r"hor[aá]rio de atendimento|retornaremos (em breve|assim que)|gracias por (comunicarte|contactarnos|su mensaje)|fuera de horario", re.I)
ROBO = re.compile(
    r"selecione|please select|select (your|the) language|escolha (uma|a) op[cç][aã]o|digite (o n[uú]mero|1|um n[uú]mero)|"
    r"responda com o n[uú]mero|reply with|consultor[a]? digital|assistente virtual|virtual assistant|"
    r"informe (seu|o seu) (nome|e-?mail)|qual [eé] o seu (nome|e-?mail)|^\s*1\s*[-.)]\s", re.I | re.M)
PEDIDO_VIDEO = re.compile(r"posso (te )?(mandar|enviar|gravar)|can i send|posso mostrar", re.I)
PARE = re.compile(r"n[aã]o (me )?(mande|envie) mais|pare de (me )?mandar|remove|unsubscribe|stop (texting|messaging)|n[aã]o tenho interesse,? (n[aã]o )?insista", re.I)
FUSO_UF = {"CA": -8, "WA": -8, "OR": -8, "NV": -8, "AZ": -7, "CO": -7, "UT": -7, "TX": -6, "IL": -6, "MN": -6, "WI": -6,
           "BC": -8, "ON": -5}  # resto: Leste (-5)


def lead_info(lead_id: str | None) -> dict:
    if not lead_id:
        return {}
    return next((l for l in linhas_planilha() if str(l.get("ID")) == str(lead_id)), {})


def link_wa(telefone: str, texto: str) -> str:
    d = re.sub(r"\D", "", telefone or "")
    if len(d) == 10:
        d = "1" + d
    return f"https://wa.me/{d}?text={urllib.parse.quote(texto)}" if d else ""


def planilha(lead_id: str, campos: dict) -> None:
    """Grava no CRM (crm.py: troque pelo seu CRM)."""
    if not lead_id or not campos:
        return
    from crm import atualizar
    atualizar(lead_id, campos)


def conversa_md(lead: dict, linhas_txt: list[str]) -> None:
    pasta = lead.get("Pasta do lead")
    if not pasta or not linhas_txt:
        return
    arq = IAOPS / str(pasta) / "04-conversa.md"
    arq.parent.mkdir(parents=True, exist_ok=True)
    if not arq.exists():
        arq.write_text(f"# Conversa · {lead.get('Empresa')} ({lead.get('ID')})\n\n", encoding="utf-8")
    with arq.open("a", encoding="utf-8") as f:
        f.write("\n".join(linhas_txt) + "\n")


def recente(dias: int) -> str:
    """Só o que chegou nos últimos dias vira ação; o histórico antigo é da carga inicial (carga_inicial.py)."""
    return (datetime.now() - timedelta(days=dias)).isoformat(timespec="seconds")


def proxima_manha(uf: str) -> str:
    """Meio da manhã (10h) do próximo dia útil no fuso do lead, em horário local do PC (Brasília, -3)."""
    fuso = FUSO_UF.get(str(uf or "").upper(), -5)
    d = datetime.now() + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return (d.replace(hour=10, minute=0, second=0) + timedelta(hours=(-3) - fuso)).isoformat(timespec="minutes")


# ----------------------------------------------------------------- 1. áudios
def transcrever_audios(con) -> int:
    pend = con.execute("SELECT id, texto FROM mensagens WHERE tipo='audio' AND transcricao IS NULL LIMIT 20").fetchall()
    pend = [p for p in pend if Path(p["texto"]).exists()]
    if not pend:
        return 0
    saida = ESTRUTURA / "dados" / "audios" / f"lote-{datetime.now():%H%M%S}.json"
    args = [WHISPER_PY, "-I", str(ESTRUTURA / "reuniao" / "transcrever.py"), str(saida)] + [f"{p['id']}={p['texto']}" for p in pend]
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        vivo(con, "transcricao", ok=False, detalhe=r.stderr[-300:])
        return 0
    por_id: dict[str, list[str]] = {}
    for t in json.loads(saida.read_text(encoding="utf-8")):
        por_id.setdefault(t["quem"], []).append(t["texto"])
    for p in pend:
        con.execute("UPDATE mensagens SET transcricao=? WHERE id=?", (" ".join(por_id.get(str(p["id"]), [])) or "(áudio sem fala)", p["id"]))
    vivo(con, "transcricao", detalhe=f"{len(pend)} áudio(s)")
    return len(pend)


# ----------------------------------------------------------------- 2. triagem
def triagem(con) -> None:
    # reação do lead na nossa pergunta "posso mandar?"
    for m in con.execute("SELECT * FROM mensagens WHERE direcao='out' AND reacao<>'' AND processada=0 AND ts>=?", (recente(7),)).fetchall():
        if any(e in (m["reacao"] or "") for e in ("👍", "❤", "♥")) and PEDIDO_VIDEO.search(m["texto"] or ""):
            evento(con, "aceite_reacao", "carteiro", m["lead_id"], reacao=m["reacao"], chat=m["chat_nome"])
            try:
                planilha(m["lead_id"], {"Disse sim": "sim", "Respondeu": "sim", "Aceite por": "reação", "Temperatura": "quente"})
            except Exception as erro:
                evento(con, "erro", "carteiro", m["lead_id"], texto=f"planilha: {erro}")
            from entrega.sugerir import sugerir
            sugerir(m["lead_id"] or m["chat_nome"], f"{m['chat_nome']} reagiu {m['reacao']} à pergunta do vídeo: é um SIM. Faça o vídeo hoje e envie com \"Vi que você reagiu à nossa mensagem\".",
                    principio="aceite por reação", con=con)
        con.execute("UPDATE mensagens SET processada=1, classe='reacao' WHERE id=?", (m["id"],))
    con.execute("UPDATE mensagens SET processada=1 WHERE direcao='out' AND processada=0 AND ts>=?", (recente(2),))
    for m in con.execute("SELECT * FROM mensagens WHERE direcao='in' AND processada=0 AND ts>=?", (recente(2),)).fetchall():
        texto = m["transcricao"] if m["tipo"] == "audio" else m["texto"]
        if m["tipo"] == "audio" and m["transcricao"] is None:
            continue  # espera a transcrição
        if ROBO.search(texto or ""):
            con.execute("UPDATE mensagens SET processada=1, classe='robo', confianca=0.9 WHERE id=?", (m["id"],))
            ja = con.execute("SELECT 1 FROM eventos WHERE tipo='robo_pausado' AND lead_id IS ? AND json_extract(dados,'$.chat')=?",
                             (m["lead_id"], m["chat_nome"])).fetchone()
            if not ja:
                evento(con, "robo_pausado", "carteiro", m["lead_id"], chat=m["chat_nome"])
                try:
                    planilha(m["lead_id"], {"Bot no caminho": "sim", "Quem respondeu": "robô"})
                except Exception:
                    pass
                try:
                    from campainha import tocar
                    tocar(f"🤖 {m['chat_nome']} caiu em robô. Assuma (Português, seu nome, o e-mail da agência, 'Outro'/'falar com atendente') e marque 'Passei do robô' na ficha do lead.",
                          f"#lead={m['lead_id']}" if m["lead_id"] else "hoje")
                except Exception:
                    pass
        elif AUTOMATICA.search(texto or ""):
            con.execute("UPDATE mensagens SET processada=1, classe='automatica', confianca=0.9 WHERE id=?", (m["id"],))
            ja = con.execute("SELECT 1 FROM eventos WHERE tipo='reforco_agendado' AND lead_id IS ? AND json_extract(dados,'$.chat')=?",
                             (m["lead_id"], m["chat_nome"])).fetchone()
            if not ja:
                evento(con, "reforco_agendado", "carteiro", m["lead_id"], chat=m["chat_nome"], quando=proxima_manha(lead_info(m["lead_id"]).get("UF")))


# ----------------------------------------------------------------- 3. humano → Claude
SISTEMA = ("Você é o assistente de vendas da agência (Dono e Prospector). Português do Brasil, frases curtas, sem travessão. "
           "Você NUNCA envia nada: escreve a próxima mensagem para o dono enviar. Regras: leia "
           r"conhecimento\manual-vendas\00-regras-negocio.md e, pelo 00-INDICE.md, só o arquivo da situação; preço nunca em número "
           "(explique como se forma; faixa só se o lead insistir muito); 'sim' ao vídeo = vídeo no mesmo dia, sem marcar reunião; "
           "'sim' à reunião = link da página de agendamento da Google Agenda e convite a quem decide junto; porteiro = reforço curto "
           "com o achado e 'posso mandar aqui para você passar ao responsável?'; 'pare' = encerrar, sem resposta. Uma pergunta só por mensagem.")


def responder_lote(con, chat: str, lead_id: str | None, ids: list[int]) -> None:
    lead = lead_info(lead_id)
    hist = con.execute("SELECT ts,direcao,tipo,texto,transcricao,reacao,classe FROM mensagens WHERE chat_nome=? ORDER BY ts DESC LIMIT 30",
                       (chat,)).fetchall()[::-1]
    linhas_txt = [f"{h['ts']} · {'IAOPS' if h['direcao']=='out' else 'lead'} · {h['tipo']} · {h['transcricao'] or h['texto']}"
                  + (f" · reação {h['reacao']}" if h["reacao"] else "") for h in hist]
    novas = [f"{h['ts']} · lead · {h['transcricao'] or h['texto']}" for h in hist if h["direcao"] == "in"][-len(ids):]
    if any(PARE.search(n) for n in novas):
        con.execute(f"UPDATE mensagens SET processada=1, classe='pare' WHERE id IN ({','.join('?'*len(ids))})", ids)
        evento(con, "pediu_para_parar", "carteiro", lead_id, chat=chat)
        try:
            planilha(lead_id, {"Status": "Encerrado", "Observação": f"{datetime.now():%Y-%m-%d}: pediu para não receber mais mensagens"})
        except Exception:
            pass
        conversa_md(lead, novas)
        return
    pasta = lead.get("Pasta do lead") or ""
    prompt = (f"Lead: {json.dumps({k: lead.get(k) for k in ('ID','Empresa','Cidade','UF','Nicho','Status','Afinidade','Decisor','Temperatura','Número de envio')}, ensure_ascii=False, default=str)}\n"
              f"Pasta do lead (leia 03-perfil-decisor.md e 01-primeira-mensagem.md se existirem): {IAOPS / pasta if pasta else '(sem pasta)'}\n\n"
              "Conversa (mais antiga primeiro):\n" + "\n".join(linhas_txt) +
              "\n\nResponda SÓ um JSON: {\"classe\": \"sim_video|sim_reuniao|nao|pergunta|preco|objecao|adiamento|porteiro|elogio|outro\", "
              "\"quem_respondeu\": \"decisor|porteiro|desconhecido\", \"confianca\": 0.0-1.0, \"resposta\": \"a mensagem pronta (vazia se não houver o que responder)\", "
              "\"principio\": \"arquivo do manual usado\", \"proximo_passo\": \"uma linha\", \"temperatura\": \"quente|morno|frio\"}")
    from plano_b_failover import pedir
    bruto = pedir("escrever", SISTEMA, prompt, setor="carteiro", ferramentas="Read Grep Glob", pasta=str(PROJETO))
    m = re.search(r"\{.*\}", bruto, re.S)
    r = json.loads(m.group(0)) if m else {"classe": "outro", "confianca": 0.0, "resposta": "", "proximo_passo": "ver a conversa"}
    conf = float(r.get("confianca", 0) or 0)
    con.execute(f"UPDATE mensagens SET processada=1, classe=?, confianca=? WHERE id IN ({','.join('?'*len(ids))})", [r.get("classe"), conf] + ids)
    evento(con, "leitura_ia", "carteiro", lead_id, setor="carteiro", chat=chat, classe=r.get("classe"), confianca=conf)
    from entrega.sugerir import sugerir
    texto = (r.get("resposta") or "").strip()
    aviso = "" if conf >= 0.7 else "⚠️ CONFIRA a leitura: a IA não teve certeza. "
    if texto:
        sugerir(lead_id or chat, f"{aviso}{texto}\n\n(próximo passo: {r.get('proximo_passo','')})",
                link=link_wa(lead.get("WhatsApp") or lead.get("Telefone") or (chat if re.sub(r'\D', '', chat) else ""), texto),
                principio=r.get("principio", ""), con=con)
    elif aviso or r.get("proximo_passo"):
        sugerir(lead_id or chat, f"{aviso}Sem resposta a enviar agora. Próximo passo: {r.get('proximo_passo','')}", principio=r.get("principio", ""), con=con)
    campos = {"Respondeu": "sim", "Temperatura": r.get("temperatura"), "Quem respondeu": r.get("quem_respondeu"),
              "Como respondeu": "áudio" if any("áudio" in l or "audio" in l for l in novas) else "texto"}
    if r.get("classe") == "sim_video":
        campos.update({"Disse sim": "sim", "Aceite por": campos["Como respondeu"]})
    try:
        planilha(lead_id, campos)
    except Exception as erro:
        evento(con, "erro", "carteiro", lead_id, texto=f"planilha: {erro}")
    conversa_md(lead, novas)


def humanos(con) -> int:
    pend = con.execute("SELECT chat_nome, lead_id, GROUP_CONCAT(id) ids, MAX(ts) ultima FROM mensagens "
                       "WHERE direcao='in' AND processada=0 AND classe IS NULL AND ts>=? GROUP BY chat_nome", (recente(2),)).fetchall()
    feitos = 0
    for p in pend:
        try:
            if datetime.now() - datetime.fromisoformat(p["ultima"][:19]) < ESPERA_JUNTAR:
                continue
        except ValueError:
            pass
        pausado = con.execute("SELECT MAX(ts) FROM eventos WHERE tipo='robo_pausado' AND json_extract(dados,'$.chat')=?", (p["chat_nome"],)).fetchone()[0]
        passou = con.execute("SELECT MAX(ts) FROM eventos WHERE tipo='robo_passou' AND lead_id IS ?", (p["lead_id"],)).fetchone()[0]
        if pausado and (not passou or passou < pausado):
            continue  # robô no caminho: zero token até o dono avisar "passei"
        try:
            responder_lote(con, p["chat_nome"], p["lead_id"], [int(i) for i in p["ids"].split(",")])
            feitos += 1
        except Exception as erro:
            vivo(con, "caixa-de-entrada", ok=False, detalhe=f"{p['chat_nome']}: {erro}")
    return feitos


# ----------------------------------------------------------------- 4. reforços
def reforcos(con) -> None:
    from plano_b_failover import pedir
    from entrega.sugerir import sugerir
    # depois do "passei do robô": reforço curto para a pessoa
    for e in con.execute("SELECT * FROM eventos WHERE tipo='robo_passou' AND id NOT IN "
                         "(SELECT CAST(json_extract(dados,'$.evento') AS INTEGER) FROM eventos WHERE tipo='reforco_feito')").fetchall():
        lead = lead_info(e["lead_id"])
        pessoa = json.loads(e["dados"] or "{}").get("pessoa") or ""
        pm = IAOPS / str(lead.get("Pasta do lead") or "") / "01-primeira-mensagem.md"
        base = pm.read_text(encoding="utf-8")[:4000] if lead.get("Pasta do lead") and pm.exists() else ""
        txt = pedir("escrever", SISTEMA, f"O dono passou do robô e chegou a {pessoa or 'um atendente'} na {lead.get('Empresa')}. "
                    f"Escreva o REFORÇO curto (até 50 palavras) com o achado inteiro da 1ª mensagem e o pedido 'posso mandar aqui para você passar ao responsável?'. "
                    f"1ª mensagem e notas:\n{base}\nResponda só com o texto.", setor="carteiro").strip()
        sugerir(e["lead_id"], txt, link=link_wa(lead.get("WhatsApp") or lead.get("Telefone"), txt), principio="reforço depois do robô", con=con)
        evento(con, "reforco_feito", "carteiro", e["lead_id"], evento=e["id"])
    # resposta automática sem humano até o meio da manhã seguinte
    for e in con.execute("SELECT * FROM eventos WHERE tipo='reforco_agendado' AND json_extract(dados,'$.quando')<=? AND id NOT IN "
                         "(SELECT CAST(json_extract(dados,'$.evento') AS INTEGER) FROM eventos WHERE tipo='reforco_feito')",
                         (agora(),)).fetchall():
        d = json.loads(e["dados"] or "{}")
        humano = con.execute("SELECT 1 FROM mensagens WHERE chat_nome=? AND direcao='in' AND classe NOT IN ('automatica','robo') AND ts>?",
                             (d.get("chat"), e["ts"])).fetchone()
        if not humano:
            lead = lead_info(e["lead_id"])
            pm = IAOPS / str(lead.get("Pasta do lead") or "") / "01-primeira-mensagem.md"
            base = pm.read_text(encoding="utf-8")[:4000] if lead.get("Pasta do lead") and pm.exists() else ""
            txt = pedir("escrever", SISTEMA, "O lead respondeu só com mensagem automática. Escreva o reforço curto de bom dia (até 50 palavras): "
                        f"'mandei a mensagem acima fora do horário de vocês' + o achado em uma frase + 'posso mandar?'. Base:\n{base}\nSó o texto.",
                        setor="carteiro").strip()
            sugerir(e["lead_id"] or d.get("chat"), txt, link=link_wa(lead.get("WhatsApp") or lead.get("Telefone"), txt), principio="reforço depois de resposta automática", con=con)
        evento(con, "reforco_feito", "carteiro", e["lead_id"], evento=e["id"])


def main() -> int:
    with conectar() as con:
        transcrever_audios(con)
        triagem(con)
    with conectar() as con:
        n = humanos(con)
        try:
            reforcos(con)
        except Exception as erro:
            vivo(con, "caixa-de-entrada", ok=False, detalhe=f"reforços: {erro}")
        vivo(con, "caixa-de-entrada", detalhe=f"{n} conversa(s) respondida(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
