"""Faixa de 60–90 s do episódio diário (dono, 03/12/2026) e a estimativa pelas palavras antes da voz."""
import json
from pathlib import Path
import tempfile
import unittest

from episodio import _portal_falado, conferir_quentinha, estimar_duracao, faixa_duracao, palavras_faladas, validar_duracao
from gates.g_forma import checar as checar_formato

VIDEO = dict(width=1080, height=1920, avg_frame_rate='30/1', r_frame_rate='30/1')


def episodio(palavras, data='2026-12-04'):
    metade = palavras // 2
    return {'data': data, 'roteiro': [['a', ' '.join(['soja'] * metade), 0.15],
                                      ['b', ' '.join(['milho'] * (palavras - metade)), 0.15]]}


class Duracao(unittest.TestCase):
    def test_formato_60_a_90_s_desde_04_12(self):
        ep = dict(legenda_instagram='Legenda', cenas=[{'tipo': 'fecho_app'}], data='2026-12-04')
        self.assertEqual(checar_formato(VIDEO, 60, -14, -1, ep), [])
        self.assertEqual(checar_formato(VIDEO, 90, -14, -1, ep), [])
        self.assertEqual(checar_formato(VIDEO, 48, -14, -1, ep), ['duração 48.00 s fora de 60–90 s'])
        self.assertEqual(checar_formato(VIDEO, 91, -14, -1, ep), ['duração 91.00 s fora de 60–90 s'])
        # Exemplo e episódios antigos seguem na faixa em que foram feitos.
        self.assertEqual(checar_formato(VIDEO, 48, -14, -1, dict(ep, data='2026-12-03')), [])
        self.assertEqual(checar_formato(VIDEO, 48, -14, -1, dict(ep, data=None)), [])

    def test_estimativa_pelas_palavras(self):
        # 1 s de cauda + 0,3 s de pausa: o exemplo de 24/11 (137 palavras) saiu com 48 s.
        self.assertAlmostEqual(estimar_duracao(episodio(137)), 47.06, places=1)
        # Número conta pelo lado falado.
        self.assertEqual(palavras_faladas({'roteiro': [['a', '*{4,2%|quatro vírgula dois por cento}*', 0]]}), 5)

    def test_reprova_fora_da_faixa_antes_da_voz(self):
        faixa = faixa_duracao(episodio(210))
        self.assertEqual(faixa, (60, 90))
        validar_duracao(episodio(210), faixa)
        with self.assertRaisesRegex(ValueError, r'137 palavras faladas dão ~47 s.*fala 194–239 palavras'):
            validar_duracao(episodio(137), faixa)
        with self.assertRaisesRegex(ValueError, 'palavras faladas dão ~85 s'):
            validar_duracao(episodio(250), faixa)
        self.assertIsNone(faixa_duracao(episodio(137, data='2026-12-03')))

    def test_noticia_quentinha(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / 'fontes').mkdir()
            (pasta / 'fontes/portais-agro.json').write_text(json.dumps({'itens': [
                {'portal': 'Canal Rural', 'titulo': 'Dólar fecha em queda com fluxo externo',
                 'resumo': 'Moeda recuou 1%.', 'publicado_em': '2026-12-03'},
                {'portal': 'Agência Brasil', 'titulo': 'Notícia velha', 'resumo': '', 'publicado_em': '2026-11-30'}]}))
            ep = {'data': '2026-12-04', 'roteiro': [['a', 'Segundo o Canal Rural, o dólar caiu.', 0.15]]}
            cita = {'afirmacoes': [{'snapshot': 'fontes/portais-agro.json',
                                    'trecho_literal': 'Dólar fecha em queda com fluxo externo'}]}
            self.assertEqual(conferir_quentinha(ep, cita, pasta), [])
            # Sem afirmação, ou com a notícia velha, ou sem o portal na fala: reprova.
            self.assertRegex(conferir_quentinha(ep, {}, pasta)[0], 'notícia quentinha: há 1 notícia')
            velha = {'afirmacoes': [{'snapshot': 'fontes/portais-agro.json', 'trecho_literal': 'Notícia velha'}]}
            self.assertEqual(len(conferir_quentinha(ep, velha, pasta)), 1)
            calado = dict(ep, roteiro=[['a', 'O dólar caiu.', 0.15]])
            self.assertEqual(len(conferir_quentinha(calado, cita, pasta)), 1)
            # Trecho curto ("Dólar") casaria com qualquer notícia: não conta.
            curto = {'afirmacoes': [{'snapshot': 'fontes/portais-agro.json', 'trecho_literal': 'Dólar fecha'}]}
            self.assertEqual(len(conferir_quentinha(ep, curto, pasta)), 1)
            # Sem notícia quente nas fontes, não exige nada.
            self.assertEqual(conferir_quentinha(dict(ep, data='2026-12-10'), {}, pasta), [])

    def test_noticia_quentinha_com_fonte_em_host(self):
        # pulso-noticias grava a fonte como host do link (coletar_dados.coletar_noticias); a fala diz o nome.
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / 'fontes').mkdir()
            (pasta / 'fontes/pulso-noticias.json').write_text(json.dumps({'artigos': [
                {'titulo': 'Exportação de soja bate recorde', 'fonte': 'agenciabrasil.ebc.com.br',
                 'publicado_em': '2026-12-04'},
                {'titulo': 'Milho firme no porto', 'fonte': 'www.canalrural.com.br', 'publicado_em': '2026-12-03'}]}))
            ep = {'data': '2026-12-04', 'roteiro': [['a', 'Segundo a Agência Brasil, a exportação bateu recorde.', 0.15]]}
            cita = {'afirmacoes': [{'snapshot': 'fontes/pulso-noticias.json',
                                    'trecho_literal': 'Exportação de soja bate recorde'}]}
            self.assertEqual(conferir_quentinha(ep, cita, pasta), [])
            canal = {'afirmacoes': [{'snapshot': 'fontes/pulso-noticias.json', 'trecho_literal': 'Milho firme no porto'}]}
            self.assertEqual(conferir_quentinha(dict(ep, roteiro=[['a', 'Segundo o Canal Rural, o milho firmou.', 0]]),
                                                canal, pasta), [])
            # Portal errado na fala continua reprovando.
            self.assertEqual(len(conferir_quentinha(dict(ep, roteiro=[['a', 'Segundo o Canal Rural, recorde.', 0]]),
                                                    cita, pasta)), 1)

    def test_marca_do_portal(self):
        # Feed com seção (FEEDS_PORTAIS "Marca · Seção"): a fala diz só a marca.
        self.assertTrue(_portal_falado('Canal Rural · Economia', 'segundo o canal rural, o dólar caiu.'))
        self.assertTrue(_portal_falado('Agência Brasil · Economia', 'segundo a agência brasil, subiu.'))
        self.assertFalse(_portal_falado('Canal Rural · Economia', 'a economia do campo subiu.'))
        # "&" falado como "e".
        self.assertTrue(_portal_falado('Safras & Mercado', 'segundo a safras e mercado, a soja subiu.'))
        self.assertTrue(_portal_falado('Notícias Agrícolas', 'no notícias agrícolas, o milho firmou.'))
        # A marca vem depois de quem atribui: "plantar mais soja" não cita o Mais Soja.
        self.assertFalse(_portal_falado('Mais Soja', 'vale plantar mais soja este ano.'))
        self.assertTrue(_portal_falado('Mais Soja', 'segundo o mais soja, a lavoura sofre.'))
        # Rótulo genérico do host (economia.uol.com.br) não vira marca.
        self.assertTrue(_portal_falado('economia.uol.com.br', 'o dólar caiu.'))
        self.assertTrue(_portal_falado('globorural.globo.com', 'segundo a globo rural, o boi subiu.'))
        # Rótulo genérico do host não casa com palavra comum da fala.
        self.assertFalse(_portal_falado('agro.estadao.com.br', 'o agronegócio de mt cresceu.'))
        self.assertTrue(_portal_falado('agro.estadao.com.br', 'segundo o estadão, cresceu.'))
        self.assertFalse(_portal_falado('canal rural', 'o canal ruralista falou.'))
        # Host sem marca útil (g1.globo.com): basta o trecho literal no dossiê.
        self.assertTrue(_portal_falado('g1.globo.com', 'o dólar caiu.'))


if __name__ == '__main__':
    unittest.main()
