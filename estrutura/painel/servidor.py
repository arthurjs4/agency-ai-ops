"""Painel da agência: o único lugar de trabalho de Dono e Prospector (decisão de 27/11/2026).

Servidor web local, só com a biblioteca padrão do Python (nada para instalar), rodando no
PC-servidor. O prospector acessa de fora pela VPN privada (Tailscale) com login próprio.
Navegar no painel não gasta token: ele lê o banco (`estrutura\\dados\\iaops.db`), os arquivos
e uma cópia da planilha. A IA só entra em "Perguntar ao Claude" (fila processada por um
trabalhador em segundo plano, pela porta única `plano_b_failover.pedir`).

Uso:
  python servidor.py                      sobe em http://127.0.0.1:8765
  python servidor.py --usuario dono     cria ou troca a senha de um usuário (pede no terminal)
Variáveis: IAOPS_PAINEL_PORTA (8765), IAOPS_PAINEL_SEGREDO (chave dos cookies; gerada na 1ª vez).
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import hmac
import json
import os
import secrets
import shutil
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

AQUI = Path(__file__).resolve().parent
ESTRUTURA = AQUI.parent
sys.path.insert(0, str(ESTRUTURA))
sys.path.insert(0, str(ESTRUTURA / "placar"))
from db import agora, conectar, evento, vivo  # noqa: E402

from config import APROVADOR, BASE as IAOPS, LEADS_DIR as PROSPECTS, MANUAL, PLANILHA, PROJETO  # noqa: E402
SEGREDO_ARQ = ESTRUTURA / "dados" / ".painel_segredo"
ESTATICO = AQUI / "static"

# Assunto da pergunta → nível do modelo (Haiku, Sonnet, Opus). "Pensar mais" sobe um nível.
ASSUNTOS = {
    "geral": "classificar", "lead": "escrever", "prospeccao": "escrever", "metricas": "escrever",
    "cliente": "escrever", "conteudo": "escrever", "objecao": "estrategia", "reuniao": "estrategia",
    "estrutura": "estrategia",
}
SUBIR = {"classificar": "escrever", "escrever": "estrategia", "estrategia": "estrategia"}
# Peças vigiadas no Mapa da estrutura e o intervalo máximo esperado entre sinais de vida (min).
PECAS = {"carteiro-P1": 10, "carteiro-P2": 10, "carteiro-principal": 10, "caixa-de-entrada": 10,
         "transcricao": 60, "painel": 5, "placar-coleta": 26 * 60, "auto-melhoria": 8 * 24 * 60,
         "backup": 26 * 60, "vigia-clientes": 26 * 60, "gravacao": 7 * 24 * 60}


# ------------------------------------------------------------------ segurança
def _segredo() -> bytes:
    if os.environ.get("IAOPS_PAINEL_SEGREDO"):
        return os.environ["IAOPS_PAINEL_SEGREDO"].encode()
    SEGREDO_ARQ.parent.mkdir(parents=True, exist_ok=True)
    if not SEGREDO_ARQ.exists():
        SEGREDO_ARQ.write_text(secrets.token_hex(32), encoding="utf-8")
    return SEGREDO_ARQ.read_text(encoding="utf-8").strip().encode()


def _hash_senha(senha: str, sal: str | None = None) -> str:
    sal = sal or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal.encode(), 200_000).hex()
    return f"{sal}${h}"


def _senha_ok(senha: str, guardada: str) -> bool:
    sal, _ = guardada.split("$", 1)
    return hmac.compare_digest(_hash_senha(senha, sal), guardada)


def _token(nome: str) -> str:
    validade = int(time.time()) + 14 * 24 * 3600
    corpo = f"{nome}|{validade}"
    assinatura = hmac.new(_segredo(), corpo.encode(), hashlib.sha256).hexdigest()
    return f"{corpo}|{assinatura}"


def _quem(token: str | None) -> str | None:
    try:
        nome, validade, assinatura = (token or "").split("|")
        esperado = hmac.new(_segredo(), f"{nome}|{validade}".encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(esperado, assinatura) and int(validade) > time.time():
            return nome
    except ValueError:
        pass
    return None


# ------------------------------------------------------------------ dados
_cache = {"t": 0.0, "leads": []}


def leads_planilha() -> list[dict]:
    """Cópia da planilha a cada 5 min (o Drive pode estar sincronizando; nunca grava nela)."""
    if time.time() - _cache["t"] < 300 and _cache["leads"]:
        return _cache["leads"]
    try:
        import openpyxl
        tmp = Path(tempfile.gettempdir()) / "iaops_painel_planilha.xlsx"
        shutil.copy2(PLANILHA, tmp)
        ws = openpyxl.load_workbook(tmp, read_only=True, data_only=True)["Leads"]
        linhas = list(ws.iter_rows(values_only=True))
        cab = [str(c or "") for c in linhas[0]]
        _cache["leads"] = [{k: (v.isoformat()[:10] if hasattr(v, "isoformat") else v) for k, v in zip(cab, l)}
                           for l in linhas[1:] if any(l)]
        _cache["t"] = time.time()
    except Exception as erro:
        with conectar() as con:
            vivo(con, "painel-planilha", ok=False, detalhe=str(erro))
    return _cache["leads"]


def mapa_estrutura(con) -> list[dict]:
    saida = []
    linhas = {r["peca"]: dict(r) for r in con.execute("SELECT * FROM saude")}
    for peca, limite in {**PECAS, **{p: 60 * 24 for p in linhas if p not in PECAS}}.items():
        r = linhas.get(peca, {})
        ok = r.get("ultimo_ok")
        erro = r.get("ultimo_erro")
        if not ok and not erro:
            estado = "sem sinal"
        elif erro and (not ok or erro > ok):
            estado = "erro"
        elif ok and datetime.fromisoformat(ok) < datetime.now() - timedelta(minutes=limite):
            estado = "parado"
        else:
            estado = "ok"
        saida.append({"peca": peca, "estado": estado, "ultimo_ok": ok, "ultimo_erro": erro, "detalhe": r.get("detalhe")})
    return saida


def filas_paradas(con) -> list[str]:
    q = []
    lim = (datetime.now() - timedelta(minutes=15)).isoformat()
    n = con.execute("SELECT COUNT(*) FROM mensagens WHERE processada=0 AND ts<?", (lim,)).fetchone()[0]
    if n:
        q.append(f"{n} mensagem(ns) de lead esperando a IA há mais de 15 min")
    lim2 = (datetime.now() - timedelta(hours=2)).isoformat()
    n = con.execute("SELECT COUNT(*) FROM sugestoes WHERE status='nova' AND ts<?", (lim2,)).fetchone()[0]
    if n:
        q.append(f"{n} sugestão(ões) de resposta sem envio há mais de 2 h")
    n = con.execute("SELECT COUNT(*) FROM eventos WHERE tipo='robo_pausado' AND ts<? AND lead_id NOT IN "
                    "(SELECT lead_id FROM eventos WHERE tipo='robo_passou' AND lead_id IS NOT NULL)",
                    ((datetime.now() - timedelta(hours=24)).isoformat(),)).fetchone()[0]
    if n:
        q.append(f"{n} lead(s) parado(s) em robô há mais de 24 h (avise 'passei' ou descarte)")
    n = con.execute("SELECT COUNT(*) FROM perguntas WHERE status='nova' AND ts<?", (lim,)).fetchone()[0]
    if n:
        q.append(f"{n} pergunta(s) ao Claude sem resposta há mais de 15 min")
    return q


def uso_ia() -> dict:
    arq = ESTRUTURA / "dados" / "uso_claude.jsonl"
    hoje = datetime.now().date().isoformat()
    semana = (datetime.now() - timedelta(days=7)).isoformat()
    tot = {"hoje_tokens": 0, "semana_tokens": 0, "semana_api_usd": 0.0, "por_setor": {}}
    if arq.exists():
        for l in arq.read_text(encoding="utf-8").splitlines():
            try:
                u = json.loads(l)
            except json.JSONDecodeError:
                continue
            t = int(u.get("tokens_in", 0)) + int(u.get("tokens_out", 0))
            if u.get("ts", "") >= semana:
                tot["semana_tokens"] += t
                tot["por_setor"][u.get("setor", "geral")] = tot["por_setor"].get(u.get("setor", "geral"), 0) + t
                if u.get("via") == "api":
                    tot["semana_api_usd"] += float(u.get("usd", 0))
            if u.get("ts", "").startswith(hoje):
                tot["hoje_tokens"] += t
    try:
        from plano_b_failover import estado
        tot["plano_b"] = estado()
    except Exception:
        tot["plano_b"] = None
    tot["semana_api_usd"] = round(tot["semana_api_usd"], 2)
    return tot


def ficha_lead(con, lid: str) -> dict:
    linha = next((l for l in leads_planilha() if str(l.get("ID")) == lid), {})
    msgs = [dict(r) for r in con.execute("SELECT ts,numero,direcao,tipo,texto,transcricao,reacao,classe FROM mensagens "
                                         "WHERE lead_id=? ORDER BY ts DESC LIMIT 60", (lid,))]
    sug = [dict(r) for r in con.execute("SELECT id,ts,texto,link,principio,status FROM sugestoes WHERE lead_id=? ORDER BY ts DESC LIMIT 20", (lid,))]
    notas = [dict(r) for r in con.execute("SELECT ts,quem,texto FROM notas_ia WHERE lead_id=? ORDER BY ts DESC", (lid,))]
    arquivos = []
    pasta = linha.get("Pasta do lead")
    if pasta:
        p = IAOPS / str(pasta)
        if p.exists():
            arquivos = sorted(x.name for x in p.iterdir() if x.is_file())
    return {"planilha": linha, "mensagens": msgs, "sugestoes": sug, "notas_ia": notas, "arquivos": arquivos}


# ------------------------------------------------------------------ perguntas ao Claude
def contexto_pergunta(con, assunto: str, ref: str | None) -> str:
    """Pacote de contexto pelo assunto. Nunca inclui a tabela chat."""
    partes = [f"Assunto: {assunto}. Responda em português do Brasil, frases curtas, sem travessão. "
              "Diga de onde tirou cada dado (arquivo, mensagem, número, trecho do manual). Se faltar informação, diga o que falta; nunca invente. "
              "Você só lê: não altere arquivos. Mudança de estrutura o dono faz numa sessão dele."]
    if assunto in ("lead", "objecao", "reuniao") and ref:
        f = ficha_lead(con, ref)
        partes.append("Lead (linha da planilha): " + json.dumps(f["planilha"], ensure_ascii=False, default=str)[:3000])
        partes.append("Últimas mensagens: " + json.dumps(f["mensagens"][:25], ensure_ascii=False)[:5000])
        partes.append("Notas para a IA: " + json.dumps(f["notas_ia"], ensure_ascii=False)[:1500])
        partes.append(f"Arquivos do lead (leia o que precisar): {f['planilha'].get('Pasta do lead')} -> {f['arquivos']}")
    if assunto in ("lead", "objecao", "reuniao", "conteudo"):
        partes.append(f"manual de vendas: leia {MANUAL / '00-regras-negocio.md'} e, pelo {MANUAL / '00-INDICE.md'}, só o arquivo da situação.")
    if assunto in ("metricas", "prospeccao", "estrutura"):
        dia = con.execute("SELECT MAX(dia) FROM metricas").fetchone()[0]
        partes.append("Placar: " + json.dumps([dict(r) for r in con.execute(
            "SELECT elo,metrica,valor FROM metricas WHERE dia=? AND valor IS NOT NULL", (dia,))], ensure_ascii=False)[:5000])
    if assunto == "estrutura":
        partes.append("Mapa da estrutura: " + json.dumps(mapa_estrutura(con), ensure_ascii=False)[:4000])
    return "\n\n".join(partes)


def trabalhador_perguntas(parar: threading.Event) -> None:
    while not parar.is_set():
        try:
            with conectar() as con:
                vivo(con, "painel")
                p = con.execute("SELECT * FROM perguntas WHERE status='nova' ORDER BY id LIMIT 1").fetchone()
                if p:
                    con.execute("UPDATE perguntas SET status='respondendo' WHERE id=?", (p["id"],))
                    ctx = contexto_pergunta(con, p["assunto"], json.loads(p["contexto"] or "{}").get("ref"))
            if p:
                from plano_b_failover import pedir
                import plano_b_failover as pb
                c = json.loads(p["contexto"] or "{}")
                nivel = ASSUNTOS.get(p["assunto"], "escrever")
                if c.get("pensar_mais"):
                    nivel = SUBIR[nivel]
                try:
                    resp = pedir(nivel, ctx, p["pergunta"], setor="pergunta-" + p["assunto"],
                                 ferramentas="Read Grep Glob WebSearch WebFetch", pasta=str(PROJETO), sessao=c.get("sessao"))
                    sessao, status = pb.ULTIMA_SESSAO, "respondida"
                except Exception as erro:
                    resp, sessao, status = f"Não consegui responder agora: {erro}", None, "erro"
                with conectar() as con:
                    con.execute("UPDATE perguntas SET resposta=?, modelo=?, sessao=?, status=? WHERE id=?",
                                (resp, nivel, sessao, status, p["id"]))
                continue
        except Exception as erro:
            try:
                with conectar() as con:
                    vivo(con, "painel", ok=False, detalhe=f"trabalhador: {erro}")
            except Exception:
                pass
        parar.wait(5)


# ------------------------------------------------------------------ HTTP
class Painel(BaseHTTPRequestHandler):
    server_version = "IAOPSPainel/1.0"

    def log_message(self, *a):  # silencioso
        pass

    def _json(self, dados, status=200, cookie: str | None = None):
        corpo = json.dumps(dados, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if cookie is not None:
            self.send_header("Set-Cookie", f"iaops={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=1209600"
                             + ("; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""))
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _arquivo(self, caminho: Path):
        tipos = {".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".svg": "image/svg+xml",
                 ".json": "application/json", ".webmanifest": "application/manifest+json", ".png": "image/png"}
        if not caminho.exists() or ESTATICO.resolve() not in caminho.resolve().parents and caminho.resolve() != ESTATICO.resolve():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        dados = caminho.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", tipos.get(caminho.suffix, "application/octet-stream") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def _usuario(self) -> str | None:
        for parte in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = parte.strip().partition("=")
            if k == "iaops":
                return _quem(v)
        return None

    def _corpo(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > 2_000_000:
            return {}
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return {}

    # ---------------- GET
    def do_GET(self):
        url = urlparse(self.path)
        if not url.path.startswith("/api/"):
            alvo = ESTATICO / (url.path.lstrip("/") or "index.html")
            return self._arquivo(alvo if alvo.is_file() else ESTATICO / "index.html")
        quem = self._usuario()
        if url.path == "/api/eu":
            return self._json({"usuario": quem, "aprovador": quem == APROVADOR})
        if not quem:
            return self._json({"erro": "entre com seu usuário"}, 401)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        with conectar() as con:
            if url.path == "/api/hoje":
                return self._json({
                    "sugestoes": [dict(r) for r in con.execute(
                        "SELECT id,ts,lead_id,texto,link,principio FROM sugestoes WHERE status='nova' ORDER BY ts LIMIT 50")],
                    "propostas_pendentes": con.execute("SELECT COUNT(*) FROM propostas WHERE status='pendente'").fetchone()[0],
                    "alertas": [json.loads(r["dados"]).get("texto") for r in con.execute(
                        "SELECT dados FROM eventos WHERE tipo IN ('anomalia','alarme') AND ts>=? ORDER BY ts DESC LIMIT 20",
                        ((datetime.now() - timedelta(days=2)).isoformat(),))],
                    "filas": filas_paradas(con),
                    "estrutura": [m for m in mapa_estrutura(con) if m["estado"] != "ok"],
                })
            if url.path == "/api/estrutura":
                return self._json({"pecas": mapa_estrutura(con), "filas": filas_paradas(con), "ia": uso_ia()})
            if url.path == "/api/metricas":
                return self._json([dict(r) for r in con.execute(
                    "SELECT dia,elo,metrica,valor FROM metricas WHERE valor IS NOT NULL AND dia>=? ORDER BY dia",
                    ((datetime.now() - timedelta(days=int(q.get("dias", 90)))).date().isoformat(),))])
            if url.path == "/api/leads":
                campos = ["ID", "Empresa", "Cidade", "UF", "Nicho", "Prio", "Status", "Afinidade", "Temperatura",
                          "Data 1ª msg", "Respondeu", "Disse sim", "Vídeo enviado", "Reunião", "Fechou", "Responsável", "Número de envio"]
                return self._json([{c: l.get(c) for c in campos} for l in leads_planilha()])
            if url.path == "/api/lead":
                evento(con, "tela_aberta", quem, q.get("id"), tela="lead")
                return self._json(ficha_lead(con, q.get("id", "")))
            if url.path == "/api/propostas":
                saida = []
                for r in con.execute("SELECT * FROM propostas ORDER BY CASE status WHEN 'pendente' THEN 0 WHEN 'aprovada' THEN 1 ELSE 2 END, ts DESC LIMIT 100"):
                    d = dict(r)
                    try:
                        d["texto"] = Path(d["arquivo"]).read_text(encoding="utf-8")
                    except OSError:
                        d["texto"] = ""
                    saida.append(d)
                return self._json(saida)
            if url.path == "/api/placar":
                return self._json({
                    "experimentos": [dict(r) for r in con.execute("SELECT * FROM experimentos ORDER BY id DESC LIMIT 30")],
                    "instintos": [dict(r) for r in con.execute("SELECT * FROM instintos ORDER BY atualizado DESC LIMIT 50")],
                    "correcoes": [dict(r) for r in con.execute("SELECT setor, tipo_erro, COUNT(*) n FROM correcoes GROUP BY setor, tipo_erro ORDER BY n DESC")],
                })
            if url.path == "/api/perguntas":
                return self._json([dict(r) for r in con.execute("SELECT * FROM perguntas ORDER BY id DESC LIMIT 50")])
            if url.path == "/api/chat":  # privado: só o painel lê; nenhum código de IA usa esta tabela
                return self._json([dict(r) for r in con.execute("SELECT * FROM chat ORDER BY id DESC LIMIT 200")][::-1])
            if url.path == "/api/alertas":
                return self._json([dict(r) for r in con.execute("SELECT ts,tipo,origem,lead_id,dados FROM eventos ORDER BY id DESC LIMIT 300")])
            if url.path == "/api/conhecimento":
                return self._json(sorted(p.name for p in MANUAL.glob("*.md")) if MANUAL.exists() else [])
        self._json({"erro": "não existe"}, 404)

    # ---------------- POST
    def do_POST(self):
        url = urlparse(self.path)
        b = self._corpo()
        if url.path == "/api/entrar":
            with conectar() as con:
                u = con.execute("SELECT * FROM usuarios WHERE nome=?", (b.get("nome", ""),)).fetchone()
                if u and _senha_ok(b.get("senha", ""), u["senha"]):
                    evento(con, "login", u["nome"])
                    return self._json({"ok": True, "usuario": u["nome"]}, cookie=_token(u["nome"]))
            time.sleep(1)
            return self._json({"erro": "usuário ou senha errados"}, 401)
        if url.path == "/api/sair":
            return self._json({"ok": True}, cookie="")
        quem = self._usuario()
        if not quem:
            return self._json({"erro": "entre com seu usuário"}, 401)
        import nucleo
        with conectar() as con:
            if url.path == "/api/perguntar":
                assunto = b.get("assunto") if b.get("assunto") in ASSUNTOS else "geral"
                ctx = {"ref": b.get("ref"), "pensar_mais": bool(b.get("pensar_mais")), "sessao": b.get("sessao")}
                cur = con.execute("INSERT INTO perguntas(ts,quem,assunto,contexto,pergunta) VALUES(?,?,?,?,?)",
                                  (agora(), quem, assunto, json.dumps(ctx), (b.get("pergunta") or "")[:8000]))
                return self._json({"id": cur.lastrowid})
            if url.path == "/api/decidir":
                try:
                    return self._json({"status": nucleo.decidir(con, b["id"], b["decisao"], quem, b.get("motivo", ""))})
                except PermissionError as erro:
                    return self._json({"erro": str(erro)}, 403)
            if url.path == "/api/corrigir":
                r = nucleo.registrar_correcao(con, quem, b.get("setor", "geral"), b.get("tipo_erro", "fato"),
                                              b.get("referencia", ""), b.get("viu", ""), b.get("concluiu", ""),
                                              b.get("certo", ""), b.get("motivo", ""), bool(b.get("grave")), bool(b.get("regra")))
                return self._json(r)
            if url.path == "/api/sugestao":  # vocês marcam o que fizeram com a sugestão
                st = b.get("status")
                if st not in ("enviada", "editada", "descartada"):
                    return self._json({"erro": "status inválido"}, 400)
                con.execute("UPDATE sugestoes SET status=?, texto_enviado=? WHERE id=?", (st, b.get("texto_enviado"), b.get("id")))
                evento(con, "sugestao_" + st, quem, b.get("lead_id"), id=b.get("id"))
                return self._json({"ok": True})
            if url.path == "/api/nota_ia":
                con.execute("INSERT INTO notas_ia(lead_id,ts,quem,texto) VALUES(?,?,?,?)", (b.get("lead_id"), agora(), quem, b.get("texto", "")[:2000]))
                return self._json({"ok": True})
            if url.path == "/api/robo_passou":
                evento(con, "robo_passou", quem, b.get("lead_id"), pessoa=b.get("pessoa"))
                return self._json({"ok": True})
            if url.path == "/api/chat":
                con.execute("INSERT INTO chat(ts,de,texto,lead_id) VALUES(?,?,?,?)", (agora(), quem, (b.get("texto") or "")[:4000], b.get("lead_id")))
                try:
                    from campainha import tocar
                    outro = "Prospector" if quem == "Dono" else "Dono"
                    tocar(f"💬 {quem} mandou mensagem para {outro} no painel", "chat")
                except Exception:
                    pass
                return self._json({"ok": True})
            if url.path == "/api/tela":
                evento(con, "tela_aberta", quem, None, tela=b.get("tela"))
                return self._json({"ok": True})
        self._json({"erro": "não existe"}, 404)


def criar_usuario(nome: str, papel: str) -> None:
    senha = getpass.getpass(f"Senha para {nome}: ")
    if len(senha) < 10:
        sys.exit("Use pelo menos 10 caracteres.")
    with conectar() as con:
        con.execute("INSERT INTO usuarios(nome,senha,papel) VALUES(?,?,?) ON CONFLICT(nome) DO UPDATE SET senha=excluded.senha, papel=excluded.papel",
                    (nome, _hash_senha(senha), papel))
    print("ok")


def subir(porta: int, host: str = "127.0.0.1") -> tuple[ThreadingHTTPServer, threading.Event]:
    srv = ThreadingHTTPServer((host, porta), Painel)
    parar = threading.Event()
    threading.Thread(target=trabalhador_perguntas, args=(parar,), daemon=True).start()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, parar


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--usuario")
    ap.add_argument("--papel", default="membro")
    a = ap.parse_args()
    if a.usuario:
        criar_usuario(a.usuario, "aprovador" if a.usuario == APROVADOR else a.papel)
        sys.exit(0)
    porta = int(os.environ.get("IAOPS_PAINEL_PORTA", "8765"))
    # 127.0.0.1 = só este PC. Com o Tailscale, IAOPS_PAINEL_HOST=0.0.0.0 e o firewall libera só a faixa 100.64.0.0/10.
    srv, parar = subir(porta, os.environ.get("IAOPS_PAINEL_HOST", "127.0.0.1"))
    print(f"Painel em http://127.0.0.1:{porta}  (Ctrl+C para parar)")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        parar.set()
        srv.shutdown()
