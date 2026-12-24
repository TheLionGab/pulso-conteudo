"""Escolhe, das notícias coletadas, as que o produtor de Mato Grosso precisa saber hoje.

Sem rede e sem modelo: só regra, para o Gemini (ou a reserva por regra) receber uma lista curta e limpa.
Notícia já dada nos últimos 7 dias (mesmo link ou título parecido) não volta.
"""
import datetime as dt
import json
import re
from pathlib import Path

ARQUIVO = "fontes/portais-agro.json"
IDADE_MAX = 2  # hoje, ontem e anteontem (segunda-feira alcança o sábado)
CANDIDATAS = 18
POR_PORTAL = 4  # um portal só não enche a lista (em 15/12/2026 o giro saiu inteiro do Globo Rural)
REPETE_DIAS = 7
PARECIDO = 0.4  # fração de palavras em comum entre dois títulos da mesma notícia

# Tema = palavra mais à esquerda do título. A chave começa o pauta_id e casa com os grupos do g_repeticao.
TEMAS = {
    "boi": r"boi|bois|arroba|pecu[aá]ri\w*|bezerro|gado|carnes?|frigor[ií]ficos?|abates?|confinamento",
    "soja": r"soja|farelo",
    "milho": r"milho|safrinha|ddg",
    "algodao": r"algod[aã]o|pluma",
    "insumo": r"fertilizantes?|adubos?|ureia|pot[aá]ssio|defensivos?|insumos?|sementes?|diesel",
    "frete": r"fretes?|log[ií]stica|portos?|ferrovia|rodovia|br-163|hidrovia|armazenagem",
    "credito": r"cr[eé]dito|juros?|selic|copom|plano safra|d[ií]vidas?|endividamento|recupera[cç][aã]o judicial|seguro rural|margens?",
    "clima": r"chuvas?|clima|el ni[nñ]o|la ni[nñ]a|seca|estiagem|tempestades?|calor|frente fria|temporais",
    "cambio": r"d[oó]lar|c[aâ]mbio",
    "safra": r"safra|colheita|plantio|produtividade|conab",
    "mercado": r"exporta\w*|importa\w*|china|chicago|tarifas?|acordo",
}
TEMAS = {nome: re.compile(rf"(?<!\w)(?:{padrao})(?!\w)", re.I) for nome, padrao in TEMAS.items()}
NOME_TEMA = {"boi": "boi", "soja": "soja", "milho": "milho", "algodao": "algodão", "insumo": "insumos", "frete": "frete",
             "credito": "crédito", "clima": "clima", "cambio": "dólar", "safra": "safra", "mercado": "exportação"}
PESO_TEMA = {"soja": 3, "boi": 3, "milho": 3, "credito": 3, "insumo": 3, "frete": 3, "algodao": 2, "cambio": 2,
             "mercado": 1, "safra": 1, "clima": 0}

MT = re.compile(r"(?<!\w)(?:mato grosso(?! do sul)|MT|cuiab[aá]|sorriso|sinop|rondon[oó]polis|lucas do rio verde|imea)(?!\w)", re.I)
# O produtor de soja, milho, boi e algodão de MT não decide nada com isto.
OUTRA_CULTURA = re.compile(r"(?<!\w)(?:trigo|uvas?|a[cç][uú]car|etanol|caf[eé]|arroz|feij[aã]o|laranja|cacau|leite|ovos?|"
                           r"frango|su[ií]n\w*|cavalos?|crioulo|florest\w*|apicultura|mel|vinhos?|biochar|banana|cana)(?!\w)", re.I)
OUTRO_LUGAR = re.compile(r"(?<!\w)(?:bahia|baian\w+|rond[oô]nia|rio grande do sul|ga[uú]ch\w+|paran[aá]|santa catarina|"
                         r"mato grosso do sul|MS|goi[aá]s|minas gerais|s[aã]o paulo|par[aá]|tocantins|maranh[aã]o|piau[ií]|"
                         r"matopiba|nordeste|argentina|[ií]ndia|col[oô]mbia\w*|ucr[aâ]nia)(?!\w)", re.I)
