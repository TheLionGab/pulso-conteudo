# escritor do episodio diario a partir das fontes ja coletadas
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gates"))
from g2_fala import COMPARATIVOS
from g_conteudo_pro import falhas_de_texto
from g_repeticao import familia, grupo

RODA = ["cambio", "soja", "gestao", "boi", "milho", "algodao", "insumo", "frete", "clima"]
RESUMO = {"soja": "soja", "boi": "boi", "milho": "milho", "algodao": "algodao"}
CULTURA_TXT = {"algodao": "algodão"}
NEUTROS = ["cena_ceu_nuvens_cerrado", "campo03_horizonte", "cena_rodovia_caminhoes", "cena_trator_preparo",
           "estrada02_br163", "cena_caminhao_carregando", "cena04_caminhoes", "campo02_trator"]
UNIDADES = ["zero","um","dois","três","quatro","cinco","seis","sete","oito","nove","dez","onze","doze","treze","quatorze","quinze","dezesseis","dezessete","dezoito","dezenove"]
DEZENAS = ["","","vinte","trinta","quarenta","cinquenta","sessenta","setenta","oitenta","noventa"]
CENTENAS = ["","cento","duzentos","trezentos","quatrocentos","quinhentos","seiscentos","setecentos","oitocentos","novecentos"]
# Só assinante vê o vídeo até o fim (a prévia grátis para em 20 s): o fecho serve a quem já tem o Pro e não vende
# o Pro (dono, 15/12/2026). "Cotações" é o nome da aba do app.
FECHO_TELA = "A cotação da sua praça está na aba Cotações."
FECHO = f"{FECHO_TELA} Amanhã cedo tem mais."
SELO = "AMANHÃ CEDO TEM MAIS"
FECHO_LEGENDA = "A cotação da sua praça está no app Pulso do Campo."  # o Instagram é para quem ainda não tem o app
SEMANA = ["segunda-feira","terça-feira","quarta-feira","quinta-feira","sexta-feira","sábado","domingo"]
# cultura -> (artigo + nome, unidade, tamanho do lote, lote por extenso); todas as unidades são femininas
PRODUTO = {
    "soja": ("a soja", "saca", 1000, "mil sacas"),
    "milho": ("o milho", "saca", 1000, "mil sacas"),
    "boi": ("o boi", "arroba", 100, "cem arrobas"),
    "algodao": ("o algodão", "arroba", 1000, "mil arrobas"),
}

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
    mil, r = divmod(n, 1000)
    cabeca = "mil" if mil == 1 else extenso_int(mil) + " mil"
    if r == 0:
        return cabeca
    liga = " e " if r < 100 or r % 100 == 0 else " "
    return cabeca + liga + extenso_int(r)

def extenso_reais(valor):
    cent = int(round(float(valor) * 100))
    reais, cents = divmod(cent, 100)
    partes = []
    if reais or not cents:
        partes.append(extenso_int(reais) + (" real" if reais == 1 else " reais"))
    if cents:
        partes.append(extenso_int(cents) + (" centavo" if cents == 1 else " centavos"))
    return " e ".join(partes)

def reais_txt(valor):
    cent = int(round(float(valor) * 100))
    reais, cents = divmod(cent, 100)
    inteiro = format(reais, ",d").replace(",", ".")
    return "R$ %s" % inteiro if cents == 0 else "R$ %s,%02d" % (inteiro, cents)

def marcado(valor):
    return "*{%s|%s}*" % (reais_txt(valor), extenso_reais(valor))

def ler(caminho):
    return json.loads(Path(caminho).read_text(encoding="utf-8"))

def ler_historico(caminho):
    path = Path(caminho)
    if not path.is_file():
        return []
    saida = []
    for linha in path.read_text(encoding="utf-8").splitlines():
        if linha.strip():
            saida.append(json.loads(linha))
    return saida

def por_data(item):
    return item["data"]

