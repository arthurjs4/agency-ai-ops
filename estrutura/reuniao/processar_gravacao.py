"""Depois da reunião: renomeia a gravação do OBS, transcreve (VENDEDOR e LEAD) e escreve as notas da call.

Decisões de 26/11/2026: OBS com o microfone (faixa 1 = Dono) e o áudio do Chrome/Meet (faixa 2 = lead)
separados; sem transcrição ao vivo; ao parar, o arquivo vira "Reuniao [lead] [data]" pelo título do
evento no Google Agenda; a transcrição fica junto; o Claude escreve as notas (dores, números, quem
decide, objeções com o minuto, minuto do preço, próximo passo ou alerta, coach contra o roteiro) e
o follow-up pós-reunião vira sugestão no painel. Pedir permissão para gravar no início de toda call
(obrigatório em FL, CA, MA e CT).

Roda a cada 5 min (agendado no módulo 08). Só pega MKV parado há pelo menos 2 min (gravação terminada).
Variáveis: IAOPS_GRAVACOES (pasta do OBS), IAOPS_AGENDA_ICS (endereço secreto iCal da Google Agenda),
IAOPS_WHISPER_PY (python com faster-whisper).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from db import conectar, evento, vivo  # noqa: E402

from config import BASE as IAOPS, DADOS_CLIENTES, GRAVACOES, LEADS_DIR as PROSPECTS, WHISPER_PY  # noqa: E402
FEITOS = AQUI.parent / "dados" / "gravacoes_processadas.json"


def _slug(t: str) -> str:
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def eventos_csv() -> list[dict]:
    """Agenda exportada pelo Apps Script (iaops-agenda.csv no Drive da empresa, sincronizado no PC). Caminho padrão."""
    import csv
    arq = DADOS_CLIENTES / "iaops-agenda.csv"
    if not arq.exists():
        return []
    evs = []
    for l in csv.DictReader(arq.open(encoding="utf-8-sig")):
        try:
            ini = datetime.fromisoformat(l["inicio"].replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
            fim = datetime.fromisoformat(l["fim"].replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
        except (KeyError, ValueError):
            continue
        evs.append({"titulo": l.get("titulo", ""), "ini": ini, "fim": fim, "descricao": l.get("descricao", "")})
    return evs


def eventos_agenda() -> list[dict]:
    """Agenda: primeiro o CSV do Apps Script; se houver IAOPS_AGENDA_ICS (endereço secreto iCal), também serve."""
    url = os.environ.get("IAOPS_AGENDA_ICS")
    if not url:
        return eventos_csv()
    txt = urllib.request.urlopen(url, timeout=30).read().decode("utf-8", "replace").replace("\r\n ", "")
    evs = []
    for bloco in txt.split("BEGIN:VEVENT")[1:]:
        def campo(nome):
            m = re.search(rf"^{nome}[^:\n]*:(.+)$", bloco, re.M)
            return m.group(1).strip() if m else ""
        def quando(v):
            v = v.strip()
            fmt = "%Y%m%dT%H%M%SZ" if v.endswith("Z") else "%Y%m%dT%H%M%S"
            try:
                d = datetime.strptime(v, fmt)
            except ValueError:
                return None
            return d.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None) if v.endswith("Z") else d
        ini, fim = quando(campo("DTSTART")), quando(campo("DTEND"))
        if ini:
            evs.append({"titulo": campo("SUMMARY").replace("\\,", ","), "ini": ini, "fim": fim or ini + timedelta(hours=1),
                        "descricao": campo("DESCRIPTION").replace("\\n", "\n")[:3000]})
    return evs


def achar_evento(inicio_gravacao: datetime, evs: list[dict]) -> dict | None:
    perto = [e for e in evs if e["ini"] - timedelta(minutes=20) <= inicio_gravacao <= e["fim"] + timedelta(minutes=10)]
    return min(perto, key=lambda e: abs((e["ini"] - inicio_gravacao).total_seconds())) if perto else None


def achar_pasta_lead(titulo: str) -> Path | None:
    s = _slug(titulo)
    melhores = [p for p in PROSPECTS.iterdir() if p.is_dir() and p.name in s] if PROSPECTS.exists() else []
    return max(melhores, key=lambda p: len(p.name)) if melhores else None


def nome_lead(titulo: str) -> str:
    t = re.sub(r"(?i)\b(reuni[aã]o|call|meet|iaops|ia ops|com|with)\b", " ", titulo)
    t = re.sub(r"[^\w&.\- ]", " ", t)
    return re.sub(r"\s+", " ", t).strip(" -.") or "lead"


def transcrever(mkv: Path, json_saida: Path) -> list[dict]:
    r = subprocess.run([WHISPER_PY, "-I", str(AQUI / "transcrever.py"), str(json_saida), f"VENDEDOR={mkv}#0", f"LEAD={mkv}#1"],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-800:])
    return json.loads(json_saida.read_text(encoding="utf-8"))


def texto_transcricao(trechos: list[dict]) -> str:
    return "\n".join(f"[{int(t['ini'] // 60):02d}:{int(t['ini'] % 60):02d}] {t['quem']}: {t['texto']}" for t in trechos)


def notas(transcricao: str, pasta_lead: Path | None, evento_agenda: dict | None) -> str:
    from plano_b_failover import pedir
    roteiro = ""
    if pasta_lead and (pasta_lead / "07-reuniao.md").exists():
        roteiro = (pasta_lead / "07-reuniao.md").read_text(encoding="utf-8")[:6000]
    prompt = f"""Notas da reunião de venda da agência (o dono conduz; a meta era fechar na call).
