"""Testes da gravação de reunião que não precisam de placa de vídeo nem de Claude."""
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "reuniao"))

ICS = """BEGIN:VCALENDAR\r
BEGIN:VEVENT\r
DTSTART:20261127T170000Z\r
DTEND:20261127T174500Z\r
SUMMARY:Reunião IAOPS · Empresa Teste\r
DESCRIPTION:Serviço: seguro saúde\\nMargem: 300\r
END:VEVENT\r
BEGIN:VEVENT\r
DTSTART;TZID=America/New_York:20261128T100000\r
DTEND;TZID=America/New_York:20261128T103000\r
SUMMARY:Outra coisa\r
END:VEVENT\r
END:VCALENDAR\r
"""


class TestReuniao(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["IAOPS_DB"] = str(Path(self.tmp.name) / "r.db")
        import processar_gravacao as pg
        self.pg = pg

    def tearDown(self):
        self.tmp.cleanup()

    def test_agenda_e_evento(self):
        os.environ["IAOPS_AGENDA_ICS"] = "http://exemplo"
        with mock.patch("urllib.request.urlopen") as u:
            u.return_value.read.return_value = ICS.encode()
            evs = self.pg.eventos_agenda()
        self.assertEqual(len(evs), 2)
        evento_teste = evs[0]
        self.assertIn("Empresa Teste", evento_teste["titulo"])
        self.assertIn("Margem: 300", evento_teste["descricao"])
        e = self.pg.achar_evento(evento_teste["ini"].replace(minute=3), evs)
        self.assertIs(e, evento_teste)
        self.assertIsNone(self.pg.achar_evento(datetime(2026, 1, 1, 9, 0), evs))
        self.assertEqual(self.pg.nome_lead(evento_teste["titulo"]), "Empresa Teste")

    def test_transcricao_com_minuto(self):
        t = self.pg.texto_transcricao([{"ini": 65.2, "quem": "VENDEDOR", "texto": "Posso gravar?"},
                                       {"ini": 70.0, "quem": "LEAD", "texto": "Pode."}])
        self.assertEqual(t, "[01:05] VENDEDOR: Posso gravar?\n[01:10] LEAD: Pode.")


if __name__ == "__main__":
    unittest.main()
