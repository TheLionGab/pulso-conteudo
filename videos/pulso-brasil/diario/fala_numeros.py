"""Escreve número de notícia do jeito que a voz lê, com a marcação do roteiro.

"MT vendeu 99,54% da safra 2025/26" vira
"MT vendeu *{99,54%|noventa e nove vírgula cinquenta e quatro por cento}* da safra {2025/26|vinte e cinco vinte e seis}".
Valor (moeda, %, casa decimal) sai em destaque; data, safra, ano e contagem, não. O G2 reprova dígito na fala:
o que este módulo não sabe ler levanta ValueError e a frase não entra no vídeo.
"""
import re

UNIDADES = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze",
            "treze", "quatorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove"]
DEZENAS = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
CENTENAS = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos",
            "oitocentos", "novecentos"]
MESES = ["", "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def extenso_int(n):
    n = int(n)
    if n < 20:
        return UNIDADES[n]
    if n < 100:
        d, u = divmod(n, 10)
        return DEZENAS[d] if u == 0 else DEZENAS[d] + " e " + UNIDADES[u]
    if n == 100:
        return "cem"
    if n < 1000:
        c, r = divmod(n, 100)
        return CENTENAS[c] if r == 0 else CENTENAS[c] + " e " + extenso_int(r)
    if n >= 1_000_000:
        milhoes, r = divmod(n, 1_000_000)
        cabeca = extenso_int(milhoes) + (" milhão" if milhoes == 1 else " milhões")
        return cabeca if r == 0 else cabeca + " e " + extenso_int(r)
    mil, r = divmod(n, 1000)
    cabeca = "mil" if mil == 1 else extenso_int(mil) + " mil"
    if r == 0:
        return cabeca
    return cabeca + (" e " if r < 100 or r % 100 == 0 else " ") + extenso_int(r)


def feminino(texto):
    """"dois mil e duzentos" -> "duas mil e duzentas" (antes de saca, tonelada, região...)."""
    texto = re.sub(r"\bdois\b", "duas", re.sub(r"\bum\b", "uma", texto))
    return re.sub(r"(duz|trez|quatroc|quinh|seisc|setec|oitoc|novec)entos\b", r"\1entas", texto)


def extenso_decimal(texto):
    """"1.160,5" -> "mil cento e sessenta vírgula cinco"; "5,05" -> "cinco vírgula zero cinco"."""
    inteiro, _, casas = texto.replace(".", "").partition(",")
    fala = extenso_int(inteiro)
    if not casas:
        return fala
    zeros = len(casas) - len(casas.lstrip("0"))
    resto = casas.lstrip("0")
    partes = ["zero"] * zeros + ([extenso_int(resto)] if resto else [])
    return fala + " vírgula " + " ".join(partes)


FEMININAS = r"(?:toneladas?|sacas?|arrobas?|cabeças?|unidades?|regi(?:ão|ões)|praças?|plantas?|empresas?|semanas?|" \
            r"safras?|horas?|vezes|pessoas?|famílias?|propriedades?|fazendas?|usinas?|cidades?|áreas?|agências?)"
NUM = r"\d+(?:\.\d{3})*(?:,\d+)?"
ESCALA = r"(?:mil|milhão|milhões|bilhão|bilhões|trilhão|trilhões)"
TOKEN = re.compile(
    rf"(?P<moeda>R\$|US\$)\s*(?P<mvalor>{NUM})(?:\s+(?P<mescala>{ESCALA})\b)?"
    rf"|(?P<safra>\b20\d{{2}}/(?:20)?\d{{2}}\b|\b\d{{2}}/\d{{2}}\b(?=\W*(?:safra|ciclo))|(?<=safra )\d{{2}}/\d{{2}}\b)"
    r"|(?P<data>\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b)"
    r"|(?P<ordinal>\b\d{1,2}[ºª])"
    rf"|(?P<pct>[+\-−]?{NUM})\s*%"
    rf"|(?P<graus>{NUM})\s*°\s*C\b"
    rf"|(?P<num>(?<![\w.,/]){NUM})(?:\s+(?P<escala>{ESCALA})\b)?(?![\w/])",
)
SIGLAS = {"MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "PR": "Paraná", "RS": "Rio Grande do Sul", "GO": "Goiás",
          "EUA": "Estados Unidos", "@": "arroba", "kg": "quilos", "ha": "hectares", "km": "quilômetros"}
ORDINAIS = {"1º": "primeiro", "1ª": "primeira", "2º": "segundo", "2ª": "segunda", "3º": "terceiro", "3ª": "terceira"}


def _reais(valor, moeda):
    """"3.694,65" -> "três mil seiscentos e noventa e quatro reais e sessenta e cinco centavos"."""
    inteiro, _, casas = valor.replace(".", "").partition(",")
    um, muitos = ("real", "reais") if moeda == "R$" else ("dólar", "dólares")
    if len(casas) > 2:
        return f"{extenso_decimal(valor)} {muitos}"
    reais, cent = int(inteiro), int((casas + "00")[:2]) if casas else 0
    partes = []
    if reais or not cent:
        de = " de" if reais and reais % 1_000_000 == 0 else ""
        partes.append(f"{extenso_int(reais)}{de} {um if reais == 1 else muitos}")
    if cent:
        partes.append(f"{extenso_int(cent)} {'centavo' if cent == 1 else 'centavos'}")
    return " e ".join(partes)


def _um(m, texto):
    """(exibe, fala, é valor em destaque)"""
    if m["moeda"]:
        muitos = "reais" if m["moeda"] == "R$" else "dólares"
        if m["mescala"]:
            de = "" if m["mescala"] == "mil" else "de "
            quanto = "mil" if (m["mvalor"], m["mescala"]) == ("1", "mil") else f"{extenso_decimal(m['mvalor'])} {m['mescala']}"
            return m.group(0), f"{quanto} {de}{muitos}", True
        return m.group(0), _reais(m["mvalor"], m["moeda"]), True
    if m["safra"]:
        a, b = m["safra"].split("/")
        return m.group(0), f"{extenso_int(a[-2:])} {extenso_int(b[-2:])}", False
    if m["data"]:
        dia, mes = (int(x) for x in m["data"].split("/")[:2])
        if mes > 12 and mes == dia + 1 and m["data"].count("/") == 1:  # "soja 26/27"
            return m.group(0), f"{extenso_int(dia)} {extenso_int(mes)}", False
        if not 1 <= dia <= 31 or not 1 <= mes <= 12:
            raise ValueError(f"data que a voz não lê: {m.group(0)}")
        return f"{dia:02d}/{mes:02d}", f"{'primeiro' if dia == 1 else extenso_int(dia)} de {MESES[mes]}", False
    if m["ordinal"]:
        if m["ordinal"] not in ORDINAIS:
            raise ValueError(f"ordinal que a voz não lê: {m.group(0)}")
        return m.group(0), ORDINAIS[m["ordinal"]], False
    if m["pct"]:
        sinal = {"-": "menos ", "−": "menos ", "+": "mais "}.get(m["pct"][0], "")
        return m.group(0), f"{sinal}{extenso_decimal(m['pct'].lstrip('+-−'))} por cento", True
    if m["graus"]:
        return m.group(0), f"{extenso_decimal(m['graus'])} graus", True
    fala = extenso_decimal(m["num"])
    depois = texto[m.end():]
    if m["escala"] in (None, "mil") and re.match(rf"\s+(?:\w+\s+)?{FEMININAS}\b", depois, re.I):
        fala = feminino(fala)
    if m["escala"] == "mil" and fala in ("um", "uma"):
        fala = ""
    return m.group(0), f"{fala} {m['escala'] or ''}".strip(), "," in m["num"] or bool(m["escala"])


def marcar(texto):
    """Texto com número em dígito -> roteiro com `*{exibe|fala}*`. ValueError se sobrar o que a voz não lê."""
    texto = " ".join(str(texto).split())
    if re.search(r"[*{}|\[\]]", texto):
        raise ValueError("texto já tem marcação")
    saida, fim = [], 0
    for m in TOKEN.finditer(texto):
        exibe, fala, destaque = _um(m, texto)
        saida += [texto[fim:m.start()], f"*{{{exibe}|{fala}}}*" if destaque else f"{{{exibe}|{fala}}}"]
        fim = m.end()
    saida.append(texto[fim:])
    for i in range(0, len(saida), 2):  # só fora das marcações
        pedaco = saida[i]
        for sigla, dita in SIGLAS.items():
            pedaco = re.sub(rf"(?<![\w{{|]){re.escape(sigla)}(?!\w)", f"{{{sigla}|{dita}}}", pedaco)
        if re.search(r"\d", pedaco):
            raise ValueError(f"número que a voz não lê em {pedaco.strip()[:60]!r}")
        saida[i] = pedaco
    return "".join(saida)


def numeros(texto):
    """{(valor, casas)} dos números de um texto pt-BR, para comparar com a fonte."""
    return {(float(n.replace(".", "").replace(",", ".")), len(n.partition(",")[2])) for n in re.findall(NUM, str(texto))}
