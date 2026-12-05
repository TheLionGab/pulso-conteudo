# escritor do episodio diario a partir das fontes ja coletadas
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gates"))
from g_repeticao import familia, grupo

RODA = ["cambio", "soja", "gestao", "boi", "milho", "algodao", "insumo", "frete", "clima"]
RESUMO = {"soja": "soja", "boi": "boi", "milho": "milho", "algodao": "algodao"}
TEMA = {"soja": "da soja", "boi": "do boi", "milho": "do milho", "algodao": "do algodão"}
CULTURA_TXT = {"algodao": "algodão"}
NEUTROS = ["cena05_porto", "cena_porto_navio", "cena_rodovia_caminhoes", "cena_silos_metalicos"]
UNIDADES = ["zero","um","dois","três","quatro","cinco","seis","sete","oito","nove","dez","onze","doze","treze","quatorze","quinze","dezesseis","dezessete","dezoito","dezenove"]
DEZENAS = ["","","vinte","trinta","quarenta","cinquenta","sessenta","setenta","oitenta","noventa"]
CENTENAS = ["","cento","duzentos","trezentos","quatrocentos","quinhentos","seiscentos","setecentos","oitocentos","novecentos"]
SEMANA = ["segunda","terça","quarta","quinta","sexta","sábado","domingo"]
MIOLO = [
"A distância entre essas praças muda o que sobra no bolso de quem vende nesta semana.",
"Não é ordem de venda e não é ordem de compra.",
"O número da praça não é o preço na porteira. Frete e comprador mudam a conta.",
"Quem fecha sem olhar a outra ponta deixa dinheiro na mesa sem perceber.",
"A negociação parte da sua praça.",
"Antes de fechar, coloque as duas pontas na mesa e o frete no meio.",
"O intervalo cabe numa conta simples, com as duas pontas e o que o caminhão come no caminho.",
"Isso vale para quem vai negociar nos próximos dias.",
"Se a sua praça fica perto de uma ponta, a conversa com o comprador muda.",
"Se fica no meio do intervalo, ainda há espaço para conversar o preço.",
"A leitura é de praça, não o balcão da sua propriedade.",
"Confira as duas pontas no dia em que for negociar.",
"O que muda de uma cidade para a outra muitas vezes é logística, não o produto em si.",
"Use as duas pontas como referência e feche com o número da sua mesa.",
"Sem essa comparação, a oferta isolada parece ser o mercado inteiro.",
]

def extenso_int(n):
    n = int(n)
    if n < 20:
        return UNIDADES[n]
    if n < 100:
        d, u = divmod(n, 10)
        return DEZENAS[d] if u == 0 else DEZENAS[d] + " e " + UNIDADES[u]
    if n == 100:
        return "cem"
    c, r = divmod(n, 100)
    return CENTENAS[c] if r == 0 else CENTENAS[c] + " e " + extenso_int(r)

def extenso_reais(valor):
    cent = int(round(float(valor) * 100))
    reais, cents = divmod(cent, 100)
    fala = extenso_int(reais) + (" real" if reais == 1 else " reais")
    if cents:
        fala += " e " + extenso_int(cents) + (" centavo" if cents == 1 else " centavos")
    return fala

def reais_txt(valor):
    cent = int(round(float(valor) * 100))
    reais, cents = divmod(cent, 100)
    return "R$ %d" % reais if cents == 0 else "R$ %d,%02d" % (reais, cents)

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
        if bloco.get("n_pracas", 0) < 3 or "amplitude" not in bloco:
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

def trecho_quente(pasta, dia):
    caminho = pasta / "fontes/portais-agro.json"
    if not caminho.is_file():
        return None
    hoje = dt.date.fromisoformat(dia)
    for item in ler(caminho).get("itens") or []:
        try:
            idade = (hoje - dt.date.fromisoformat(str(item.get("publicado_em", ""))[:10])).days
        except ValueError:
            continue
        if not 0 <= idade <= 1 or not item.get("portal"):
            continue
        for campo in ("titulo", "resumo"):
            texto = str(item.get(campo) or "")
            palavras = list(re.finditer(r"\S+", texto))
            for i in range(len(palavras)):
                limite = min(i + 12, len(palavras))
                for j in range(i + 4, limite + 1):
                    trecho = texto[palavras[i].start():palavras[j - 1].end()]
                    if not re.search(r"\d", trecho):
                        portal = str(item["portal"]).split("·")[0].strip()
                        return {"portal": portal, "trecho": trecho}
    return None

