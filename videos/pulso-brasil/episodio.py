"""Valida o subconjunto de JSON Schema usado no contrato local, sem instalação."""
from datetime import date
import json
import math
from pathlib import Path
import re
import sys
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
    usados = [c["clipe"] for c in episodio["cenas"] if "clipe" in c]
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


def validar_forma(episodio):
    """Regras 1, 4 e 5 do DESIGN.md para o episódio do dia (os exemplos antigos são anteriores a elas).

    Em 01/12/2026 o vídeo da tempestade trouxe uma cena de soja e dólar no meio e o "o que fazer"
    só aos 32 s: a pauta pedia, mas nada reprovava.
    """
    cenas = episodio["cenas"]
    acoes = [i for i, c in enumerate(cenas) if c["tipo"] == "checklist_acao"]
    if len(acoes) != 1 or acoes[0] >= ACAO_ATE:
        raise ValueError(f"cenas: uma checklist_acao, na 2ª ou 3ª cena (DESIGN regra 4); posições: {[i + 1 for i in acoes]}")
    for c in cenas:
        if c["tipo"] in ("cards", "barras") and len(c.get("itens", [])) > ITENS_MAX:
            raise ValueError(f"cenas: {c['id']}: no máximo {ITENS_MAX} itens (DESIGN regra 5)")
    assunto = f"{episodio.get('pauta_id', '')} {episodio.get('tema', '')} {episodio.get('titulo', '')}"
    if not MERCADO.search(assunto):
        for c in cenas:
            if FONTE_MERCADO.search(f"{c.get('fonte', '')} {c.get('titulo', '')}"):
                raise ValueError(f"cenas: {c['id']}: mercado (IMEA/PTAX) num episódio de outro assunto;"
                                 " a âncora fica só no dossiê e na legenda (DESIGN regra 1)")


def conferir_derivados(dossie):
    """Refaz os derivados do dossiê com a mesma conta do G1 (gates/g1_dossie.py) e devolve as divergências.

    Em 30/11/2026 o G1 reprovou o episódio porque o dossiê trazia 8,04 e a conta dava 8,05 (o autor
    truncou em vez de arredondar). Conferir aqui, antes de sair, deixa o autor corrigir o número.
    """
    ids = {l["id"]: l["numero"] for l in dossie.get("linhas", []) if "id" in l and "numero" in l}
    erros = []
    for dv in dossie.get("derivados", []):
        try:
            a, b = (ids[i] for i in dv["de"])
            f = dv["formula"].replace(" ", "")
            if re.fullmatch(r"[^/]+/[^/]+-1", f):
                calc = round((a / b - 1) * 100, 2)
            elif re.fullmatch(r"[^/\-]+-[^/\-]+", f):
                calc = round(a - b, 2)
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


if __name__ == "__main__":
    try:
        caminho = Path(sys.argv[1])
        episodio = validar(json.loads(caminho.read_text()))
        if episodio["data"] >= FORMA_DESDE:
            validar_forma(episodio)
        dossie = caminho.with_name("dossie.json")
        if dossie.is_file():
            erros = conferir_derivados(json.loads(dossie.read_text()))
            if erros:
                raise ValueError("; ".join(erros))
    except (ValueError, OSError) as erro:
        sys.exit(f"Schema: {erro}")
    print("Schema aprovado")