def tem_imea(pasta):
    """A coleta só grava este arquivo com IMEA novo; sem ele, nenhum preço do IMEA vai ao ar."""
    return (Path(pasta) / "fontes/pulso-imea.json").is_file()

AMPLITUDE_MINIMA = 1.0  # abaixo de R$ 1 entre praças não há o que contar

def escolher(mercado, dia, linhas):
    data = dt.date.fromisoformat(dia)
    recentes = [item for item in linhas if dt.date.fromisoformat(item["data"]) <= data]
    recentes.sort(reverse=True, **{"key": por_data})
    bloqueados = [grupo(item) for item in recentes[:2]]
    familias = set(familia(item.get("pauta_id")) for item in recentes[:5])
    ultimo = bloqueados[0] if bloqueados else None
    inicio = (RODA.index(ultimo) + 1) % len(RODA) if ultimo in RODA else 0
    ordem = RODA[inicio:] + RODA[:inicio]
    resumo = mercado.get("resumo_pracas") or {}
    for nome in ordem:
        cultura = RESUMO.get(nome)
        if not cultura or nome in bloqueados:
            continue
        bloco = resumo.get(cultura) or {}
        if bloco.get("n_pracas", 0) < 3 or bloco.get("amplitude", 0) < AMPLITUDE_MINIMA:
            continue
        if cultura + "-pracas-mt" in familias:
            continue
        return cultura, bloco
    return None, None


def dia_cotacao(item):
    return str(item.get("dataHoraCotacao") or "")[:10]

def cotacao_ultima(pasta):
    pontos = ler(pasta / "fontes/bcb-ptax.json").get("value") or []
    if not pontos:
        raise ValueError("serie de cambio vazia")
    item = pontos[0]
    for candidato in pontos[1:]:
        if dia_cotacao(candidato) > dia_cotacao(item):
            item = candidato
    return item["cotacaoVenda"], dia_cotacao(item), pontos.index(item)

FONTES_NOTICIA = (("fontes/portais-agro.json", "itens", "portal"), ("fontes/pulso-noticias.json", "artigos", "fonte"))
RAIZ_PRODUTO = {"soja": r"\bsoja\b", "milho": r"\bmilho\b", "boi": r"\b(boi|arroba|pecu[aá]ri\w+)\b", "algodao": r"\balgod[aã]o\b"}

# o pulso-noticias traz o portal como host; só host conhecido tem nome para a voz dizer
NOME_DO_HOST = {
    "canalrural.com.br": "Canal Rural", "globorural.globo.com": "Globo Rural", "agrolink.com.br": "Agrolink",
    "noticiasagricolas.com.br": "Notícias Agrícolas", "safras.com.br": "Safras & Mercado", "maissoja.com.br": "Mais Soja",
    "agfeed.com.br": "AgFeed", "portaldoagronegocio.com.br": "Portal do Agronegócio", "comprerural.com": "Compre Rural",
    "agenciabrasil.ebc.com.br": "Agência Brasil",
}

def frases_inteiras(item):
    """Título e frases completas do resumo; nada é cortado no meio e pergunta nunca vira afirmação."""
    titulo = " ".join(str(item.get("titulo") or "").split())
    if "?" not in titulo:
        yield True, titulo.rstrip(" .!:;")
    resumo = " ".join(str(item.get("resumo") or "").split())
    for achado in re.finditer(r"[^.!?]+[.!?](?=\s|$)", resumo):
        frase = achado.group(0).strip()
        if not frase.endswith("?"):
            yield False, frase[:-1].strip()

def serve_na_fala(frase):
    """Sem número, comparativo, marcação nem texto que o gate do Pro recusa."""
    if not 4 <= len(frase.split()) <= 22 or re.search(r"\d|[*{}|\[\]]", frase) or COMPARATIVOS.search(frase):
        return False
    return not falhas_de_texto({"legenda_instagram": "Segundo o portal: %s." % frase})