def clipes_de(cultura):
    if cultura in ("soja", "milho"):
        mapa = ler(ROOT / "config/clipes.json")["cultura"]
        proprios = [nome for nome, dono in mapa.items() if dono == cultura]
        if len(proprios) >= 4:
            return proprios[:4]
    return NEUTROS

def palavras_de(texto):
    fala = re.sub(r"\*\{[^|]*\|([^}]*)\}*", r"\1", texto)
    return len(fala.split())

def linha_isenta(ident, numero, descricao, caminho, motivo, data):
    return {
        "id": ident, "numero": numero, "unidade": "R$", "descricao": descricao,
        "banco": None, "isento_motivo": motivo, "fonte_primaria": "IMEA",
        "fonte_url": "https://www.imea.com.br/",
        "data_publicacao": data.strftime("%d/%m/%Y"),
        "json_campo": {"arquivo": "fontes/pulso-mercado.json", "caminho": caminho},
    }


def montar(pasta, dia, linhas):
    mercado = ler(pasta / "fontes/pulso-mercado.json")
    cultura, bloco = escolher(mercado, dia, linhas)
    if not cultura:
        return None
    alta, baixa, amplitude = bloco["maior"], bloco["menor"], bloco["amplitude"]
    data_dado = str(mercado.get("data") or dia)[:10]
    cambio, cambio_dia, cambio_i = cotacao_ultima(pasta)
    quente = trecho_quente(pasta, dia)
    data = dt.date.fromisoformat(dia)
    clips = clipes_de(cultura)
    unidade = "arroba" if cultura == "boi" else "saca" if cultura in ("soja", "milho") else "preço"
    artigo = "O" if unidade == "preço" else "A"
    # "a saca" / "a arroba" depois do valor; sem unidade conhecida (algodão), nada
    por_unidade = "" if unidade == "preço" else " a %s" % unidade
    titulo = "%s %s varia entre praças" % (artigo, unidade)
    txt_amp = reais_txt(amplitude)
    txt_alta = reais_txt(alta["valor"])
    txt_baixa = reais_txt(baixa["valor"])
    abertura = "%s %s varia *{%s|%s}* entre praças." % (artigo, unidade, txt_amp, extenso_reais(amplitude))
    pracas = "Em %s, *{%s|%s}*%s. Em %s, *{%s|%s}*." % (
        alta["localidade"], txt_alta, extenso_reais(alta["valor"]), por_unidade,
        baixa["localidade"], txt_baixa, extenso_reais(baixa["valor"]))
    contexto = "Entre %s e %s o intervalo é a referência da semana." % (alta["localidade"], baixa["localidade"])
    passo = 0
    while True:
        fecho = "No Pulso Pro, veja a cotação da sua praça, não a média."
        if quente:
            fecho = "Segundo o %s, %s. %s" % (quente["portal"], quente["trecho"], fecho)
        roteiro = [["intro", abertura, 0.2], ["pracas", pracas, 0.2], ["contexto", contexto, 0.2], ["fecho", fecho, 0.2]]
        palavras = sum(palavras_de(texto) for _, texto, _ in roteiro)
        estimado = palavras * 0.334 + 1.8
        if 68 <= estimado <= 80 or palavras > 260:
            break
        contexto = contexto + " " + MIOLO[passo % len(MIOLO)]
        passo += 1
    episodio = {
        "pauta_id": "%s-pracas-mt-%s" % (cultura, data.strftime("%d%m")),
        "tema": "Preço %s entre praças" % TEMA[cultura],
        "titulo": titulo,
        "data": dia,
        "cabecalho": "%s, %s · %s" % (SEMANA[data.weekday()].upper(), data.strftime("%d/%m/%Y"), CULTURA_TXT.get(cultura, cultura).upper()),
        "resumo": "No pregão de %s/%s, %s %s vai de %s a %s. O intervalo é %s." % (data_dado[8:10], data_dado[5:7], artigo.lower(), unidade, txt_baixa, txt_alta, txt_amp),
        "legenda_instagram": "%s.\n\n%s: %s. %s: %s. Intervalo: %s.\n\nIndicador de praça, não preço de balcão. Não é recomendação de venda.\n\nNo Pulso Pro, veja a cotação da sua praça, não a média.\n" %(titulo, alta["localidade"], txt_alta, baixa["localidade"], txt_baixa, txt_amp),
        "fontes": [
            {"nome": "IMEA", "url": "https://www.imea.com.br/", "data": data_dado},
            {"nome": "Banco Central do Brasil", "url": "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/", "data": cambio_dia},
        ],
        "numeros_chave": [
            {"numero": amplitude, "fonte": "https://www.imea.com.br/", "data": data_dado},
            {"numero": alta["valor"], "fonte": "https://www.imea.com.br/", "data": data_dado},
            {"numero": baixa["valor"], "fonte": "https://www.imea.com.br/", "data": data_dado},
        ],
        "push": {"titulo": titulo, "corpo": "De %s a %s%s. Veja a sua praça." % (txt_baixa, txt_alta, por_unidade)},
        "roteiro": roteiro,
        "cenas": [
            {"id": "intro", "tipo": "gancho_numero", "clipe": clips[0], "fonte": "IMEA.", "chamada": "PRAÇAS","titulo": titulo, "numero": txt_amp, "rotulo": unidade.upper()},
            {"id": "pracas", "tipo": "cards", "clipe": clips[1], "fonte": "IMEA.", "chamada": "AS DUAS PONTAS", "titulo": "%s de intervalo" % txt_amp,
             "itens": [{"titulo": alta["localidade"], "numero": txt_alta, "rotulo": unidade.upper(), "cor": "verde"},
                       {"titulo": baixa["localidade"], "numero": txt_baixa, "rotulo": unidade.upper(), "cor": "cinza"}]},
            {"id": "contexto", "tipo": "cards", "clipe": clips[2], "fonte": "IMEA. Indicador de praça, não preço de balcão.","chamada": "NA CONTA", "titulo": "As duas pontas na mesa",
             "itens": [{"titulo": alta["localidade"], "numero": txt_alta, "rotulo": "PONTA", "cor": "verde"},
                       {"titulo": baixa["localidade"], "numero": txt_baixa, "rotulo": "PONTA", "cor": "cinza"}]},
            {"id": "fecho", "tipo": "fecho_app", "clipe": clips[3], "fonte": "Voz sintética.","selo": "PULSO DO CAMPO"},
        ],
        "cta_final": "No Pulso Pro, veja a cotação da sua praça.",
    }
    motivo = "Praça do arquivo de mercado; a âncora de frescor é a série de câmbio do arquivo."
    dossie = {
        "data": dia,
        "episodio": "pulso-brasil-%s-%s-pracas" % (dia, cultura),
        "pesquisado_em": "%s: fontes ja gravadas pelo coletor." % dia,
        "tese": "%s %s varia %s entre as praças." % (artigo, unidade, txt_amp),
        "ressalvas": ["Indicador de praça, não preço de balcão.","Não é recomendação de venda."],
        "linhas": [
            linha_isenta("intervalo", amplitude, "intervalo entre praças de %s" % cultura, ["resumo_pracas", cultura, "amplitude"], motivo, data),
            linha_isenta("ponta_alta", alta["valor"], "ponta alta %s" % alta["localidade"], ["resumo_pracas", cultura, "maior", "valor"], motivo, data),
            linha_isenta("ponta_baixa", baixa["valor"], "ponta baixa %s" % baixa["localidade"], ["resumo_pracas", cultura, "menor", "valor"], motivo, data),
            {"id": "cambio_dia", "numero": cambio, "unidade": "R$/US$", "descricao": "venda do arquivo de cambio",
             "banco": {"serie": "ptax", "campo": "valor", "data": cambio_dia},
             "fonte_primaria": "Banco Central",
             "fonte_url": "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/",
             "data_publicacao": "/".join(reversed(cambio_dia.split("-"))),
             "json_campo": {"arquivo": "fontes/bcb-ptax.json", "caminho": ["value", cambio_i, "cotacaoVenda"]}},
        ],
    }
    if quente:
        dossie["afirmacoes"] = [{"id": "noticia", "snapshot": "fontes/portais-agro.json", "trecho_literal": quente["trecho"], "portal": quente["portal"]}]
    return episodio, dossie

def escrever(pasta, dia, historico_path):
    pasta = Path(pasta)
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
