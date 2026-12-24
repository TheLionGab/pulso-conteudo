"""Mais portais, corpo da matéria, número com escala, fecho sem Pro, takes novos e chave só no passo do giro (15/12/2026)."""
import copy
import json
import re
import unittest
from unittest import mock

from test_coleta import LER_MATERIA_REAL, coleta
from test_giro import DIA, NOTICIAS, ROOT, Gemini, ep, escrever, giro, noticias, pasta_do_dia, resposta

MILHO = ("Notícias Agrícolas", "Milho de Mato Grosso sobe 2% na semana",
         "O preço do milho em Mato Grosso subiu 2% na semana com a procura das usinas e dos confinamentos do Estado.")

PAGINA = """<html><body><nav><p>Assine já e receba tudo sobre soja, milho e boi no seu e-mail todos os dias.</p></nav>
<article><div class="corpo"><p>A colheita de soja em Mato Grosso chegou a 12% da área,<br>segundo o levantamento semanal do Imea.</p>
<p>Foto: divulgação</p>
<p>Leia também: veja como a colheita de soja avança em outros estados do país nesta safra.</p>
<p>No mesmo período do ano passado, o índice era de 8%, e a chuva segurou as máquinas no norte do Estado.</p></div></article>
<aside><p>Outra matéria qualquer, que fala de futebol e não tem nada a ver com o assunto desta página aqui.</p></aside></body></html>"""


class Resposta:
    def __init__(self, corpo, url):
        self.corpo, self.url, self.headers = corpo, url, self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def geturl(self):
        return self.url

    def get_content_charset(self):
        return None

    def read(self, *a):
        return self.corpo


class CorpoDaMateria(unittest.TestCase):
    ITEM = {"url": "https://www.a.test/x", "host": "a.test", "titulo": "Colheita de soja chega a 12% em Mato Grosso"}

    def ler(self, url):
        with mock.patch.object(coleta, "urlopen", return_value=Resposta(PAGINA.encode(), url)):
            return LER_MATERIA_REAL(self.ITEM)

    def test_so_os_paragrafos_da_materia(self):
        texto = self.ler("https://www.a.test/x")
        self.assertTrue(texto.startswith("A colheita de soja em Mato Grosso chegou a 12% da área"), texto)
        self.assertIn("8%", texto)
        for fora in ("Assine", "Foto", "Leia também", "futebol"):
            self.assertNotIn(fora, texto)

    def test_outro_site_ou_outro_assunto_nao_vale(self):
        self.assertEqual(self.ler("https://b.test/x"), "")
        self.assertEqual(coleta._corpo_da_materia(PAGINA, "Dólar fecha em alta com fala do Fed"), "")

    def test_pagina_com_marcas_sem_fim_e_abandonada(self):
        with self.assertRaisesRegex(ValueError, "marcas demais"):
            coleta._corpo_da_materia("<div>" * 50_000 + PAGINA, self.ITEM["titulo"])

    def test_completa_so_o_resumo_curto_e_pagina_ruim_nao_derruba(self):
        longo = "x" * coleta.MATERIA_RESUMO_CURTO
        itens = [{"resumo": r, "relevancia": n, "mt": False, "url": u} for n, (r, u) in
                 enumerate([("curto", "cai"), ("curto", "boa"), (longo, "longa")])]

        def ler(item):
            if item["url"] == "cai":
                raise OSError("fora do ar")
            return "Texto da matéria em Mato Grosso."

        self.assertEqual(coleta.completar_resumos(itens, ler), 2)
        self.assertEqual([i["resumo"] for i in itens], ["curto", "Texto da matéria em Mato Grosso.", longo])
        self.assertEqual((itens[1]["resumo_de"], itens[1]["mt"], "resumo_de" in itens[0]), ("matéria", True, False))