INSTITUCIONAL = re.compile(r"(?<!\w)(?:pr[eê]mios?|premia[cç][aã]o|posicionamento|CEO|presidente|lan[cç]a\w*|evento|feira|"
                           r"inscri[cç][oõ]es|curso|patroc\w+|parceria|campanha|novo produto|bioinsumo|encontro|"
                           r"posse|prestigia\w*|diretoria|primeira-dama|homenag\w+|solenidade|cerim[oô]nia|"
                           r"patrim[oô]nio|aposta|l[ií]deres|lideran[cç]a|produ[cç][aã]o industrial|petrobras)(?!\w)", re.I)

# Morte de pessoa não é pauta do giro: em 24/12/2026 um obituário teve a maior nota do dia (tema insumo).
# Perda de gado ou de lavoura e dívida ou seguro de produtor falecido são notícia e continuam entrando.
_PESSOA = (r"(?:(?:um|uma|o|a|os|as|dois|duas|tr[eê]s|\d+)\s+)?(?:ex-)?(?:(?:pioneir|empres[aá]ri|produtor|pecuarist|criador|"
           r"agricultor|fazendeir|fundador|presidente|engenheir|agr[oô]nom|veterin[aá]ri|pesquisador|trabalhador|funcion[aá]ri|"
           r"operador|tratorist|vaqueir|motorist|caminhoneir|piloto|l[ií]der|ministr|governador|prefeit|deputad|senador|pessoa)\w*|"
           r"(?:homem|homens|mulher|mulheres|jovem|jovens|idos[oa]s?|crian[cç]as?|casal|pai|m[aã]e|filh[oa]s?)(?!\w))")
_NO_CAMPO = (r"(?:bois?|boiada|gado|vacas?|bezerr\w+|rebanhos?|anima(?:l|is)|cabe[cç]as|novilh\w+|touros?|bovin\w+|"
             r"lavouras?|plantas?|capim|past\w+|[ao]\s+(?:soja|milho|algod[aã]o))(?!\w)")
_MORREU = r"(?<!\w)(?:morre|morreu|falece|faleceu)(?!\w)"
MORTE_NO_TITULO = re.compile("|".join((
    rf"^(?:morre|morreu),?\s+(?!(?:(?:o|a|um|uma|mais|cerca|de|\d+)\s+)*{_NO_CAMPO})",  # Morre Fulano de Tal
    rf"(?<!\w)(?:morre(?:u|m|ram)?|mat(?:a|ou|am|aram))\s+{_PESSOA}",  # Agro de MT: morre pioneiro; raio mata trabalhador
    rf"^(?:morte|falecimento)\s+d[aeo]s?\s+{_PESSOA}",
    r"(?<!\w)(?:luto|(?:um|uma|dois|duas|tr[eê]s|quatro|cinco|\d+)\s+(?:pessoas?\s+)?mort[oa]s?)(?!\w)",
    rf"(?<!\w){_PESSOA}(?:(?!(?<!\w){_NO_CAMPO}).)*(?<!\w)(?:(?:morre|falece)(?:u|m|ram)?|perde(?:u|m|ram)?\s+a\s+vida|"
    r"(?:[eé]|s[aã]o|foi|foram)\s+(?:mort|assassinad)[oa]s?|encontrad[oa]s?\s+mort[oa]s?)(?!\w)")), re.I)
OBITUARIO = re.compile(rf"{_MORREU}[^.!?]{{0,90}}(?<!\w)aos \d{{1,3}} anos|(?<!\w)aos \d{{1,3}} anos[^.!?]{{0,60}}{_MORREU}|"
                       r"(?<!\w)(?:obitu[aá]rio|vel[oó]rio|sepultamento|nota de pesar)(?!\w)", re.I)

GENERICOS = ("safra", "mercado", "clima")  # só valem quando o título não cita produto, insumo, frete, crédito nem dólar


def tema_de(item):
    for texto in (item.get("titulo") or "", item.get("resumo") or ""):
        achados = [(m.start(), nome) for nome, padrao in TEMAS.items() for m in [padrao.search(texto)] if m]
        if achados:
            return min([a for a in achados if a[1] not in GENERICOS] or achados)[1]
    return None


