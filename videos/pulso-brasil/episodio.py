"""Valida o subconjunto de JSON Schema usado no contrato local, sem instalação."""
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from audio.roteiro import parse_validado

ROOT = Path(__file__).resolve().parent
SCHEMA = json.loads((ROOT / "episodio.schema.json").read_text())


def validar_campo(valor, regra, caminho):
    def erro(mensagem):
        raise ValueError(f"{caminho}: {mensagem}")

    variantes = regra.get("oneOf", regra.get("anyOf"))
    if variantes is not None:
        selecionada = [r for r in variantes if r.get("properties", {}).get("tipo", {}).get("const") ==
                        (valor.get("tipo") if isinstance(valor, dict) else None)]
        if isinstance(valor, dict) and "tipo" in valor and len(selecionada) == 1:
            validar_campo(valor, selecionada[0], caminho)
            return
        for variante in variantes:
            try:
                validar_campo(valor, variante, caminho)
            except ValueError:
                continue
            return
        erro("valor ou tipo de cena não previsto no schema")
    tipo = regra.get("type")
    tipos = {"object": dict, "array": list, "string": str}
    if tipo in tipos and not isinstance(valor, tipos[tipo]):
        erro(f"esperado {tipo}")
    if tipo == "number" and not (type(valor) is int or type(valor) is float and math.isfinite(valor)):
        erro("esperado número finito")
    if "const" in regra and valor != regra["const"]:
        erro(f"esperado {regra['const']!r}")
    if "enum" in regra and valor not in regra["enum"]:
        erro(f"esperado um de {regra['enum']}")
    if tipo == "object":
        propriedades = regra["properties"]
        for chave in regra.get("required", ()):
            if chave not in valor:
                raise ValueError(f"{caminho}.{chave}: obrigatório")
        for chave, dado in valor.items():
            if chave in propriedades:
                validar_campo(dado, propriedades[chave], f"{caminho}.{chave}")
            elif regra.get("additionalProperties") is False:
                erro(f"campo desconhecido: {chave}")
    if tipo == "array":
        if not regra.get("minItems", 0) <= len(valor) <= regra.get("maxItems", math.inf):
            erro("quantidade de itens inválida")
        for i, item in enumerate(valor):
            validar_campo(item, regra["prefixItems"][i] if "prefixItems" in regra else regra["items"],
                          f"{caminho}[{i}]")
    if tipo == "string":
        if not re.search(regra["pattern"], valor) or len(valor) > regra.get("maxLength", math.inf):
            erro("texto vazio ou formato/tamanho inválido")
        if regra.get("format") == "date":
            try:
                if date.fromisoformat(valor).isoformat() != valor:
                    erro("use data AAAA-MM-DD")
            except ValueError:
                erro("use uma data válida AAAA-MM-DD")
        if regra.get("format") == "uri" and not urlsplit(valor).hostname:
            erro("URL sem domínio")
    if tipo == "number" and not regra.get("minimum", -math.inf) <= valor <= regra.get("maximum", math.inf):
        erro("número fora da faixa")


def validar(episodio):
    validar_campo(episodio, SCHEMA, "episodio")
    cenas = episodio["cenas"]
    if cenas[-1]["tipo"] != "fecho_app" or any(c["tipo"] == "fecho_app" for c in cenas[:-1]):
        raise ValueError("cenas: fecho_app deve aparecer apenas no fim")
    ids = [c["id"] for c in cenas]
    if any(not re.fullmatch(r"[a-z][a-z0-9_-]*", id_cena) for id_cena in ids):
        raise ValueError("cenas: IDs devem ser identificadores ASCII em minúsculas")
    if len(set(ids)) != len(ids):
        raise ValueError("cenas: IDs duplicados")
    ordem = []
    for cena, texto, _ in episodio["roteiro"]:
        parse_validado(texto)
        if not ordem or ordem[-1] != cena:
            ordem.append(cena)
    if ordem != ids:
        raise ValueError("roteiro: as cenas devem aparecer uma vez em blocos, na ordem declarada")
    validar_gancho(episodio["roteiro"])
    validar_clipes(episodio)
    validar_barras(cenas)
    return episodio


GANCHO_MAX = 4  # palavras faladas antes do 1º número em destaque: ~1 s de voz


def validar_gancho(roteiro):
    """O vídeo abre pelo número: o 1º destaque *{…}* cai nas primeiras palavras da fala."""
    unidades = parse_validado(roteiro[0][1])
    pos = next((i for i, u in enumerate(unidades) if u["hl"]), None)
    if pos is None or pos > GANCHO_MAX or not re.search(r"\d", unidades[pos]["exibe"]):
        raise ValueError(f"roteiro: o gancho abre pelo número; o 1º *{{…}}* deve vir até a palavra {GANCHO_MAX + 1} da 1ª frase")


def cultura_do_episodio(episodio):
    texto = f"{episodio.get('tema', '')} {episodio.get('titulo', '')}".lower()
    return {c for c in ("soja", "milho", "algodão", "boi") if c in texto}


def validar_clipes(episodio):
    manifesto = json.loads((ROOT / "assets/manifest.json").read_text())
    cultura = json.loads((ROOT / "config/clipes.json").read_text())["cultura"]
    assunto = cultura_do_episodio(episodio)
    if any("clipes_extra" in c and "clipe" not in c for c in episodio["cenas"]):
        raise ValueError("cenas: clipes_extra exige clipe")
    usados = [n for c in episodio["cenas"] if "clipe" in c for n in (c["clipe"], *c.get("clipes_extra", []))]
    for clipe in usados:
        if not manifesto.get(clipe, {}).get("destino", "").startswith("cenas/"):
            raise ValueError(f"cenas: clipe não canônico: {clipe}")
        if clipe in cultura and cultura[clipe] not in assunto:
            raise ValueError(f"cenas: clipe {clipe} mostra {cultura[clipe]}, fora do assunto do episódio")
    if len(set(usados)) != len(usados):
        raise ValueError("cenas: clipe repetido no mesmo episódio")


