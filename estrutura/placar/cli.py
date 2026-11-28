"""Linha de comando do placar (usada pelas skills e pelo dono).

  python cli.py aprovadas                      lista as propostas aprovadas, esperando aplicação
  python cli.py pendentes                      lista as que esperam decisão
  python cli.py aplicada P-0007 [quem]         marca como aplicada
  python cli.py decidir P-0007 aprovar|recusar|ajustar Dono "motivo"
  python cli.py corrigir QUEM SETOR TIPO REFERENCIA "concluiu" "certo" ["motivo"] [--grave] [--regra]
  python cli.py experimento NOME               mostra o veredito atual de um teste
  python cli.py diario "texto"                 acrescenta uma linha no diário de decisões
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
sys.path.insert(0, str(AQUI))
from db import conectar  # noqa: E402
import nucleo  # noqa: E402

DIARIO = AQUI.parent / "dados" / "diario-de-decisoes.md"


def main(a: list[str]) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if not a:
        print(__doc__)
        return
    cmd = a[0]
    with conectar() as con:
        if cmd in ("aprovadas", "pendentes"):
            st = "aprovada" if cmd == "aprovadas" else "pendente"
            for r in con.execute("SELECT id, titulo, tipo, arquivo FROM propostas WHERE status=? ORDER BY id", (st,)):
                print(f"{r['id']} · {r['tipo']} · {r['titulo']} · {r['arquivo']}")
        elif cmd == "aplicada":
            nucleo.marcar_aplicada(con, a[1], a[2] if len(a) > 2 else "Dono")
            print("ok")
        elif cmd == "decidir":
            print(nucleo.decidir(con, a[1], a[2], a[3], a[4] if len(a) > 4 else ""))
        elif cmd == "corrigir":
            pos = [x for x in a[1:] if not x.startswith("--")]
            r = nucleo.registrar_correcao(con, pos[0], pos[1], pos[2], pos[3], "", pos[4], pos[5],
                                          pos[6] if len(pos) > 6 else "", grave="--grave" in a, regra="--regra" in a)
            print(json.dumps(r, ensure_ascii=False))
        elif cmd == "experimento":
            print(json.dumps(nucleo.avaliar(con, a[1]), ensure_ascii=False))
        elif cmd == "diario":
            DIARIO.parent.mkdir(parents=True, exist_ok=True)
            with DIARIO.open("a", encoding="utf-8") as f:
                f.write(f"- {date.today().isoformat()}: {' '.join(a[1:])}\n")
            print("ok")
        else:
            print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
