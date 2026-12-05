import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "diario"))
import escrever_episodio

SEM_ACENTO = (r"(?i)\b(nao|preco|balcao|media|pregao|proximos|espaco|caminhao|referencia|comparacao|numero|"
              r"praca|pracas|sintetica|sabado|terca|algodao)\b|\be ordem|\bleitura e de|\bainda ha\b|intervalo e ")


def valores(item):
    if isinstance(item, dict):
        # id, tipo, clipe e cor são identificadores, não texto exibido
        item = [v for k, v in item.items() if k not in ("id", "tipo", "clipe", "cor")]
    if isinstance(item, list):
        return [texto for v in item for texto in valores(v)]
    return [item] if isinstance(item, str) else []


def texto_publico(episodio):
    campos = ("tema", "titulo", "cabecalho", "resumo", "legenda_instagram", "push", "cenas", "cta_final")
    falas = [fala for _, fala, _ in episodio["roteiro"]]
    return "\n".join(valores([episodio[c] for c in campos]) + falas)


class EscreverEpisodio(unittest.TestCase):
    def test_boi_passa_schema_g1_e_g2(self):
        pasta = Path(tempfile.mkdtemp())
        (pasta / "fontes").mkdir()
        (pasta / "fontes/pulso-mercado.json").write_text(json.dumps({
            "data": "2026-12-03",
            "resumo_pracas": {"boi": {
                "n_pracas": 149,
                "maior": {"localidade": "Acorizal", "valor": 376.0},
                "menor": {"localidade": "Rondolandia", "valor": 361.61},
                "amplitude": 14.39,
            }},
        }), encoding="utf-8")
        (pasta / "fontes/bcb-ptax.json").write_text(json.dumps({
            "value": [{"cotacaoVenda": 5.6934, "dataHoraCotacao": "2026-12-04 13:00:00"}],
        }), encoding="utf-8")
        (pasta / "fontes/portais-agro.json").write_text(json.dumps({
            "itens": [{"portal": "Canal Rural", "titulo": "Pecuarista de Mato Grosso segura a venda",
                       "publicado_em": "2026-12-04"}],
        }), encoding="utf-8")
        subprocess.check_call([sys.executable, str(ROOT / "diario/escrever_episodio.py"), str(pasta),
                               "2026-12-04", str(ROOT / "historico.jsonl")])
        for cmd in (
            [sys.executable, str(ROOT / "episodio.py"), str(pasta / "episodio.json")],
            [sys.executable, str(ROOT / "gates/g1_dossie.py"), str(pasta), "--travar"],
            [sys.executable, str(ROOT / "gates/g2_fala.py"), str(pasta)],
        ):
            subprocess.check_call(cmd, cwd=ROOT)
        episodio = json.loads((pasta / "episodio.json").read_text(encoding="utf-8"))
        self.assertEqual(episodio["tema"], "Preço do boi entre praças")
        self.assertNotRegex(texto_publico(episodio), SEM_ACENTO)

    def test_textos_publicos_com_acento_e_concordancia(self):
        praca = {"localidade": "Sorriso", "valor": 130.0}
        for cultura, tema, titulo in (
            ("soja", "Preço da soja entre praças", "A saca varia entre praças"),
            ("algodao", "Preço do algodão entre praças", "O preço varia entre praças"),
        ):
            pasta = Path(tempfile.mkdtemp())
            (pasta / "fontes").mkdir()
            (pasta / "fontes/pulso-mercado.json").write_text(json.dumps({
                "data": "2026-12-04",
                "resumo_pracas": {cultura: {"n_pracas": 3, "maior": praca,
                                            "menor": {"localidade": "Sinop", "valor": 120.0}, "amplitude": 10.0}},
            }), encoding="utf-8")
            (pasta / "fontes/bcb-ptax.json").write_text(json.dumps({
                "value": [{"cotacaoVenda": 5.5, "dataHoraCotacao": "2026-12-05 13:00:00"}],
            }), encoding="utf-8")
            # 2026-12-05 é sábado
            episodio, _ = escrever_episodio.montar(pasta, "2026-12-05", [])
            self.assertEqual((episodio["tema"], episodio["titulo"]), (tema, titulo))
            self.assertTrue(episodio["cabecalho"].startswith("SÁBADO"))
            texto = texto_publico(episodio)
            self.assertNotRegex(texto, SEM_ACENTO)
            self.assertNotRegex(texto, r"\ba preço|\bA preço")


if __name__ == "__main__":
    unittest.main()
