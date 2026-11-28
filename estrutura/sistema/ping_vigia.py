"""Sinal de vida do PC-servidor para o vigia de fora (Apps Script do módulo 05). Roda a cada 10 min.

Se o PC parar de mandar por mais de 25 min, o Google avisa no Discord e por e-mail.
Variáveis: IAOPS_VIGIA_URL (URL do app da web do Apps Script) e IAOPS_VIGIA_SEGREDO (o mesmo SEGREDO_PC).
"""
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import conectar, vivo  # noqa: E402

url, segredo = os.environ.get("IAOPS_VIGIA_URL", ""), os.environ.get("IAOPS_VIGIA_SEGREDO", "")
if not url or not segredo:
    sys.exit("Configure IAOPS_VIGIA_URL e IAOPS_VIGIA_SEGREDO.")
try:
    r = urllib.request.urlopen(url + ("&" if "?" in url else "?") + "t=" + urllib.parse.quote(segredo), timeout=30).read().decode()
    ok = r.strip() == "ok"
except OSError as erro:
    ok, r = False, str(erro)
with conectar() as con:
    vivo(con, "vigia-externo", ok=ok, detalhe=r[:200])