def valor_exibido(texto):
    """Número de um texto exibido em pt-BR ("−2,48%", "R$ 145,50"); None se não houver."""
    m = re.search(r"([+\-−]?)\s*(?:R\$|US\$)?\s*(\d[\d.]*(?:,\d+)?)", texto)
    if not m:
        return None
    v = float(m.group(2).replace(".", "").replace(",", "."))
    return -v if m.group(1) in ("-", "−") else v


def validar_barras(cenas):
    """Barra é medida: em % de um todo, o tamanho é o próprio número; em barras, todos os itens têm número."""
    for cena in cenas:
        itens = cena.get("itens", []) if cena["tipo"] == "cards" else [cena] if cena["tipo"] == "gancho_numero" else []
        for item in itens:
            if item.get("percentual") is None:
                continue
            numero = item.get("numero", "").strip()
            v = valor_exibido(numero)
            # Barra solta desenha o próprio percentual, da esquerda: só % positivo de um todo, igual ao número.
            if not numero.endswith("%") or v is None or v < 0 or abs(v - item["percentual"]) > 0.5:
                raise ValueError(f"cenas: {cena['id']}: barra só para % de um todo, com o tamanho igual ao número ({item.get('numero')!r} ≠ {item['percentual']})")
        if cena["tipo"] == "barras" and any(valor_exibido(i["numero"]) is None for i in cena["itens"]):
            raise ValueError(f"cenas: {cena['id']}: cada barra precisa de número para o tamanho sair dele")


FORMA_DESDE = "2026-12-02"  # episódios (e exemplos) de antes disso são anteriores às regras de forma
ACAO_ATE = 3  # DESIGN.md regra 4: a cena de ação vem até a 3ª cena (~12 s)
ITENS_MAX = 2  # regra 5: no máximo 2 cards (ou barras) por cena
MERCADO = re.compile(r"soja|milho|d[oó]lar|ptax|c[aâ]mbio|pra[cç]a|imea|algod|boi", re.I)
FONTE_MERCADO = re.compile(r"IMEA|PTAX|Banco Central")
FONTE_PRECO = re.compile(r"IMEA|PTAX|Banco Central|CEPEA|Cepea|\bB3\b")
MOEDA = re.compile(r"(?:R|US)\$")


def validar_forma(episodio):
    """Regras 1, 4 e 5 do DESIGN.md para o episódio do dia (os exemplos antigos são anteriores a elas).

    Em 01/12/2026 o vídeo da tempestade trouxe uma cena de soja e dólar no meio e o "o que fazer"
    só aos 32 s: a pauta pedia, mas nada reprovava.
    """
    cenas = episodio["cenas"]
    if e_giro(episodio):
        validar_giro(episodio)
        validar_numeros_chave(episodio)
        validar_semana(episodio)
        validar_capa(cenas[0])
        return
    assunto = f"{episodio.get('pauta_id', '')} {episodio.get('tema', '')} {episodio.get('titulo', '')}"
    acoes = [i for i, c in enumerate(cenas) if c["tipo"] == "checklist_acao"]
    # Preço: assunto de mercado, cena com fonte de cotação e valor em moeda na tela ("Chuva no plantio da soja",
    # só com INMET, é clima; "Plantio da soja chega a 45%", com IMEA e sem R$, é safra).
    if (episodio["data"] >= RITMO_DESDE and MERCADO.search(assunto)
            and any(FONTE_PRECO.search(c.get("fonte", "")) for c in cenas)
            and any(MOEDA.search(t) for t in textos(cenas))):
        validar_ritmo(episodio)
    elif len(acoes) != 1 or acoes[0] >= ACAO_ATE:
        raise ValueError(f"cenas: uma checklist_acao, na 2ª ou 3ª cena (DESIGN regra 4); posições: {[i + 1 for i in acoes]}")
    for c in cenas:
        if c["tipo"] in ("cards", "barras") and len(c.get("itens", [])) > ITENS_MAX:
            raise ValueError(f"cenas: {c['id']}: no máximo {ITENS_MAX} itens (DESIGN regra 5)")
    if not MERCADO.search(assunto):
        for c in cenas:
            if FONTE_MERCADO.search(f"{c.get('fonte', '')} {c.get('titulo', '')}"):
                raise ValueError(f"cenas: {c['id']}: mercado (IMEA/PTAX) num episódio de outro assunto;"
                                 " a âncora fica só no dossiê e na legenda (DESIGN regra 1)")
    validar_numeros_chave(episodio)
    validar_semana(episodio)
    if episodio["data"] >= CAPA_DESDE:
        validar_capa(cenas[0])


GIRO_NOTICIAS = (3, 4)
GIRO_IDADE = 2  # dias: hoje, ontem e anteontem


def e_giro(episodio):
    """Formato giro do dia (DESIGN.md, "Giro do dia"): 3 ou 4 notícias de temas diferentes e os preços."""
    return episodio.get("formato") == "giro"


def falas_por_cena(episodio):
    trechos = {}
    for cena, texto, _ in episodio["roteiro"]:  # uma cena pode ter mais de um trecho, em bloco
        trechos[cena] = f"{trechos.get(cena, '')} {texto}".strip()
    return trechos


