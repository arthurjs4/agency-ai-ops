"""Liga o nome ou o telefone de uma conversa do WhatsApp ao lead da planilha mestre (cópia em cache, só leitura)."""
from __future__ import annotations

import re
import shutil
import tempfile
import time
import unicodedata
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import PLANILHA  # noqa: E402
_cache = {"t": 0.0, "linhas": []}


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _digitos(t: str) -> str:
    return re.sub(r"\D", "", str(t or ""))[-10:]


def linhas(planilha: Path = PLANILHA) -> list[dict]:
    if time.time() - _cache["t"] < 600 and _cache["linhas"]:
        return _cache["linhas"]
    try:
        import openpyxl
        tmp = Path(tempfile.gettempdir()) / "iaops_carteiro_planilha.xlsx"
        shutil.copy2(planilha, tmp)
        ws = openpyxl.load_workbook(tmp, read_only=True, data_only=True)["Leads"]
        ls = list(ws.iter_rows(values_only=True))
        cab = [str(c or "") for c in ls[0]]
        _cache["linhas"] = [dict(zip(cab, l)) for l in ls[1:] if any(l)]
        _cache["t"] = time.time()
    except Exception:
        pass
    return _cache["linhas"]


def achar_lead(chat: str, base: list[dict] | None = None) -> tuple[str | None, str]:
    """Devolve (ID do lead ou None, telefone com 10 dígitos se o chat for um número)."""
    base = base if base is not None else linhas()
    tel = _digitos(chat) if len(_digitos(chat)) >= 10 else ""
    if tel:
        for l in base:
            if tel in (_digitos(l.get("WhatsApp")), _digitos(l.get("Telefone"))):
                return str(l.get("ID")), tel
        return None, tel
    alvo = _norm(chat)
    if len(alvo) < 3:
        return None, ""
    for l in base:
        emp = _norm(l.get("Empresa"))
        if emp and (emp == alvo or (len(alvo) >= 6 and (alvo in emp or emp in alvo))):
            return str(l.get("ID")), ""
    return None, ""
