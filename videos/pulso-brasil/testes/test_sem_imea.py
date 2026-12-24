"""IMEA parado (recesso): o giro de notícias sai sem nenhum preço dele, e o episódio de preço não sai (24/12/2026).

Da coleta ao roteiro, sem rede: IMEA de 18/12 num dia 24/12, com a tabela de mercado trazendo praça mais nova, que
também não pode virar preço no ar.
"""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from test_coleta import coleta
from test_giro import Gemini, ep, escrever, giro, noticias, pasta_do_dia
import conferir_episodio
import escrever_episodio

DIA = "2026-12-24"
FEEDS = (("Globo Rural", "https://globo.test/rss"), ("Canal Rural", "https://canal.test/rss"), ("Compre Rural", "https://compre.test/rss"))
NOTICIAS = (
    ("Produtores de MT vendem 99,5% da colheita de soja do ciclo 2025/26",
     "Produtores de soja de Mato Grosso venderam quase toda a safra. O ritmo de vendas passa do registrado no mesmo período do "
     "ciclo anterior em quase todo o Estado. As tradings buscam o grão que resta nos armazéns das fazendas do norte. "
     "O produtor guarda o restante para entregar depois da virada do ano, quando as fábricas de farelo voltam às compras."),
    ("Crédito rural a juros livres cai mais de 50%",
     "A concessão de crédito rural com juros livres para médios e grandes produtores caiu mais de 50% na safra. "
     "Foram contratados R$ 27,6 bilhões de julho a novembro, com juros elevados e renegociação de dívidas. "
     "Os bancos pedem mais garantias e o produtor usa recursos próprios para comprar insumos."),
    ("Exportação de carne bovina de Mato Grosso soma 70 mil toneladas em novembro",
     "Os frigoríficos de Mato Grosso embarcaram 70 mil toneladas de carne bovina em novembro. "
     "A China comprou mais de metade desse volume no mês. Os frigoríficos do Estado mantêm escalas de abate cheias "
     "e procuram gado pronto nas fazendas de confinamento para cumprir os contratos."),
)
VALORES = (137.66, 138.11, 42.55, 42.94, 145.5, 136.0, 139.0)  # nenhum pode aparecer no que vai ao ar


def rss(k):
    titulo, resumo = NOTICIAS[k]
    link = FEEDS[k][1].replace("/rss", "/materia")
    return (f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><item><title>{titulo}</title><link>{link}</link>'
            f"<description>{resumo}</description><pubDate>Wed, 23 Dec 2026 12:00:00 -0300</pubDate></item></channel></rss>").encode()


def rede(imea="2026-12-18", quantas=3, ptax=True, pregoes=("2026-12-17", "2026-12-18"), erro_imea=False):
    """O Banco Central, o banco do app e os portais em 24/12/2026, com o IMEA parado em 18/12."""
    feeds = {url: k for k, (_, url) in enumerate(FEEDS)}

    def baixar(url, cabecalhos=None, **_):
        if "olinda.bcb.gov.br" in url:
            return json.dumps({"value": [{"cotacaoVenda": 5.4321, "dataHoraCotacao": "2026-12-23 13:00:00"}] if ptax else []}).encode()
        if url in feeds:
            return rss(feeds[url]) if feeds[url] < quantas else b'<rss version="2.0"><channel></channel></rss>'
        if "select=data_publicacao&papel=eq.imea" in url:
            if erro_imea:
                raise RuntimeError("mercado_quotes: HTTP 500")
            return json.dumps([{"data_publicacao": imea}] if imea else []).encode()
        if "cultura=in.(soja,milho)" in url:
            return json.dumps([{"data_publicacao": d, "cultura": "soja", "valor": 137.66} for d in pregoes]).encode()
        if "select=localidade,valor" in url:
            return json.dumps([{"localidade": "Rondonópolis", "valor": 145.5}]).encode()
        if "select=data_publicacao&papel=in." in url:
            return json.dumps([{"data_publicacao": "2026-12-22" if "data_publicacao=lt." in url else "2026-12-23"}]).encode()
        if "mercado_quotes?select=cultura,papel" in url:
            novo = "data_publicacao=eq.2026-12-23" in url
            linhas = [("soja", "imea", "Mato Grosso", 137.66 if novo else 138.11), ("milho", "imea", "Mato Grosso", 42.55 if novo else 42.94),
                      *(("soja", "praca", l, v) for l, v in (("Rondonópolis", 145.5), ("Sorriso", 136.0), ("Sapezal", 139.0)))]
            return json.dumps([{"cultura": c, "papel": p, "localidade": l, "source": "imea", "valor": v, "unidade": "R$/sc"}
                               for c, p, l, v in linhas]).encode()
        raise RuntimeError("HTTP 404")  # as outras fontes opcionais estão fora do ar
    return baixar