def validar_giro(episodio):
    """Regras do giro no lugar da regra 1 (um assunto) e da 4 (ação ou R$ até a 3ª cena): dono, 15/12/2026,
    "passar informações com as notícias mais relevantes do dia e não falar a mesma coisa todos os dias"."""
    cenas, noticias, trechos = episodio["cenas"], episodio.get("noticias") or [], falas_por_cena(episodio)
    if not episodio["pauta_id"].startswith("giro-"):
        raise ValueError("giro: o pauta_id começa por giro-<tema da 1ª notícia>")
    if not GIRO_NOTICIAS[0] <= len(noticias) <= GIRO_NOTICIAS[1]:
        raise ValueError(f"giro: {len(noticias)} notícia(s); são de {GIRO_NOTICIAS[0]} a {GIRO_NOTICIAS[1]}")
    for campo in ("url", "tema"):
        if len({n[campo] for n in noticias}) != len(noticias):
            raise ValueError(f"giro: duas notícias com o mesmo {campo}")
    ids = {c["id"] for c in cenas}
    for n in noticias:
        if not n.get("cenas") or set(n["cenas"]) - ids:
            raise ValueError(f"giro: notícia {n['titulo']!r} sem cena própria")
    livres = ids - {c for n in noticias for c in n["cenas"]}
    for c in cenas:
        if c["id"] in livres and c["tipo"] != "fecho_app" and not FONTE_MERCADO.search(c.get("fonte", "")):
            raise ValueError(f"giro: {c['id']}: cena que não é de notícia, de preço (IMEA/PTAX) nem o fecho")
        if c["tipo"] == "checklist_acao":
            raise ValueError(f"giro: {c['id']}: sem checklist_acao; o giro conta o que aconteceu")
        if len(c.get("itens", [])) > ITENS_MAX:
            raise ValueError(f"giro: {c['id']}: no máximo {ITENS_MAX} itens (DESIGN regra 5)")
        for numero in (parte.get("numero", "") for parte in (c, *c.get("itens", []))):
            if len(numero) > GIRO_NUMERO:
                raise ValueError(f"giro: {c['id']}: numero {numero!r} tem mais de {GIRO_NUMERO} caracteres e não cabe na tela")
    abertura = fala(trechos[cenas[0]["id"]]).split()
    if len(abertura) > FALA_ABERTURA:
        raise ValueError(f"giro: abertura com {len(abertura)} palavras faladas; até {FALA_ABERTURA} (DESIGN regra 10)")
    for cid, texto in trechos.items():
        if len(numeros_falados(texto)) > NUMEROS_POR_FALA:
            raise ValueError(f"giro: {cid}: mais de {NUMEROS_POR_FALA} números falados (DESIGN regra 10)")


GIRO_NUMERO = 9
POR_EXTENSO = set("""dois duas três quatro cinco seis sete oito nove dez onze doze treze quatorze catorze quinze dezesseis
dezessete dezoito dezenove vinte trinta quarenta cinquenta sessenta setenta oitenta noventa cem cento duzentos duzentas
trezentos trezentas quatrocentos quinhentos metade dobro triplo terço terços""".split())
ESCALAS = {"mil": 10**3, "mi": 10**6, "milhão": 10**6, "milhões": 10**6, "bi": 10**9, "bilhão": 10**9, "bilhões": 10**9,
           "tri": 10**12, "trilhão": 10**12, "trilhões": 10**12}
ESCALA = "|".join(sorted(ESCALAS, key=len, reverse=True))
NUMERO_ESCALADO = re.compile(rf"(\d+(?:\.\d{{3}})*(?:,\d+)?)(?:\s+({ESCALA})\b)?", re.I)
# "três milhões", "um bilhão", "cem mil": sem algarismo, a quantidade e a escala têm de vir juntas do portal.
# "Um" e "uma" só contam aqui: sozinhos são artigo ("um volume menor") e reprovariam texto certo.
ESCALA_FALADA = re.compile(rf"(?<!\d )\b(?:([^\W\d]+)\s+)?\b({ESCALA})\b", re.I)


def valores_com_escala(texto):
    """{valor: como está escrito}; "27,6 bilhões" e "27,6 milhões" são valores diferentes, "70 mil" e "70.000" o mesmo."""
    return {round(float(n.replace(".", "").replace(",", ".")) * ESCALAS.get(e.casefold(), 1), 4): f"{n} {e}".strip()
            for n, e in NUMERO_ESCALADO.findall(texto)}


def escalas_faladas(texto):
    """Pares (quantidade, escala) sem algarismo; em "cerca de mil" a palavra de antes não é quantidade e fica vazia."""
    return {(q.casefold() if q.casefold() in POR_EXTENSO | {"um", "uma"} else "", ESCALAS[e.casefold()])
            for q, e in ESCALA_FALADA.findall(texto)}


def frases_da_tela(cena):
    """Textos da cena como aparecem; o número grande, da cena ou do card, vai junto do rótulo, que traz a escala
    ("R$ 27,6" + "BILHÕES")."""
    frases = []
    for parte in (cena, *cena.get("itens", [])):
        frases += textos({k: v for k, v in parte.items()
                          if k not in ("id", "tipo", "clipe", "clipes_extra", "chamada", "fonte", "cor", "itens", "numero", "rotulo")})
        if numero := f"{parte.get('numero', '')} {parte.get('rotulo', '')}".strip():
            frases.append(numero)
    return frases