def morte_de_pessoa(item):
    return bool(MORTE_NO_TITULO.search(item["titulo"]) or OBITUARIO.search(f"{item['titulo']}. {item['resumo']}"))


def palavras(titulo):
    return set(re.findall(r"\w{4,}", str(titulo).casefold()))


def parecidos(a, b):
    a, b = palavras(a), palavras(b)
    return bool(a and b) and len(a & b) / len(a | b) >= PARECIDO


def nota(item, tema, idade):
    """Quanto a notícia interessa ao produtor de MT. Abaixo de 4, não entra."""
    titulo, resumo = item["titulo"], item["resumo"]
    tudo = f"{titulo} {resumo}"
    de_mt = bool(MT.search(tudo))
    pontos = PESO_TEMA[tema] + 2 * min(int(item.get("repercussao") or 0), 2) + (4 if de_mt else 0)
    pontos += 2 if re.search(r"\d", titulo) else 1 if re.search(r"\d", resumo) else 0
    pontos += 2 if len(resumo) >= 160 else 1 if len(resumo) >= 80 else -2
    pontos -= idade
    if OUTRA_CULTURA.search(titulo):
        pontos -= 8
    if OUTRO_LUGAR.search(titulo) and not MT.search(titulo):
        pontos -= 6
    if INSTITUCIONAL.search(titulo):
        pontos -= 6
    if "?" in titulo:
        pontos -= 2
    if tema == "clima" and not de_mt and not re.search(r"centro-oeste", tudo, re.I):
        pontos -= 5
    return pontos


def ja_dadas(historico, dia):
    """(links, títulos) das notícias dos episódios dos últimos 7 dias, sem contar o próprio dia."""
    hoje = dt.date.fromisoformat(dia)
    urls, titulos = set(), []
    for publicado in historico:
        if 0 < (hoje - dt.date.fromisoformat(publicado["data"])).days <= REPETE_DIAS:
            for n in publicado.get("noticias") or []:
                urls.add(n["url"])
                titulos.append(n["titulo"])
            urls |= {n["fonte"] for n in publicado.get("numeros_chave") or [] if str(n.get("fonte", "")).startswith("http")}
    return urls, titulos


def ler_noticias(pasta):
    """Itens de portais-agro.json (o pulso-noticias.json só tem manchete e o host, sem o link da matéria)."""
    arquivo = Path(pasta) / ARQUIVO
    if not arquivo.is_file():
        return []
    saida = []
    for bruto in json.loads(arquivo.read_text(encoding="utf-8")).get("itens") or []:
        item = {campo: " ".join(str(bruto.get(campo) or "").split()) for campo in ("portal", "url", "titulo", "resumo")}
        if item["portal"] and item["titulo"] and item["url"].startswith("http"):
            saida.append({**item, "publicado_em": str(bruto.get("publicado_em") or "")[:10],
                          "repercussao": bruto.get("repercussao") or 0})
    return saida


def candidatas(pasta, dia, historico):
    """As notícias do dia para o produtor de MT, da mais para a menos importante, uma por acontecimento."""
    hoje = dt.date.fromisoformat(dia)
    urls, titulos = ja_dadas(historico, dia)
    notas = []
    for item in ler_noticias(pasta):
        try:
            idade = (hoje - dt.date.fromisoformat(item["publicado_em"])).days
        except ValueError:
            continue
        tema = tema_de(item)
        if not 0 <= idade <= IDADE_MAX or not tema or morte_de_pessoa(item):
            continue
        if item["url"] in urls or any(parecidos(item["titulo"], t) for t in titulos):
            continue
        pontos = nota(item, tema, idade)
        if pontos >= 4:
            notas.append((-pontos, idade, len(notas), {**item, "tema": tema, "nota": pontos, "idade": idade}))
    escolhidas = []
    for *_, item in sorted(notas, key=lambda n: n[:3]):
        do_portal = sum(e["portal"] == item["portal"] for e in escolhidas)
        if do_portal < POR_PORTAL and not any(parecidos(item["titulo"], e["titulo"]) for e in escolhidas):
            escolhidas.append(item)
    for i, item in enumerate(escolhidas[:CANDIDATAS]):
        item["id"] = f"n{i + 1}"
    return escolhidas[:CANDIDATAS]
