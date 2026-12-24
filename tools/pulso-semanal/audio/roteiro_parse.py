"""Marcacao do roteiro do Pulso News (gerada por diario/editorial/roteiro.mjs).

[cue] marca o instante em que a proxima palavra e dita; *palavra* destaca na legenda;
{exibe|fala} mostra um texto e fala outro (numero por extenso). Uma {..} e uma unidade so.
"""
import re

TOKEN = re.compile(r"\[(\w+)\]|\{([^|}]+)\|([^}]+)\}|(\S+)")


def parse(texto):
    """Devolve unidades: {exibe, fala, hl, cues}. Um {a|b} vira uma unidade só."""
    unidades, cues_pendentes = [], []
    texto = re.sub(r"\*\{([^}]*)\}\*", r"{*\1*}", texto)
    for m in TOKEN.finditer(texto):
        cue, ex, fa, palavra = m.groups()
        if cue:
            cues_pendentes.append(cue)
            continue
        if ex is not None:
            hl = ex.startswith("*")
            ex, fa = ex.strip("*"), fa.strip("*")
            unidades.append({"exibe": ex, "fala": fa, "hl": hl, "cues": cues_pendentes})
        else:
            tail_cues = re.findall(r"\[(\w+)\]", palavra)
            palavra = re.sub(r"\[\w+\]", "", palavra)
            if not palavra:
                cues_pendentes += tail_cues
                continue
            hl = "*" in palavra
            limpa = palavra.replace("*", "")
            if unidades and re.fullmatch(r"[.,:;!?…]+", limpa):
                unidades[-1]["exibe"] += limpa
                unidades[-1]["fala"] += limpa
                for c in tail_cues:
                    unidades[-1].setdefault("cues_fim", []).append(c)
                continue
            unidades.append({"exibe": limpa, "fala": limpa, "hl": hl, "cues": cues_pendentes})
            for c in tail_cues:
                unidades[-1].setdefault("cues_fim", []).append(c)
        cues_pendentes = []
    if cues_pendentes and unidades:
        unidades[-1].setdefault("cues_fim", []).extend(cues_pendentes)
    return unidades
