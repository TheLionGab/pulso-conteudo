"""Teste visual do molde: renderiza cenas de verdade e confere o DESIGN.md com medida, não com olho.

Uso: python3 testes/visual.py [--props props.json] [--public pasta] [--video pasta] [--saida pasta]

Sem argumentos, usa os episódios de testes/material e uma filmagem branca no lugar dos takes: é o pior fundo possível, e
o que passa nela passa em qualquer take. Com --props e --public, confere um render já feito com os takes dele. --video
aponta outra cópia de video/ (serve para medir uma versão antiga do molde).

Reprova: texto com contraste abaixo de 4,5:1 (sem contar a sombra); número dito na fala com menos de 150 px na tela; texto
ou card dentro da faixa da legenda; preço que aparece antes da voz. Precisa de node_modules em video/, ffmpeg e numpy.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FPS, W, H = 30, 1080, 1920
CONTRASTE, NUMERO_PX = 4.5, 150
PIOR = 2  # percentil: ignora só a borda serrilhada do fundo, não uma mancha clara
FAIXA_LEGENDA = H - 420 - (3 * 62 + 34)  # chrome.tsx: REELS.baseLegenda e 3 linhas de legenda com o respiro do card
COM_NUMERO = ("gancho_numero", "cards", "barras")


def quadros_de(props):
    """{quadro: [(o que conferir, cena, dado)]}: três momentos por cena, o fim dela e a entrada de cada preço."""
    tl, pedidos = props["timeline"], {}

    def pedir(t, *conferir):
        pedidos.setdefault(int(round(t * FPS)), []).append(conferir)

    for cena in props["episodio"]["cenas"]:
        s, e = tl["cenas"][cena["id"]]["s"], tl["cenas"][cena["id"]]["e"]
        legendas = [l for l in tl["legendas"] if s <= l["s"] and l["e"] <= e and l["e"] - l["s"] > 0.45]
        for l in {id(x): x for x in (legendas[:1] + legendas[len(legendas) // 2:][:1] + legendas[-1:])}.values():
            pedir(l["s"] + 0.4, "meio", cena, None)
        pedir(e - 0.35, "fim", cena, None)
        precos = [i["numero"] for i in cena.get("itens", []) if i.get("numero")] if cena["tipo"] == "cards" else []
        if len(precos) == 2:
            for numero in precos:
                dito = next((w["s"] for w in tl["palavras"] if w["s"] >= s - 0.1 and numero in w["d"]), None)
                if dito is not None and dito - 0.5 > s:
                    pedir(dito - 0.5, "antes da voz", cena, numero)
                    pedir(dito + 0.4, "com a voz", cena, numero)
    return pedidos


def ler_png(caminho):
    cru = subprocess.run(["ffmpeg", "-v", "error", "-i", str(caminho), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(cru, np.uint8).reshape(H, W, 3).astype(float)


def luminancia(rgb):
    c = np.asarray(rgb, float) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return c @ np.array([0.2126, 0.7152, 0.0722])


def contraste(texto, fundo):
    """O pior contraste do texto contra os pixels que ficam atrás dele."""
    partes = [float(v) for v in re.findall(r"[\d.]+", texto["cor"])]
    alfa = texto["opacidade"] * (partes[3] if len(partes) > 3 else 1)
    pior = 21.0
    for x0, y0, x1, y1 in texto["linhas"]:
        atras = fundo[max(0, int(y0)):min(H, int(y1) + 1), max(0, int(x0)):min(W, int(x1) + 1)].reshape(-1, 3)
        if not len(atras):
            continue
        a, b = luminancia(atras * (1 - alfa) + np.array(partes[:3]) * alfa), luminancia(atras)
        pior = min(pior, float(np.percentile((np.maximum(a, b) + 0.05) / (np.minimum(a, b) + 0.05), PIOR)))
    return pior


def conferir(props, pasta, pedidos):
    medidas = json.loads((pasta / "medidas.json").read_text())
    palavras, falhas, menor = props["timeline"]["palavras"], {}, (21.0, "")

    def falha(chave, texto):
        falhas.setdefault(chave, texto)

    for quadro, conferencias in sorted(pedidos.items()):
        m, fundo = medidas[str(quadro)], ler_png(pasta / f"fundo-{quadro}.png")
        onde = f"{quadro / FPS:.1f} s"
        na_cena = [t for t in m["textos"] if t["parte"] == "cena"]
        fim = any(c[0] == "fim" for c in conferencias)
        for t in m["textos"]:
            if t["parte"] == "cena" and t["opacidade"] < 0.95 and not fim:
                continue  # ainda entrando; no fim da cena tudo já entrou
            c = contraste(t, fundo)
            menor = min(menor, (c, f"{t['texto'][:30]!r} em {onde}"))
            if c < CONTRASTE:
                falha(("contraste", t["texto"]), f"contraste {c:.2f}:1 em {t['texto'][:40]!r} ({onde})")
        baixos = [(l[3], t["texto"]) for t in na_cena for l in t["linhas"]] + [(c["caixa"][3], "card") for c in m["cards"]]
        for y, nome in baixos:
            if y > FAIXA_LEGENDA + 0.5:
                falha(("legenda", nome, conferencias[0][1]["id"]), f"{nome[:40]!r} desce até {y:.0f} px e invade a faixa da legenda, em {FAIXA_LEGENDA} ({onde})")
        for tipo, cena, numero in conferencias:
            if tipo == "fim" and cena["tipo"] in COM_NUMERO:
                j = props["timeline"]["cenas"][cena["id"]]
                ditos = [w["d"] for w in palavras if j["s"] - 0.05 <= w["s"] < j["e"] and w["hl"] and re.search(r"\d", w["d"])]
                proprios = [i["numero"] for i in [cena, *cena.get("itens", [])] if i.get("numero")]
                grandes = [t["tamanho"] for t in na_cena if re.search(r"\d", t["texto"]) and t["tamanho"] >= NUMERO_PX - 0.5]
                if (ditos or proprios) and len(grandes) < max(1, len(proprios)):
                    maior = max((t["tamanho"] for t in na_cena if re.search(r"\d", t["texto"])), default=0)
                    falha(("numero", cena["id"]), f"{cena['id']}: número {(ditos or proprios)[0]!r} com {maior:.0f} px na tela; o mínimo é {NUMERO_PX} ({onde})")
            if tipo in ("antes da voz", "com a voz"):
                visto = max((t["opacidade"] for t in na_cena if t["texto"] == numero), default=0)
                if (visto > 0.05) if tipo == "antes da voz" else (visto < 0.95):
                    falha(("voz", numero, tipo), f"{cena['id']}: {numero} {'já está na tela 0,5 s antes da voz' if tipo == 'antes da voz' else 'não está na tela quando a voz diz'} ({onde})")
    return list(falhas.values()), menor


def filmagem_branca(pasta, props):
    (pasta / "cenas").mkdir(parents=True)
    ffmpeg = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i"]
    subprocess.run([*ffmpeg, f"color=white:s={W}x{H}:r={FPS}:d=8", "-pix_fmt", "yuv420p", str(pasta / "branco.mp4")], check=True)
    subprocess.run([*ffmpeg, "anullsrc=r=44100:cl=mono", "-t", "1", str(pasta / "mix.m4a")], check=True)
    for cena in props["episodio"]["cenas"]:
        for clipe in (cena.get("clipe"), *cena.get("clipes_extra", [])):
            if clipe:
                os.link(pasta / "branco.mp4", pasta / f"cenas/{clipe}.mp4")


def rodar(nome, props, public, video, saida):
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(saida or tmp).resolve() / nome
        pasta.mkdir(parents=True, exist_ok=True)
        if not public:
            public = Path(tmp).resolve() / "public"
            filmagem_branca(public, props)
        pedidos = quadros_de(props)
        pedido = Path(tmp) / "pedido.json"
        pedido.write_text(json.dumps({"props": {"episodio": props["episodio"], "timeline": props["timeline"], "capa": False},
                                      "public": str(public), "saida": str(pasta), "quadros": sorted(pedidos)}))
        subprocess.run(["node", "testes/medir.mjs", str(pedido.resolve())], cwd=video, check=True)
        falhas, (pior, qual) = conferir(props, pasta, pedidos)
    print(f"{'REPROVADO' if falhas else 'ok'}: {nome}, {len(pedidos)} quadros; menor contraste {pior:.2f}:1, {qual}")
    for f in falhas:
        print(f"  FALHA {f}")
    return not falhas


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    for opcao in ("--props", "--public", "--video", "--saida"):
        a.add_argument(opcao)
    a = a.parse_args()
    arquivos = [Path(a.props)] if a.props else sorted((ROOT / "testes/material").glob("*.json"))
    if not arquivos:
        sys.exit("visual: sem episódio para conferir")
    certos = [rodar(p.stem, json.loads(p.read_text()), Path(a.public).resolve() if a.public else None,
                    Path(a.video).resolve() if a.video else ROOT / "video", a.saida) for p in arquivos]
    sys.exit(0 if all(certos) else 1)
