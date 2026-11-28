"""Afinidade com uma comunidade-alvo (sem IA, custo zero). EXEMPLO PRONTO: comunidade brasileira fora do Brasil.

Para outra comunidade, troque as listas de sobrenomes, primeiros nomes, palavras e a regex de menção.
O exemplo abaixo separa grafia portuguesa (Rodrigues) da espanhola (Rodriguez).

Sinais de que uma empresa tem dono da comunidade:

Faz a parte determinística da nota de afinidade. O Haiku usa estes números para a
pré-nota final, e o Claude confere os finalistas (lead A).

Comandos:
  python afinidade_comunidade.py idioma "texto"                -> pt | es | en | ? (com contagens)
  python afinidade_comunidade.py nome "Júlia Gonçalves"     -> br | hisp | ? (e o motivo)
  python afinidade_comunidade.py nota sinais.json              -> nota 0-100, faixa e motivos
  python afinidade_comunidade.py --teste                       -> roda os testes embutidos

Formato de sinais.json (todos os campos são opcionais):
{
  "fonte_comunidade": "guia-da-comunidade.exemplo",    # achado num guia/jornal/câmara/grupo brasileiro
  "site_texto": "...texto da home e da página Sobre...",
  "avaliacoes": ["texto da avaliação 1", "..."],
  "avaliadores": ["Nome Sobrenome", "..."],
  "elogiados": ["Renata", "Carolina"],                  # funcionários citados nas avaliações
  "decisores": ["Nome Sobrenome do dono"]
}
Faixas: 70-100 confirmado (pode receber mensagem em português) · 40-69 provável (o Haiku
confere; mensagem neutra, sem presumir a origem) · 0-39 improvável (descarta com o motivo).
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata

# Sobrenomes com grafia portuguesa (ou muito mais comuns no Brasil que na América hispânica).
SOBRENOMES_BR = {
    "goncalves", "rodrigues", "fernandes", "nunes", "lopes", "gomes", "mendes", "marques", "peres",
    "alves", "soares", "pires", "tavares", "neves", "antunes", "guimaraes", "magalhaes", "carvalho",
    "coelho", "botelho", "medeiros", "monteiro", "teixeira", "ferreira", "pereira", "oliveira",
    "souza", "sousa", "almeida", "araujo", "ribeiro", "barbosa", "dias", "martins", "vieira",
    "moreira", "nascimento", "freitas", "cavalcanti", "cavalcante", "batista", "baptista",
    "correia", "siqueira", "moraes", "morais", "azevedo", "brandao", "damasceno", "figueiredo",
    "gouveia", "leite", "lacerda", "lemos", "macedo", "matos", "pinheiro", "queiroz", "rezende",
    "resende", "sampaio", "valadares", "vasconcelos", "bezerra", "caldeira", "cunha", "falcao",
    "fagundes", "furtado", "junqueira", "loureiro", "mascarenhas", "meireles", "mota", "motta",
    "paiva", "rangel", "viana", "barros", "brito", "farias", "feitosa", "holanda", "assis",
    "aguiar", "borges", "camargo", "conceicao", "assuncao", "esteves", "fialho", "braganca",
    "leao", "simoes", "guedes", "quintanilha", "paes", "peixoto", "lustosa", "abreu", "amaral",
    "andrade", "bastos", "bittencourt", "cabral", "caetano", "campelo", "carneiro", "coutinho",
    "domingues", "fontoura", "frota", "galvao", "goulart", "jardim", "lessa", "linhares",
    "lobato", "magalhaes", "malta", "mattos", "meirelles", "mesquita", "nogueira", "novaes",
    "pacheco", "pimentel", "porto", "prates", "rabelo", "rebelo", "reis", "rios", "rocha",
    "sardinha", "seixas", "serrano", "tome", "torres", "vaz", "veloso", "xavier", "zanetti",
    }
# Sobrenomes com grafia espanhola (marcam origem hispânica).
SOBRENOMES_HISP = {
    "gonzalez", "rodriguez", "fernandez", "hernandez", "lopez", "martinez", "perez", "sanchez",
    "ramirez", "gomez", "diaz", "alvarez", "jimenez", "gutierrez", "ruiz", "vasquez", "vazquez",
    "dominguez", "suarez", "garcia", "morales", "ortiz", "castillo", "rivera", "reyes", "flores",
    "aguilar", "herrera", "medina", "vargas", "guerrero", "mendoza", "chavez", "rojas", "delgado",
    "navarro", "cabrera", "villanueva", "contreras", "sandoval", "pena", "munoz", "ibanez",
    "nunez", "marquez", "mendez", "alvarado", "arroyo", "bautista", "carrasquero", "cervantes",
    "espinoza", "fuentes", "guzman", "juarez", "lozano", "maldonado", "mejia", "molina", "montero",
    "orozco", "pacheco_es", "quintero", "salazar", "sarmiento", "valdez", "velasquez", "zamora",
}
# Primeiros nomes que quase só aparecem no Brasil (as grafias espanholas ficam de fora).
PRIMEIROS_BR = {
    "joao", "thiago", "tiago", "luiz", "vinicius", "marcio", "rogerio", "gilberto", "renato",
    "paulo", "antonio_acento", "julio_acento", "mauricio_acento", "thais", "jessica_acento",
    "leticia", "debora", "patricia_acento", "cristiane", "renata", "tatiana", "daniele",
    "viviane", "aline", "larissa", "kelly", "katia", "marcia", "sonia", "rosangela", "graziela",
    "gisele", "elaine", "eliane", "joana", "fatima", "wellington", "washington",
    "edson", "gilmar", "valdir", "claudinei", "rosimeire", "lucimara", "jose_carlos",
}
PRIMEIROS_HISP = {"juan", "pablo", "diego_es", "jesus", "guadalupe", "lupita", "yesenia", "maritza",
                  "xiomara", "yolanda", "nayeli", "itzel", "araceli"}

MARCAS_PT = {"nao", "voce", "voces", "muito", "muita", "obrigado", "obrigada", "atendimento",
             "otimo", "otima", "tambem", "pelo", "pela", "meu", "minha", "eles", "foi", "recomendo",
             "ja", "entao", "agora", "servico", "servicos", "excelente", "mais", "melhor", "sao",
             "estao", "nos", "brasileiro", "brasileira", "brasileiros", "falamos", "portugues", "aqui",
             "pessoal", "equipe", "ajudou", "atencioso", "atenciosa", "parabens", "sempre"}
MARCAS_ES = {"muy", "gracias", "usted", "ustedes", "el", "los", "las", "pero", "servicio",
             "recomiendo", "excelente_es", "fue", "estoy", "nosotros", "ayudo", "hablamos",
             "espanol", "siempre_es", "atencion", "amable", "rapido_es", "todo", "mucho", "senor"}
MARCAS_EN = {"the", "and", "very", "great", "service", "they", "helped", "highly", "recommend",
             "with", "was", "were", "best", "thank", "you", "professional", "friendly"}
PADROES_PT = re.compile(r"(ção|ções|ão|ões|ã|õ|lh|nh)", re.I)
PADROES_ES = re.compile(r"(ñ|ción|ciones|¿|¡)", re.I)
MENCAO_BRASIL = re.compile(r"\b(brasil|brazil|brasileir[oa]s?|brazilian|falamos portugu[eê]s|"
                           r"atendimento em portugu[eê]s|we speak portuguese|portuguese[- ]speaking)\b", re.I)


def _sem_acento(t: str) -> str:
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()


def idioma(texto: str) -> tuple[str, dict]:
    """Devolve ('pt'|'es'|'en'|'?', contagens). Script puro, sem IA."""
    if not texto or not texto.strip():
        return "?", {}
    palavras = re.findall(r"[a-z]+", _sem_acento(texto))
    c = {
        "pt": sum(p in MARCAS_PT for p in palavras) + 2 * len(PADROES_PT.findall(texto)),
        "es": sum(p in MARCAS_ES for p in palavras) + 3 * len(PADROES_ES.findall(texto)),
        "en": sum(p in MARCAS_EN for p in palavras),
    }
    melhor = max(c, key=c.get)
    total = sum(c.values())
    if total < 2 or c[melhor] < 0.5 * total:
        return "?", c
    return melhor, c


def nome(nome_completo: str) -> tuple[str, str]:
    """Devolve ('br'|'hisp'|'?', motivo) pelo primeiro nome e pelos sobrenomes."""
    original = nome_completo.strip()
    if not original:
        return "?", "vazio"
    if "ñ" in original.lower():
        return "hisp", "tem ñ"
    if "," in original:  # "Sobrenome, Nome" -> "Nome Sobrenome"
        a, b = original.split(",", 1)
        original = f"{b.strip()} {a.strip()}"
    partes = [_sem_acento(p) for p in re.findall(r"[^\W\d_]+", original)]
    if not partes:
        return "?", "vazio"
    acento_br = bool(re.search(r"[ãõôê]", original.lower()))
    br = [p for p in partes[1:] if p in SOBRENOMES_BR]
    hi = [p for p in partes[1:] if p in SOBRENOMES_HISP]
    if partes[0] in PRIMEIROS_HISP:
        hi.append(partes[0])
    if partes[0] in PRIMEIROS_BR or acento_br:
        br.append(partes[0])
    if br and not hi:
        return "br", "sinais: " + ", ".join(br)
    if hi and not br:
        return "hisp", "sinais: " + ", ".join(hi)
    if br and hi:
        return "?", f"misto: br {br}, hisp {hi}"
    return "?", "sem sinal"


def nota(s: dict) -> dict:
    pts, motivos = 0, []
    if s.get("fonte_comunidade"):
        pts += 30
        motivos.append(f"+30 achado em fonte da comunidade brasileira ({s['fonte_comunidade']})")
    site = s.get("site_texto") or ""
    if site:
        lng, _ = idioma(site)
        if lng == "pt":
            pts += 20
            motivos.append("+20 site em português")
        elif lng == "es":
            pts -= 25
            motivos.append("-25 site em espanhol")
        if MENCAO_BRASIL.search(site):
            pts += 15
            motivos.append("+15 site cita Brasil/brasileiros/atendimento em português")
    avals = [a for a in s.get("avaliacoes", []) if a and a.strip()]
    if avals:
        langs = [idioma(a)[0] for a in avals]
        pt, es = langs.count("pt") / len(avals), langs.count("es") / len(avals)
        if pt >= 0.4:
            pts += 20
            motivos.append(f"+20 {pt:.0%} das avaliações em português")
        elif pt >= 0.2:
            pts += 15
            motivos.append(f"+15 {pt:.0%} das avaliações em português")
        if es >= 0.4 and es > pt:
            pts -= 20
            motivos.append(f"-20 {es:.0%} das avaliações em espanhol")
    for campo, mais, menos, rotulo in (("decisores", 20, -20, "dono/decisor"),):
        res = [nome(n)[0] for n in s.get(campo, [])]
        if "br" in res:
            pts += mais
            motivos.append(f"+{mais} {rotulo} com nome brasileiro")
        elif "hisp" in res:
            pts += menos
            motivos.append(f"{menos} {rotulo} com nome hispânico")
    for campo, peso, rotulo in (("avaliadores", 10, "de quem avalia"), ("elogiados", 10, "dos elogiados")):
        res = [nome(n)[0] for n in s.get(campo, [])]
        if res:
            br = res.count("br") / len(res)
            if br >= 0.3:
                pts += peso
                motivos.append(f"+{peso} {br:.0%} dos nomes {rotulo} são brasileiros")
    pts = max(0, min(100, pts))
    faixa = "confirmado" if pts >= 70 else "provavel" if pts >= 40 else "improvavel"
    return {"nota": pts, "faixa": faixa, "motivos": motivos or ["nenhum sinal"]}


def _testes() -> None:
    assert idioma("Atendimento ótimo, muito obrigado pela atenção, recomendo!")[0] == "pt"
    assert idioma("Muy buen servicio, gracias por la atención, los recomiendo")[0] == "es"
    assert idioma("Great service, they helped us a lot, highly recommend")[0] == "en"
    assert nome("Júlia Gonçalves")[0] == "br"
    assert nome("Maria González")[0] == "hisp"
    assert nome("Lucía Ramírez Ejemplo")[0] == "hisp"
    assert nome("João Silva")[0] == "br"
    assert nome("Ana Santos")[0] == "?"  # Santos e Ana existem nos dois: não decide
    r = nota({"fonte_comunidade": "guia-da-comunidade.exemplo",
              "site_texto": "Somos brasileiros e falamos português. Atendimento para você.",
              "avaliacoes": ["Muito bom atendimento, recomendo", "Great service"],
              "decisores": ["Teixeira, Rafael"]})
    assert r["faixa"] == "confirmado", r
    r = nota({"site_texto": "Servicio de seguros, hablamos español, gracias",
              "avaliacoes": ["Muy amable, gracias", "Excelente servicio"],
              "decisores": ["Lucía Ramírez Ejemplo"]})
    assert r["faixa"] == "improvavel", r
    print("testes ok")


def main(argv: list[str]) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # acentos certos no terminal do Windows
    except (AttributeError, ValueError):
        pass
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return
    if argv[0] == "--teste":
        _testes()
    elif argv[0] == "idioma":
        print(json.dumps(dict(zip(("idioma", "contagens"), idioma(" ".join(argv[1:])))), ensure_ascii=False))
    elif argv[0] == "nome":
        print(json.dumps(dict(zip(("origem", "motivo"), nome(" ".join(argv[1:])))), ensure_ascii=False))
    elif argv[0] == "nota":
        with open(argv[1], encoding="utf-8") as f:
            print(json.dumps(nota(json.load(f)), ensure_ascii=False, indent=1))
    else:
        print("comando desconhecido; use --help")


if __name__ == "__main__":
    main(sys.argv[1:])
