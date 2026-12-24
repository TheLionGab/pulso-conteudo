import gzip
import unittest

from test_coleta import RSS_TESTE, coleta


class PortaisGzip(unittest.TestCase):
    # 02/12/2026: o Globo Rural responde em gzip mesmo sem Accept-Encoding.
    def test_feed_em_gzip_e_lido_como_o_texto(self):
        self.assertEqual(list(coleta._itens_feed(gzip.compress(RSS_TESTE))), list(coleta._itens_feed(RSS_TESTE)))

    def test_gzip_que_abre_acima_do_teto_e_recusado(self):
        bomba = gzip.compress(b' ' * (coleta.PORTAIS_BYTES_MAX + 10))
        with self.assertRaisesRegex(coleta.SemFonte, 'fora do formato'):
            list(coleta._itens_feed(bomba))

    def test_globo_rural_na_lista_fechada(self):
        self.assertIn(('Globo Rural', 'https://globorural.globo.com/rss/globorural/'), coleta.FEEDS_PORTAIS)


if __name__ == '__main__':
    unittest.main()
