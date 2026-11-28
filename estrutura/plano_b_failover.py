"""Plano B (failsafe de tokens) e porta única para o Claude em toda a estrutura agência.

Toda chamada automática ao Claude passa por `pedir()`. Caminho normal: Claude Code em modo
headless (`claude -p`), que usa a assinatura (assento premium do Teams). Se a assinatura
bater o limite (janela de 5 horas ou semanal), o pedido vai para a API paga por uso, com o
modelo do nível pedido, até o limite voltar. Ao voltar, tudo retorna sozinho à assinatura.

- Avisa na campainha do Discord quando liga e quando desliga o plano B.
- Para sozinho se o gasto do mês na API passar do teto (IAOPS_PLANO_B_TETO_USD).
- `permitir_plano_b=False` (usado pela auto-melhoria): no limite, levanta SemCota e espera
  a próxima janela, sem gastar na API.
- Registra o uso de cada chamada em `dados\\uso_claude.jsonl` (o placar lê para Custos de IA).

Configuração (variáveis de ambiente, definidas na instalação):
  ANTHROPIC_API_KEY        chave da API, criada pelo dono no Console da Anthropic
  IAOPS_PLANO_B_TETO_USD     teto de gasto mensal na API (padrão 20)
  IAOPS_DISCORD_WEBHOOK      webhook do canal de avisos no Discord da agência
  IAOPS_ESTADO_DIR           pasta do estado (padrão: estrutura\\dados)

Níveis:
  classificar  tarefas simples (tipo de resposta, assunto, formato)   → API: Haiku 5.5
  escrever     texto que o lead lê ou que o dono usa               → API: Sonnet 5.5
  estrategia   placar semanal, regras, auto-melhoria, reunião        → API: Opus 5.5
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DIR = Path(os.environ.get("IAOPS_ESTADO_DIR", RAIZ / "dados"))
ESTADO = DIR / "plano_b_estado.json"
USO = DIR / "uso_claude.jsonl"
TETO_USD = float(os.environ.get("IAOPS_PLANO_B_TETO_USD", "20"))

# Modelos da API por nível (preço por milhão de tokens: entrada, saída), referência de 03/11/2026.
MODELOS = {
    "classificar": ("claude-haiku-5-5", 0.10, 0.50),
    "escrever": ("claude-sonnet-5-5", 2.00, 10.00),
    "estrategia": ("claude-opus-5-5", 4.00, 20.00),
}
# Modelo do Claude Code por nível (o assento usa os mesmos modelos).
MODELO_CLI = {"classificar": "haiku", "escrever": "sonnet", "estrategia": "opus"}
LIMITE = re.compile(r"usage limit|limit reached|limit will reset|rate.?limit|weekly limit|out of (extra )?usage", re.I)
RESET = re.compile(r"\|(\d{10})")  # alguns avisos trazem "|<epoch do reset>"
PROVA_A_CADA_S = 30 * 60
ULTIMA_SESSAO: str | None = None  # id da sessão do Claude Code da última chamada (para continuar a conversa)


class SemCota(Exception):
    """A assinatura bateu o limite e o plano B não foi permitido para este pedido."""


def _ler() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {"ativo": False, "desde": None, "volta_em": 0, "mes": "", "gasto_usd": 0.0}


def _salvar(e: dict) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ESTADO)


def _registrar_uso(via: str, nivel: str, setor: str, tin: int, tout: int, usd: float) -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    with USO.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), "via": via, "nivel": nivel,
                            "setor": setor, "tokens_in": tin, "tokens_out": tout, "usd": round(usd, 5)}) + "\n")


def _avisar(texto: str) -> None:
    try:
        from campainha import tocar
        tocar(texto, "estrutura")
    except Exception:  # o aviso nunca derruba o trabalho
        pass


def _assinatura(nivel: str, system: str, prompt: str, timeout: int, ferramentas: str | None,
                pasta: str | None, sessao: str | None) -> tuple[bool, str, dict]:
    """Tenta pelo Claude Code. Devolve (bateu_limite, texto, saida_json)."""
    cmd = ["claude", "-p", "--output-format", "json", "--model", MODELO_CLI[nivel]]
    if system:
        cmd += ["--append-system-prompt", system]
    if ferramentas:
        cmd += ["--allowedTools", ferramentas]
    if sessao:
        cmd += ["--resume", sessao]
    env = dict(os.environ)
    if os.environ.get("CLAUDE_CONFIG_DIR_SERVIDOR"):  # o servidor usa a conta do assento premium, numa configuração própria
        env["CLAUDE_CONFIG_DIR"] = os.environ["CLAUDE_CONFIG_DIR_SERVIDOR"]
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                           timeout=timeout, cwd=pasta, env=env)
    except (subprocess.TimeoutExpired, FileNotFoundError) as erro:
        raise RuntimeError(f"Claude Code não respondeu: {erro}") from erro
    bruto = (r.stdout or "") + "\n" + (r.stderr or "")
    try:
        saida = json.loads(r.stdout)
        texto, erro = saida.get("result", ""), bool(saida.get("is_error"))
    except json.JSONDecodeError:
        saida, texto, erro = {}, r.stdout.strip(), r.returncode != 0
    if LIMITE.search(bruto) and (erro or r.returncode != 0 or not texto):
        return True, bruto, saida
    if erro or r.returncode != 0:
        raise RuntimeError(f"Claude Code falhou (código {r.returncode}): {bruto[-500:]}")
    return False, texto, saida


def _api(nivel: str, system: str, prompt: str, e: dict, setor: str, web: bool) -> str:
    import anthropic
    modelo, p_in, p_out = MODELOS[nivel]
    mes = datetime.now(timezone.utc).strftime("%Y-%m")
    if e.get("mes") != mes:
        e.update(mes=mes, gasto_usd=0.0, aviso_80=False)
    if e["gasto_usd"] >= TETO_USD:
        raise RuntimeError(f"Plano B parado: gasto do mês na API chegou ao teto de US$ {TETO_USD:.2f}.")
    ws = os.environ.get("IAOPS_ANTHROPIC_WORKSPACE", "")  # chave sem área de trabalho exige o cabeçalho com o ID dela
    cliente = anthropic.Anthropic(default_headers={"anthropic-workspace-id": ws}) if ws else anthropic.Anthropic()
    args = {"model": modelo, "max_tokens": 16000, "messages": [{"role": "user", "content": prompt}]}
    if system:
        args["system"] = system
    if web and nivel != "classificar":
        args["tools"] = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 10}]
    try:
        if nivel == "classificar":
            with cliente.messages.stream(**args) as s:
                resp = s.get_final_message()
        else:  # Sonnet/Opus: se o modelo recusar, o servidor tenta outro modelo sozinho
            with cliente.beta.messages.stream(**args, betas=["server-side-fallback-2026-07-01"], fallbacks="default") as s:
                resp = s.get_final_message()
    except anthropic.RateLimitError as erro:
        raise RuntimeError("API também no limite de taxa; tentar de novo em alguns minutos.") from erro
    except anthropic.APIStatusError as erro:
        raise RuntimeError(f"API recusou ({erro.status_code}): {erro.message}") from erro
    except anthropic.APIConnectionError as erro:
        raise RuntimeError("Sem conexão com a API.") from erro
    if resp.stop_reason == "refusal":
        raise RuntimeError("O modelo recusou o pedido; revisar manualmente.")
    u = resp.usage
    custo = (u.input_tokens * p_in + u.output_tokens * p_out) / 1_000_000
    custo += (getattr(u, "cache_read_input_tokens", 0) or 0) * p_in * 0.1 / 1_000_000
    e["gasto_usd"] = round(e["gasto_usd"] + custo, 4)
    _salvar(e)
    _registrar_uso("api", nivel, setor, u.input_tokens, u.output_tokens, custo)
    if e["gasto_usd"] >= TETO_USD * 0.8 and not e.get("aviso_80"):
        e["aviso_80"] = True
        _salvar(e)
        _avisar(f"⚠️ Plano B: gasto do mês na API em US$ {e['gasto_usd']:.2f} (80% do teto de US$ {TETO_USD:.2f}).")
    return "".join(b.text for b in resp.content if b.type == "text")


def pedir(nivel: str, system: str, prompt: str, *, setor: str = "geral", timeout: int = 900,
          ferramentas: str | None = None, web: bool = False, permitir_plano_b: bool = True,
          pasta: str | None = None, sessao: str | None = None) -> str:
    """Pede ao Claude pela assinatura; se o limite acabou, pela API (plano B).

    ferramentas: lista do Claude Code separada por espaço (ex.: "Read Grep Glob WebSearch WebFetch").
    web: no plano B, liga a busca na web da API (Sonnet/Opus).
    permitir_plano_b=False: no limite, levanta SemCota em vez de gastar na API.
    """
    if nivel not in MODELOS:
        raise ValueError(f"nível desconhecido: {nivel}")
    e = _ler()
    agora = time.time()
    if e["ativo"] and agora < e.get("volta_em", 0):
        if not permitir_plano_b:
            raise SemCota("assinatura sem limite agora; tente na próxima janela")
        return _api(nivel, system, prompt, e, setor, web)
    if os.environ.get("IAOPS_FORCAR_PLANO_B") == "1":  # só para o teste da instalação
        limite, texto, saida = True, "", {}
    else:
        limite, texto, saida = _assinatura(nivel, system, prompt, timeout, ferramentas, pasta, sessao)
    global ULTIMA_SESSAO
    ULTIMA_SESSAO = saida.get("session_id") if not limite else None
    if not limite:
        u = saida.get("usage") or {}
        _registrar_uso("assinatura", nivel, setor,
                       int(u.get("input_tokens", 0) or 0) + int(u.get("cache_read_input_tokens", 0) or 0),
                       int(u.get("output_tokens", 0) or 0), float(saida.get("total_cost_usd", 0) or 0))
        if e["ativo"]:
            e.update(ativo=False, desde=None, volta_em=0)
            _salvar(e)
            _avisar(f"✅ Assinatura do Claude de volta. Plano B desligado (gasto do mês na API: US$ {e['gasto_usd']:.2f}).")
        return texto
    m = RESET.search(texto)
    volta = int(m.group(1)) if m else int(agora + PROVA_A_CADA_S)
    if not e["ativo"]:
        e.update(ativo=True, desde=datetime.now().isoformat(timespec="minutes"))
        _avisar("🔁 Limite da assinatura do Claude atingido. Plano B ligado: as sugestões seguem pela API paga por uso "
                f"até {datetime.fromtimestamp(volta).strftime('%d/%m %H:%M')}.")
    e["volta_em"] = volta
    _salvar(e)
    if not permitir_plano_b:
        raise SemCota("assinatura no limite; plano B não permitido para este pedido")
    return _api(nivel, system, prompt, e, setor, web)


def estado() -> dict:
    return _ler()


if __name__ == "__main__":  # teste rápido: python plano_b_failover.py
    print(pedir("classificar", "Responda só com uma palavra.", "Diga 'ok'.", setor="teste"))
    print(json.dumps(_ler(), ensure_ascii=False, indent=1))