# Nome próprio que a fala pode trazer sem estar na notícia: o lugar e o dia.
NOME_LIVRE = {"mato", "grosso", "mt", "brasil", "estado", "estados", "país", "segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"}


def conferir_giro(episodio, dossie, pasta):
    """Cada notícia do giro contra o texto do portal: existe na coleta, é recente, o portal é dito, há trecho
    literal no dossiê, e nenhum número ou nome próprio da fala e da tela está fora do título e do resumo."""
    try:
        itens = {i["url"]: i for i in json.loads((pasta / "fontes/portais-agro.json").read_text())["itens"]}
    except (OSError, ValueError, KeyError, TypeError):
        return ["giro: sem fontes/portais-agro.json para conferir as notícias"]
    hoje, trechos = date.fromisoformat(episodio["data"]), falas_por_cena(episodio)
    cenas = {c["id"]: c for c in episodio["cenas"]}
    erros = []
    for n in episodio["noticias"]:
        item = itens.get(n["url"])
        if not item or item["titulo"] != n["titulo"] or item["portal"] != n["portal"]:
            erros.append(f"giro: {n['titulo']!r} não está em portais-agro.json com esse link, título e portal")
            continue
        publicado = date.fromisoformat(item["publicado_em"][:10])
        if not 0 <= (hoje - publicado).days <= GIRO_IDADE:
            erros.append(f"giro: {n['titulo']!r} é de {publicado}; só entra notícia de até {GIRO_IDADE} dias")
        texto = f"{item['titulo']} {item.get('resumo', '')}"
        if not any(len(_norm(a.get("trecho_literal", "")).split()) >= TRECHO_MIN_PALAVRAS
                   and _norm(a["trecho_literal"]) in _norm(texto) for a in dossie.get("afirmacoes", [])):
            erros.append(f"giro: {n['titulo']!r} sem afirmação com trecho literal de {TRECHO_MIN_PALAVRAS} palavras ou mais no dossiê")
        dito = " ".join(trechos[c] for c in n["cenas"])
        if not _portal_falado(n["portal"], _norm(fala(dito))):
            erros.append(f"giro: a fala de {n['titulo']!r} não diz o portal {n['portal']}")
        exibido = [" ".join(u["exibe"] for u in parse_validado(trechos[c])) for c in n["cenas"]]
        tela = [t for c in n["cenas"] for t in frases_da_tela(cenas[c])]
        da_fonte = {*valores_com_escala(texto), publicado.day, publicado.month, publicado.year}
        # "Soma milhões de toneladas", sem dizer quantos, vale se o portal usa a mesma escala em algum número.
        escalas_fonte = escalas_faladas(texto)
        escalas_fonte |= {("", v) for _, v in escalas_fonte} | {("", ESCALAS[e.casefold()]) for _, e in NUMERO_ESCALADO.findall(texto) if e}
        palavras_fonte = set(re.findall(r"\w+", texto.casefold()))
        for frase in exibido + tela:
            for valor, escrito in valores_com_escala(frase).items():
                if valor not in da_fonte:
                    erros.append(f"giro: número {escrito} não está na notícia {n['titulo']!r} (confira também a escala:"
                                 f" mil, milhões, bilhões): {frase[:80]!r}")
            for quantidade, escala in escalas_faladas(frase) - escalas_fonte:
                nome = next(e for e, v in ESCALAS.items() if v == escala and len(e) > 2)
                erros.append(f"giro: '{quantidade or '…'} {nome}' não está na notícia {n['titulo']!r}; copie o número"
                             f" como o portal escreve: {frase[:80]!r}")
            for palavra in re.findall(r"\w+", frase.casefold()):
                if palavra in POR_EXTENSO and palavra not in palavras_fonte:
                    erros.append(f"giro: {palavra!r} não está na notícia {n['titulo']!r}; copie o número como o portal escreve: {frase[:80]!r}")
        portal = set(re.findall(r"\w+", n["portal"].casefold()))
        for frase in exibido:  # nome próprio no meio da frase (a 1ª palavra tem maiúscula de qualquer jeito)
            for nome in re.findall(r"(?<![.!?:]\s)(?<!^)\b([A-ZÀ-Ú][\w-]{2,})", frase):
                if nome.casefold() not in palavras_fonte | portal | NOME_LIVRE:
                    erros.append(f"giro: {nome!r} não está na notícia {n['titulo']!r}: {frase[:80]!r}")
    return erros


RITMO_DESDE = "2026-12-03"
FALA_ABERTURA = 16  # palavras faladas na 1ª cena: ~5 s; em 02/12 eram ~25 e a capa ficou 9 s parada
NUMEROS_POR_FALA = 2  # em 02/12 a cena do gráfico falou 4 cotações do dólar seguidas
REAIS_ATE = 3  # a conta em reais aparece até a 3ª cena (~12 s), no lugar da dica genérica
NUMERO_FALADO = re.compile(r"\*\{[^|}]*\|([^}]*)\}\*")
DATA_FALADA = re.compile(r"(?<!\*)\{[^|}]*\|([^}]*)\}")


def fala(texto):
    """O que a voz diz no trecho do roteiro: o lado falado de *{exibe|fala}* e {data|fala}, sem [marcas]."""
    return re.sub(r"\[[^\]]*\]", " ", DATA_FALADA.sub(r"\1", NUMERO_FALADO.sub(r"\1", texto)))


