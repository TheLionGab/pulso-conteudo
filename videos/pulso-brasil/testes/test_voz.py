"""audio/voz.py sem rede e sem voz paga: ElevenLabs é sempre um dublê (urlopen/sintetizar trocados por mock)."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from urllib.error import HTTPError, URLError
import wave

from audio import voz
from gates.g_voz import CANON

ROOT = Path(__file__).resolve().parents[1]
EPISODIO = json.loads((ROOT / 'exemplos/2026-11-24-dolar-soja/episodio.json').read_text())
PCM = b'\x01\x00' * 2400  # 0,1 s de áudio mono 16 bits


def gravar_wav(destino, params=(1, 2, 24000, 0, 'NONE', 'not compressed'), quadros=b'\x01\x00' * 100):
    with wave.open(str(destino), 'wb') as w:
        w.setparams(params)
        w.writeframes(quadros)


class Resposta:
    """O que urlopen devolve: gerenciador de contexto com read() e headers."""
    def __init__(self, corpo=PCM, request_id='req-1'):
        self.corpo, self.headers = corpo, {'request-id': request_id}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return self.corpo


class CacheValido(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.tmp, ignore_errors=True))

    def test_wav_mono_16_bits_24khz_com_audio_vale(self):
        gravar_wav(self.tmp / 'a.wav')
        self.assertTrue(voz.cache_valido(self.tmp / 'a.wav'))

    def test_ausente_vazio_e_corrompido_nao_valem(self):
        self.assertFalse(voz.cache_valido(self.tmp / 'nao-existe.wav'))
        gravar_wav(self.tmp / 'vazio.wav', quadros=b'')
        self.assertFalse(voz.cache_valido(self.tmp / 'vazio.wav'))
        (self.tmp / 'lixo.wav').write_bytes(b'isto nao e um wav')
        self.assertFalse(voz.cache_valido(self.tmp / 'lixo.wav'))
        (self.tmp / 'zero.wav').write_bytes(b'')
        self.assertFalse(voz.cache_valido(self.tmp / 'zero.wav'))

    def test_wav_cortado_no_meio_nao_vale(self):
        gravar_wav(self.tmp / 'inteiro.wav')
        bruto = (self.tmp / 'inteiro.wav').read_bytes()
        (self.tmp / 'cortado.wav').write_bytes(bruto[:-50])  # cabeçalho promete mais quadros do que o arquivo tem
        self.assertFalse(voz.cache_valido(self.tmp / 'cortado.wav'))

    def test_formato_diferente_do_canonico_nao_vale(self):
        for nome, params in (('estereo', (2, 2, 24000, 0, 'NONE', 'not compressed')),
                             ('16k', (1, 2, 16000, 0, 'NONE', 'not compressed')),
                             ('8bits', (1, 1, 24000, 0, 'NONE', 'not compressed'))):
            with self.subTest(nome):
                gravar_wav(self.tmp / f'{nome}.wav', params, quadros=b'\x01\x00' * 100)
                self.assertFalse(voz.cache_valido(self.tmp / f'{nome}.wav'))


class Pronuncia(unittest.TestCase):
    def test_troca_a_sigla_inteira_so_no_texto_enviado(self):
        self.assertEqual(voz.pronunciar('A PTAX fechou em alta. PTAX, de novo.'), 'A petax fechou em alta. petax, de novo.')

    def test_sigla_dentro_de_outra_palavra_nao_muda(self):
        for fala in ('PTAXES', 'XPTAX', 'PTAX2', 'a_PTAX'):
            with self.subTest(fala):
                self.assertEqual(voz.pronunciar(fala), fala)

    def test_texto_sem_sigla_fica_igual(self):
        self.assertEqual(voz.pronunciar('O dólar subiu.'), 'O dólar subiu.')


class Sintetizar(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.tmp, ignore_errors=True))
        self.destino = self.tmp / 'seg.wav'
        env = mock.patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop('PULSO_VOZ_SEED', None)

    def chamar(self, resposta=None, anteriores=(), efeito=None):
        with mock.patch.object(voz, 'urlopen', side_effect=efeito, return_value=resposta or Resposta()) as urlopen:
            id_pedido = voz.sintetizar('Olá, mundo.', 'chave-de-teste', self.destino, list(anteriores))
        return id_pedido, urlopen

    def test_pedido_usa_a_voz_o_modelo_os_ajustes_e_a_seed_oficiais(self):
        id_pedido, urlopen = self.chamar()
        pedido = urlopen.call_args.args[0]
        self.assertIn(CANON['voz'], pedido.full_url)
        self.assertIn('output_format=pcm_24000', pedido.full_url)
        self.assertEqual(pedido.get_header('Xi-api-key'), 'chave-de-teste')
        corpo = json.loads(pedido.data)
        self.assertEqual(corpo, {'text': 'Olá, mundo.', 'model_id': CANON['modelo'], 'language_code': 'pt',
                                 'voice_settings': CANON['ajustes'], 'seed': CANON['seed']})
        self.assertEqual(urlopen.call_args.kwargs['timeout'], 180)
        self.assertEqual(id_pedido, 'req-1')

    def test_grava_wav_valido_e_nao_deixa_temporario(self):
        self.chamar()
        self.assertTrue(voz.cache_valido(self.destino))
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ['seg.wav'])

    def test_falha_ao_gravar_nao_deixa_temporario_nem_destino(self):
        with mock.patch.object(Path, 'replace', side_effect=OSError('disco')):
            with self.assertRaises(OSError):
                self.chamar()
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_seed_da_nova_tentativa_vem_do_ambiente(self):
        os.environ['PULSO_VOZ_SEED'] = '777'
        _, urlopen = self.chamar()
        self.assertEqual(json.loads(urlopen.call_args.args[0].data)['seed'], 777)
        os.environ['PULSO_VOZ_SEED'] = ''
        _, urlopen = self.chamar()
        self.assertEqual(json.loads(urlopen.call_args.args[0].data)['seed'], CANON['seed'])

    def test_manda_so_os_tres_ultimos_ids_anteriores(self):
        _, urlopen = self.chamar(anteriores=['a', 'b', 'c', 'd'])
        self.assertEqual(json.loads(urlopen.call_args.args[0].data)['previous_request_ids'], ['b', 'c', 'd'])
        _, urlopen = self.chamar(anteriores=[])
        self.assertNotIn('previous_request_ids', json.loads(urlopen.call_args.args[0].data))

    def test_http_erro_vira_mensagem_curta_sem_a_chave(self):
        erro = HTTPError('u', 401, 'x', {}, mock.Mock(read=lambda: ('detalhe ' * 100).encode()))
        self.addCleanup(erro.close)
        with self.assertRaises(ValueError) as ctx:
            self.chamar(efeito=erro)
        msg = str(ctx.exception)
        self.assertTrue(msg.startswith('ElevenLabs: HTTP 401 detalhe'))
        self.assertEqual(len(msg), len('ElevenLabs: HTTP 401 ') + 200)
        self.assertNotIn('chave-de-teste', msg)
        self.assertFalse(self.destino.exists())

    def test_rede_fora_ou_tempo_esgotado_vira_indisponivel(self):
        for efeito in (URLError('sem rede'), TimeoutError()):
            with self.subTest(type(efeito).__name__), self.assertRaisesRegex(ValueError, 'indisponível'):
                self.chamar(efeito=efeito)
        self.assertFalse(self.destino.exists())

    def test_audio_vazio_ou_truncado_e_recusado_sem_gravar(self):
        for corpo in (b'', b'\x01\x00\x02'):
            with self.subTest(len(corpo)), self.assertRaisesRegex(ValueError, 'vazio ou truncado'):
                self.chamar(resposta=Resposta(corpo))
        self.assertFalse(self.destino.exists())

    def test_resposta_sem_request_id_devolve_none(self):
        resposta = Resposta()
        resposta.headers = {}
        id_pedido, _ = self.chamar(resposta=resposta)
        self.assertIsNone(id_pedido)


class Gerar(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.tmp, ignore_errors=True))
        self.cache, self.destino = self.tmp / 'cache', self.tmp / 'audio'
        self.cache.mkdir()
        _, self.arquivos = voz.arquivos_do_cache(EPISODIO['roteiro'], self.cache)
        env = mock.patch.dict(os.environ, {'ELEVENLABS_API_KEY': 'chave-de-teste'})
        env.start()
        self.addCleanup(env.stop)

    def encher_cache(self, quais=None):
        for arq in (self.arquivos if quais is None else quais):
            gravar_wav(arq)

    def test_cache_completo_nao_chama_a_voz_e_escreve_sintese_com_hashes(self):
        self.encher_cache()
        with mock.patch.object(voz, 'sintetizar') as sintetizar:
            voz.gerar(EPISODIO, self.destino, self.cache)
        sintetizar.assert_not_called()
        sintese = json.loads((self.destino / 'sintese.json').read_text())
        self.assertEqual(sintese['segmentos'], len(EPISODIO['roteiro']))
        for campo in CANON:
            self.assertEqual(sintese[campo], CANON[campo])
        esperados = [hashlib.sha256((self.destino / 'segs' / f'seg_{i:03d}.wav').read_bytes()).hexdigest()
                     for i in range(len(self.arquivos))]
        self.assertEqual(sintese['segmentos_sha256'], esperados)
        roteiro_sha = hashlib.sha256(json.dumps(EPISODIO['roteiro'], ensure_ascii=False).encode()).hexdigest()
        self.assertEqual(sintese['roteiro_sha256'], roteiro_sha)

    def test_resposta_sem_id_nao_entra_na_cadeia_de_ids(self):
        chamadas = []

        def falso(fala, chave, destino, anteriores):
            chamadas.append(list(anteriores))
            gravar_wav(destino)
            return None if len(chamadas) == 1 else f'id-{len(chamadas)}'

        with mock.patch.object(voz, 'sintetizar', side_effect=falso):
            voz.gerar(EPISODIO, self.destino, self.cache)
        self.assertEqual(chamadas[:3], [[], [], ['id-2']])

    def test_sintese_reprovada_pelo_gate_para_antes_de_gravar(self):
        self.encher_cache()
        with mock.patch.object(voz, 'checar', side_effect=ValueError('gate')):
            with self.assertRaisesRegex(ValueError, 'gate'):
                voz.gerar(EPISODIO, self.destino, self.cache)
        self.assertFalse((self.destino / 'sintese.json').exists())

    def test_sintetiza_so_o_que_falta_encadeando_os_ids(self):
        self.encher_cache(self.arquivos[2:])  # faltam os 2 primeiros
        chamadas = []

        def falso(fala, chave, destino, anteriores):
            chamadas.append((chave, destino, list(anteriores)))
            gravar_wav(destino)
            return f'id-{len(chamadas)}'

        with mock.patch.object(voz, 'sintetizar', side_effect=falso):
            voz.gerar(EPISODIO, self.destino, self.cache)
        self.assertEqual([c[1] for c in chamadas], self.arquivos[:2])
        self.assertEqual([c[2] for c in chamadas], [[], ['id-1']])
        self.assertEqual({c[0] for c in chamadas}, {'chave-de-teste'})
        self.assertEqual(len(list((self.destino / 'segs').glob('seg_*.wav'))), len(self.arquivos))

    def test_cache_incompleto_sem_chave_para_antes_de_gastar(self):
        for chave in ('', '   '):
            os.environ['ELEVENLABS_API_KEY'] = chave
            with self.subTest(repr(chave)), mock.patch.object(voz, 'sintetizar') as sintetizar:
                with self.assertRaisesRegex(ValueError, r'Cache incompleto \(\d+ trecho\(s\)\) e ELEVENLABS_API_KEY ausente'):
                    voz.gerar(EPISODIO, self.destino, self.cache)
                sintetizar.assert_not_called()
        self.assertFalse((self.destino / 'sintese.json').exists())

    def test_teto_de_caracteres_novos_para_antes_de_chamar_a_voz(self):
        with mock.patch.object(voz, 'TETO', 5), mock.patch.object(voz, 'sintetizar') as sintetizar:
            with self.assertRaisesRegex(ValueError, r'passam do teto de 5 \(PULSO_ELEVEN_TETO\)'):
                voz.gerar(EPISODIO, self.destino, self.cache)
        sintetizar.assert_not_called()

    def test_teto_conta_so_o_que_falta_e_vale_igual_ao_limite(self):
        self.encher_cache(self.arquivos[1:])
        falas, _ = voz.arquivos_do_cache(EPISODIO['roteiro'], self.cache)
        novos = len(falas[0])

        def falso(fala, chave, destino, anteriores):
            gravar_wav(destino)

        with mock.patch.object(voz, 'TETO', novos), mock.patch.object(voz, 'sintetizar', side_effect=falso):
            voz.gerar(EPISODIO, self.destino, self.cache)  # exatamente no teto: passa
        self.assertTrue((self.destino / 'sintese.json').exists())
        (self.destino / 'sintese.json').unlink()
        self.arquivos[0].unlink()
        with mock.patch.object(voz, 'TETO', novos - 1), mock.patch.object(voz, 'sintetizar'):
            with self.assertRaisesRegex(ValueError, 'teto'):
                voz.gerar(EPISODIO, self.destino, self.cache)

    def test_cache_corrompido_conta_como_faltando(self):
        self.encher_cache()
        self.arquivos[1].write_bytes(b'lixo')
        refeitos = []

        def falso(fala, chave, destino, anteriores):
            refeitos.append(destino)
            gravar_wav(destino)

        with mock.patch.object(voz, 'sintetizar', side_effect=falso):
            voz.gerar(EPISODIO, self.destino, self.cache)
        self.assertEqual(refeitos, [self.arquivos[1]])

    def test_falha_da_voz_no_meio_nao_escreve_sintese(self):
        with mock.patch.object(voz, 'sintetizar', side_effect=ValueError('ElevenLabs: HTTP 500 x')):
            with self.assertRaisesRegex(ValueError, 'HTTP 500'):
                voz.gerar(EPISODIO, self.destino, self.cache)
        self.assertFalse((self.destino / 'sintese.json').exists())

    def test_pronuncia_vai_so_para_a_voz_e_a_chave_do_cache_inclui_o_canon(self):
        episodio = json.loads(json.dumps(EPISODIO))
        episodio['roteiro'][0] = [episodio['roteiro'][0][0], 'A PTAX fechou em alta.', episodio['roteiro'][0][2]]
        falas, arquivos = voz.arquivos_do_cache(episodio['roteiro'], self.cache)
        self.assertIn('petax', falas[0])
        self.assertNotIn('PTAX', falas[0])
        prefixo = json.dumps(CANON, sort_keys=True) + '\n'
        self.assertEqual(arquivos[0].name, hashlib.sha256((prefixo + falas[0]).encode()).hexdigest() + '.wav')


if __name__ == '__main__':
    unittest.main()