def resposta(lista):
    ident = {i["tema"]: i["id"] for i in lista}
    vazios = dict(numero="", rotulo="", numero2="", rotulo2="")
    return {
        "gancho_titulo": "MT já vendeu 99,5% da soja", "gancho_fala": "99,5% da soja de Mato Grosso já foi vendida.",
        "push_titulo": "MT já vendeu 99,5% da soja", "push_corpo": "Crédito a juros livres cai mais de 50% e carne de MT segue para a China.",
        "noticias": [
            {**vazios, "id": ident["soja"], "numero": "99,5%", "rotulo": "DA SAFRA 2025/26 VENDIDA", "titulo1": "Quase toda a soja já tem dono",
             "apoio1": "Produtores de MT venderam a safra", "titulo2": "Vendas passam do ciclo anterior", "apoio2": "Tradings buscam o grão que resta",
             "fala1": "", "fala2": "Segundo o Globo Rural, o ritmo de vendas passa do registrado no mesmo período do ciclo anterior em quase todo "
             "o Estado. As tradings buscam o grão que resta nos armazéns das fazendas do norte, e o produtor guarda o restante para entregar "
             "depois da virada do ano, quando as fábricas de farelo voltam às compras.", "trecho": "Produtores de MT vendem 99,5% da colheita de soja"},
            {**vazios, "id": ident["credito"], "numero": "50%", "rotulo": "MENOS CRÉDITO CONTRATADO", "titulo1": "Crédito a juros livres cai",
             "apoio1": "Queda para médios e grandes produtores", "titulo2": "Bancos pedem mais garantias", "numero2": "R$ 27,6",
             "rotulo2": "BILHÕES CONTRATADOS", "apoio2": "Produtor usa recursos próprios nos insumos",
             "fala1": "O crédito rural com juros livres para médios e grandes produtores caiu mais de 50% na safra, conforme o Canal Rural.",
             "fala2": "Foram contratados R$ 27,6 bilhões de julho a novembro, com juros elevados e renegociação de dívidas. Os bancos pedem mais "
             "garantias, e o produtor usa recursos próprios para comprar insumos.", "trecho": "Crédito rural a juros livres cai mais de 50%"},
            {**vazios, "id": ident["boi"], "titulo1": "Carne de MT segue para fora", "apoio1": "Embarque de 70 mil toneladas em novembro",
             "titulo2": "China leva mais de metade", "apoio2": "Frigoríficos procuram gado pronto",
             "fala1": "Os frigoríficos de Mato Grosso embarcaram 70 mil toneladas de carne bovina em novembro, informa o Compre Rural.",
             "fala2": "A China comprou mais de metade desse volume no mês. Os frigoríficos do Estado mantêm escalas de abate cheias e procuram "
             "gado pronto nas fazendas de confinamento para cumprir os contratos.", "trecho": "embarcaram 70 mil toneladas de carne bovina em novembro"},
        ]}


