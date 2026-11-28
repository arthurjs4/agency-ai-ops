"""Teste de ponta a ponta do painel (servidor real numa porta livre, banco temporário, Claude simulado)."""
import json
import os
import socket
import sys
import tempfile
import time
import unittest
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "placar"))
sys.path.insert(0, str(RAIZ / "painel"))


def porta_livre():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class TestPainel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ["IAOPS_DB"] = str(Path(cls.tmp.name) / "p.db")
        os.environ["IAOPS_PAINEL_SEGREDO"] = "segredo-de-teste"
        import plano_b_failover as pb
        pb.pedir = lambda nivel, system, prompt, **k: f"[{nivel}] resposta simulada"  # nada de Claude de verdade
        import servidor
        cls.s = servidor
        from db import conectar
        with conectar() as con:
            con.execute("INSERT INTO usuarios VALUES(?,?,?)", ("Dono", servidor._hash_senha("senha-dono-123"), "aprovador"))
            con.execute("INSERT INTO usuarios VALUES(?,?,?)", ("Prospector", servidor._hash_senha("senha-prosp-123"), "membro"))
            con.execute("INSERT INTO chat(ts,de,texto) VALUES('2026-11-27','Dono','segredo do chat')")
        cls.porta = porta_livre()
        cls.srv, cls.parar = servidor.subir(cls.porta)
        time.sleep(0.3)

    @classmethod
    def tearDownClass(cls):
        cls.parar.set(); cls.srv.shutdown(); cls.tmp.cleanup()

    def cliente(self, nome, senha):
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        req = urllib.request.Request(f"http://127.0.0.1:{self.porta}/api/entrar", data=json.dumps({"nome": nome, "senha": senha}).encode(),
                                     headers={"Content-Type": "application/json"})
        op.open(req)
        return op

    def get(self, op, c):
        return json.loads(op.open(f"http://127.0.0.1:{self.porta}{c}").read())

    def post(self, op, c, d):
        req = urllib.request.Request(f"http://127.0.0.1:{self.porta}{c}", data=json.dumps(d).encode(), headers={"Content-Type": "application/json"})
        try:
            return json.loads(op.open(req).read())
        except urllib.error.HTTPError as e:
            return {"status": e.code, **json.loads(e.read())}

    def test_sem_login_bloqueia(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{self.porta}/api/hoje")
        self.assertEqual(e.exception.code, 401)

    def test_senha_errada(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.cliente("Dono", "errada")

    def test_pagina_e_telas(self):
        op = self.cliente("Dono", "senha-dono-123")
        html = op.open(f"http://127.0.0.1:{self.porta}/").read().decode()
        self.assertIn("IA Ops · Painel", html)
        for c in ("/api/hoje", "/api/estrutura", "/api/metricas", "/api/propostas", "/api/placar", "/api/perguntas", "/api/alertas"):
            self.get(op, c)
        self.assertEqual(self.get(op, "/api/eu")["aprovador"], True)

    def test_caminho_fora_da_pasta(self):
        op = self.cliente("Dono", "senha-dono-123")
        try:
            r = op.open(f"http://127.0.0.1:{self.porta}/../servidor.py").read().decode()
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 404)  # recusado: ótimo
            return
        self.assertNotIn("import", r[:200])  # ou devolve a página, nunca o código

    def test_prospector_nao_aprova(self):
        import nucleo
        from db import conectar
        with conectar() as con:
            pid = nucleo.criar_proposta(con, "t", "estrutural", "e", "p", "c", "o", [], [], "t", "d", "c", "teste")
        g = self.cliente("Prospector", "senha-prosp-123")
        self.assertEqual(self.post(g, "/api/decidir", {"id": pid, "decisao": "aprovar"})["status"], 403)
        a = self.cliente("Dono", "senha-dono-123")
        self.assertEqual(self.post(a, "/api/decidir", {"id": pid, "decisao": "aprovar"})["status"], "aprovada")

    def test_pergunta_respondida_pelo_trabalhador(self):
        op = self.cliente("Prospector", "senha-prosp-123")
        pid = self.post(op, "/api/perguntar", {"assunto": "geral", "pergunta": "teste?"})["id"]
        for _ in range(30):
            ps = self.get(op, "/api/perguntas")
            p = next(x for x in ps if x["id"] == pid)
            if p["status"] != "nova" and p["status"] != "respondendo":
                break
            time.sleep(0.5)
        self.assertEqual(p["status"], "respondida")
        self.assertIn("[classificar]", p["resposta"])

    def test_contexto_de_ia_nunca_le_o_chat(self):
        from db import conectar
        with conectar() as con:
            for assunto in self.s.ASSUNTOS:
                self.assertNotIn("segredo do chat", self.s.contexto_pergunta(con, assunto, "L1"))

    def test_correcao_pelo_painel(self):
        op = self.cliente("Dono", "senha-dono-123")
        r = self.post(op, "/api/corrigir", {"setor": "carteiro", "tipo_erro": "classificacao", "referencia": "L1@1", "concluiu": "sim", "certo": "porteiro"})
        self.assertIn("proposta", r)


if __name__ == "__main__":
    unittest.main()
