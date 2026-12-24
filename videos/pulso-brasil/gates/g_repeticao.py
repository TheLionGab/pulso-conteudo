from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
import unicodedata


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto.casefold())
    return " ".join(re.findall(r"\w+", "".join(c for c in texto if not unicodedata.combining(c))))


def chaves(episodio):
    return {
        (Decimal(str(item["numero"]).replace(",", ".")), normalizar(item["fonte"]), item["data"])
        for item in episodio.get("numeros_chave", [])
    }


ULTIMOS = 5  # o assunto de um dos últimos 5 episódios não volta, mesmo com título e id novos


def familia(pauta_id):
    """Assunto do pauta_id sem o sufixo de data (soja-pracas-mt-2511 -> soja-pracas-mt)."""
    return re.sub(r"-(?:\d{4}|\d{2}-\d{2})$", "", normalizar(str(pauta_id or "")).replace(" ", "-"))


ULTIMOS_GRUPO = 2  # o grupo (clima, câmbio, boi...) dos 2 últimos episódios não volta no dia seguinte

# Grupo editorial pela palavra que aparece primeiro no pauta_id (depois no tema). Em 02/12/2026 o episódio
# "chuva-janela-aplicacao-mt" passou porque o slug era diferente do "tempestade-inmet-mt" de 01/12: era chuva
# dois dias seguidos. A ordem da lista não importa; vale a palavra mais à esquerda.
GRUPOS = {
    "enso": r"el nino|la nina|enso|pacifico",
    "clima": r"chuva|tempestade|inmet|janela|pulveriz\w*|clima|seca|geada|calor|estiagem|veranico",
    "cambio": r"dolar|ptax|cambio",
    "boi": r"boi|arroba|pecuaria|bezerro|reposicao|gado",
    "algodao": r"algodao|pluma",
    "milho": r"milho|ddg",
    "soja": r"soja",
    "insumo": r"insumo|adubo|fertiliz\w*|ureia|potassio|cloreto|map|defensivo|semente",
    "frete": r"frete|diesel|combustivel|logistica|porto",
    "gestao": r"custo|margem|margens|gestao|operacao|caixa|credito|juros|seguro|plano safra|endividamento",
}
# Palavra inteira (com plural em s): "enso" não casa em "extensao", "gado" em "agregado", "custo" em "custodia".
GRUPOS = {nome: re.compile(rf"(?<!\w)(?:{padrao})s?(?!\w)") for nome, padrao in GRUPOS.items()}


def grupo(publicado):
    """Grupo editorial do episódio (ou None): o da palavra-chave mais à esquerda no pauta_id, senão no tema."""
    for campo in ("pauta_id", "tema"):
        texto = " " + normalizar(str(publicado.get(campo) or "").replace("-", " ")) + " "
        achados = [(m.start(), nome) for nome, padrao in GRUPOS.items() for m in [padrao.search(texto)] if m]
        if achados:
            return min(achados)[1]
    return None


def noticias_de(episodio):
    """Links e títulos das notícias do giro, já normalizados."""
    noticias = episodio.get("noticias") or []
    return {n["url"].split("?")[0].rstrip("/") for n in noticias} | {normalizar(n["titulo"]) for n in noticias}


def checar(episodio, publicados):
    data = date.fromisoformat(episodio["data"])
    publicados = list(publicados)
    recentes = sorted((p for p in publicados if date.fromisoformat(p["data"]) <= data), key=lambda p: p["data"], reverse=True)[:ULTIMOS]
    mia = familia(episodio.get("pauta_id"))
    for publicado in recentes:
        if mia and mia == familia(publicado.get("pauta_id")):
            raise ValueError(f"g_repeticao: assunto {mia!r} já saiu em {publicado['data']} (um dos últimos {ULTIMOS} episódios)")
    for publicado in publicados:
        dias = (data - date.fromisoformat(publicado["data"])).days
        if not 0 <= dias <= 7:
            continue
        for campo in ("pauta_id", "tema", "titulo"):
            if publicado.get(campo) and normalizar(episodio[campo]) == normalizar(publicado[campo]):
                raise ValueError(f"g_repeticao: {campo} já publicado em {publicado['data']}")
        if chaves(episodio) & chaves(publicado):
            raise ValueError(f"g_repeticao: mesmo número, fonte e data de {publicado['data']}")
        repetida = noticias_de(episodio) & noticias_de(publicado)
        if repetida:
            raise ValueError(f"g_repeticao: notícia já dada em {publicado['data']}: {sorted(repetida)[0]!r}")
    meu_grupo = grupo(episodio)
    for publicado in recentes[:ULTIMOS_GRUPO]:
        if (data - date.fromisoformat(publicado["data"])).days > ULTIMOS_GRUPO:
            continue  # buraco no calendário: episódio de mais de 2 dias atrás não conta como "ontem"
        if meu_grupo and meu_grupo == grupo(publicado):
            raise ValueError(f"g_repeticao: grupo {meu_grupo!r} já saiu em {publicado['data']} "
                             f"(um dos últimos {ULTIMOS_GRUPO} episódios): escolha outro assunto")


if __name__ == "__main__":
    try:
        episodio = json.loads(Path(sys.argv[1]).read_text())
        with Path(sys.argv[2]).open() as historico:
            checar(episodio, (json.loads(linha) for linha in historico if linha.strip()))
    except (ValueError, KeyError, OSError, ArithmeticError) as erro:
        sys.exit(f"Histórico: {erro}")
    print("g_repeticao aprovado")
