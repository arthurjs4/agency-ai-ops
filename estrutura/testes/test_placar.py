"""Testes do placar (rodar: python -m unittest discover -s estrutura\\testes -v)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "placar"))


class TestPlacar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["IAOPS_DB"] = str(Path(self.tmp.name) / "t.db")
        import importlib
        import db
        importlib.reload(db)
        import nucleo
        importlib.reload(nucleo)
        nucleo.PASTA_PROPOSTAS = Path(self.tmp.name) / "propostas"
        self.db, self.n = db, nucleo

    def tearDown(self):
        self.tmp.cleanup()

    def test_tres_correcoes_viram_proposta(self):
        with self.db.conectar() as c:
            r1 = self.n.registrar_correcao(c, "Prospector", "carteiro", "classificacao", "msg1", "x", "sim", "porteiro")
            r2 = self.n.registrar_correcao(c, "Dono", "carteiro", "classificacao", "msg2", "x", "sim", "porteiro")
            self.assertIsNone(r1["proposta"]); self.assertIsNone(r2["proposta"])
            r3 = self.n.registrar_correcao(c, "Dono", "carteiro", "classificacao", "msg3", "x", "sim", "porteiro")
            self.assertTrue(r3["proposta"].startswith("P-"))
            self.assertTrue(Path(c.execute("SELECT arquivo FROM propostas").fetchone()[0]).exists())

    def test_grave_precisa_de_duas(self):
        with self.db.conectar() as c:
            self.n.registrar_correcao(c, "Dono", "video", "fato", "a", "x", "y", "z", grave=True)
            r = self.n.registrar_correcao(c, "Dono", "video", "fato", "b", "x", "y", "z", grave=True)
            self.assertIsNotNone(r["proposta"])

    def test_regra_do_dono_vale_na_hora_e_do_prospector_nao(self):
        with self.db.conectar() as c:
            r = self.n.registrar_correcao(c, "Prospector", "follow", "fato", "a", "x", "y", "z", regra=True)
            self.assertIsNone(r["proposta"])
            r = self.n.registrar_correcao(c, "Dono", "resp", "fato", "b", "x", "y", "z", regra=True)
            self.assertIsNotNone(r["proposta"])

    def test_tom_do_prospector_nao_conta(self):
        with self.db.conectar() as c:
            for i in range(3):
                r = self.n.registrar_correcao(c, "Prospector", "follow", "tom", f"t{i}", "x", "y", "z")
            self.assertIsNone(r["proposta"])

    def test_conflito(self):
        with self.db.conectar() as c:
            self.n.registrar_correcao(c, "Dono", "carteiro", "classificacao", "msgX", "x", "sim", "não")
            r = self.n.registrar_correcao(c, "Prospector", "carteiro", "classificacao", "msgX", "x", "sim", "porteiro")
            self.assertIsNotNone(r["conflito"])

    def test_so_usuarior_aprova(self):
        with self.db.conectar() as c:
            pid = self.n.criar_proposta(c, "t", "estrutural", "e", "p", "c", "o", [], [], "t", "d", "c", "teste")
            with self.assertRaises(PermissionError):
                self.n.decidir(c, pid, "aprovar", "Prospector")
            self.assertEqual(self.n.decidir(c, pid, "aprovar", "Dono"), "aprovada")

    def test_limite_semanal_auto(self):
        with self.db.conectar() as c:
            ids = [self.n.criar_proposta(c, f"t{i}", "pequena", "e", "p", "c", "o", [], [], "t", "d", "c", "auto-melhoria") for i in range(4)]
            self.assertIsNone(ids[3])

    def test_experimento(self):
        with self.db.conectar() as c:
            self.n.criar_experimento(c, "1a_msg", "e1", "N", "N2", "resposta", amostra_min=20)
            for i in range(200):
                v = self.n.atribuir(c, "e1", f"L{i}")
                ok = (i % 10 < 5) if v == "N2" else (i % 10 < 2)  # desafiante 50% x campeã 20%
                self.n.registrar_resultado(c, "e1", f"L{i}", ok)
            self.assertEqual(self.n.avaliar(c, "e1")["veredito"], "desafiante vence")

    def test_instinto(self):
        with self.db.conectar() as c:
            for _ in range(10):
                r = self.n.evidencia_instinto(c, "concorrente pelo nome aumenta resposta", "1a_msg", True)
            self.assertEqual(r["status"], "forte")


if __name__ == "__main__":
    unittest.main()
