"""Núcleo do placar da auto-melhoria: propostas, correções, experimentos e instintos.

Regras de 27/11/2026 implementadas aqui:
- Correção vira proposta de regra: 3 do mesmo tipo em 60 dias; 2 se o erro for grave;
  1 se o dono disser "isso é regra". Toda proposta mostra as correções que a justificam.
- O prospector corrige fatos; tom, estratégia e regra nova valem só com o dono.
- Correções que se contradizem não viram aprendizado: geram pergunta.
- Experimento: campeã x desafiante (70/30), veredito só com amostra mínima; se a
  desafiante piorar com segurança, para sozinha (volta à campeã).
- Instinto: padrão aprendido com confiança = (sucessos+1)/(total+2); forte vira proposta.
- No máximo 3 propostas por semana vindas da auto-melhoria; só o dono aprova ou recusa.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import agora, evento  # noqa: E402

PASTA_PROPOSTAS = Path(__file__).resolve().parent.parent / "propostas"
TIPOS_FATO = {"classificacao", "transcricao", "intencao", "fato", "leitura"}
TIPOS_DONO = {"tom", "estrategia", "regra"}
from config import APROVADOR  # noqa: E402
MAX_SEMANA_AUTO = 3


# ---------------------------------------------------------------- propostas
def _proximo_id(con) -> str:
    n = con.execute("SELECT COUNT(*) FROM propostas").fetchone()[0] + 1
    return f"P-{n:04d}"


def criar_proposta(con, titulo: str, tipo: str, elo: str, problema: str, causa: str, proposta: str,
                   arquivos: list[str], fontes: list[str], teste: str, desfazer: str, custo_risco: str,
                   origem: str, evidencias: list[str] | None = None) -> str | None:
    """Cria o arquivo da proposta e a linha no banco. Devolve o id, ou None se passou do limite."""
    if tipo not in ("pequena", "estrutural"):
        raise ValueError("tipo deve ser 'pequena' ou 'estrutural'")
    if origem == "auto-melhoria":
        semana = (datetime.now() - timedelta(days=7)).isoformat()
        feitas = con.execute("SELECT COUNT(*) FROM propostas WHERE origem='auto-melhoria' AND ts>=?",
                             (semana,)).fetchone()[0]
        if feitas >= MAX_SEMANA_AUTO:
            return None
    pid = _proximo_id(con)
    PASTA_PROPOSTAS.mkdir(parents=True, exist_ok=True)
    arq = PASTA_PROPOSTAS / f"{pid}.md"
    linhas = [f"# {pid} · {titulo}", "",
              f"- **Tipo:** {tipo} ({'a IA aplica sozinha, dentro da autonomia' if tipo == 'pequena' else 'precisa da sessão do dono: diga aplicar ' + pid})",
              f"- **Elo:** {elo}", f"- **Origem:** {origem}", f"- **Criada em:** {agora()}", "",
              "## Problema", problema, "", "## Causa provável e evidência", causa]
    for e in evidencias or []:
        linhas.append(f"- {e}")
    linhas += ["", "## O que muda", proposta, "", "## Arquivos que mudam"] + [f"- `{a}`" for a in arquivos or ["(nenhum)"]]
    linhas += ["", "## Fontes"] + [f"- {f}" for f in fontes or ["(dados internos da agência)"]]
    linhas += ["", "## Teste", teste, "", "## Como desfazer", desfazer, "", "## Custo e risco", custo_risco, ""]
    arq.write_text("\n".join(linhas), encoding="utf-8")
    con.execute("INSERT INTO propostas(id,ts,origem,titulo,tipo,elo,status,arquivo) VALUES(?,?,?,?,?,?,?,?)",
                (pid, agora(), origem, titulo, tipo, elo, "pendente", str(arq)))
    evento(con, "proposta_criada", origem, None, id=pid, titulo=titulo, tipo_proposta=tipo)
    return pid


def decidir(con, pid: str, decisao: str, quem: str, motivo: str = "") -> str:
    """aprovar | recusar | ajustar. Só o dono aprova ou recusa."""
    if decisao not in ("aprovar", "recusar", "ajustar"):
        raise ValueError("decisão inválida")
    if decisao in ("aprovar", "recusar") and quem != APROVADOR:
        raise PermissionError("só o dono aprova ou recusa propostas")
    status = {"aprovar": "aprovada", "recusar": "recusada", "ajustar": "ajustar"}[decisao]
    con.execute("UPDATE propostas SET status=?, decisao_ts=?, decisao_quem=?, motivo=? WHERE id=?",
                (status, agora(), quem, motivo, pid))
    evento(con, "proposta_" + status, quem, None, id=pid, motivo=motivo)
    return status


def marcar_aplicada(con, pid: str, quem: str) -> None:
    con.execute("UPDATE propostas SET status='aplicada', decisao_ts=?, decisao_quem=? WHERE id=?", (agora(), quem, pid))
    evento(con, "proposta_aplicada", quem, None, id=pid)


# ---------------------------------------------------------------- correções
def registrar_correcao(con, quem: str, setor: str, tipo_erro: str, referencia: str, viu: str, concluiu: str,
                       certo: str, motivo: str = "", grave: bool = False, regra: bool = False) -> dict:
    """Registra a correção e devolve {'conflito': ..., 'proposta': id ou None}."""
    if regra and quem != APROVADOR:
        regra = False  # "isso é regra" só vale vindo do dono
    con.execute("INSERT INTO correcoes(ts,quem,setor,tipo_erro,grave,referencia,viu,concluiu,certo,motivo,regra_pedida) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (agora(), quem, setor, tipo_erro, int(grave), referencia, viu, concluiu, certo, motivo, int(regra)))
    evento(con, "correcao", quem, None, setor=setor, tipo_erro=tipo_erro, referencia=referencia)
    outros = con.execute("SELECT quem, certo FROM correcoes WHERE referencia=? AND quem<>? ORDER BY ts DESC LIMIT 1",
                         (referencia, quem)).fetchone()
    if outros and outros["certo"].strip().lower() != certo.strip().lower():
        evento(con, "correcao_conflito", "placar", None, referencia=referencia)
        return {"conflito": f"{outros['quem']} corrigiu '{referencia}' para '{outros['certo']}', {quem} para '{certo}'. Qual vale?",
                "proposta": None}
    return {"conflito": None, "proposta": checar_gatilho(con, setor, tipo_erro)}


def checar_gatilho(con, setor: str, tipo_erro: str) -> str | None:
    desde = (datetime.now() - timedelta(days=60)).isoformat()
    linhas = con.execute("SELECT * FROM correcoes WHERE setor=? AND tipo_erro=? AND ts>=? ORDER BY ts",
                         (setor, tipo_erro, desde)).fetchall()
    if tipo_erro in TIPOS_DONO:
        linhas = [l for l in linhas if l["quem"] == APROVADOR]
    if not linhas:
        return None
    if any(l["regra_pedida"] for l in linhas):
        limite = 1
    elif any(l["grave"] for l in linhas):
        limite = 2
    else:
        limite = 3
    if len(linhas) < limite:
        return None
    ja = con.execute("SELECT id FROM propostas WHERE origem='correcoes' AND elo=? AND titulo LIKE ? AND status IN ('pendente','aprovada')",
                     (setor, f"%{tipo_erro}%")).fetchone()
    if ja:
        return None
    evid = [f"{l['ts'][:10]} · {l['quem']}: a IA concluiu \"{l['concluiu']}\", o certo era \"{l['certo']}\""
            + (f" (motivo: {l['motivo']})" if l["motivo"] else "") for l in linhas]
    return criar_proposta(
        con, titulo=f"Regra nova em {setor}: erro de {tipo_erro} repetido", tipo="estrutural", elo=setor,
        problema=f"{len(linhas)} correções do mesmo tipo ({tipo_erro}) em 60 dias.",
        causa="As correções abaixo mostram o mesmo padrão de erro.",
        proposta="A IA redige a regra a partir das correções na próxima revisão; o dono ajusta o texto na sessão de aplicação.",
        arquivos=["(definidos na aplicação)"], fontes=["Registro de correções da agência"],
        teste="A regra nova precisa acertar todos os casos corrigidos e não errar os casos antigos do conjunto de prova.",
        desfazer="Volta a versão anterior do arquivo pelo histórico de versões.", custo_risco="Sem custo; risco baixo.",
        origem="correcoes", evidencias=evid)


def taxa_acerto(con, setor: str, dias: int = 30) -> dict:
    desde = (datetime.now() - timedelta(days=dias)).isoformat()
    corr = con.execute("SELECT COUNT(*) FROM correcoes WHERE setor=? AND ts>=?", (setor, desde)).fetchone()[0]
    feitas = con.execute("SELECT COUNT(*) FROM eventos WHERE tipo='leitura_ia' AND json_extract(dados,'$.setor')=? AND ts>=?",
                         (setor, desde)).fetchone()[0]
    return {"setor": setor, "leituras": feitas, "corrigidas": corr,
            "acerto": None if not feitas else round(1 - corr / feitas, 3)}


# ---------------------------------------------------------------- experimentos
def criar_experimento(con, setor: str, nome: str, campea: str, desafiante: str, metrica: str, amostra_min: int = 20) -> int:
    cur = con.execute("INSERT INTO experimentos(setor,nome,campea,desafiante,metrica,amostra_min,inicio,status) "
                      "VALUES(?,?,?,?,?,?,?, 'rodando')", (setor, nome, campea, desafiante, metrica, amostra_min, agora()))
    evento(con, "experimento_inicio", "placar", None, nome=nome, campea=campea, desafiante=desafiante)
    return cur.lastrowid


def atribuir(con, nome: str, unidade: str) -> str:
    """Variante fixa por unidade (lead): 70% campeã, 30% desafiante (regra 70/20/10)."""
    ex = con.execute("SELECT * FROM experimentos WHERE nome=? AND status='rodando'", (nome,)).fetchone()
    if not ex:
        raise LookupError(f"experimento '{nome}' não está rodando")
    ja = con.execute("SELECT variante FROM atribuicoes WHERE experimento_id=? AND unidade=?", (ex["id"], unidade)).fetchone()
    if ja:
        return ja["variante"]
    h = int(hashlib.md5(f"{nome}|{unidade}".encode()).hexdigest(), 16) % 100
    variante = ex["desafiante"] if h < 30 else ex["campea"]
    con.execute("INSERT INTO atribuicoes(experimento_id,unidade,variante,ts) VALUES(?,?,?,?)", (ex["id"], unidade, variante, agora()))
    return variante


def registrar_resultado(con, nome: str, unidade: str, ok: bool) -> None:
    ex = con.execute("SELECT id FROM experimentos WHERE nome=?", (nome,)).fetchone()
    con.execute("UPDATE atribuicoes SET resultado=? WHERE experimento_id=? AND unidade=?", (int(ok), ex["id"], unidade))


def _prob_melhor(s1: int, n1: int, s2: int, n2: int, sorteios: int = 20000, semente: int = 7) -> float:
    """P(taxa da variante 2 > taxa da variante 1), com Beta(1,1) a priori (Monte Carlo)."""
    rng = random.Random(semente)
    vence = sum(rng.betavariate(s2 + 1, n2 - s2 + 1) > rng.betavariate(s1 + 1, n1 - s1 + 1) for _ in range(sorteios))
    return vence / sorteios


def avaliar(con, nome: str) -> dict:
    ex = con.execute("SELECT * FROM experimentos WHERE nome=?", (nome,)).fetchone()
    def conta(v):
        r = con.execute("SELECT COUNT(*), COALESCE(SUM(resultado),0) FROM atribuicoes WHERE experimento_id=? AND variante=? AND resultado IS NOT NULL",
                        (ex["id"], v)).fetchone()
        return r[0], r[1]
    n1, s1 = conta(ex["campea"])
    n2, s2 = conta(ex["desafiante"])
    p = _prob_melhor(s1, n1, s2, n2) if n1 and n2 else 0.5
    if n2 >= 5 and p <= 0.05:
        veredito = "desafiante piorou: parar e voltar à campeã"
    elif n1 < ex["amostra_min"] or n2 < ex["amostra_min"]:
        veredito = "empate por enquanto (falta amostra)"
    elif p >= 0.95:
        veredito = "desafiante vence"
    elif p <= 0.05:
        veredito = "campeã fica"
    else:
        veredito = "empate (diferença pequena demais)"
    return {"nome": nome, "campea": (s1, n1), "desafiante": (s2, n2), "prob_desafiante_melhor": round(p, 3), "veredito": veredito}


def encerrar(con, nome: str, veredito: str) -> None:
    con.execute("UPDATE experimentos SET status='encerrado', fim=?, veredito=? WHERE nome=?", (agora(), veredito, nome))
    evento(con, "experimento_fim", "placar", None, nome=nome, veredito=veredito)


# ---------------------------------------------------------------- instintos
def evidencia_instinto(con, texto: str, setor: str, sucesso: bool) -> dict:
    con.execute("INSERT INTO instintos(texto,setor,criado,atualizado) VALUES(?,?,?,?) ON CONFLICT(texto) DO NOTHING",
                (texto, setor, agora(), agora()))
    campo = "sucessos" if sucesso else "falhas"
    con.execute(f"UPDATE instintos SET {campo}={campo}+1, atualizado=? WHERE texto=?", (agora(), texto))
    i = con.execute("SELECT * FROM instintos WHERE texto=?", (texto,)).fetchone()
    n = i["sucessos"] + i["falhas"]
    conf = (i["sucessos"] + 1) / (n + 2)
    status = "forte" if conf >= 0.8 and n >= 10 else "fraco" if conf <= 0.3 and n >= 10 else "teste"
    if status != i["status"]:
        con.execute("UPDATE instintos SET status=? WHERE texto=?", (status, texto))
        evento(con, "instinto_" + status, "placar", None, texto=texto, confianca=round(conf, 2), n=n)
    return {"texto": texto, "confianca": round(conf, 2), "n": n, "status": status}


if __name__ == "__main__":
    print(json.dumps({"ok": True, "pasta_propostas": str(PASTA_PROPOSTAS)}, ensure_ascii=False))
