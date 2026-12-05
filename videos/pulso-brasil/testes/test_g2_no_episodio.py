import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class G2NoEpisodio(unittest.TestCase):
    def test_comparativo_sem_prova_reprova_ja_no_episodio(self):
        origem = ROOT / "exemplos/2026-11-24-dolar-soja"
        pasta = Path(tempfile.mkdtemp())
        episodio = json.loads((origem / "episodio.json").read_text(encoding="utf-8"))
        dossie = json.loads((origem / "dossie.json").read_text(encoding="utf-8"))
        dossie.pop("fontes_sha256", None)
        episodio["roteiro"][-1][1] += " É a maior de todas."
        (pasta / "episodio.json").write_text(json.dumps(episodio, ensure_ascii=False), encoding="utf-8")
        (pasta / "dossie.json").write_text(json.dumps(dossie, ensure_ascii=False), encoding="utf-8")
        saida = subprocess.run([sys.executable, str(ROOT / "episodio.py"), str(pasta / "episodio.json")],
                               capture_output=True, text=True)
        self.assertNotEqual(saida.returncode, 0)
        self.assertIn("sem entrada em dossie.comparativos", saida.stderr)


if __name__ == "__main__":
    unittest.main()
