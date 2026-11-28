"""Receptor do carteiro: recebe o que as extensões (um perfil do Chrome por número) leem do WhatsApp Web.

Só escuta em 127.0.0.1:8766 (nunca fora do PC) e exige o token IAOPS_CARTEIRO_TOKEN.
Grava mensagens no banco (sem repetir), salva áudios para a transcrição, registra prévias
(fora do horário), a lista de não lidas da carga inicial e o sinal de vida de cada número.
O processamento (triagem, Claude, sugestões) é do `processar.py`.
"""
from __future__ import annotations

import base64
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))
from db import agora, conectar, evento, hash_msg, vivo  # noqa: E402
from leads import achar_lead  # noqa: E402

TOKEN = os.environ.get("IAOPS_CARTEIRO_TOKEN", "")
AUDIOS = AQUI.parent / "dados" / "audios"


def gravar_mensagens(con, numero: str, chat: str, msgs: list[dict], audios: list[dict]) -> int:
    lead_id, telefone = achar_lead(chat)
    novas = 0
    for m in msgs:
        h = hash_msg(numero, chat, m.get("id", ""), m.get("texto", ""))
        cur = con.execute(
            "INSERT OR IGNORE INTO mensagens(ts,numero,chat_id,chat_nome,telefone,direcao,tipo,texto,citada,reacao,lead_id,hash) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (m.get("ts") or agora(), numero, m.get("id"), chat, telefone, m.get("direcao"), m.get("tipo", "texto"),
             m.get("texto", ""), m.get("citada", ""), m.get("reacao", ""), lead_id, h))
        novas += cur.rowcount
    for a in audios:
        if a.get("erro") or not a.get("base64"):
            evento(con, "audio_pendente", "carteiro", lead_id, chat=chat, erro=a.get("erro"))
            continue
        AUDIOS.mkdir(parents=True, exist_ok=True)
        ext = ".ogg" if "ogg" in (a.get("mime") or "") else ".webm" if "webm" in (a.get("mime") or "") else ".bin"
        arq = AUDIOS / f"{hash_msg(numero, a['id'])}{ext}"
        arq.write_bytes(base64.b64decode(a["base64"]))
        h = hash_msg(numero, chat, a["id"], "audio")
        cur = con.execute(
            "INSERT OR IGNORE INTO mensagens(ts,numero,chat_id,chat_nome,telefone,direcao,tipo,texto,lead_id,hash) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (agora(), numero, a["id"], chat, telefone, a.get("direcao", "in"), "audio", str(arq), lead_id, h))
        novas += cur.rowcount
    return novas


class Receptor(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _resp(self, dados, status=200):
        corpo = json.dumps(dados, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        if not TOKEN or self.headers.get("X-IAOPS-Token") != TOKEN:
            return self._resp({"erro": "token"}, 403)
        n = int(self.headers.get("Content-Length") or 0)
        if n > 60_000_000:
            return self._resp({"erro": "grande demais"}, 413)
        try:
            b = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._resp({"erro": "json"}, 400)
        numero = str(b.get("numero", "?"))
        with conectar() as con:
            if self.path == "/mensagens":
                novas = gravar_mensagens(con, numero, b.get("chat", ""), b.get("mensagens", []), b.get("audios", []))
                vivo(con, f"carteiro-{numero}", detalhe=f"{novas} nova(s)")
                return self._resp({"ok": True, "novas": novas})
            if self.path == "/previas":
                for p in b.get("previas", []):
                    lead_id, _ = achar_lead(p.get("chat", ""))
                    evento(con, "previa", f"carteiro-{numero}", lead_id, chat=p.get("chat"), previa=p.get("previa"))
                return self._resp({"ok": True})
            if self.path == "/naolidas":
                evento(con, "nao_lidas_antes_da_carga", f"carteiro-{numero}", None, chats=b.get("chats", []))
                try:
                    from campainha import tocar
                    tocar(f"📥 Carga inicial ({numero}): {len(b.get('chats', []))} conversa(s) estavam NÃO LIDAS antes de abrir. Lista no painel (Central de alertas).", "alertas")
                except Exception:
                    pass
                return self._resp({"ok": True})
            if self.path == "/progresso":
                vivo(con, f"carga-{numero}", detalhe=f"{b.get('feitos')} conversa(s){' · fim' if b.get('fim') else ''}")
                return self._resp({"ok": True})
            if self.path == "/vivo":
                vivo(con, f"carteiro-{numero}", ok=bool(b.get("ok")), detalhe=json.dumps(b.get("seletores") or b.get("erro") or "")[:300])
                return self._resp({"ok": True})
        self._resp({"erro": "não existe"}, 404)


def subir(porta: int = 8766):
    srv = ThreadingHTTPServer(("127.0.0.1", porta), Receptor)
    return srv


if __name__ == "__main__":
    if not TOKEN:
        sys.exit("Defina IAOPS_CARTEIRO_TOKEN (o mesmo das opções da extensão).")
    s = subir(int(os.environ.get("IAOPS_CARTEIRO_PORTA", "8766")))
    print("Carteiro ouvindo em 127.0.0.1:8766")
    s.serve_forever()
