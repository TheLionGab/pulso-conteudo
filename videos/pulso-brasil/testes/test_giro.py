"""Giro do dia: seleção das notícias, montagem, conferência contra o portal e reservas. Sem rede: o Gemini é trocado."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "diario"), str(ROOT / "gates"), str(ROOT)]
import episodio as ep
import escrever_giro as giro
import g_repeticao
import noticias
import registrar_historico
from fala_numeros import marcar

DIA = "2026-12-15"
NOTICIAS = [
    ("Globo Rural", "Produtores de MT vendem 99,5% da colheita de soja do ciclo 2025/26",
     "Produtores de soja de Mato Grosso venderam 99,54% da safra 2025/26. O ritmo de vendas passa do registrado no "
     "mesmo período do ciclo anterior em quase todo o Estado, segundo o Imea."),
    ("Canal Rural", "Crédito rural a juros livres cai mais de 50%",
     "A concessão de crédito rural com juros livres para médios e grandes produtores caiu mais de 50% na safra. "
     "Foram contratados R$ 27,6 bilhões de julho a novembro, com juros elevados e renegociação de dívidas."),
    ("Compre Rural", "Exportação de carne bovina de Mato Grosso soma 70 mil toneladas em novembro",
     "Os frigoríficos de Mato Grosso embarcaram 70 mil toneladas de carne bovina em novembro. "
     "A China comprou mais de metade desse volume no mês."),
]


def preco(valor, antes):
    return {"imea": {"Mato Grosso": {"imea": {"valor": valor, "data": "2026-12-14", "unidade": "R$",
                                              "anterior": {"valor": antes, "data": "2026-12-11"}}}}}


def pasta_do_dia(itens=NOTICIAS, publicado="2026-12-15"):
    pasta = Path(tempfile.mkdtemp())
    (pasta / "fontes").mkdir()

    def gravar(nome, dado):
        (pasta / "fontes" / nome).write_text(json.dumps(dado, ensure_ascii=False), encoding="utf-8")

    gravar("portais-agro.json", {"itens": [
        {"portal": portal, "titulo": titulo, "resumo": resumo, "publicado_em": publicado,
         "url": f"https://exemplo.com.br/{k}", "relevancia": 5, "mt": True, "assuntos": [], "repercussao": 0}
        for k, (portal, titulo, resumo) in enumerate(itens)]})
    gravar("bcb-ptax.json", {"value": [{"cotacaoVenda": 5.4321, "dataHoraCotacao": "2026-12-14 13:00:00"}]})
    gravar("pulso-imea.json", {"imea_mt": {"soja": {"2026-12-11": 138.11, "2026-12-14": 137.66}}})  # IMEA novo na coleta
    gravar("pulso-mercado.json", {"data": "2026-12-14",
                                  "mercado": {"soja": preco(137.66, 138.11), "milho": preco(42.55, 42.94)}})
    historico = pasta / "historico.jsonl"
    historico.write_text(json.dumps({"data": "2026-12-14", "pauta_id": "milho-pracas-mt-1412",
                                     "tema": "Preço do milho entre praças", "titulo": "R$ 7,20 separam o milho",
                                     "numeros_chave": []}) + "\n", encoding="utf-8")
    return pasta, historico


def resposta(lista):
    """O que o Gemini devolve, com os ids da lista que ele recebeu."""
    ident = {i["tema"]: i["id"] for i in lista}
    textos = [
        dict(id=ident["soja"], titulo1="Quase toda a soja já tem dono", titulo2="Vendas passam do ciclo anterior",
             numero="99,5%", rotulo="DA SAFRA 2025/26 VENDIDA", numero2="", rotulo2="", apoio1="Produtores de MT venderam 99,54% da safra",
             apoio2="Ritmo passa do ciclo anterior",
             fala1="Os produtores de Mato Grosso já venderam 99,5% da colheita de soja do ciclo 2025/26, segundo o Globo Rural.",
             fala2="Segundo o Globo Rural, o ritmo de vendas passa do registrado no mesmo período do ciclo anterior em quase todo o Estado, de acordo com o Imea.",
             trecho="Produtores de MT vendem 99,5% da colheita de soja"),
        dict(id=ident["credito"], titulo1="Crédito a juros livres cai", titulo2="Juro alto segura a contratação",
             numero="50%", rotulo="MENOS CRÉDITO CONTRATADO", numero2="R$ 27,6", rotulo2="BILHÕES CONTRATADOS", apoio1="Queda passa de 50% para médios e grandes",
             apoio2="Dívidas em renegociação também pesam",
             fala1="O crédito rural com juros livres para médios e grandes produtores caiu mais de 50%, conforme o Canal Rural.",
             fala2="Foram contratados R$ 27,6 bilhões de julho a novembro, com juros elevados e renegociação de dívidas dos médios e grandes produtores.",
             trecho="Crédito rural a juros livres cai mais de 50%"),
        dict(id=ident["boi"], titulo1="Carne de MT segue para fora", titulo2="China leva mais de metade", numero="",
             rotulo="", numero2="", rotulo2="", apoio1="Frigoríficos embarcaram 70 mil toneladas em novembro",
             apoio2="China comprou mais de metade",
             fala1="Os frigoríficos de Mato Grosso embarcaram 70 mil toneladas de carne bovina em novembro, informa o Compre Rural.",
             fala2="A China comprou mais de metade desse volume de carne bovina embarcado pelos frigoríficos do Estado no mês de novembro.",
             trecho="embarcaram 70 mil toneladas de carne bovina em novembro"),
    ]
    return {"gancho_titulo": "MT já vendeu 99,5% da soja", "gancho_fala": "99,5% da soja de Mato Grosso já foi vendida.",
            "push_titulo": "MT já vendeu 99,5% da soja",
            "push_corpo": "Crédito a juros livres cai mais de 50% e carne de MT segue para a China.", "noticias": textos}


class Gemini:
    """Troca a API: devolve os roteiros na ordem; o conferidor de fatos não acha problema."""

    def __init__(self, *roteiros):
        self.roteiros, self.prompts = list(roteiros), []

    def __call__(self, prompt, esquema, temperatura):
        if esquema is giro.ESQUEMA_PROBLEMAS:
            return {"problemas": []}
        self.prompts.append(prompt)
        if not self.roteiros:
            raise giro.SemGemini("teste: acabaram as respostas")
        return self.roteiros.pop(0)


def escrever(pasta, historico, api):
    with mock.patch.object(giro, "gemini", api):
        return giro.escrever(pasta, DIA, historico)


class Escrever(unittest.TestCase):
    def setUp(self):
        self.pasta, self.historico = pasta_do_dia()
        self.lista = noticias.candidatas(self.pasta, DIA, [])

    def episodio(self):
        return json.loads((self.pasta / "episodio.json").read_text(encoding="utf-8"))

    def test_gemini_vira_giro_que_passa_em_todos_os_gates(self):
        self.assertEqual(escrever(self.pasta, self.historico, Gemini(resposta(self.lista))), "gemini")
        e = self.episodio()
        self.assertEqual([n["tema"] for n in e["noticias"]], ["soja", "credito", "boi"])
        self.assertTrue(e["pauta_id"].startswith("giro-soja-") and e["pauta_id"].endswith("-1512"))
        self.assertIn("preco1", [c["id"] for c in e["cenas"]])
        self.assertEqual((self.pasta / "roteiro-origem.txt").read_text().strip(), "gemini")

    def test_abertura_e_o_fato_da_primeira_noticia(self):
        escrever(self.pasta, self.historico, Gemini(resposta(self.lista)))
        e = self.episodio()
        self.assertEqual([c["id"] for c in e["cenas"]][:3], ["intro", "n1_detalhe", "n2_fato"])
        self.assertEqual(e["noticias"][0]["cenas"], ["n1_detalhe", "intro"])
        cores = [i["cor"] for c in e["cenas"] if c["id"] == "preco1" for i in c["itens"]]
        self.assertEqual(cores, ["vermelho", "vermelho"])

    def test_numero_do_gancho_nao_volta_e_milhao_tem_unidade(self):
        ruim = resposta(self.lista)
        ruim["noticias"][0]["titulo2"] = "99,5% já vendidos"
        ruim["noticias"][1]["apoio2"] = "Contratação chega a 27,6 bilhões"
        api = Gemini(ruim, resposta(self.lista))
        self.assertEqual(escrever(self.pasta, self.historico, api), "gemini")
        self.assertIn("repete o número do gancho", api.prompts[1])
        self.assertIn("sem unidade", api.prompts[1])
        self.assertIsNone(giro.SEM_UNIDADE.search("R$ 27,6 bilhões e 85,3 milhões de hectares"))

    def test_detalhe_mostra_o_numero_da_fala_em_grande(self):
        self.assertEqual(escrever(self.pasta, self.historico, Gemini(resposta(self.lista))), "gemini")
        telas = {c["id"]: c for c in self.episodio()["cenas"]}
        self.assertEqual((telas["n2_detalhe"]["itens"][0]["numero"], telas["n2_detalhe"]["itens"][0]["cor"]), ("R$ 27,6", "neutro"))
        self.assertNotIn("numero", telas["n3_detalhe"]["itens"][0])

    def test_numero2_vazio_fora_da_fala_ou_longo_demais_volta(self):
        for numero2, motivo in (("", "a fala2 diz 'R$ 27,6 BILHÕES'"), ("50%", "não é dito na fala2"), ("R$ 27,6 bilhões", "passa de 9")):
            ruim = resposta(self.lista)
            ruim["noticias"][1]["numero2"] = numero2
            self.assertIn(motivo, " | ".join(giro.problemas_de_forma(ruim, self.lista, [])), numero2)

    def test_tela_e_fala_com_o_mesmo_grau_de_certeza(self):
        fala = "Santos deve receber a maior parte: 1,676 milhão de toneladas. O resto já chegou ao porto."
        for tela, passa in (("Santos recebe a maior parte", False), ("Santos deve receber a maior parte", True),
                            ("1,676 MILHÃO DE T EM SANTOS", False), ("1,676 MILHÃO DE T PREVISTO", True),
                            ("Resto deve chegar ao porto", False), ("Resto já chegou ao porto", True), ("Adubo na semana", True)):
            self.assertEqual(not giro.certeza_diferente(tela, fala), passa, tela)
        self.assertFalse(giro.certeza_diferente("6,506 MILHÕES DE T AGENDADAS", "O Brasil agendou 6,506 milhões de toneladas."))
        for fato in ("Juro baixo estimula o plantio", "Projeto de lei muda o crédito", "Na agenda de 2026, o crédito soma R$ 5 bi",
                     "A agenda do governo", "Agenda da semana tem leilão"):
            self.assertIsNone(giro.INCERTO.search(fato), fato)
        self.assertTrue(giro.INCERTO.search("Brasil agenda embarque de 6 milhões de toneladas"))

    def test_certeza_de_outra_ideia_na_mesma_frase_nao_conta(self):
        mista = "A venda da soja chega a 99,5%, e a colheita pode acelerar."
        for tela, fala, passa in (("Soja vendida: 99,5%", mista, True), ("Venda da soja pode chegar a 99,5%", mista, False),
                                  ("Colheita pode acelerar", mista, True),
                                  ("Preço da soja sobe", "O preço da soja sobe e deve continuar subindo.", True),
                                  ("Preço da soja em Santos sobe", "O preço da soja em Santos e Paranaguá deve subir.", False),
                                  ("Milho cai 5%", "A previsão é que a soja suba, e o milho caia 5%.", False),
                                  ("Soja sobe 5%", "A soja sobe 5%, segundo a previsão do Imea.", False),
                                  ("Soja sobe 5% na previsão", "A soja sobe 5%, segundo a previsão do Imea.", True)):
            self.assertEqual(not giro.certeza_diferente(tela, fala), passa, (tela, fala))

    def test_previsao_que_vira_fato_na_manchete_volta(self):
        ruim = resposta(self.lista)
        ruim["noticias"][2].update(fala2="A China deve comprar mais de metade desse volume.", titulo2="China compra mais de metade",
                                   apoio2="China deve comprar mais de metade")
        certezas = [e for e in giro.problemas_de_forma(ruim, self.lista, []) if "grau de certeza" in e]
        self.assertEqual([e.split(":")[0] for e in certezas], ["notícia 3 titulo2"])

    def test_reserva_por_regra_leva_o_numero_do_detalhe(self):
        pronto = giro.giro_por_regra(self.lista, set(), 3)
        credito = next(n for n in pronto["noticias"] if n["_tema"] == "credito")
        self.assertEqual((credito["numero2"], credito["rotulo2"].split(" · ")[0]), ("R$ 27,6", "BILHÕES"))

    def test_numero_inventado_volta_para_o_gemini_com_o_motivo(self):
        ruim = resposta(self.lista)
        ruim["noticias"][0]["fala2"] = ("Segundo o Globo Rural, o ritmo de vendas deve chegar a 99,9% até o fim deste mês"
                                        " em quase todo o Estado.")
        ruim["noticias"][0].update(numero2="99,9%", rotulo2="DEVE SER VENDIDO NO MÊS")
        api = Gemini(ruim, resposta(self.lista))
        self.assertEqual(escrever(self.pasta, self.historico, api), "gemini")
        self.assertEqual(len(api.prompts), 2)
        self.assertIn("REPROVADA", api.prompts[1])
        self.assertIn("número 99,9 não está", api.prompts[1])

    def test_gancho_sem_valor_volta_com_motivo_que_o_modelo_entende(self):
        # 28/12/2026: 8 de 9 tentativas caíram com "o 1º *{…}*", marcação interna que o pedido nunca mostra.
        for gancho in ("Em 2027 a soja de Mato Grosso muda de dono.", "A soja de Mato Grosso já foi vendida quase toda, 99,5% dela."):
            ruim = resposta(self.lista)
            ruim["gancho_fala"] = gancho
            api = Gemini(ruim, resposta(self.lista))
            self.assertEqual(escrever(self.pasta, self.historico, api), "gemini")
            self.assertIn("até a 5ª palavra, um número com %, R$", api.prompts[1])
            self.assertIn(gancho, api.prompts[1])
            self.assertNotIn("*{", api.prompts[1])

    def test_pedido_diz_quais_noticias_podem_abrir(self):
        ids = {i["tema"]: i["id"] for i in self.lista}
        linha = giro.quem_abre(self.lista, {"boi"})
        self.assertIn(f"{ids['soja']} (99,5%; 99,54%)", linha)
        self.assertIn(f"{ids['credito']} (50%; R$ 27,6 bilhões)", linha)
        self.assertNotIn("70 mil", linha)  # tema que abriu os últimos dias
        sem_valor = [{"id": "x", "tema": "soja", "titulo": "Safra de 2027 tem 7 usinas novas", "resumo": "Começa em 12/01."}]
        self.assertEqual(giro.quem_abre(sem_valor, set()), "")
        api = Gemini(resposta(self.lista))
        escrever(self.pasta, self.historico, api)
        self.assertIn("Só estas podem ser a 1ª", api.prompts[0])

    def test_falas_curtas_voltam_com_o_tamanho_de_cada_uma(self):
        ruim = resposta(self.lista)
        for n in ruim["noticias"]:
            n["fala2"] = " ".join(n["fala2"].split()[:12]) + "."
        erros = giro.problemas_de_forma(ruim, self.lista, [])
        minimo, maximo = giro.orcamento([])
        erro = next(e for e in erros if e.startswith("falas: somam"))
        alvo = int(erro.split("com cerca de ")[1].split()[0])
        ditas = giro.palavras_de(marcar(ruim["gancho_fala"]))
        self.assertTrue(minimo <= ditas + 5 * alvo <= maximo, erro)

    def test_sem_gemini_a_reserva_por_regra_assume(self):
        self.assertEqual(escrever(self.pasta, self.historico, Gemini()), "regra")
        self.assertEqual(self.episodio()["formato"], "giro")
        self.assertEqual((self.pasta / "roteiro-origem.txt").read_text().strip(), "regra")

    def test_poucos_temas_nao_gera_giro(self):
        pasta, historico = pasta_do_dia(NOTICIAS[:2])
        self.assertIsNone(escrever(pasta, historico, Gemini()))
        self.assertFalse((pasta / "episodio.json").exists())

    def test_preco_do_mesmo_pregao_nao_volta(self):
        mercado = json.loads((self.pasta / "fontes/pulso-mercado.json").read_text())
        self.assertEqual(len(giro.cenas_de_preco(mercado, [], DIA, "soja")), 1)
        ontem = [{"data": "2026-12-14", "numeros_chave": [giro.chave_imea(137.66, "2026-12-14")]}]
        self.assertEqual(giro.cenas_de_preco(mercado, ontem, DIA, "soja"), [])

    def test_fala_do_preco_diz_o_sentido_certo(self):
        par = [("soja", 137.66, "2026-12-14", 138.11, "2026-12-11"), ("milho", 43.0, "2026-12-14", 42.94, "2026-12-11")]
        self.assertIn("A saca da soja caiu e a saca do milho subiu", giro.fala_de_preco(par, True))


class Conferir(unittest.TestCase):
    """conferir_giro e validar_giro reprovam o que o texto do portal não sustenta."""

    def setUp(self):
        self.pasta, historico = pasta_do_dia()
        origem = escrever(self.pasta, historico, Gemini(resposta(noticias.candidatas(self.pasta, DIA, []))))
        self.assertEqual(origem, "gemini")
        self.e = json.loads((self.pasta / "episodio.json").read_text(encoding="utf-8"))
        self.d = json.loads((self.pasta / "dossie.json").read_text(encoding="utf-8"))

    def erros(self, e):
        return " | ".join(ep.conferir_giro(e, self.d, self.pasta))

    def trocar_fala(self, cena, texto):
        e = copy.deepcopy(self.e)
        for trecho in e["roteiro"]:
            if trecho[0] == cena:
                trecho[1] = marcar(texto)
        return e

    def test_giro_bom_passa(self):
        self.assertEqual(self.erros(self.e), "")
        ep.validar_giro(self.e)

    def test_numero_fora_da_noticia(self):
        self.assertIn("número 88", self.erros(self.trocar_fala("n2_detalhe", "Foram contratados 88% a menos.")))

    def test_numero_por_extenso_fora_da_noticia(self):
        self.assertIn("'trinta'", self.erros(self.trocar_fala("n2_detalhe", "A queda dura trinta dias.")))

    def test_nome_proprio_fora_da_noticia(self):
        self.assertIn("'Sorriso'", self.erros(self.trocar_fala("n2_detalhe", "A queda foi forte em Sorriso e região.")))

    def test_portal_nao_dito(self):
        self.assertIn("não diz o portal Canal Rural",
                      self.erros(self.trocar_fala("n2_fato", "O crédito caiu mais de 50% na safra.")))

    def test_noticia_que_nao_esta_na_coleta(self):
        e = copy.deepcopy(self.e)
        e["noticias"][0]["url"] = "https://outro.com.br/x"
        self.assertIn("não está em portais-agro.json", self.erros(e))

    def test_noticia_velha(self):
        e = copy.deepcopy(self.e)
        e["data"] = "2026-12-19"
        self.assertIn("só entra notícia de até 2 dias", self.erros(e))

    def test_forma(self):
        def reprova(mudar, motivo):
            e = copy.deepcopy(self.e)
            mudar(e)
            with self.assertRaisesRegex(ValueError, motivo):
                ep.validar_giro(e)

        reprova(lambda e: e["noticias"].pop(), "2 notícia")
        reprova(lambda e: e["noticias"][1].update(tema="soja"), "mesmo tema")
        reprova(lambda e: e["roteiro"][0].__setitem__(1, "uma palavra " * 9), "abertura com 18 palavras")
        reprova(lambda e: e.update(pauta_id="soja-giro-1512"), "pauta_id")

    def test_episodio_comum_continua_nas_regras_antigas(self):
        e = copy.deepcopy(self.e)
        del e["formato"]
        # sem a notícia do crédito, nenhuma das 3 primeiras cenas tem R$: a regra 4 antiga reprova
        e["cenas"] = [c for c in e["cenas"] if not c["id"].startswith("n2_")]
        with self.assertRaises(ValueError):
            ep.validar_forma(e)


class Repeticao(unittest.TestCase):
    def test_noticia_dada_nao_volta_em_7_dias(self):
        pasta, historico = pasta_do_dia()
        escrever(pasta, historico, Gemini(resposta(noticias.candidatas(pasta, DIA, []))))
        self.assertTrue(registrar_historico.registrar(pasta / "episodio.json", historico, DIA))
        publicados = [json.loads(linha) for linha in historico.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(publicados[-1]["noticias"]), 3)
        self.assertEqual(noticias.candidatas(pasta, "2026-12-16", publicados), [])
        amanha = {"data": "2026-12-16", "pauta_id": "giro-frete-x-1612", "tema": "Giro de 16/12", "titulo": "Outro",
                  "numeros_chave": [], "noticias": [publicados[-1]["noticias"][1]]}
        with self.assertRaisesRegex(ValueError, "notícia já dada em 2026-12-15"):
            g_repeticao.checar(amanha, publicados)


if __name__ == "__main__":
    unittest.main()
