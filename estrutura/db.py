"""Banco de dados local da estrutura agência (SQLite, um arquivo só, sem servidor).

Usado pelo carteiro (WhatsApp), pelo placar da auto-melhoria e pelo painel.
Local padrão: estrutura\\dados\\iaops.db (mude com IAOPS_DB).

Regra de privacidade: a tabela `chat` (conversa entre Dono e Prospector) NUNCA é lida
por código que monta contexto para IA. Só o painel lê, para mostrar aos dois.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DB = Path(os.environ.get("IAOPS_DB", RAIZ / "dados" / "iaops.db"))

ESQUEMA = """
CREATE TABLE IF NOT EXISTS eventos(id INTEGER PRIMARY KEY, ts TEXT, tipo TEXT, origem TEXT, lead_id TEXT, dados TEXT);
CREATE TABLE IF NOT EXISTS mensagens(
  id INTEGER PRIMARY KEY, ts TEXT, numero TEXT, chat_id TEXT, chat_nome TEXT, telefone TEXT,
  direcao TEXT, tipo TEXT, texto TEXT, transcricao TEXT, citada TEXT, reacao TEXT,
  lead_id TEXT, classe TEXT, confianca REAL, processada INTEGER DEFAULT 0, hash TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS sugestoes(
  id INTEGER PRIMARY KEY, ts TEXT, lead_id TEXT, mensagens TEXT, texto TEXT, link TEXT,
  principio TEXT, modelo TEXT, status TEXT DEFAULT 'nova', texto_enviado TEXT);
CREATE TABLE IF NOT EXISTS correcoes(
  id INTEGER PRIMARY KEY, ts TEXT, quem TEXT, setor TEXT, tipo_erro TEXT, grave INTEGER,
  referencia TEXT, viu TEXT, concluiu TEXT, certo TEXT, motivo TEXT, regra_pedida INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS propostas(
  id TEXT PRIMARY KEY, ts TEXT, origem TEXT, titulo TEXT, tipo TEXT, elo TEXT, status TEXT,
  arquivo TEXT, decisao_ts TEXT, decisao_quem TEXT, motivo TEXT);
CREATE TABLE IF NOT EXISTS experimentos(
  id INTEGER PRIMARY KEY, setor TEXT, nome TEXT UNIQUE, campea TEXT, desafiante TEXT, metrica TEXT,
  amostra_min INTEGER, inicio TEXT, fim TEXT, status TEXT, veredito TEXT);
CREATE TABLE IF NOT EXISTS atribuicoes(
  experimento_id INTEGER, unidade TEXT, variante TEXT, resultado INTEGER, ts TEXT,
  PRIMARY KEY(experimento_id, unidade));
CREATE TABLE IF NOT EXISTS instintos(
  id INTEGER PRIMARY KEY, texto TEXT UNIQUE, setor TEXT, sucessos INTEGER DEFAULT 0,
  falhas INTEGER DEFAULT 0, criado TEXT, atualizado TEXT, status TEXT DEFAULT 'teste');
CREATE TABLE IF NOT EXISTS metricas(dia TEXT, elo TEXT, metrica TEXT, valor REAL, n INTEGER,
  PRIMARY KEY(dia, elo, metrica));
CREATE TABLE IF NOT EXISTS saude(peca TEXT PRIMARY KEY, ultimo_ok TEXT, ultimo_erro TEXT, detalhe TEXT);
CREATE TABLE IF NOT EXISTS custos(ts TEXT, conta TEXT, setor TEXT, tokens_in INTEGER, tokens_out INTEGER, usd REAL, via TEXT);
CREATE TABLE IF NOT EXISTS perguntas(
  id INTEGER PRIMARY KEY, ts TEXT, quem TEXT, assunto TEXT, contexto TEXT, pergunta TEXT,
  resposta TEXT, modelo TEXT, sessao TEXT, status TEXT DEFAULT 'nova');
CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY, ts TEXT, de TEXT, texto TEXT, anexo TEXT, lead_id TEXT);
CREATE TABLE IF NOT EXISTS notas_ia(id INTEGER PRIMARY KEY, lead_id TEXT, ts TEXT, quem TEXT, texto TEXT);
CREATE TABLE IF NOT EXISTS usuarios(nome TEXT PRIMARY KEY, senha TEXT, papel TEXT);
CREATE INDEX IF NOT EXISTS ix_msg_lead ON mensagens(lead_id, ts);
CREATE INDEX IF NOT EXISTS ix_msg_proc ON mensagens(processada);
CREATE INDEX IF NOT EXISTS ix_corr ON correcoes(setor, tipo_erro, ts);
"""


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def conectar(caminho: Path | None = None):
    p = Path(caminho or DB)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    try:
        con.executescript(ESQUEMA)
        yield con
        con.commit()
    finally:
        con.close()


def evento(con, tipo: str, origem: str, lead_id: str | None = None, **dados) -> None:
    con.execute("INSERT INTO eventos(ts,tipo,origem,lead_id,dados) VALUES(?,?,?,?,?)",
                (agora(), tipo, origem, lead_id, json.dumps(dados, ensure_ascii=False)))


def vivo(con, peca: str, ok: bool = True, detalhe: str = "") -> None:
    """Sinal de "estou vivo" de cada peça; o Mapa da estrutura no painel lê esta tabela."""
    if ok:
        con.execute("INSERT INTO saude(peca,ultimo_ok,detalhe) VALUES(?,?,?) "
                    "ON CONFLICT(peca) DO UPDATE SET ultimo_ok=excluded.ultimo_ok, detalhe=excluded.detalhe",
                    (peca, agora(), detalhe))
    else:
        con.execute("INSERT INTO saude(peca,ultimo_erro,detalhe) VALUES(?,?,?) "
                    "ON CONFLICT(peca) DO UPDATE SET ultimo_erro=excluded.ultimo_erro, detalhe=excluded.detalhe",
                    (peca, agora(), detalhe))


def hash_msg(*partes: str) -> str:
    return hashlib.sha1("|".join(p or "" for p in partes).encode("utf-8")).hexdigest()


if __name__ == "__main__":
    with conectar() as c:
        print("banco pronto em", DB, "tabelas:", [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")])
