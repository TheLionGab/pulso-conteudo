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
        item = [v for k, v in item.items() if k not in ("id", "tipo", "clipe", "clipes_extra", "cor")]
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
        (pasta / "fontes/pulso-imea.json").write_text("{}", encoding="utf-8")  # a coleta só grava com IMEA novo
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
            ("soja", "Preço da soja entre praças", "R$ 10 separam a soja em MT"),
            ("algodao", "Preço do algodão entre praças", "R$ 10 separam o algodão em MT"),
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

    def test_toda_cultura_cabe_na_duracao_sem_noticia_nem_media(self):
        """Sem fonte opcional o roteiro ainda passa schema, duração, ritmo, G1 e G2."""
        for cultura, alta, baixa in (("soja", 142.85, 132.3), ("milho", 47.6, 41.1),
                                     ("boi", 376.4, 361.85), ("algodao", 141.86, 138.58)):
            pasta = Path(tempfile.mkdtemp())
            (pasta / "fontes").mkdir()
            (pasta / "fontes/pulso-mercado.json").write_text(json.dumps({
                "data": "2026-12-04",
                "resumo_pracas": {cultura: {"n_pracas": 22, "maior": {"localidade": "Rondonopolis", "valor": alta},
                                            "menor": {"localidade": "Sinop", "valor": baixa},
                                            "amplitude": round(alta - baixa, 2)}},
            }), encoding="utf-8")
            (pasta / "fontes/bcb-ptax.json").write_text(json.dumps({
                "value": [{"cotacaoVenda": 5.5, "dataHoraCotacao": "2026-12-04 13:00:00"}],
            }), encoding="utf-8")
            episodio, dossie = escrever_episodio.montar(pasta, "2026-12-05", [])
            (pasta / "episodio.json").write_text(json.dumps(episodio, ensure_ascii=False), encoding="utf-8")
            (pasta / "dossie.json").write_text(json.dumps(dossie, ensure_ascii=False), encoding="utf-8")
            for cmd in (
                [sys.executable, str(ROOT / "episodio.py"), str(pasta / "episodio.json")],
                [sys.executable, str(ROOT / "gates/g1_dossie.py"), str(pasta), "--travar"],
                [sys.executable, str(ROOT / "gates/g2_fala.py"), str(pasta)],
            ):
                subprocess.check_call(cmd, cwd=ROOT)

    def test_noticia_vai_inteira_ou_nao_vai(self):
        pasta = Path(tempfile.mkdtemp())
        (pasta / "fontes").mkdir()
        inteiro = "Preço do boi gordo encerra a semana com estabilidade"
        (pasta / "fontes/portais-agro.json").write_text(json.dumps({"itens": [
            {"portal": "Canal Rural", "titulo": "Arroba chega a 380 reais no melhor dia", "publicado_em": "2026-12-05"},
            {"portal": "Globo Rural", "titulo": inteiro, "publicado_em": "2026-12-05", "assuntos": ["boi"]},
        ]}), encoding="utf-8")
        self.assertEqual(escrever_episodio.trecho_quente(pasta, "2026-12-05", "boi")["trecho"], inteiro)

    def test_milhar_por_extenso(self):
        self.assertEqual(escrever_episodio.extenso_reais(1455), "mil quatrocentos e cinquenta e cinco reais")
        self.assertEqual(escrever_episodio.reais_txt(10550), "R$ 10.550")

    def test_frases_de_apoio_passam_no_gate_de_fala(self):
        for _, frase in escrever_episodio.APOIO:
            self.assertIsNone(escrever_episodio.COMPARATIVOS.search(frase), frase)

    def test_centavos_e_diferenca_irrisoria(self):
        self.assertEqual(escrever_episodio.extenso_reais(0.5), "cinquenta centavos")
        mercado = {"resumo_pracas": {"soja": {"n_pracas": 22, "amplitude": 0.0}}}
        self.assertEqual(escrever_episodio.escolher(mercado, "2026-12-05", []), (None, None))

    def test_noticia_recusa_pro_e_fora_do_assunto_e_usa_o_resumo(self):
        pasta = Path(tempfile.mkdtemp())
        (pasta / "fontes").mkdir()
        (pasta / "fontes/portais-agro.json").write_text(json.dumps({"itens": [
            {"portal": "Canal Rural", "titulo": "Inscrições para curso de apicultura começam no Pará",
             "publicado_em": "2026-12-05", "assuntos": ["safra"]},
            {"portal": "Canal Rural", "titulo": "Soja sobe 2% em Chicago", "publicado_em": "2026-12-05",
             "resumo": "Negócios com soja seguem lentos no porto. Fim.", "assuntos": ["soja"]},
        ]}), encoding="utf-8")
        achado = escrever_episodio.trecho_quente(pasta, "2026-12-05", "soja")
        self.assertEqual(achado["trecho"], "Negócios com soja seguem lentos no porto")

    def test_pergunta_nunca_vira_afirmacao_e_host_vira_nome(self):
        pasta = Path(tempfile.mkdtemp())
        (pasta / "fontes").mkdir()
        (pasta / "fontes/portais-agro.json").write_text(json.dumps({"itens": [
            {"portal": "Canal Rural", "titulo": "O preço da soja vai disparar?", "publicado_em": "2026-12-05",
             "resumo": "Chegou a hora de vender a soja? Analistas divergem.", "assuntos": ["soja"]},
        ]}), encoding="utf-8")
        self.assertIsNone(escrever_episodio.trecho_quente(pasta, "2026-12-05", "soja"))
        (pasta / "fontes/pulso-noticias.json").write_text(json.dumps({"artigos": [
            {"fonte": "canalrural.com.br", "titulo": "Soja avança no porto nesta sexta", "publicado_em": "2026-12-05"},
        ]}), encoding="utf-8")
        achado = escrever_episodio.trecho_quente(pasta, "2026-12-05", "soja")
        self.assertEqual((achado["portal"], achado["arquivo"]), ("Canal Rural", "fontes/pulso-noticias.json"))


if __name__ == "__main__":
    unittest.main()