class Escala(unittest.TestCase):
    def setUp(self):
        self.pasta, historico = pasta_do_dia()
        escrever(self.pasta, historico, Gemini(resposta(noticias.candidatas(self.pasta, DIA, []))))
        self.e = json.loads((self.pasta / "episodio.json").read_text(encoding="utf-8"))
        self.d = json.loads((self.pasta / "dossie.json").read_text(encoding="utf-8"))

    def erros(self, e):
        return " | ".join(ep.conferir_giro(e, self.d, self.pasta))

    def test_bilhao_que_vira_milhao_na_tela_ou_na_fala(self):
        e = copy.deepcopy(self.e)
        next(i for c in e["cenas"] for i in c.get("itens", []) if i.get("numero") == "R$ 27,6")["rotulo"] = "MILHÕES CONTRATADOS NA SAFRA"
        self.assertIn("27,6 MILHÕES", self.erros(e))
        e = copy.deepcopy(self.e)
        trecho = next(t for t in e["roteiro"] if t[0] == "n2_detalhe")
        trecho[1] = trecho[1].replace("bilhões", "milhões")
        self.assertNotEqual(trecho[1], dict(map(lambda t: (t[0], t[1]), self.e["roteiro"]))["n2_detalhe"])
        self.assertIn("milhões", self.erros(e))

    def test_escala_sem_quantidade_vale_so_se_o_portal_usa_a_mesma(self):
        for escala, passa in (("bilhões", True), ("milhões", False)):
            e = copy.deepcopy(self.e)
            next(c for c in e["cenas"] if c["id"] == "n2_detalhe")["titulo"] = f"Crédito soma {escala} na safra"
            self.assertEqual(self.erros(e) == "", passa, self.erros(e))

    def test_mesmo_valor_escrito_de_dois_jeitos(self):
        self.assertEqual(set(ep.valores_com_escala("70 mil toneladas")), set(ep.valores_com_escala("70.000 toneladas")))
        self.assertNotEqual(set(ep.valores_com_escala("R$ 27,6 bi")), set(ep.valores_com_escala("R$ 27,6 milhões")))

    def test_escala_por_extenso(self):
        self.assertEqual(ep.escalas_faladas("três milhões de toneladas"), {("três", 10**6)})
        self.assertEqual(ep.escalas_faladas("um bilhão e cerca de mil"), {("um", 10**9), ("", 10**3)})
        self.assertEqual(ep.escalas_faladas("um volume menor, 70 mil toneladas"), set())


class Previsao(unittest.TestCase):
    def test_o_que_ainda_pode_acontecer_nao_vira_fato_na_tela(self):
        def ainda(numero, titulo, resumo=""):
            return giro.ainda_nao_aconteceu(numero, {"titulo": titulo, "resumo": resumo})

        self.assertTrue(ainda("5%", "Colheita pode atingir recorde de 5% da área", "Há possibilidade de alcançar 5% das lavouras."))
        self.assertTrue(ainda("6,506", "Brasil deve importar 6,506 milhões de toneladas", "Foi agendada a importação de 6,506 milhões."))
        self.assertFalse(ainda("50%", "Vendas de soja superam 50% da safra prevista"))
        self.assertFalse(ainda("2%", "Preço deve subir 2%", "Na semana, o preço subiu 2% em Sorriso."))
        self.assertFalse(ainda("5%", "Área pode subir 15% e custo 7,5%"))

    def test_rotulo_sem_a_ressalva_volta_para_o_gemini(self):
        pasta, _ = pasta_do_dia([("Globo Rural", "Produtores de MT podem vender 99,5% da colheita de soja do ciclo 2025/26", "Frase."), *NOTICIAS[1:]])
        lista = noticias.candidatas(pasta, DIA, [])
        r = resposta(lista)
        self.assertIn("a tela dá como feito", " ".join(giro.problemas_de_forma(r, lista, [])))
        r["noticias"][0]["rotulo"] = "DA SAFRA PODE SER VENDIDA"
        self.assertNotIn("a tela dá como feito", " ".join(giro.problemas_de_forma(r, lista, [])))


    def test_reserva_nao_mostra_nem_abre_com_numero_previsto(self):
        previsto = ("Globo Rural", "Produtores de MT podem vender 99,5% da soja neste ciclo", "O levantamento da semana mostra o movimento no campo.")
        pasta, historico = pasta_do_dia([previsto, *NOTICIAS[1:]])
        self.assertEqual(escrever(pasta, historico, Gemini()), "regra")
        episodio = json.loads((pasta / "episodio.json").read_text(encoding="utf-8"))
        self.assertNotIn("99,5%", [c.get("numero") for c in episodio["cenas"]])
        self.assertNotIn("99,5%", episodio["roteiro"][0][1])
        self.assertIn("soja", [n["tema"] for n in episodio["noticias"]])


