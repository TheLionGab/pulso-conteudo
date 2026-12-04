import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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


if __name__ == "__main__":
    unittest.main()
