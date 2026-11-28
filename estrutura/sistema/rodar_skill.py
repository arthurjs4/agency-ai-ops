"""Roda uma skill do projeto sem ninguém digitando (usado pelo agendador: relatório de segunda etc.).

Uso: python rodar_skill.py relatorio-segunda [nivel]
Passa pela porta única do Claude (plano B incluído) com as ferramentas de leitura e de escrita de arquivos.
"""
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from db import conectar, vivo  # noqa: E402
from plano_b_failover import pedir  # noqa: E402

skill = sys.argv[1]
nivel = sys.argv[2] if len(sys.argv) > 2 else "escrever"
projeto = AQUI.parent.parent
try:
    r = pedir(nivel, "", f"/{skill}", setor=f"skill-{skill}", timeout=3600, pasta=str(projeto),
              ferramentas="Read Grep Glob Write Edit Bash(venv\\Scripts\\python.exe:*)")
    ok, detalhe = True, r[:200]
except Exception as erro:
    ok, detalhe = False, str(erro)[:300]
with conectar() as con:
    vivo(con, f"skill-{skill}", ok=ok, detalhe=detalhe)