class RespostaForaDoEsquema(unittest.TestCase):
    def setUp(self):
        self.pasta, self.historico = pasta_do_dia()
        self.boa = resposta(noticias.candidatas(self.pasta, DIA, []))

    def test_nulo_lista_ou_campo_vazio_gasta_a_tentativa_e_segue(self):
        sem_campo = copy.deepcopy(self.boa)
        sem_campo["noticias"][0]["fala1"] = None
        for ruim in (None, [], "texto", {"noticias": None}, {"noticias": [None] * 3}, sem_campo):
            api = Gemini(ruim, copy.deepcopy(self.boa))
            self.assertEqual(escrever(self.pasta, self.historico, api), "gemini", ruim)
            self.assertEqual(len(api.prompts), 2)

    def test_o_erro_de_duas_tentativas_atras_continua_no_pedido(self):
        longo, inventado = copy.deepcopy(self.boa), copy.deepcopy(self.boa)
        longo["gancho_fala"] = "99,5% da soja de Mato Grosso já foi vendida pelos produtores do Estado neste ano."
        inventado["noticias"][0]["fala2"] = ("Segundo o Globo Rural, o ritmo de vendas deve chegar a 99,9% até o fim deste mês"
                                             " em quase todo o Estado.")
        inventado["noticias"][0].update(numero2="99,9%", rotulo2="DEVE SER VENDIDO NO MÊS")
        api = Gemini(longo, inventado, copy.deepcopy(self.boa))
        self.assertEqual(escrever(self.pasta, self.historico, api), "gemini")
        self.assertNotIn("mais antigas", api.prompts[1])
        ultimo, antigas = api.prompts[2].split("Erros de tentativas mais antigas")
        self.assertIn("número 99,9", ultimo)
        self.assertIn("gancho_fala: lida em voz alta", antigas)

    def test_sem_a_conferencia_dos_fatos_o_roteiro_nao_passa(self):
        for ruim in (None, [], {}, {"problemas": None}):
            api = Gemini(*(copy.deepcopy(self.boa) for _ in range(giro.TENTATIVAS)))

            def falso(prompt, esquema, temperatura, ruim=ruim, api=api):
                return ruim if esquema is giro.ESQUEMA_PROBLEMAS else api(prompt, esquema, temperatura)

            self.assertEqual(escrever(self.pasta, self.historico, falso), "regra", ruim)
            self.assertEqual(len(api.prompts), giro.TENTATIVAS)


