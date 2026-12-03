"""Portais do agro (03/12/2026): marca e seção, só assunto do produtor, e as melhores notícias do dia primeiro."""
import datetime as dt
import http.client
import unittest
from unittest import mock

from test_coleta import coleta


class Ctx:
    dia = '2026-12-03'

    def dias_antes(self, n):
        return (dt.date.fromisoformat(self.dia) - dt.timedelta(days=n)).isoformat()


def rss(host, *itens):
    corpo = ''.join(f'<item><title>{t}</title><link>https://{host}/{n}</link><description>{r}</description>'
                    f'<pubDate>{d}</pubDate></item>' for n, (t, r, d) in enumerate(itens))
    return f'<?xml version="1.0"?><rss><channel>{corpo}</channel></rss>'.encode()


HOJE, ONTEM = 'Thu, 03 Dec 2026 09:00:00 -0300', 'Wed, 02 Dec 2026 09:00:00 -0300'
FEEDS = (('Canal Rural · Economia', 'https://a.test/feed'), ('Safras & Mercado', 'https://b.test/feed'))
CORPOS = {
    'https://a.test/feed': rss('a.test',
                               ('Décimo terceiro deve ser pago até sexta', 'Prazo da CLT.', HOJE),
                               ('Soja sobe em Chicago com demanda da China', 'Alta de 1%.', ONTEM),
                               ('Chuva atrasa plantio de soja em Mato Grosso', 'Sorriso e Sinop.', HOJE)),
    'https://b.test/feed': rss('b.test', ('Plantio de soja atrasa com chuva em Mato Grosso', 'Imea.', HOJE),
                               ('Dólar fecha em leve alta', 'Câmbio.', HOJE)),
}


class Ranking(unittest.TestCase):
    def coletar(self, baixar=None):
        with mock.patch.object(coleta, 'baixar', baixar or (lambda url, *a, **k: CORPOS[url])):
            return coleta.coletar_portais(Ctx(), FEEDS)[0]

    def test_marca_secao_assunto_e_ordem(self):
        itens = self.coletar()['itens']
        titulos = [i['titulo'] for i in itens]
        # Fora do negócio do produtor não entra.
        self.assertNotIn('Décimo terceiro deve ser pago até sexta', titulos)
        # Hoje antes de ontem; no mesmo dia, MT e repercussão em outro portal sobem.
        self.assertEqual(titulos[:2], ['Plantio de soja atrasa com chuva em Mato Grosso',
                                       'Chuva atrasa plantio de soja em Mato Grosso'])
        self.assertEqual(titulos[-1], 'Soja sobe em Chicago com demanda da China')
        canal = next(i for i in itens if i['host'] == 'a.test' and i['mt'])
        self.assertEqual((canal['portal'], canal['secao']), ('Canal Rural', 'Economia'))
        self.assertEqual(canal['repercussao'], 1)
        self.assertEqual(canal['assuntos'], ['soja', 'clima', 'safra'])
        safras = next(i for i in itens if i['titulo'].startswith('Dólar'))
        self.assertEqual((safras['portal'], 'secao' in safras, safras['repercussao'], safras['mt']),
                         ('Safras & Mercado', False, 0, False))

    def test_assunto_e_mt_sem_falso_positivo(self):
        # Revisão do PR #42: "importante", "preço da gasolina", "Porto Alegre" e "financiamento imobiliário"
        # não são negócio do produtor; Mato Grosso do Sul e "sinopse" não são MT.
        for fora in ('É importante saber do décimo terceiro', 'Preço da gasolina sobe nos postos',
                     'Porto Alegre recebe evento', 'Financiamento imobiliário cresce'):
            self.assertEqual(coleta._assuntos(fora), [], fora)
        self.assertEqual(coleta._assuntos('Exportações de milho crescem'), ['milho', 'mercado'])
        self.assertEqual(coleta._assuntos('Financiamento rural com juros menores'), ['crédito'])
        self.assertIsNone(coleta.re.search(coleta.MT, 'soja em mato grosso do sul'))
        self.assertIsNone(coleta.re.search(coleta.MT, 'a sinopse do relatório'))
        self.assertIsNotNone(coleta.re.search(coleta.MT, 'plantio em mato grosso avança'))

    def test_teto_de_itens(self):
        with mock.patch.object(coleta, 'PORTAIS_MAX', 2):
            self.assertEqual(len(self.coletar()['itens']), 2)

    def test_feed_cortado_no_meio_e_pulado_sem_derrubar_os_outros(self):
        def baixar(url, *a, **k):
            if url == 'https://a.test/feed':
                raise http.client.IncompleteRead(b'')
            return CORPOS[url]
        dados = self.coletar(baixar)
        self.assertEqual(dados['estado_por_feed']['Canal Rural · Economia'], 'pulado: IncompleteRead')
        self.assertEqual({i['portal'] for i in dados['itens']}, {'Safras & Mercado'})

    def test_baixar_tenta_de_novo_quando_a_resposta_vem_cortada(self):
        chamadas = []

        class Resposta:
            status = 200
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, *a):
                chamadas.append(1)
                if len(chamadas) == 1:
                    raise http.client.IncompleteRead(b'')
                return b'ok'

        with mock.patch.object(coleta, 'urlopen', lambda *a, **k: Resposta()), \
                mock.patch.object(coleta.time, 'sleep', lambda s: None):
            self.assertEqual(coleta.baixar('https://a.test/feed', {}, tentativas=2, espera=0), b'ok')
        self.assertEqual(len(chamadas), 2)


if __name__ == '__main__':
    unittest.main()