Formulário e descrição do agendamento: {evento_agenda.get('descricao','') if evento_agenda else '(sem evento achado)'}
Roteiro preparado (07-reuniao.md): {roteiro or '(não havia)'}

Transcrição com minuto e quem fala:
{transcricao[:120000]}

Escreva em português do Brasil, sem travessão, com o minuto entre colchetes em cada item:
## Resumo (3 linhas)
## Dores e números ditos pelo lead
## Quem decide e quem influencia
## Objeções (o que ele disse, o minuto, como o dono respondeu e se resolveu)
## Preço (minuto em que apareceu e a reação)
## Resultado: fechou? Se não, o próximo passo combinado com data. Se não houve data, ALERTA.
## Coach: o que seguiu e o que fugiu do roteiro, e 3 melhorias para a próxima (cite o princípio do manual quando couber)
## Follow-up pós-reunião (a mensagem pronta, curta, citando as palavras dele, uma pergunta só, sem pressão)
Nada inventado: o que não foi dito, escreva "não apareceu"."""
    return pedir("escrever", "", prompt, setor="notas-reuniao", timeout=1800)


def processar(mkv: Path, evs: list[dict]) -> dict:
    inicio = datetime.fromtimestamp(mkv.stat().st_ctime)
    m = re.search(r"(\d{4}-\d{2}-\d{2})[ _](\d{2})-(\d{2})-(\d{2})", mkv.name)  # padrão de nome do OBS
    if m:
        inicio = datetime.strptime(f"{m.group(1)} {m.group(2)}:{m.group(3)}:{m.group(4)}", "%Y-%m-%d %H:%M:%S")
    ev = achar_evento(inicio, evs)
    lead = nome_lead(ev["titulo"]) if ev else "sem-agenda"
    pasta_lead = achar_pasta_lead(ev["titulo"]) if ev else None
    destino = (pasta_lead / "reuniao") if pasta_lead else GRAVACOES / "processadas"
    destino.mkdir(parents=True, exist_ok=True)
    base = f"Reuniao {lead} {inicio:%Y-%m-%d}"
    novo = destino / f"{base}{mkv.suffix}"
    n = 2
    while novo.exists():
        novo = destino / f"{base} ({n}){mkv.suffix}"
        n += 1
    mkv.rename(novo)
    trechos = transcrever(novo, destino / f"{base}.json")
    transc = texto_transcricao(trechos)
    (destino / f"Transcricao {lead} {inicio:%Y-%m-%d}.md").write_text(f"# Transcrição · {lead} · {inicio:%d/%m/%Y %H:%M}\n\n{transc}\n", encoding="utf-8")
    texto_notas = notas(transc, pasta_lead, ev)
    (destino / f"Notas {lead} {inicio:%Y-%m-%d}.md").write_text(texto_notas, encoding="utf-8")
    fu = re.search(r"## Follow-up p[óo]s-reuni[ãa]o\s*\n(.+?)(\n## |\Z)", texto_notas, re.S)
    if fu:
        from entrega.sugerir import sugerir  # módulo 05
        sugerir(lead, fu.group(1).strip(), principio="follow-up pós-reunião")
    return {"arquivo": str(novo), "lead": lead, "pasta_lead": str(pasta_lead) if pasta_lead else None, "trechos": len(trechos)}


def main() -> int:
    feitos = set(json.loads(FEITOS.read_text(encoding="utf-8"))) if FEITOS.exists() else set()
    GRAVACOES.mkdir(parents=True, exist_ok=True)
    prontos = [p for p in GRAVACOES.glob("*.mkv") if str(p) not in feitos and time.time() - p.stat().st_mtime > 120]
    if not prontos:
        with conectar() as con:
            vivo(con, "gravacao", detalhe="nada novo")
        return 0
    try:
        evs = eventos_agenda()
    except Exception as erro:
        evs = []
        with conectar() as con:
            vivo(con, "gravacao", ok=False, detalhe=f"agenda: {erro}")
    for mkv in prontos:
        try:
            r = processar(mkv, evs)
            with conectar() as con:
                evento(con, "reuniao_processada", "gravacao", None, **r)
                vivo(con, "gravacao", detalhe=f"processada: {r['lead']}")
            try:
                from campainha import tocar
                tocar(f"🎙️ Reunião com {r['lead']} transcrita: notas e follow-up prontos", "hoje")
            except Exception:
                pass
        except Exception as erro:
            with conectar() as con:
                vivo(con, "gravacao", ok=False, detalhe=f"{mkv.name}: {erro}")
        feitos.add(str(mkv))
    FEITOS.parent.mkdir(parents=True, exist_ok=True)
    FEITOS.write_text(json.dumps(sorted(feitos)), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