class SemImea(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta, self.trava = Path(tmp.name) / "dia", Path(tmp.name) / "trava/coleta.sha256"
        self.pasta.mkdir()
        self.historico = Path(tmp.name) / "historico.jsonl"
        self.historico.write_text("", encoding="utf-8")
        for troca in (mock.patch.dict("os.environ", {"SUPABASE_SERVICE_ROLE_KEY": "chave-falsa"}), mock.patch.object(coleta, "FEEDS_PORTAIS", FEEDS)):
            troca.start()
            self.addCleanup(troca.stop)

    def coletar(self, **kw):
        self.log = io.StringIO()
        with mock.patch.object(coleta, "baixar", rede(**kw)), contextlib.redirect_stdout(self.log):
            return coleta.main([str(self.pasta), DIA, "--trava", str(self.trava)])

    def conferir_trava(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return coleta.main(["--conferir", str(self.pasta), "--trava", str(self.trava)])

    def escrever(self, *roteiros):
        self.reprovas = io.StringIO()
        with mock.patch.object(giro, "gemini", Gemini(*roteiros)), contextlib.redirect_stderr(self.reprovas):
            return giro.escrever(self.pasta, DIA, self.historico)

    def conferir_que_nao_ha_imea_no_ar(self):
        self.assertEqual(conferir_episodio.conferir(DIA, self.pasta), "pulso-brasil-2026-12-24-giro-soja")
        episodio = json.loads((self.pasta / "episodio.json").read_text(encoding="utf-8"))
        self.assertEqual([c["id"] for c in episodio["cenas"] if c["id"].startswith("preco")], [])
        self.assertEqual({f["nome"] for f in episodio["fontes"]}, {"Globo Rural", "Canal Rural", "Compre Rural", "Banco Central do Brasil"})
        for nome in ("episodio.json", "dossie.json"):  # a legenda e a fala vão dentro do episodio.json
            texto = (self.pasta / nome).read_text(encoding="utf-8")
            self.assertNotIn("imea", texto.casefold(), nome)
            for valor in VALORES:
                self.assertNotIn(str(valor), texto, nome)
                self.assertNotIn(f"{valor:.2f}".replace(".", ","), texto, nome)

    def test_imea_de_18_12_no_dia_24_12_com_tres_noticias_gera_o_giro_sem_preco(self):
        self.assertEqual(self.coletar(), 0)
        self.assertIn("IMEA de 2026-12-18 é velho demais", self.log.getvalue())
        self.assertFalse((self.pasta / "sem-episodio.txt").exists())  # o workflow leria isto como dia sem vídeo
        self.assertTrue((self.pasta / "fontes/pulso-mercado.json").is_file())  # há praça nova, e mesmo assim nada de preço
        self.assertEqual(self.escrever(resposta(noticias.candidatas(self.pasta, DIA, []))), "gemini", self.reprovas.getvalue())
        self.conferir_que_nao_ha_imea_no_ar()
        self.assertEqual(self.conferir_trava(), 0)

    def test_o_piso_de_palavras_do_giro_sem_preco_passa_na_duracao(self):
        """O piso pedido ao Gemini tem de caber na faixa do episodio.py mesmo com só 7 cenas (3 notícias, sem preço)."""
        minimo, _ = giro.orcamento([])
        roteiro = [["intro", " ".join(["fala"] * minimo), 0.2], *([f"c{k}", "", 0.2] for k in range(5)), ["fecho", giro.FECHO, 0.2]]
        episodio = {"data": DIA, "roteiro": roteiro}
        ep.validar_duracao(episodio, ep.faixa_duracao(episodio))

    def test_praca_nova_na_tabela_de_mercado_nao_vira_preco_sem_o_imea(self):
        """A mesma tabela de mercado, com e sem IMEA novo na coleta: a cena de preço só existe no primeiro caso."""
        self.assertEqual(self.coletar(imea="2026-12-23", pregoes=("2026-12-22", "2026-12-23")), 0)
        self.assertEqual([[p[0] for p in par] for par in giro.pares_do_dia(self.pasta, [], DIA, "soja")], [["soja", "milho"]])
        self.assertEqual(self.coletar(), 0)
        self.assertTrue((self.pasta / "fontes/pulso-mercado.json").is_file())
        self.assertEqual(giro.pares_do_dia(self.pasta, [], DIA, "soja"), [])

    def test_sem_gemini_a_reserva_por_regra_tambem_sai_sem_preco(self):
        self.assertEqual(self.coletar(), 0)
        self.assertEqual(self.escrever(), "regra")
        self.conferir_que_nao_ha_imea_no_ar()

    def test_reserva_com_resumo_curto_usa_o_tempo_que_era_do_preco(self):
        """As três notícias curtas de test_giro só davam 178 palavras sem a cena de preço; o piso é 190."""
        pasta, historico = pasta_do_dia()
        (pasta / "fontes/pulso-imea.json").unlink()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(escrever(pasta, historico, Gemini()), "regra")
        self.assertNotIn("preco1", (pasta / "episodio.json").read_text(encoding="utf-8"))

    def test_reserva_acha_a_noticia_que_abre_mesmo_atras_de_outra_do_mesmo_tema(self):
        """Em 24/12/2026 havia 18 notícias boas e a reserva não saiu: a única com número era a 2ª do tema."""
        itens = [("Agrolink", "Produtores de Mato Grosso seguram a venda da soja", NOTICIAS[0][1]), ("Globo Rural", *NOTICIAS[0]),
                 ("Canal Rural", "Bancos pedem mais garantias no crédito rural", NOTICIAS[1][1]),
                 ("Compre Rural", "Frigoríficos procuram gado pronto em Mato Grosso", NOTICIAS[2][1])]
        pasta, historico = pasta_do_dia(itens)
        lista = noticias.candidatas(pasta, "2026-12-15", [])
        lista.sort(key=lambda i: i["portal"] != "Agrolink")  # a de soja sem número vem antes da que tem
        self.assertEqual(len(lista), 4)
        self.assertIsNone(giro.giro_por_regra(lista, set(), 3))
        with mock.patch.object(giro, "candidatas", lambda *_: lista), contextlib.redirect_stderr(io.StringIO()):
            self.assertIsNone(escrever(pasta, historico, Gemini()))  # com IMEA novo nada muda: quem cobre é o episódio de preço
            (pasta / "fontes/pulso-imea.json").unlink()
            self.assertEqual(escrever(pasta, historico, Gemini()), "regra")

    def rodar_passo_do_roteiro(self, codigo_giro):
        """Roda o passo do workflow como ele está no arquivo, com o código em que o giro saiu."""
        workflow = (giro.ROOT.parents[1] / ".github/workflows/pulso-brasil-diario.yml").read_text(encoding="utf-8")
        passo = next(p for p in re.split(r"\n      - (?=name:|uses:)", workflow) if p.startswith("name: Roteiro do dia"))
        script = textwrap.dedent(passo.split("        run: |\n", 1)[1])
        base = self.pasta.parent
        (base / "bin").mkdir()
        (base / "bin/python").symlink_to(sys.executable)
        ambiente = {"PATH": f"{base / 'bin'}:{os.environ['PATH']}", "RAIZ": str(giro.ROOT), "PASTA": str(self.pasta), "DIA": DIA, "LOGS": str(base),
                    "TRAVA": str(self.trava), "PULSO_HISTORICO": str(self.historico), "CODIGO_GIRO": codigo_giro,
                    "GITHUB_ENV": str(base / "env"), "GITHUB_OUTPUT": str(base / "saida")}
        passou = subprocess.run(["bash", "-eo", "pipefail", "-c", script], env=ambiente, capture_output=True, text=True)
        return passou, (base / "env").read_text(encoding="utf-8")

    def test_workflow_dia_sem_giro_possivel_fica_sem_episodio_e_sem_erro(self):
        self.assertEqual(self.coletar(quantas=2), 0)
        passou, ambiente = self.rodar_passo_do_roteiro("4")
        self.assertEqual(passou.returncode, 0, passou.stderr)
        self.assertIn("SEM_EPISODIO=1", ambiente)
        self.assertIn("IMEA de 2026-12-18 é velho demais", passou.stdout)

    def test_workflow_giro_quebrado_sem_imea_falha_o_job(self):
        self.assertEqual(self.coletar(), 0)
        passou, ambiente = self.rodar_passo_do_roteiro("124")
        self.assertEqual(passou.returncode, 1)
        self.assertIn("O giro quebrou (código 124)", passou.stderr)
        self.assertNotIn("SEM_EPISODIO", ambiente)

    def test_os_testes_rodam_em_pr_que_muda_so_o_workflow_diario(self):
        """Os testes daqui leem o pulso-brasil-diario.yml: mudar só ele também tem de disparar o testes.yml."""
        gatilhos = (giro.ROOT.parents[1] / ".github/workflows/testes.yml").read_text(encoding="utf-8").split("\npermissions:", 1)[0]
        self.assertIn("- '.github/workflows/pulso-brasil-diario.yml'\n", gatilhos)

    def test_sem_tres_noticias_o_dia_fica_sem_episodio_com_o_motivo(self):
        self.assertEqual(self.coletar(quantas=2), 0)
        self.assertIsNone(self.escrever())
        self.assertEqual(escrever_episodio.escrever(self.pasta, DIA, self.historico), "sem-episodio")
        motivo = (self.pasta / "sem-episodio.txt").read_text(encoding="utf-8")
        self.assertIn("IMEA de 2026-12-18 é velho demais para 2026-12-24", motivo)
        self.assertFalse((self.pasta / "episodio.json").exists())
        self.assertEqual(self.conferir_trava(), 0)

    def test_ptax_vazia_continua_sem_episodio(self):
        self.assertEqual(self.coletar(ptax=False), 3)
        self.assertEqual((self.pasta / "sem-episodio.txt").read_text(encoding="utf-8").strip(), "PTAX vazia no Banco Central")
        self.assertFalse(self.trava.exists())

    def test_imea_ausente_ou_com_um_pregao_so_tambem_fica_fora(self):
        for kw in ({"imea": None}, {"imea": "2026-12-23", "pregoes": ("2026-12-23",)}):
            self.assertEqual(self.coletar(**kw), 0, kw)
            self.assertFalse((self.pasta / "fontes/pulso-imea.json").exists(), kw)
            self.assertEqual(self.conferir_trava(), 0)

    def test_erro_de_leitura_do_imea_derruba_a_coleta(self):
        with self.assertRaisesRegex(RuntimeError, "HTTP 500"):
            self.coletar(erro_imea=True)
        self.assertFalse(self.trava.exists())

    def test_coleta_refeita_nao_herda_o_imea_nem_o_motivo_da_anterior(self):
        novo = {"imea": "2026-12-23", "pregoes": ("2026-12-22", "2026-12-23")}
        self.assertEqual(self.coletar(**novo), 0)
        self.assertTrue((self.pasta / "fontes/pulso-imea.json").is_file())
        self.assertEqual(self.coletar(), 0)
        self.assertFalse((self.pasta / "fontes/pulso-imea.json").exists())
        self.assertTrue((self.pasta / "sem-imea.txt").is_file())
        self.assertEqual(self.coletar(**novo), 0)
        self.assertFalse((self.pasta / "sem-imea.txt").exists())

    def test_ninguem_cria_o_arquivo_do_imea_depois_da_coleta(self):
        self.assertEqual(self.coletar(), 0)
        (self.pasta / "fontes/pulso-imea.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "arquivo novo em fontes/.*pulso-imea.json"):
            self.conferir_trava()


if __name__ == "__main__":
    unittest.main()