def validar_ritmo(episodio):
    """Episódio de preço (DESIGN regras 4 e 10): abre rápido, fala pouco número por cena e põe reais até 12 s.

    O 02/12/2026 refeito (dólar × soja) abriu com 9 s na mesma tela, falou 4 cotações na cena do gráfico
    e gastou a 2ª cena com "confira o câmbio do dia, a praça e o frete", que o produtor já sabe.
    """
    trechos = falas_por_cena(episodio)
    cenas = episodio["cenas"]
    abertura = fala(trechos.get(cenas[0]["id"], "")).split()
    if len(abertura) > FALA_ABERTURA:
        raise ValueError(f"roteiro: {cenas[0]['id']}: abertura com {len(abertura)} palavras faladas;"
                         f" até {FALA_ABERTURA} (~5 s), o resto vai para a cena seguinte (DESIGN regra 10)")
    for cid, texto in trechos.items():
        n = len(numeros_falados(texto))
        if n > NUMEROS_POR_FALA:
            raise ValueError(f"roteiro: {cid}: {n} números falados; até {NUMEROS_POR_FALA} por cena (DESIGN regra 10)")
    if any(c["tipo"] == "checklist_acao" for c in cenas):
        raise ValueError("cenas: episódio de preço sem checklist_acao: dica genérica ('confira o câmbio do dia')"
                         " não é cena; mostre a conta em reais (DESIGN regra 4)")
    if not any("R$" in str(n) for c in cenas[:REAIS_ATE] for n in numeros_da_cena(c)):
        raise ValueError(f"cenas: episódio de preço sem valor em R$ nas {REAIS_ATE} primeiras cenas;"
                         " mostre quanto muda na saca, na arroba ou no lote (DESIGN regra 4)")
    # O G1 prova cada numeros_chave contra o dossiê: todo valor em R$ dessas cenas (número, título, apoio, rótulo)
    # só vale provado (linha ou derivado).
    reais = {(float(n.replace(".", "").replace(",", ".")), len(n.partition(",")[2]))
             for t in textos(cenas[:REAIS_ATE]) for n in REAIS_EXIBIDOS.findall(t)}
    for valor in sorted(reais):
        if not any(aparece(i["numero"], {valor}) for i in episodio["numeros_chave"]):
            raise ValueError(f"numeros_chave: o valor em R$ {valor[0]:g} das 3 primeiras cenas entra em numeros_chave,"
                             " para o G1 conferir contra o dossiê (linha ou derivado, ex.: lote X * 1000)")


# Voz oficial: o exemplo de 24/11 tem 137 palavras faladas, 1,25 s de pausa e 48 s. O montar.py só acelera
# (atempo 1,0–1,25), então a voz bruta é desse ritmo ou mais lenta: o roteiro aprovado aqui (até 81 s estimado)
# nunca fica curto, e o mais lento cabe no ALVO de 87 s do montar.py até 108 s de fala bruta.
SEGUNDOS_POR_PALAVRA = 0.334
CAUDA_S = 1.0  # audio/montar.py CAUDA
FOLGA_S = 0.1  # ±10% de ritmo da voz entre episódios: o estimado mira o meio da faixa final, não a borda


def palavras_faladas(episodio):
    return sum(len(fala(texto).split()) for _, texto, _ in episodio["roteiro"])


def estimar_duracao(episodio):
    """Segundos do vídeo previstos antes da voz: palavras faladas, pausas e a cauda da trilha."""
    pausas = sum(float(p) for *_, p in episodio["roteiro"])
    return palavras_faladas(episodio) * SEGUNDOS_POR_PALAVRA + pausas + CAUDA_S


def validar_duracao(episodio, faixa):
    """Reprova antes de gastar voz o roteiro que não cabe na faixa (g_forma) com a folga do ritmo da voz.

    Até 03/12/2026 os episódios saíam com 39–50 s; o dono pediu 1 a 1:30 min.
    """
    minimo, maximo = faixa
    de, ate = minimo * (1 + FOLGA_S), maximo * (1 - FOLGA_S)
    estimado = estimar_duracao(episodio)
    if not de <= estimado <= ate:
        pausas = sum(float(p) for *_, p in episodio["roteiro"])
        alvo = [round((s - pausas - CAUDA_S) / SEGUNDOS_POR_PALAVRA) for s in (de, ate)]
        raise ValueError(f"roteiro: {palavras_faladas(episodio)} palavras faladas dão ~{estimado:.0f} s; o vídeo tem"
                         f" de ter {minimo}–{maximo} s, então o roteiro fala {alvo[0]}–{alvo[1]} palavras"
                         " (mais contexto e consequência para o produtor, nunca número sem fonte)")


QUENTE_DIAS = 1  # dono, 03/12/2026: "notícias quentinhas" todo dia; quente = publicada no Dia ou na véspera
FONTES_NOTICIA = {"fontes/portais-agro.json": ("itens", "portal"), "fontes/pulso-noticias.json": ("artigos", "fonte")}


def _norm(texto):
    return " ".join(str(texto).split()).casefold()


def _compacto(texto):
    """Só letras e dígitos, sem acento: "Agência Brasil" e "agenciabrasil.ebc.com.br" viram "agenciabrasil"."""
    sem_acento = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento.casefold())


ROTULO_GENERICO = {"www", "m", "com", "br", "gov", "org", "net", "ebc", "globo", "uol", "rss", "feed", "agro",
                   "noticias", "noticia", "portal", "site", "news", "economia", "agricultura", "pecuaria", "mercado",
                   "agronegocio", "rural", "campo", "blog", "blogs", "revista"}


