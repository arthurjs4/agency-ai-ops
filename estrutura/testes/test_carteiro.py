"""Testes do carteiro (sem WhatsApp, sem placa de vídeo, Claude e planilha simulados)."""
import json
import os
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
for p in (RAIZ, RAIZ / "carteiro", RAIZ / "placar"):
    sys.path.insert(0, str(p))

BASE = [{"ID": "L1", "Empresa": "Empresa Alfa", "WhatsApp": "+1 (604) 555-0101", "UF": "BC", "Pasta do lead": ""},
        {"ID": "L2", "Empresa": "Escritório Beta", "Telefone": "555-010-0202", "UF": "MA", "Pasta do lead": ""},
        {"ID": "L3", "Empresa": "Contabilidade Exemplo", "WhatsApp": "+1 770 555 0199", "UF": "GA", "Pasta do lead": ""}]


class TestCarteiro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["IAOPS_DB"] = str(Path(self.tmp.name) / "c.db")
        import importlib
        import db
        importlib.reload(db)
        import leads
        leads._cache.update(t=9e12, linhas=BASE)
        import processar
        importlib.reload(processar)
        self.p, self.db = processar, db
        self.planilha = mock.patch.object(processar, "planilha").start()
        import plano_b_failover as pb
        self.pedir = mock.patch.object(pb, "pedir").start()
        self.pedir.return_value = json.dumps({"classe": "objecao", "quem_respondeu": "decisor", "confianca": 0.9,
                                              "resposta": "Faz sentido. Qual dúvida ficou aberta?", "principio": "02-08-vou-pensar.md",
                                              "proximo_passo": "esperar", "temperatura": "morno"})

    def tearDown(self):
        mock.patch.stopall()
        self.tmp.cleanup()

    def msg(self, con, chat, direcao, texto, ts=None, reacao="", lead=None):
        from datetime import datetime, timedelta
        ts = ts or (datetime.now() - timedelta(minutes=10)).isoformat(timespec="seconds")
        con.execute("INSERT INTO mensagens(ts,numero,chat_id,chat_nome,direcao,tipo,texto,reacao,lead_id,hash) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (ts, "P1", texto[:10], chat, direcao, "texto", texto, reacao, lead, self.db.hash_msg(chat, texto, ts)))

    def test_fluxo_completo(self):
        with self.db.conectar() as con:
            self.msg(con, "Empresa Alfa", "in", "Obrigada por entrar em contato com a Empresa Alfa! Selecione o idioma que deseja atendimento", lead="L1")
            self.msg(con, "Escritório Beta", "in", "Thank you for your message. We're unavailable right now, but will respond as soon as possible.", lead="L2")
            self.msg(con, "Escritório Beta", "out", "Posso te mandar um vídeo curto, 100% gratuito?", reacao="👍", lead="L2")
            self.msg(con, "Contabilidade Exemplo", "in", "Gostei do vídeo, mas vou pensar e te falo.", lead="L3")
        self.p.main()
        with self.db.conectar() as con:
            tipos = [r[0] for r in con.execute("SELECT tipo FROM eventos")]
            self.assertIn("robo_pausado", tipos)
            self.assertIn("reforco_agendado", tipos)
            self.assertIn("aceite_reacao", tipos)
            sug = [dict(r) for r in con.execute("SELECT lead_id, texto, link FROM sugestoes")]
        self.assertEqual(self.pedir.call_count, 1)  # só a mensagem do humano gastou Claude
        resp = [s for s in sug if s["lead_id"] == "L3"][0]
        self.assertIn("Qual dúvida", resp["texto"])
        self.assertTrue(resp["link"].startswith("https://wa.me/17705550199"))
        self.assertTrue(any(s["lead_id"] == "L2" and "vídeo hoje" in s["texto"] for s in sug))

    def test_robo_pausa_ate_passar(self):
        with self.db.conectar() as con:
            self.msg(con, "Empresa Alfa", "in", "Selecione o idioma", lead="L1")
        self.p.main()
        with self.db.conectar() as con:
            self.msg(con, "Empresa Alfa", "in", "Olá, sou a Júlia do atendimento", lead="L1")
        self.p.main()
        self.assertEqual(self.pedir.call_count, 0)  # pausado: zero token
        with self.db.conectar() as con:
            self.db.evento(con, "robo_passou", "Dono", "L1", pessoa="Júlia")
        self.p.main()
        self.assertGreaterEqual(self.pedir.call_count, 1)

    def test_pare_encerra_sem_sugestao(self):
        with self.db.conectar() as con:
            self.msg(con, "Contabilidade Exemplo", "in", "Por favor não me mande mais mensagens", lead="L3")
        self.p.main()
        self.assertEqual(self.pedir.call_count, 0)
        self.planilha.assert_any_call("L3", mock.ANY)
        with self.db.conectar() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM sugestoes").fetchone()[0], 0)

    def test_followups_vencidos(self):
        from datetime import date
        import followups_do_dia as f
        base = [{"ID": "A", "Data 1ª msg": "2026-11-20", "Status": "1ª msg enviada"},
                {"ID": "B", "Data 1ª msg": "2026-11-20", "Dia 3": "2026-11-23", "Status": "1ª msg enviada"},
                {"ID": "C", "Data 1ª msg": "2026-11-20", "Vídeo enviado": "2026-11-25", "Respondeu": "sim", "Status": "Quente"},
                {"ID": "D", "Data 1ª msg": "2026-11-26", "Status": "1ª msg enviada"},
                {"ID": "E", "Data 1ª msg": "2026-11-01", "Status": "Encerrado"}]
        v = {(l["ID"], c) for l, c, _, _ in f.vencidos(date(2026, 11, 27), base)}
        self.assertEqual(v, {("A", "Dia 3"), ("B", "Dia 5"), ("C", "Dia +1")})

    def test_texto_pronto(self):
        import followups_do_dia as f
        d = Path(self.tmp.name)
        (d / "03-perfil-decisor.md").write_text("## Mensagens\n**Dia +1**\n```text\nOi, conseguiu ver o vídeo?\n```\n**Dia +4**\nTexto do dia 4\n", encoding="utf-8")
        self.assertEqual(f.texto_pronto(d, "03-perfil-decisor.md", r"Dia \+1"), "Oi, conseguiu ver o vídeo?")
        self.assertEqual(f.texto_pronto(d, "03-perfil-decisor.md", r"Dia \+4"), "Texto do dia 4")

    def test_achar_lead(self):
        from leads import achar_lead
        self.assertEqual(achar_lead("+1 (555) 010-0202", BASE)[0], "L2")
        self.assertEqual(achar_lead("Empresa Alfa", BASE)[0], "L1")
        self.assertEqual(achar_lead("Pizzaria Qualquer", BASE)[0], None)

    def test_receptor_exige_token(self):
        os.environ["IAOPS_CARTEIRO_TOKEN"] = "tok"
        import importlib
        import receptor
        importlib.reload(receptor)
        srv = receptor.subir(0)
        import threading
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_address[1]}/mensagens"
        corpo = json.dumps({"numero": "P1", "chat": "+1 555 010 0303", "mensagens": [{"id": "true_x", "direcao": "out", "texto": "oi"}]}).encode()
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(urllib.request.Request(url, data=corpo, headers={"X-IAOPS-Token": "errado"}))
        r = json.loads(urllib.request.urlopen(urllib.request.Request(url, data=corpo, headers={"X-IAOPS-Token": "tok"})).read())
        self.assertEqual(r["novas"], 1)
        r = json.loads(urllib.request.urlopen(urllib.request.Request(url, data=corpo, headers={"X-IAOPS-Token": "tok"})).read())
        self.assertEqual(r["novas"], 0)  # não repete
        srv.shutdown()


if __name__ == "__main__":
    unittest.main()