def trecho_quente(pasta, dia, cultura):
    """Frase inteira de notícia de hoje ou da véspera, ligada ao produto ou, na falta, ao mercado."""
    hoje = dt.date.fromisoformat(dia)
    candidatos = []
    for rel, chave, campo in FONTES_NOTICIA:
        if not (pasta / rel).is_file():
            continue
        for item in ler(pasta / rel).get(chave) or []:
            try:
                idade = (hoje - dt.date.fromisoformat(str(item.get("publicado_em", ""))[:10])).days
            except ValueError:
                continue
            portal = str(item.get(campo) or "").split("·")[0].strip()
            if "." in portal and " " not in portal:
                portal = NOME_DO_HOST.get(portal.removeprefix("www."), "")
            if not 0 <= idade <= 1 or not portal:
                continue
            for e_titulo, frase in frases_inteiras(item):
                if not serve_na_fala(frase):
                    continue
                if re.search(RAIZ_PRODUTO[cultura], frase.casefold()):
                    peso = 0
                elif "mercado" in (item.get("assuntos") or []):
                    peso = 1
                else:
                    continue
                candidatos.append((peso, idade, not e_titulo, len(candidatos),
                                   {"portal": portal, "trecho": frase, "idade": idade, "arquivo": rel}))
    if not candidatos:
        return None
    return min(candidatos, key=lambda c: c[:4])[4]

def media_estado(mercado, cultura):
    """(atual, anterior, data anterior) do indicador IMEA de Mato Grosso; None sem os dois pregões."""
    try:
        reg = mercado["mercado"][cultura]["imea"]["Mato Grosso"]["imea"]
        return reg["valor"], reg["anterior"]["valor"], str(reg["anterior"]["data"])[:10]
    except (KeyError, TypeError):
        return None

def linha_isenta(ident, numero, descricao, caminho, motivo, data):
    return {
        "id": ident, "numero": numero, "unidade": "R$", "descricao": descricao,
        "banco": None, "isento_motivo": motivo, "fonte_primaria": "IMEA",
        "fonte_url": "https://www.imea.com.br/",
        "data_publicacao": data.strftime("%d/%m/%Y"),
        "json_campo": {"arquivo": "fontes/pulso-mercado.json", "caminho": caminho},
    }


# frases de apoio (sem número): entram, nesta ordem, só enquanto o roteiro estiver curto para 60–90 s
APOIO = [
    ("conta", "Compare pelo que sobra no bolso, não pelo número anunciado."),
    ("lote", "Essa conta ainda não tira frete, prazo nem desconto do comprador."),
    ("estado", "Esse número serve de referência, mas não é o preço de nenhuma porteira."),
    ("porque", "Olhe a sua praça, e não só o número do Estado."),
    ("pracas", "São duas realidades dentro do mesmo Estado, no mesmo dia e para o mesmo produto."),
    ("conta", "Vale ligar para mais de um comprador e anotar cada proposta lado a lado."),
    ("porque", "Anote o valor dela no dia em que for negociar, junto com a data."),
    ("lote", "Em volumes grandes, essa conta cresce na mesma proporção, e merece atenção antes da assinatura."),
]
PALAVRAS_ALVO = 212  # o fecho soma 11; a faixa do episodio.py é 190–235

def completar(roteiro):
    def total():
        return sum(palavras_de(texto) for _, texto, _ in roteiro)
    for ident, frase in APOIO:
        if total() + 11 >= PALAVRAS_ALVO:
            return
        for trecho in roteiro:
            if trecho[0] == ident:
                trecho[1] += " " + frase

def palavras_de(texto):
    """Palavras faladas do trecho: o lado falado de *{exibe|fala}*."""
    return len(re.sub(r"\*\{[^|]*\|([^}]*)\}\*", r"\1", texto).split())