def _marca(quem):
    """Marca do portal como a fala a diz, compacta: "Canal Rural" → "canalrural", "Safras & Mercado" → "safrasmercado";
    host do pulso-noticias "agenciabrasil.ebc.com.br" → "agenciabrasil". None se não há marca útil."""
    if "." in quem and " " not in quem:
        rotulos = [r for r in quem.split(".") if _compacto(r) not in ROTULO_GENERICO]
        marca = _compacto(max(rotulos, key=len)) if rotulos else ""
    else:  # portal do portais-agro já é a marca, sem a seção (FEEDS_PORTAIS "Marca · Seção" no coletor)
        marca = _compacto(quem.partition("·")[0])
    return marca if len(marca) >= 5 else None  # "g1", "agro" soltos casariam por acaso


def _portal_falado(quem, falado):
    """O portal aparece na fala pela marca, como palavras inteiras ("Safras e Mercado" vale por "Safras & Mercado");
    sem marca útil, basta o trecho literal."""
    marca = _marca(quem)
    if marca is None:
        return True
    nome = quem.partition("·")[0].replace("&", " e ")
    marcas = {marca, _compacto(nome), _compacto(re.sub(r"\bMT\b", "Mato Grosso", nome))}  # a voz lê MT por extenso
    palavras = [_compacto(p) for p in falado.split()]
    palavras = [p for p in palavras if p]
    # A marca vem logo depois de quem atribui ("segundo o Canal Rural", "no Notícias Agrícolas"): "plantar mais
    # soja" não cita o Mais Soja.
    return any("".join(palavras[i:j]) in marcas and ATRIBUICAO & set(palavras[max(0, i - 3):i])
               for i in range(len(palavras)) for j in range(i + 1, min(i + 5, len(palavras)) + 1))


ATRIBUICAO = {"segundo", "conforme", "acordo", "diz", "disse", "dizem", "informa", "informou", "publicou", "publica",
              "mostra", "mostrou", "aponta", "apontou", "traz", "trouxe", "relata", "noticiou", "site", "portal",
              "no", "na", "do", "da", "pelo", "pela"}
TRECHO_MIN_PALAVRAS = 4  # "dólar" sozinho casaria com qualquer notícia quente


def conferir_quentinha(episodio, dossie, pasta):
    """Com notícia do Dia ou da véspera nas fontes, o episódio cita ao menos uma: afirmação no dossiê com
    trecho literal dela e o portal dito na fala. Sem notícia quente nas fontes, não exige nada."""
    hoje = date.fromisoformat(episodio["data"])
    quentes = {}
    for rel, (chave, campo) in FONTES_NOTICIA.items():
        arq = pasta / rel
        if not arq.is_file():
            continue
        try:
            itens = json.loads(arq.read_text()).get(chave, [])
        except (ValueError, AttributeError):
            continue
        for item in itens if isinstance(itens, list) else []:
            try:
                idade = (hoje - date.fromisoformat(str(item.get("publicado_em", ""))[:10])).days
            except ValueError:
                continue
            if 0 <= idade <= QUENTE_DIAS and item.get(campo):
                texto = _norm(f"{item.get('titulo', '')} {item.get('resumo', '')}")
                quentes.setdefault(rel, []).append((texto, _norm(item[campo])))
    if not quentes:
        return []
    falado = _norm(" ".join(fala(t) for _, t, _ in episodio["roteiro"]))
    for af in dossie.get("afirmacoes", []):
        trecho = _norm(af.get("trecho_literal", ""))
        for texto, quem in quentes.get(af.get("snapshot"), []):
            if len(trecho.split()) >= TRECHO_MIN_PALAVRAS and trecho in texto and _portal_falado(quem, falado):
                return []
    total = sum(len(v) for v in quentes.values())
    return [f"notícia quentinha: há {total} notícia(s) do Dia ou da véspera em portais-agro/pulso-noticias e o"
            " episódio não cita nenhuma; leve ao menos uma como afirmação (trecho_literal de"
            f" {TRECHO_MIN_PALAVRAS} palavras ou mais, do título ou resumo)"
            " e diga o portal na fala (\"segundo o Canal Rural, ...\")"]


def faixa_duracao(episodio):
    gates = str(ROOT / "gates")
    if gates not in sys.path:
        sys.path.insert(0, gates)
    from g_forma import DURACAO_DESDE, faixa_duracao as faixa
    return faixa(episodio) if episodio["data"] >= DURACAO_DESDE else None


REAIS_EXIBIDOS = re.compile(r"R\$\s*(\d+(?:\.\d{3})*(?:,\d+)?)")
DATA_EXIBIDA = re.compile(r"(?<![\d.,])(?:\d{4}/\d{2,4}|\d{1,2}/\d{1,2}(?:/\d{2,4})?)(?!\d|,\d)"  # 23/11, safra 2025/26
                          r"|(?<!\$)(?<!\$\s)\b20\d{2}\b(?![.,/]\d)"  # ano solto (não R$ 2050)
                          r"|\bdias?\s+\d{1,2}(?:\s*(?:,|e|a)\s+\d{1,2}(?![\d,]\d))*\b", re.I)  # dia 23, dias 23 e 24
NUMERO = r"\d+(?:\.\d{3})*(?:,\d+)?"
# Fora de destaque, só conta o que tem cara de cotação: moeda, % ou casa decimal. Data ("23 de novembro",
# "dia 1º", "maio/27", "de 23 a 27/11"), ano e tamanho de lote ("em 1.000 sacas") ficam de fora sem lista.
COTACAO = re.compile(rf"(?:R|US)\$\s*{NUMERO}|\d+(?:\.\d{{3}})*,\d+%?|{NUMERO}\s*%")