class VariosPortais(unittest.TestCase):
    def test_um_portal_nao_enche_a_lista(self):
        titulos = ["Soja de Mato Grosso sobe 3% com a China", "Arroba do boi reage 4% nos frigoríficos", "Diesel fica 2% mais barato nos postos",
                   "Cotação do milho avança 5% no porto", "Juros do crédito rural recuam 1%", "Pluma de algodão embarca 5 milhões"]
        resumo = "O levantamento do Imea em Mato Grosso traz o número da semana, que muda a conta do produtor neste mês."
        for portais, total in ((["Globo Rural"] * 6, noticias.POR_PORTAL), (["Globo Rural", "Canal Rural"] * 3, 6)):
            pasta, _ = pasta_do_dia([(p, t, resumo) for p, t in zip(portais, titulos)])
            self.assertEqual(len(noticias.candidatas(pasta, DIA, [])), total)

    def test_evento_de_gente_importante_nao_e_noticia_para_o_produtor(self):
        for titulo in ("Posse da diretoria da Famato reúne produtores de soja", "Autoridades prestigiam produtores de soja"):
            self.assertTrue(noticias.INSTITUCIONAL.search(titulo), titulo)

    def na_lista(self, titulo, resumo):
        pasta, _ = pasta_do_dia([*NOTICIAS, ("Agrolink", titulo, resumo)])
        lista = [i["titulo"] for i in noticias.candidatas(pasta, DIA, [])]
        self.assertGreaterEqual(len(lista), len(NOTICIAS), titulo)
        return titulo in lista

    def test_morte_de_pessoa_nao_entra_na_lista(self):
        """Em 24/12/2026 um obituário teve a maior nota do dia, com o tema insumo."""
        resumo = ("O empresário atuava no mercado de insumos e fertilizantes em Mato Grosso, com 40 anos de trabalho no setor. "
                  "A família comunicou a notícia nas redes sociais nesta quarta-feira.")
        for titulo, fim in (("Morre Fulano de Tal, aos 83 anos", ""), ("Morre pioneiro da soja em Mato Grosso", ""),
                            ("Pioneiro dos fertilizantes em Mato Grosso morre aos 83 anos", ""),
                            ("Produtor de soja morre em acidente com colheitadeira em Mato Grosso", ""),
                            ("Ex-ministro que abriu o crédito rural morre em Brasília", ""),
                            ("Morte de pioneiro dos fertilizantes em Mato Grosso", ""), ("Luto no agro: insumos perdem pioneiro em Mato Grosso", ""),
                            ("Morte do ex-ministro da Agricultura deixa legado na soja", ""), ("Agro de Mato Grosso: morre pioneiro da soja", ""),
                            ("Morre, em Cuiabá, pioneiro da soja", ""), ("Raio mata trabalhador rural em fazenda de soja em Mato Grosso", ""),
                            ("Dois trabalhadores morrem soterrados em silo de soja em Mato Grosso", ""),
                            ("Produtor rural é morto a tiros em fazenda de soja em Mato Grosso", ""),
                            ("Acidente na BR-163 mata caminhoneiro que levava soja em Mato Grosso", ""),
                            ("Acidente com carreta de soja deixa dois mortos na BR-163 em Mato Grosso", ""),
                            ("Fertilizantes: setor se despede de pioneiro em Mato Grosso", " Ele morreu na quarta-feira (23), aos 83 anos."),
                            ("Fertilizantes: setor se despede de pioneiro em Mato Grosso", " O velório será em Cuiabá.")):
            self.assertFalse(self.na_lista(titulo, resumo + fim), titulo + fim)

    def test_perda_no_campo_e_heranca_continuam_sendo_noticia(self):
        """A palavra "morte" não basta: gado, lavoura, dívida e seguro são notícia para o produtor."""
        raio = "A descarga matou 30 animais em uma fazenda de Mato Grosso. O pecuarista que perdeu gado deve avisar a defesa sanitária, porque cada boi que morreu precisa de registro."
        for titulo, resumo in (
                ("Gado morre após queda de raio em Mato Grosso", raio), ("Morre gado de frio em Mato Grosso", raio),
                ("Boi morre de frio e pecuaristas de Mato Grosso calculam prejuízo", raio), ("Pecuarista relata que boi morreu após raio em Mato Grosso", raio),
                ("Raio mata 30 bois de pecuarista em Mato Grosso", raio), ("Pecuarista perde 80 cabeças: boiada morre de frio em Mato Grosso", raio),
                ("Rebanho de bois morreu após intoxicação em Mato Grosso", raio),
                ("Lavoura de soja morre com a seca em Mato Grosso", "A falta de chuva matou parte da lavoura de soja no norte de Mato Grosso, e o produtor avalia replantar."),
                ("Pesquisador explica por que a soja morre antes da hora em Mato Grosso", "Fungos de solo atacam a raiz da soja, e o produtor de Mato Grosso perde parte da safra."),
                ("Morte súbita da soja avança em lavouras de Mato Grosso", "A doença reduz a produtividade da soja e preocupa produtores de Mato Grosso nesta safra."),
                ("Dívidas rurais: como fica o crédito em Mato Grosso", "Projeto permite que herdeiros de produtor falecido renegociem dívidas de crédito rural em Mato Grosso."),
                ("Seguro rural cobre falecimento do produtor e quita dívida em Mato Grosso", "O seguro rural paga o saldo do crédito em caso de morte do titular.")):
            self.assertTrue(self.na_lista(titulo, resumo), titulo)

    def test_quatro_noticias_com_quatro_temas(self):
        lista = [{"id": f"n{k}", "tema": t, "portal": p} for k, (t, p) in
                 enumerate([("soja", "A"), ("boi", "A"), ("credito", "B"), ("milho", "B"), ("milho", "C")])]
        self.assertEqual(giro.quantas_noticias(lista), 4)
        self.assertEqual(giro.portais_possiveis(lista, 4), 3)
        self.assertEqual(giro.quantas_noticias(lista[:3]), 3)

    def test_roteiro_de_um_portal_so_volta_quando_havia_outros(self):
        globo = [("Globo Rural", t, r) for _, t, r in NOTICIAS]
        pasta, _ = pasta_do_dia([*globo, *NOTICIAS[1:]])
        with mock.patch.object(noticias, "PARECIDO", 2):  # as cópias de outro portal ficam na lista
            lista = noticias.candidatas(pasta, DIA, [])
        so_globo = {i["tema"]: i["id"] for i in lista if i["portal"] == "Globo Rural"}
        r = resposta(lista)
        for n, tema in zip(r["noticias"], ("soja", "credito", "boi")):
            n["id"] = so_globo[tema]
        self.assertIn("use portais diferentes", " ".join(giro.problemas_de_forma(r, lista, [])))

    def test_reserva_prefere_portais_diferentes(self):
        item = {"publicado_em": DIA, "resumo": "O levantamento da semana mostra o movimento no campo."}
        lista = [{**item, "id": f"n{k}", "tema": t, "portal": p, "titulo": titulo} for k, (t, p, titulo) in enumerate([
            ("soja", "Globo Rural", "Soja sobe 3% em Mato Grosso com a China"),
            ("boi", "Globo Rural", "Boi sobe 2% em Mato Grosso nesta semana"),
            ("boi", "Compre Rural", "Arroba do boi sobe 4% em Mato Grosso"),
            ("credito", "Canal Rural", "Crédito rural cai 5% em Mato Grosso")])]
        pronto = giro.giro_por_regra(lista, set(), 3)
        portais = {i["id"]: i["portal"] for i in lista}
        self.assertEqual(len({portais[n["id"]] for n in pronto["noticias"]}), 3)

    def test_voz_diz_mt_por_extenso_no_nome_do_portal(self):
        self.assertTrue(ep._portal_falado("Cenário MT", ep._norm("segundo o Cenário Mato Grosso")))
        self.assertFalse(ep._portal_falado("Cenário MT", ep._norm("segundo o Globo Rural")))


