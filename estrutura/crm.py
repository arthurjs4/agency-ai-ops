"""CRM mínimo em Excel (aba "Leads", uma linha por lead, coluna "ID").

Troque este arquivo para ligar o seu CRM de verdade (HubSpot, Pipedrive, Google Sheets...):
basta manter as duas funções, `linhas()` e `atualizar()`.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from config import PLANILHA


def linhas(planilha: Path = PLANILHA) -> list[dict]:
    """Lê uma cópia (o arquivo pode estar aberto ou sincronizando)."""
    import openpyxl
    tmp = Path(tempfile.gettempdir()) / "iaops_crm_leitura.xlsx"
    shutil.copy2(planilha, tmp)
    ws = openpyxl.load_workbook(tmp, read_only=True, data_only=True)["Leads"]
    ls = list(ws.iter_rows(values_only=True))
    cab = [str(c or "") for c in ls[0]]
    return [dict(zip(cab, l)) for l in ls[1:] if any(l)]


def atualizar(lead_id: str, campos: dict, planilha: Path = PLANILHA) -> None:
    """Grava os campos na linha do lead; cria as colunas que faltarem."""
    import openpyxl
    wb = openpyxl.load_workbook(planilha)
    ws = wb["Leads"]
    cab = [str(c.value or "") for c in ws[1]]
    for nome in campos:
        if nome not in cab:
            cab.append(nome)
            ws.cell(row=1, column=len(cab), value=nome)
    col_id = cab.index("ID") + 1
    for r in range(2, ws.max_row + 1):
        if str(ws.cell(row=r, column=col_id).value) == str(lead_id):
            for nome, valor in campos.items():
                if valor not in (None, ""):
                    ws.cell(row=r, column=cab.index(nome) + 1, value=valor)
            wb.save(planilha)
            return
    raise KeyError(f"lead {lead_id} não está na planilha")