def numeros_falados(texto):
    """Números do trecho que pesam no ouvido: todo número em destaque (*5,45*, *{R$ 9,70|…}*) e, fora dele,
    os com moeda, % ou casa decimal (5,60; 145,50–135,80 conta 2). Data, ano e lote não contam."""
    unidades = parse_validado(texto)
    destaque = DATA_EXIBIDA.sub(" ", " ".join(u["exibe"] for u in unidades if u["hl"]))
    solto = DATA_EXIBIDA.sub(" ", " ".join(u["exibe"] for u in unidades if not u["hl"]))
    return re.findall(NUMERO, destaque) + COTACAO.findall(solto)


def numeros_da_cena(cena):
    return [cena.get("numero", "")] + [i.get("numero", "") for i in cena.get("itens", [])]


CAPA_DESDE = "2026-12-03"
CAPA_PALAVRAS = 8  # "O dólar subiu mais que a soja" (146 views) e "O milho caiu 2,5%. O boi subiu 1,8%."
CAPA_PROIBIDO = re.compile(r"\b(boletim|IMEA|INMET|Conab|CONAB|Banco Central|ANP|INDEA|USDA|ECMWF)\b", re.I)


def validar_capa(cena):
    """O título da 1ª cena é a capa do Reel no perfil (MODELO-INSTAGRAM.md).

    De 09/10 a 24/11, as capas curtas com movimento ou contraste tiveram 337 a 816 visualizações;
    as de órgão, aviso ou boletim, 38 a 78.
    """
    titulo = cena.get("titulo", "")
    # Palavra = trecho entre espaços com letra ou dígito ("2,5%." e "pré-plantio" contam 1; "R$" e "·" não contam).
    palavras = [t for t in titulo.split() if re.search(r"\w", t) and t not in ("R$", "US$")]
    if len(palavras) > CAPA_PALAVRAS:
        raise ValueError(f"cenas: {cena['id']}: título da capa com mais de {CAPA_PALAVRAS} palavras: {titulo!r}")
    if CAPA_PROIBIDO.search(titulo):
        raise ValueError(f"cenas: {cena['id']}: capa sem nome de órgão nem 'boletim'; diga o que mexeu: {titulo!r}")


def numeros_do_texto(texto):
    """Números pt-BR de um texto ("R$ 5,86", "−0,89%", "10 regiões"), sem sinal, com as casas exibidas."""
    return {(float(n.replace(".", "").replace(",", ".")), len(n.partition(",")[2]))
            for n in re.findall(r"\d+(?:\.\d{3})*(?:,\d+)?", texto)}


def aparece(numero, visto):
    """O número (4,16) aparece se algum número exibido é ele arredondado às casas exibidas (4,2%)."""
    n = abs(float(str(numero).replace(",", ".")))  # o schema aceita "5,86" em numeros_chave
    # Número com casas não casa com inteiro exibido (5,5686 não é o "6" de "06/12").
    return any(abs(round(n, casas) - valor) < 1e-9 for valor, casas in visto if casas or n == int(n))


def validar_numeros_chave(episodio):
    """numeros_chave são os números do assunto: os que o vídeo mostra ou fala.

    No ensaio de 02/12/2026 o autor pôs a âncora (PTAX e soja IMEA, só da legenda) em numeros_chave;
    a soja IMEA de 30/11 já estava no episódio de 01/12 e o g_repeticao matou o episódio sem dado novo.
    """
    visto = set()
    for _, texto, _ in episodio["roteiro"]:
        visto |= numeros_do_texto(" ".join(u["exibe"] for u in parse_validado(texto)))
    for valor in valores(episodio["cenas"]):
        if isinstance(valor, str):
            visto |= numeros_do_texto(valor)
        else:  # ponto de série (pontos[].valor) e outros números das cenas, com as casas que trazem
            visto.add((abs(valor), len(repr(float(valor)).partition(".")[2].rstrip("0"))))
    for item in episodio["numeros_chave"]:
        if not aparece(item["numero"], visto):
            raise ValueError(f"numeros_chave: {item['numero']} não aparece no roteiro nem nas cenas; numeros_chave"
                             " leva só número do assunto, e a âncora (PTAX/IMEA da legenda) fica fora dele")


DIAS_SEMANA = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
DIA_COM_DATA = re.compile(r"\b(segunda|ter[cç]a|quarta|quinta|sexta|s[aá]bado|domingo)(?:-feira)?\s*[,(]?\s*"
                          r"(?:dia\s+(\d{1,2})\b|(\d{1,2})/(\d{1,2})\b)", re.I)


def valores(valor):
    """Folhas de texto e número (sem bool) de um JSON."""
    if isinstance(valor, (str, int, float)) and not isinstance(valor, bool):
        yield valor
    elif isinstance(valor, dict):
        for v in valor.values():
            yield from valores(v)
    elif isinstance(valor, list):
        for v in valor:
            yield from valores(v)


def textos(valor):
    return (v for v in valores(valor) if isinstance(v, str))