class FechoParaAssinante(unittest.TestCase):
    def test_giro_nao_anuncia_o_pro(self):
        for itens, esperado in ((NOTICIAS, 3), ([*NOTICIAS, MILHO], 4)):
            pasta, historico = pasta_do_dia(itens)
            self.assertEqual(escrever(pasta, historico, Gemini()), "regra")
            texto = (pasta / "episodio.json").read_text(encoding="utf-8")
            self.assertNotRegex(texto, r"(?i)pulso pro")
            episodio = json.loads(texto)
            self.assertEqual(episodio["cenas"][-1]["selo"], giro.SELO)
            self.assertIn(len(episodio["noticias"]), (3, esperado))

    def test_episodio_de_preco_tambem_nao(self):
        fonte = (ROOT / "diario/escrever_episodio.py").read_text(encoding="utf-8")
        codigo = re.sub(r"#.*", "", fonte)
        self.assertNotRegex(codigo, r"(?i)pulso pro")


class Takes(unittest.TestCase):
    def test_todo_take_do_giro_esta_no_acervo(self):
        manifesto = json.loads((ROOT / "assets/manifest.json").read_text(encoding="utf-8"))
        cultura = json.loads((ROOT / "config/clipes.json").read_text(encoding="utf-8"))["cultura"]
        for tema, takes in giro.CLIPES.items():
            self.assertEqual([t for t in takes if t not in manifesto], [], tema)
            if tema in ("soja", "milho", "boi"):
                self.assertEqual([t for t in takes if cultura.get(t, tema) != tema], [], tema)
        self.assertEqual([t for t in cultura if t not in manifesto], [])

    def clipes(self, itens):
        pasta, historico = pasta_do_dia(itens)
        self.assertEqual(escrever(pasta, historico, Gemini()), "regra")
        e = json.loads((pasta / "episodio.json").read_text(encoding="utf-8"))
        ids = {n["tema"]: n["cenas"] for n in e["noticias"]}
        return e, {tema: {t for c in e["cenas"] if c["id"] in cenas for t in self.takes(c)} for tema, cenas in ids.items()}

    @staticmethod
    def takes(cena):
        return [cena["clipe"], *cena.get("clipes_extra", [])]

    def test_noticia_de_boi_mostra_boi_e_so_ela(self):
        e, por_tema = self.clipes(NOTICIAS)
        self.assertLessEqual(por_tema["boi"], set(giro.CLIPES["boi"]))
        das_outras = {t for c in e["cenas"] for t in self.takes(c)} - por_tema["boi"]
        self.assertFalse(das_outras & set(giro.CLIPES["boi"]))

    def test_cena_longa_troca_de_take_sem_repetir_no_episodio(self):
        e, _ = self.clipes(NOTICIAS)
        todos = [t for c in e["cenas"] for t in self.takes(c)]
        self.assertEqual(len(todos), len(set(todos)))
        preco = [c for c in e["cenas"] if c["id"].startswith("preco")]
        self.assertTrue(preco and all(len(c["clipes_extra"]) == 2 for c in preco))
        self.assertNotIn("clipes_extra", e["cenas"][0])
        self.assertNotIn("clipes_extra", e["cenas"][-1])
        ep.validar(e)
        e["cenas"][1]["clipes_extra"] = [e["cenas"][0]["clipe"]]
        with self.assertRaisesRegex(ValueError, "clipe repetido"):
            ep.validar(e)

    def test_clima_de_seca_nao_mostra_chuva(self):
        for titulo, tema in (("Estiagem em Mato Grosso atrasa 12% do plantio", "seca"),
                             ("Estiagem em Mato Grosso atinge 12% da área sem previsão de chuva", "seca"),
                             ("Chuva demora e 12% da área de Mato Grosso fica sem plantio", "tempo"),
                             ("Chuva de 100 mm em 90 dias preocupa Mato Grosso", "tempo"),
                             ("Chuva forte em Mato Grosso passa de 100 mm na semana", "clima")):
            noticia = ("Canal Rural", titulo, f"{titulo}. O boletim do tempo saiu nesta segunda-feira para todo o Estado.")
            _, por_tema = self.clipes([*NOTICIAS[:2], noticia])
            self.assertLessEqual(por_tema["clima"], set(giro.CLIPES[tema]), titulo)

    def test_so_chuva_afirmada_mostra_chuva(self):
        for titulo in ("Chuva forte passa de 100 mm em Mato Grosso", "Chuva volta a Mato Grosso", "CHUVAS FORTES ATINGEM SORRISO",
                       "Temporal alaga lavouras em MT", "Chuva forte prejudica colheita da soja", "Chuvas chegam a Sorriso",
                       "Chuva de 120 mm alaga lavouras"):
            self.assertTrue(giro.de_chuva(titulo), titulo)
        for titulo in ("Chuva põe fim à seca em Mato Grosso", "Chuva volta após estiagem", "Frente fria chega ao Estado",
                       "Estiagem segue em MT e não há previsão de retorno da chuva", "Sem previsão de chuva, produtor de MT adia plantio",
                       "Chuva não volta a Mato Grosso nesta semana", "Chuva demora a chegar e atrasa plantio da soja",
                       "Chuva tarda e preocupa produtores", "Chuva não veio", "Chuva não dá sinais de volta em MT",
                       "Previsão não indica chuva até o fim do mês", "Chuva escassa preocupa produtor de milho",
                       "Chuvas irregulares atrasam plantio", "Chuvas abaixo da média preocupam produtores",
                       "Chuva deve passar de 100 mm em MT", "Quando a chuva volta a Mato Grosso?", "Produtor à espera de chuva forte",
                       "Mato Grosso registra 0 mm de chuva em outubro", "Mato Grosso tem 5 mm de chuva em 30 dias",
                       "Chuva de 100 mm em 90 dias, pior da série", "Chuva de 150 mm em 6 meses preocupa",
                       "Mato Grosso acumula 80 mm; média é 300 mm", "Chuva cai 40% em Mato Grosso", "Chuva cai pela metade em outubro",
                       "Chuvas atingem 60% da média em MT", "Chuvas voltam a cair de volume", "Chuva volta a falhar em MT","Chuva chega a 10 mm no mês", "Chuva chega ao fim em Mato Grosso",
                       "Alagoas registra calor de 38 graus"):
            self.assertFalse(giro.de_chuva(titulo), titulo)

    def test_nenhum_dia_do_ano_fica_sem_take_nem_mostra_chuva_na_seca(self):
        itens = [(portal, titulo, f"{titulo}. O levantamento saiu nesta segunda-feira para todo o Estado.") for portal, titulo in (
            ("Canal Rural", "Estiagem reduz 12% da safra de soja em Mato Grosso"),
            ("Globo Rural", "Déficit hídrico reduz 12% da produtividade do milho em Mato Grosso"),
            ("Compre Rural", "Tempo seco derruba 12% do preço da arroba do boi em Mato Grosso"),
            ("Notícias Agrícolas", "Estiagem em Mato Grosso continua sem previsão de chuva"))]
        for noticias_do_dia in (itens, itens[:3], itens[1:]):
            pasta, historico = pasta_do_dia(noticias_do_dia)
            historico = giro.ler_historico(historico)
            lista = noticias.candidatas(pasta, DIA, historico)
            texto = giro.giro_por_regra(lista, [], 4)
            self.assertEqual(len(texto["noticias"]), len(noticias_do_dia))
            pares = giro.pares_do_dia(pasta, historico, DIA, "soja")
            self.assertTrue(pares)
            for k in range(366):
                dia = (giro.dt.date(2026, 12, 16) + giro.dt.timedelta(k)).isoformat()
                episodio, _ = giro.montar(pasta, dia, historico, texto, lista, pares)
                todos = [t for c in episodio["cenas"] for t in self.takes(c)]
                self.assertEqual(len(todos), len(set(todos)), dia)
                self.assertFalse(giro.DE_CHUVA & set(todos), dia)

    def test_solo_rachado_so_com_seca_e_mais_nada_de_chuva(self):
        for titulo, seca in (("Tempo seco segue em Mato Grosso", True), ("Falta de chuva atrasa o plantio", True),
                             ("Estiagem segue em MT sem previsão de retorno da chuva", True), ("Chuva põe fim à seca em Mato Grosso", False),
                             ("Chuva cai em MT e encerra período de seca", False), ("Frente fria chega ao Estado", False)):
            self.assertIs(giro.de_seca(titulo), seca, titulo)

    def test_todo_dia_tem_take_mesmo_na_estiagem(self):
        cultura = json.loads((ROOT / "config/clipes.json").read_text(encoding="utf-8"))["cultura"]
        self.assertFalse(giro.DE_CHUVA & {*giro.CLIPES["seca"], *giro.CLIPES["tempo"], *giro.NEUTROS})
        # Os neutros sozinhos cobrem o maior giro: abertura, 2 cenas por notícia (4), 2 de preço e o fecho.
        self.assertGreaterEqual(len(set(giro.NEUTROS) - set(cultura)), 1 + 2 * 4 + 2 + 1)

    def test_soja_na_estiagem_nao_mostra_chuva(self):
        self.assertLessEqual(giro.DE_CHUVA, {t for takes in giro.CLIPES.values() for t in takes})
        self.assertTrue(giro.DE_CHUVA & set(giro.CLIPES["soja"]))
        for titulo in ("Estiagem reduz 12% da safra de soja em Mato Grosso", "Déficit hídrico reduz 12% da safra de soja em Mato Grosso"):
            noticia = ("Canal Rural", titulo, f"{titulo}. O levantamento da soja saiu nesta segunda-feira.")
            e, por_tema = self.clipes([noticia, *NOTICIAS[1:]])
            self.assertIn("soja", por_tema)
            self.assertFalse(giro.DE_CHUVA & {t for c in e["cenas"] for t in self.takes(c)}, titulo)


class ChaveDoGemini(unittest.TestCase):
    def test_so_o_passo_do_giro_recebe_a_chave(self):
        texto = (ROOT.parents[1] / ".github/workflows/pulso-brasil-diario.yml").read_text(encoding="utf-8")
        passos = re.split(r"\n      - (?=name:|uses:)", texto)
        com_chave = [p for p in passos if "secrets.GEMINI_API_KEY" in p]
        self.assertEqual(len(com_chave), 1)
        scripts = set(re.findall(r"diario/(\w+\.(?:py|sh))\"", com_chave[0]))
        self.assertEqual(scripts, {"escrever_giro.py", "redigir.sh"})


if __name__ == "__main__":
    unittest.main()