def montar(pasta, dia, linhas):
    mercado = ler(pasta / "fontes/pulso-mercado.json")
    cultura, bloco = escolher(mercado, dia, linhas)
    if not cultura:
        return None
    alta, baixa, amplitude = bloco["maior"], bloco["menor"], bloco["amplitude"]
    data_dado = str(mercado.get("data") or dia)[:10]
    cambio, cambio_dia, cambio_i = cotacao_ultima(pasta)
    quente = trecho_quente(pasta, dia, cultura)
    media = media_estado(mercado, cultura)
    data = dt.date.fromisoformat(dia)
    dado = dt.date.fromisoformat(data_dado)
    dado_curto = dado.strftime("%d/%m")
    nome, unidade, lote, lote_fala = PRODUTO[cultura]
    pracas_n = bloco.get("n_pracas")
    valor_lote = round(amplitude * lote, 2)
    separa = "separa" if int(round(amplitude * 100)) == 100 else "separam"
    titulo = "%s %s %s em MT" % (reais_txt(amplitude), separa, nome)
    txt_amp, txt_alta, txt_baixa = reais_txt(amplitude), reais_txt(alta["valor"]), reais_txt(baixa["valor"])
    txt_lote = reais_txt(valor_lote)
    fonte = "IMEA · praças de MT · %s" % dado_curto

    roteiro, cenas = [], []

    def cena(ident, falado, visual):
        roteiro.append([ident, falado, 0.2])
        visual = dict({"id": ident}, **visual)
        visual["clipe"] = NEUTROS[len(cenas)]
        cenas.append(visual)

    cena("intro", "%s: %s por %s %s duas praças." % (nome[2:].capitalize(), marcado(amplitude), unidade, separa),
         {"tipo": "gancho_numero", "fonte": fonte, "chamada": "PRAÇAS DE MT", "titulo": titulo,
          "numero": txt_amp, "rotulo": "POR %s ENTRE DUAS PRAÇAS" % unidade.upper()})
    cena("pracas", "Em %s, a %s está em %s. Já em %s, sai por %s. É o indicador do IMEA do {dia %d|dia %s}."
         % (alta["localidade"], unidade, marcado(alta["valor"]), baixa["localidade"], marcado(baixa["valor"]),
            dado.day, "primeiro" if dado.day == 1 else extenso_int(dado.day)),
         {"tipo": "cards", "fonte": fonte, "chamada": "AS DUAS PONTAS", "titulo": "Mesmo produto, outra praça",
          "itens": [{"titulo": alta["localidade"], "numero": txt_alta, "rotulo": "POR %s" % unidade.upper(), "cor": "neutro"},
                    {"titulo": baixa["localidade"], "numero": txt_baixa, "rotulo": "POR %s" % unidade.upper(), "cor": "cinza"}]})
    cena("lote", "Num lote de %s, essa distância soma %s." % (lote_fala, marcado(valor_lote)),
         {"tipo": "gancho_numero", "fonte": "Conta do Pulso sobre o IMEA de %s." % dado_curto, "chamada": "NO SEU LOTE",
          "titulo": "A diferença em %s" % lote_fala, "numero": txt_lote, "rotulo": "ENTRE AS DUAS PRAÇAS"})
    if media:
        atual, anterior, data_ant = media
        sentido = "acima do" if atual > anterior else "abaixo do" if atual < anterior else "igual ao"
        cena("estado", "No indicador do Estado, o IMEA marcou %s por %s, %s valor anterior, que foi de %s."
             % (marcado(atual), unidade, sentido, marcado(anterior)),
             {"tipo": "cards", "fonte": "IMEA · Mato Grosso · %s e %s." % (data_ant[8:10] + "/" + data_ant[5:7], dado_curto),
              "chamada": "MATO GROSSO", "titulo": "A referência do Estado",
              "itens": [{"titulo": "Indicador de %s" % dado_curto, "numero": reais_txt(atual),
                         "cor": "verde" if atual > anterior else "vermelho" if atual < anterior else "cinza"},
                        {"titulo": "Pregão anterior", "numero": reais_txt(anterior), "cor": "cinza"}]})
    if quente:
        quando = "hoje" if quente["idade"] == 0 else "ontem"
        cena("noticia", "Segundo %s %s, %s: %s." % ("a" if quente["portal"].startswith("Agência") else "o", quente["portal"], quando, quente["trecho"]),
             {"tipo": "cards", "fonte": "%s · %s" % (quente["portal"], (data - dt.timedelta(days=quente["idade"])).strftime("%d/%m/%Y")),
              "chamada": "NOTÍCIA DE %s" % quando.upper(), "titulo": "O que saiu no portal",
              "itens": [{"titulo": quente["trecho"], "rotulo": quente["portal"].upper(), "cor": "ouro"}]})
    cena("porque", "E de onde vem essa distância? A diferença entre praças pode incluir frete e logística."
         " O indicador mostra o preço de cada cidade, mas não separa quanto é cada parte."
         " Por isso a sua conta começa pela praça onde você entrega a produção.",
         {"tipo": "cards", "fonte": "IMEA é indicador, não preço de balcão.", "chamada": "ENTENDA",
          "titulo": "Pode pesar na praça",
          "itens": [{"titulo": "Frete", "cor": "neutro"}, {"titulo": "Logística", "cor": "cinza"}]})
    cena("conta", "Antes de fechar negócio, faça a conta completa. Pegue o preço da sua praça, tire o frete"
         " e os descontos, e confira o prazo de pagamento."
         " Isso não é recomendação de venda: é informação para você decidir.",
         {"tipo": "cards", "fonte": "Não é recomendação de venda.", "chamada": "ANTES DE FECHAR",
          "titulo": "Compare o que sobra",
          "itens": [{"titulo": "Preço da sua praça", "cor": "neutro"},
                    {"titulo": "Menos frete, descontos e prazo", "cor": "cinza"}]})
    completar(roteiro)
    cena("fecho", FECHO,
         {"tipo": "fecho_app", "fonte": "Voz sintética.", "selo": SELO})

    cabeca = "%s, %s · %s" % (SEMANA[data.weekday()].split("-")[0].upper(), data.strftime("%d/%m/%Y"),
                              CULTURA_TXT.get(cultura, cultura).upper())
    extra_media = ("\nMato Grosso (IMEA): %s, contra %s no pregão anterior.\n" % (reais_txt(media[0]), reais_txt(media[1]))
                   if media else "")
    extra_noticia = "\n%s: %s.\n" % (quente["portal"], quente["trecho"]) if quente else ""
    numeros = [amplitude, alta["valor"], baixa["valor"], valor_lote] + ([media[0], media[1]] if media else [])
    episodio = {
        "pauta_id": "%s-pracas-mt-%s" % (cultura, data.strftime("%d%m")),
        "tema": "Preço %s entre praças" % ("d" + nome),
        "titulo": titulo,
        "data": dia,
        "cabecalho": cabeca,
        "resumo": "IMEA de %s: a %s vai de %s a %s entre %s praças de MT. Em %s, a diferença soma %s." % (
            dado_curto, unidade, txt_baixa, txt_alta, pracas_n, lote_fala, txt_lote),
        "legenda_instagram": "%s.\n\n%s: %s por %s.\n%s: %s por %s.\nDiferença: %s por %s, ou %s em %s.\n%s%s\n"
                             "IMEA é indicador, não preço de balcão. Não é recomendação de venda.\n\n"
                             "%s\n\n#agro #matogrosso #%s #pulsodocampo\n" % (
                                 titulo, alta["localidade"], txt_alta, unidade, baixa["localidade"], txt_baixa, unidade,
                                 txt_amp, unidade, txt_lote, lote_fala, extra_media, extra_noticia, FECHO_LEGENDA, CULTURA_TXT.get(cultura, cultura)),
        "fontes": [
            {"nome": "IMEA", "url": "https://www.imea.com.br/", "data": data_dado},
            {"nome": "Banco Central do Brasil", "url": "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/", "data": cambio_dia},
        ],
        "numeros_chave": [{"numero": n, "fonte": "https://www.imea.com.br/", "data": data_dado} for n in numeros],
        "push": {"titulo": "%s %s %s em MT" % (txt_amp, separa, nome),
                 "corpo": "IMEA de %s: de %s a %s por %s. Veja a sua praça." % (dado_curto, txt_baixa, txt_alta, unidade)},
        "roteiro": roteiro,
        "cenas": cenas,
        "cta_final": FECHO_TELA,
    }
    motivo = "Praça do arquivo de mercado; a âncora de frescor é a série de câmbio do arquivo."
    base_resumo = ["resumo_pracas", cultura]
    linhas_dossie = [
        linha_isenta("intervalo", amplitude, "intervalo entre praças de %s" % cultura, base_resumo + ["amplitude"], motivo, dado),
        linha_isenta("ponta_alta", alta["valor"], "ponta alta %s" % alta["localidade"], base_resumo + ["maior", "valor"], motivo, dado),
        linha_isenta("ponta_baixa", baixa["valor"], "ponta baixa %s" % baixa["localidade"], base_resumo + ["menor", "valor"], motivo, dado),
    ]
    if media:
        base_mt = ["mercado", cultura, "imea", "Mato Grosso", "imea"]
        linhas_dossie.append(linha_isenta("mt_atual", media[0], "indicador de MT", base_mt + ["valor"], motivo, dado))
        linhas_dossie.append(linha_isenta("mt_anterior", media[1], "indicador de MT no pregão anterior",
                                          base_mt + ["anterior", "valor"], motivo, dt.date.fromisoformat(media[2])))
    linhas_dossie.append(
        {"id": "cambio_dia", "numero": cambio, "unidade": "R$/US$", "descricao": "venda do arquivo de cambio",
         "banco": {"serie": "ptax", "campo": "valor", "data": cambio_dia},
         "fonte_primaria": "Banco Central",
         "fonte_url": "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/",
         "data_publicacao": "/".join(reversed(cambio_dia.split("-"))),
         "json_campo": {"arquivo": "fontes/bcb-ptax.json", "caminho": ["value", cambio_i, "cotacaoVenda"]}})
    dossie = {
        "data": dia,
        "episodio": "pulso-brasil-%s-%s-pracas" % (dia, cultura),
        "pesquisado_em": "%s: fontes ja gravadas pelo coletor." % dia,
        "tese": "%s %s %s por %s entre as praças." % (txt_amp, separa, nome, unidade),
        "ressalvas": ["Indicador de praça, não preço de balcão.","Não é recomendação de venda."],
        "linhas": linhas_dossie,
        "derivados": [{"id": "lote", "valor": valor_lote, "formula": "A * %d" % lote, "de": ["intervalo"]}],
    }
    if quente:
        dossie["afirmacoes"] = [{"id": "noticia", "snapshot": quente["arquivo"], "trecho_literal": quente["trecho"], "portal": quente["portal"]}]
    return episodio, dossie

def escrever(pasta, dia, historico_path):
    pasta = Path(pasta)
    if not tem_imea(pasta):
        motivo = pasta / "sem-imea.txt"
        motivo = motivo.read_text(encoding="utf-8").strip() if motivo.is_file() else "IMEA fora da coleta"
        (pasta / "sem-episodio.txt").write_text("sem giro, e o episódio de preço exige IMEA novo: %s\n" % motivo, encoding="utf-8")
        return "sem-episodio"
    pronto = montar(pasta, dia, ler_historico(historico_path))
    if pronto is None:
        (pasta / "sem-episodio.txt").write_text("sem cultura livre com pracas nas fontes\n", encoding="utf-8")
        return "sem-episodio"
    episodio, dossie = pronto
    (pasta / "episodio.json").write_text(json.dumps(episodio, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (pasta / "dossie.json").write_text(json.dumps(dossie, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return dossie["episodio"]

def main(argv):
    historico = argv[3] if len(argv) > 3 else str(ROOT / "historico.jsonl")
    print(escrever(argv[1], argv[2], historico))

if __name__ == "__main__":
    try:
        main(sys.argv)
    except (ValueError, OSError, IndexError) as erro:
        sys.exit("escrever_episodio: %s" % erro)
