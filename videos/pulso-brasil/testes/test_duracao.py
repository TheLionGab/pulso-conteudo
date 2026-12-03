"""Faixa de 60–90 s do episódio diário (dono, 03/12/2026) e a estimativa pelas palavras antes da voz."""
import unittest

from episodio import estimar_duracao, faixa_duracao, palavras_faladas, validar_duracao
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


if __name__ == '__main__':
    unittest.main()