def validar_semana(episodio):
    """Dia da semana colado a uma data ("sábado, 06/12", "na quinta, dia 3") tem de bater com o calendário.

    No ensaio de 02/12/2026 o autor escreveu "Sábado, 06/12" e "Domingo, 07/12" (eram domingo e segunda).
    """
    hoje = date.fromisoformat(episodio["data"])
    roteiro = [" ".join(u["exibe"] for u in parse_validado(t)) for _, t, _ in episodio["roteiro"]]
    for texto in [*textos({k: v for k, v in episodio.items() if k != "roteiro"}), *roteiro]:
        for m in DIA_COM_DATA.finditer(texto):
            nome = m.group(1).lower().replace("terca", "terça").replace("sabado", "sábado")
            if m.group(2):
                datas = [hoje.fromordinal(hoje.toordinal() + d) for d in range(-3, 15)]
                datas = [d for d in datas if d.day == int(m.group(2))]
            else:
                dia, mes = int(m.group(3)), int(m.group(4))
                ano = hoje.year + (1 if mes < hoje.month - 6 else -1 if mes > hoje.month + 6 else 0)
                try:
                    datas = [date(ano, mes, dia)]
                except ValueError:
                    continue  # "sexta, 3/40" não é data
            if not datas or DIAS_SEMANA[datas[0].weekday()] != nome:
                certo = DIAS_SEMANA[datas[0].weekday()] if datas else "?"
                raise ValueError(f"dia da semana errado: {m.group(0)!r} cai em {certo}; use o dias_semana das fontes")


def conferir_derivados(dossie):
    """Refaz os derivados do dossiê com a mesma conta do G1 (gates/g1_dossie.py) e devolve as divergências.

    Em 30/11/2026 o G1 reprovou o episódio porque o dossiê trazia 8,04 e a conta dava 8,05 (o autor
    truncou em vez de arredondar). Conferir aqui, antes de sair, deixa o autor corrigir o número.
    """
    ids = {l["id"]: l["numero"] for l in dossie.get("linhas", []) if "id" in l and "numero" in l}
    erros = []
    for dv in dossie.get("derivados", []):
        try:
            f = dv["formula"].replace(" ", "")
            lote = re.fullmatch(r"[^*]+\*(100|1000|10000)", f)
            if lote and len(dv["de"]) == 1:  # valor num lote do produtor (R$/sc × 1.000 sacas), igual ao G1
                calc = round(ids[dv["de"][0]] * int(lote.group(1)), 2)
            elif lote or "*" in f:
                erros.append(f"derivado {dv.get('id', '?')}: fórmula não suportada: {dv['formula']}")
                continue
            else:
                a, b = (ids[i] for i in dv["de"])
                if re.fullmatch(r"[^/]+/[^/]+-1", f):
                    calc = round((a / b - 1) * 100, 2)
                elif re.fullmatch(r"[^/\-]+-[^/\-]+", f):
                    calc = round(a - b, 2)
                    ids[dv["id"]] = calc
                elif re.fullmatch(r"[^/\-]+/[^/\-]+", f):
                    calc = round(a / b, 2)
                    ids[dv["id"]] = calc
                else:
                    erros.append(f"derivado {dv.get('id', '?')}: fórmula não suportada: {dv['formula']}")
                    continue
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
            erros.append(f"derivado {dv.get('id', '?')}: {e!r}")
            continue
        if calc != dv.get("valor"):
            erros.append(f"derivado {dv['id']}: valor {dv.get('valor')}, a conta arredondada em 2 casas dá {calc};"
                         f" use {calc} no dossiê e o mesmo número no roteiro, nas cenas e em numeros_chave")
    return erros


def conferir_travas(dossie, pasta):
    """fontes_sha256 é do agendador (g1_dossie.py --travar); o autor não escreve.

    No ensaio de 02/12/2026 o autor deixou "fontes_sha256": {} no dossiê: o workflow pula o --travar
    quando a chave existe e o G1 do render reprovou todas as linhas.
    """
    if "fontes_sha256" not in dossie:
        return []
    travas = dossie["fontes_sha256"]
    if not isinstance(travas, dict) or not travas:
        return ["dossie.json: tire fontes_sha256 (vazio); quem trava as fontes é o agendador, depois de você"]
    erros = []
    for rel, sha in travas.items():
        arq = pasta / rel
        if not arq.is_file() or hashlib.sha256(arq.read_bytes()).hexdigest() != sha:
            erros.append(f"dossie.json: fontes_sha256 de {rel} não confere com a cópia; tire fontes_sha256,"
                         " quem trava é o agendador")
    return erros


if __name__ == "__main__":
    try:
        caminho = Path(sys.argv[1])
        episodio = validar(json.loads(caminho.read_text()))
        if episodio["data"] >= FORMA_DESDE:
            validar_forma(episodio)
        faixa = faixa_duracao(episodio)
        if faixa:
            validar_duracao(episodio, faixa)
        dossie = caminho.with_name("dossie.json")
        if dossie.is_file():
            dados = json.loads(dossie.read_text())
            erros = conferir_derivados(dados)
            # O autor do workflow só pode rodar este arquivo: o gate do Pro (que o render roda depois) vem junto.
            sys.path.insert(0, str(ROOT / "gates"))
            from g_conteudo_pro import falhas_de
            erros += falhas_de(episodio, dados)
            # G2 também aqui: em 04/12/2026 o autor escreveu "maior" sem dossie.comparativos e só o render viu.
            from g2_fala import falhas_de as falhas_de_fala
            erros += falhas_de_fala(episodio["roteiro"], parse_validado, dados)
            erros += conferir_travas(dados, caminho.parent)
            if faixa:  # mesma data de corte da faixa de 60–90 s
                erros += conferir_quentinha(episodio, dados, caminho.parent)
            if e_giro(episodio):
                erros += conferir_giro(episodio, dados, caminho.parent)
            if erros:
                raise ValueError("; ".join(erros))
    except (ValueError, OSError) as erro:
        sys.exit(f"Schema: {erro}")
    print("Schema aprovado")
