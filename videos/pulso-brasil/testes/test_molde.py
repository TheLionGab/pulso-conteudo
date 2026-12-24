import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from assets.integridade import verificar
from audio.roteiro import parse_validado
from episodio import conferir_derivados, conferir_travas, textos, validar, validar_forma
from gates.g_forma import checar as checar_formato
from gates.g_repeticao import checar as checar_repeticao
from gates.g_voz import checar as checar_voz

ROOT = Path(__file__).resolve().parents[1]
CANON_VOZ = {'provedor': 'elevenlabs', 'modelo': 'eleven_v4', 'voz': 'A0vayB3pXPiiEvllfYw5',
             'ajustes': {'stability': 0.5, 'similarity_boost': 0.75}, 'seed': 4242}


class Molde(unittest.TestCase):
    def test_schema_legenda(self):
        with self.assertRaisesRegex(ValueError, 'legenda_instagram'):
            exemplo = json.loads((ROOT / 'exemplos/2026-11-04-soja.json').read_text())
            validar(dict(exemplo, legenda_instagram='  '))

    def test_roteiro(self):
        self.assertEqual(parse_validado('[c] *{2,5%|dois vírgula cinco por cento}*.'), [
            {'exibe': '2,5%.', 'fala': 'dois vírgula cinco por cento.', 'hl': True, 'cues': ['c']},
        ])
        with self.assertRaisesRegex(ValueError, 'marcação'):
            parse_validado('texto {incompleto')

    def test_voz(self):
        canon = dict(CANON_VOZ)
        self.assertEqual(checar_voz(canon), canon)
        for chave in ('provedor', 'modelo', 'voz', 'ajustes', 'seed'):
            with self.subTest(chave=chave), self.assertRaisesRegex(ValueError, chave):
                checar_voz(dict(canon, **{chave: 'alternativo'}))

    def test_pronuncia_so_na_voz(self):
        from audio.voz import pronunciar
        self.assertEqual(pronunciar('A PTAX foi de cinco. PTAX, hoje.'), 'A petax foi de cinco. petax, hoje.')
        self.assertEqual(pronunciar('PTAXES e XPTAX ficam'), 'PTAXES e XPTAX ficam')

    def test_voz_sem_chave_nao_troca_de_voz(self):
        from audio import voz
        exemplo = json.loads((ROOT / 'exemplos/2026-11-04-soja.json').read_text())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict('os.environ', {'ELEVENLABS_API_KEY': ''}), \
                mock.patch.object(voz, 'sintetizar') as sintetizar:
            with self.assertRaisesRegex(ValueError, 'ELEVENLABS_API_KEY ausente'):
                voz.gerar(exemplo, Path(tmp) / 'audio', Path(tmp) / 'cache')
            sintetizar.assert_not_called()
            self.assertFalse((Path(tmp) / 'audio' / 'sintese.json').exists())

    def test_repeticao(self):
        antigo = dict(data='2026-10-28', tema='El Niño', pauta_id='el-nino-out', titulo='Sinal no Pacífico')
        novo = dict(data='2026-11-15', tema=' EL NINO ', pauta_id='el-nino-nov', titulo='Risco de clima')
        self.assertIsNone(checar_repeticao(novo, [antigo]))
        numeros = [{'numero': '12,50', 'fonte': 'Conab', 'data': '2026-11-20'}]
        publicado = dict(data='2026-11-21', tema='Frete de grãos', pauta_id='a', titulo='Frete hoje', numeros_chave=numeros)
        candidato = dict(data='2026-11-23', tema='Custo rodoviário', pauta_id='b', titulo='Outro título',
                         numeros_chave=[dict(numeros[0], numero=12.5)])
        with self.assertRaisesRegex(ValueError, 'número'):
            checar_repeticao(candidato, [publicado])
        with self.assertRaisesRegex(ValueError, 'tema'):
            checar_repeticao(dict(candidato, tema='FRETE DE GRAOS!', numeros_chave=[]), [publicado])

    def test_repeticao_assunto_dos_ultimos_5_episodios(self):
        def pub(dia, pauta):
            return dict(data=f'2026-11-{dia:02d}', pauta_id=pauta, tema=f'Tema {pauta}', titulo=f'Título {pauta}')
        recentes = [pub(16, 'milho-1611'), pub(17, 'insumos-ureia-1711'), pub(18, 'clima-inmet-1811'), pub(19, 'cambio-1911'),
                    pub(20, 'soja-pracas-mt-2011')]
        novo = dict(data='2026-11-23', pauta_id='soja-pracas-mt-2311', tema='Outro tema', titulo='Outro título', numeros_chave=[])
        with self.assertRaisesRegex(ValueError, "assunto 'soja-pracas-mt'.*2026-11-20"):
            checar_repeticao(novo, recentes)
        self.assertIsNone(checar_repeticao(dict(novo, pauta_id='algodao-pracas-2311'), recentes))
        # Fora dos 5 últimos o assunto pode voltar (o 1º da lista é o 6º mais recente).
        self.assertIsNone(checar_repeticao(dict(novo, pauta_id='milho-2311'), recentes + [pub(21, 'a-2111')]))
        # Episódio publicado depois do dia que se confere não conta como "recente".
        self.assertIsNone(checar_repeticao(dict(novo, data='2026-11-19', pauta_id='soja-pracas-mt-1911'), [recentes[-1]]))

    def test_repeticao_grupo_dos_ultimos_2_episodios(self):
        # 01 e 02/12/2026: tempestade do INMET e chuva na janela de aplicação, slugs diferentes, mesmo assunto.
        ontem = dict(data='2026-12-01', pauta_id='tempestade-inmet-mt-0112', tema='Aviso de tempestade do INMET em Mato Grosso',
                     titulo='Aviso de tempestade')
        hoje = dict(data='2026-12-02', pauta_id='chuva-janela-aplicacao-mt-0212', titulo='Chuva forte na quinta', numeros_chave=[],
                    tema='Previsão de chuva forte e janela de pulverização em Mato Grosso')
        with self.assertRaisesRegex(ValueError, "grupo 'clima'.*2026-12-01"):
            checar_repeticao(hoje, [ontem])
        anteontem = dict(ontem, data='2026-11-30')
        meio = dict(data='2026-12-01', pauta_id='boi-pracas-mt-0112', tema='Boi', titulo='Boi')
        with self.assertRaisesRegex(ValueError, "grupo 'clima'.*2026-11-30"):
            checar_repeticao(hoje, [anteontem, meio])
        # No 3º dia o grupo pode voltar.
        self.assertIsNone(checar_repeticao(hoje, [dict(ontem, data='2026-11-29'), meio, dict(meio, data='2026-11-30',
                                                                                          pauta_id='dolar-semana-3011', tema='Dólar')]))
        # A palavra mais à esquerda manda: dólar contra soja é câmbio, não soja.
        soja = dict(data='2026-12-01', pauta_id='soja-pracas-mt-0112', tema='Soja', titulo='Soja')
        self.assertIsNone(checar_repeticao(dict(hoje, pauta_id='dolar-soja-0212', tema='Dólar e soja'), [soja]))
        with self.assertRaisesRegex(ValueError, "grupo 'soja'"):
            checar_repeticao(dict(hoje, pauta_id='soja-safra-nova-b3-0212', tema='Soja na colheita'), [soja])
        # El Niño não é o mesmo grupo da chuva da semana.
        self.assertIsNone(checar_repeticao(dict(hoje, pauta_id='el-nino-verao-0212', tema='El Niño e o verão'), [ontem]))
        # Palavra inteira: "extensao" não é ENSO, "agregado" não é gado, "custodia" não é custo; plural conta.
        for falso_grupo in ('extensao-rural-mt-0112', 'valor-agregado-mt-0112', 'custodia-graos-0112'):
            with self.subTest(falso_grupo=falso_grupo):
                velho = dict(data='2026-12-01', pauta_id=falso_grupo, tema='Outro', titulo='Outro')
                self.assertIsNone(checar_repeticao(dict(hoje, pauta_id='el-nino-verao-0212', tema='El Niño'), [velho]))
                self.assertIsNone(checar_repeticao(dict(hoje, pauta_id='boi-arroba-0212', tema='Boi'), [velho]))
                self.assertIsNone(checar_repeticao(dict(hoje, pauta_id='custo-hectare-0212', tema='Custo'), [velho]))
        with self.assertRaisesRegex(ValueError, "grupo 'clima'"):
            checar_repeticao(dict(hoje, pauta_id='chuvas-semana-0212'), [ontem])

    def test_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            arquivo = Path(tmp) / 'trilha.wav'
            arquivo.write_bytes(b'abc')
            sha = 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
            self.assertEqual(verificar(arquivo, sha), arquivo)
            arquivo.write_bytes(b'alterado')
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                verificar(arquivo, sha)

    def test_composicao(self):
        root = (ROOT / 'video/src/Root.tsx').read_text()
        self.assertIn('id="PulsoBrasil"', root)
        self.assertEqual(root.count('<Composition'), 1)
        exemplos = sorted((ROOT / 'exemplos').glob('*.json'))
        self.assertEqual(len(exemplos), 2)
        for arquivo in exemplos:
            validar(json.loads(arquivo.read_text()))

    def test_cor_das_cenas_so_vem_da_paleta(self):
        # DESIGN.md: nenhuma cor fora de C (lib.tsx); o chrome.tsx fica de fora pelo desenho do logo.
        for arquivo in ("scenesBR.tsx", "MapaBR.tsx", "PulsoBrasil.tsx"):
            self.assertEqual(re.findall(r"#[0-9A-Fa-f]{6}\b", (ROOT / "video/src" / arquivo).read_text()), [], arquivo)

    def test_schema_numeros_chave(self):
        exemplo = json.loads((ROOT / 'exemplos/2026-11-04-soja.json').read_text())
        with self.assertRaisesRegex(ValueError, 'numeros_chave'):
            validar(dict(exemplo, numeros_chave=[]))

    def _g1(self, pasta, *extra):
        return subprocess.run([sys.executable, '-I', str(ROOT / 'gates/g1_dossie.py'), str(pasta), *extra],
                              capture_output=True, text=True)

    def test_g1_trava_e_numeros_chave(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / 'fontes').mkdir()
            (pasta / 'fontes/f.json').write_text(json.dumps({'a': 10.0, 'b': 8.0}))
            linhas = [dict(id=k, numero=v, json_campo=dict(arquivo='fontes/f.json', caminho=[k]))
                      for k, v in (('a', 10.0), ('b', 8.0))]
            dossie = dict(linhas=linhas, derivados=[dict(id='d', de=['a', 'b'], formula='A - B', valor=2.0)])
            (pasta / 'dossie.json').write_text(json.dumps(dossie))
            ep = dict(numeros_chave=[dict(numero=2.0, fonte='x', data='2026-11-24')])
            (pasta / 'episodio.json').write_text(json.dumps(ep))
            sem_trava = self._g1(pasta)
            self.assertEqual(sem_trava.returncode, 1, sem_trava.stdout)
            self.assertIn('sem trava', sem_trava.stdout)
            self.assertNotIn('fontes_sha256', (pasta / 'dossie.json').read_text())
            self.assertEqual(self._g1(pasta, '--travar').returncode, 0)
            self.assertIn('fontes_sha256', (pasta / 'dossie.json').read_text())
            self.assertEqual(self._g1(pasta).returncode, 0)
            (pasta / 'episodio.json').write_text(json.dumps(dict(numeros_chave=[dict(ep['numeros_chave'][0], numero=3.0)])))
            fora = self._g1(pasta)
            self.assertEqual(fora.returncode, 1)
            self.assertIn('numeros_chave', fora.stdout)
            (pasta / 'episodio.json').write_text(json.dumps(ep))
            (pasta / 'fontes/f.json').write_text(json.dumps({'a': 10.0, 'b': 8.0, 'c': 1}))
            self.assertIn('mudou depois de travado', self._g1(pasta).stdout)

    def test_forma_do_design(self):
        # 01/12/2026: tempestade com cena de soja e dólar no meio e a ação só na 5ª cena.
        ex = json.loads((ROOT / 'exemplos/2026-11-24-dolar-soja/episodio.json').read_text())
        cenas = {c['id']: c for c in ex['cenas']}
        with self.assertRaisesRegex(ValueError, 'regra 4'):
            validar_forma(ex)  # ação na 5ª cena
        # numeros_chave só com o que o vídeo mostra: 4,16 sai como 4,2% e 5,8573 como 5,86.
        bom = dict(ex, cenas=[cenas[i] for i in ('intro', 'acao', 'conta', 'fecho')], numeros_chave=ex['numeros_chave'][:2])
        validar_forma(bom)
        # 02/12/2026 (ensaio): a âncora em numeros_chave repetia a de 01/12 e o g_repeticao matava o episódio.
        with self.assertRaisesRegex(ValueError, 'numeros_chave: 138.66'):
            validar_forma(dict(bom, numeros_chave=ex['numeros_chave'][:3]))
        # O schema aceita "5,86" (texto) e o ponto da série (5,9708 em 23/11) é número mostrado.
        nc = [dict(ex['numeros_chave'][0], numero='5,86'), dict(ex['numeros_chave'][0], numero=5.9708)]
        validar_forma(dict(bom, cenas=[cenas[i] for i in ('intro', 'acao', 'serie', 'fecho')], numeros_chave=nc))
        with self.assertRaisesRegex(ValueError, 'numeros_chave: 5.5686'):
            validar_forma(dict(bom, numeros_chave=[dict(nc[0], numero=5.5686)]))
        # 02/12/2026 (ensaio): "Sábado, 06/12" e "Domingo, 07/12" eram domingo e segunda.
        datado = dict(bom, data='2026-12-02')
        for texto, certo in (('Sábado, 06/12', False), ('domingo, 06/12', True), ('na quinta, dia 3', True),
                             ('na sexta, dia 3', False), ('QUARTA, 02/12/2026', True), ('Na quinta, 10 regiões', True)):
            with self.subTest(texto=texto):
                ep = dict(datado, resumo=texto)
                if certo:
                    validar_forma(ep)
                else:
                    with self.assertRaisesRegex(ValueError, 'dia da semana errado'):
                        validar_forma(ep)
        tempestade = dict(bom, pauta_id='tempestade-inmet-0212', tema='Aviso do INMET em MT',
                          titulo='Tempestade em 61 municípios de MT')
        with self.assertRaisesRegex(ValueError, 'regra 1'):
            validar_forma(tempestade)
        sem_mercado = [dict(c, fonte='INMET · avisos de 02/12') for c in bom['cenas']]
        validar_forma(dict(tempestade, cenas=sem_mercado))
        tres = dict(cenas['pracas'], itens=cenas['pracas']['itens'] * 2)
        with self.assertRaisesRegex(ValueError, 'regra 5'):
            validar_forma(dict(bom, cenas=[cenas['intro'], cenas['acao'], tres, cenas['fecho']]))
        # Capa do Reel (MODELO-INSTAGRAM.md): curta, com movimento, sem órgão nem "boletim".
        capa = dict(bom, data='2026-12-03', cenas=[cenas[i] for i in ('intro', 'pracas', 'conta', 'fecho')],
                    roteiro=[['intro', 'O dólar subiu *{4,2%|quatro vírgula dois por cento}* em uma semana.', 0.15],
                             *[t for t in ex['roteiro'] if t[0] in ('pracas', 'conta', 'fecho')]],
                    numeros_chave=[ex['numeros_chave'][0], *(dict(ex['numeros_chave'][2], numero=n) for n in (145.5, 135.8, 9.7))])
        for titulo, certo in (('O dólar subiu mais que a soja', True), ('O milho caiu. O boi subiu.', True),
                              ('O milho caiu 2,5%. O boi subiu 1,8%.', True), ('Dólar sobe 1,4% e soja cai R$ 1,40', True),
                              ('Pré-plantio: diesel cai R$ 0,07 · MT', True),
                              ('Aviso do INMET cobre 61 municípios', False), ('Boletim do dia', False),
                              ('Soja de MT sobe 1,74% na semana e praças variam', False)):
            with self.subTest(titulo=titulo):
                # R$ da capa também entra em numeros_chave (regra do episódio de preço).
                reais = [dict(capa['numeros_chave'][1], numero=float(r.replace(',', '.'))) for r in re.findall(r'R\$ ([\d,]+)', titulo)]
                ep = dict(capa, cenas=[dict(capa['cenas'][0], titulo=titulo), *capa['cenas'][1:]],
                          numeros_chave=capa['numeros_chave'] + reais)
                if certo:
                    validar_forma(ep)
                else:
                    with self.assertRaisesRegex(ValueError, 'capa'):
                        validar_forma(ep)
        validar_forma(dict(bom, cenas=[dict(bom['cenas'][0], titulo='Boletim do dia'), *bom['cenas'][1:]]))  # antes de 03/12
        caminho = ROOT / 'episodio.py'
        with tempfile.TemporaryDirectory() as tmp:
            for data, codigo in (('2026-11-24', 0), ('2026-12-02', 1)):
                with self.subTest(data=data):
                    arq = Path(tmp) / 'episodio.json'
                    arq.write_text(json.dumps(dict(ex, data=data)))
                    r = subprocess.run([sys.executable, caminho, arq], cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual(r.returncode, codigo, r.stderr)

    def test_autor_nao_escreve_fontes_sha256(self):
        # 02/12/2026 (ensaio): "fontes_sha256": {} fez o workflow pular o --travar e o G1 reprovar tudo.
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / 'fontes').mkdir()
            (pasta / 'fontes/f.json').write_text('{"a": 1}')
            sha = hashlib.sha256(b'{"a": 1}').hexdigest()
            self.assertEqual(conferir_travas({}, pasta), [])
            self.assertEqual(conferir_travas({'fontes_sha256': {'fontes/f.json': sha}}, pasta), [])
            for travas in ({}, {'fontes/f.json': '0' * 64}, {'fontes/x.json': sha}):
                with self.subTest(travas=travas):
                    self.assertTrue(conferir_travas({'fontes_sha256': travas}, pasta))

    def test_derivados_iguais_ao_g1(self):
        # 30/11/2026: dossiê com 8,04 (truncado) e G1 com 8,05 (arredondado) reprovaram o episódio.
        a, b = 5.4027, 5.0002
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / 'fontes').mkdir()
            (pasta / 'fontes/f.json').write_text(json.dumps({'a': a, 'b': b}))
            linhas = [dict(id=k, numero=v, json_campo=dict(arquivo='fontes/f.json', caminho=[k]))
                      for k, v in (('a', a), ('b', b))]
            for valor, aprova in ((8.04, False), (8.05, True)):
                with self.subTest(valor=valor):
                    dossie = dict(linhas=linhas, derivados=[dict(id='d', de=['a', 'b'], formula='A / B - 1', valor=valor)])
                    (pasta / 'dossie.json').write_text(json.dumps(dossie))
                    self.assertEqual(self._g1(pasta, '--travar').returncode == 0, aprova)
                    erros = conferir_derivados(dossie)
                    self.assertEqual(erros == [], aprova, erros)
                    if not aprova:
                        self.assertIn('use 8.05', erros[0])
        razao = dict(linhas=[dict(id='ha', numero=5000.0), dict(id='sc', numero=60.0), dict(id='p', numero=80.0)],
                     derivados=[dict(id='rsc', de=['ha', 'sc'], formula='HA / SC', valor=83.33),
                                dict(id='dif', de=['rsc', 'p'], formula='RSC - P', valor=3.33)])
        self.assertEqual(conferir_derivados(razao), [])
        self.assertIn('fórmula não suportada', conferir_derivados(dict(razao, derivados=[
            dict(id='x', de=['ha', 'sc'], formula='HA * SC', valor=1)]))[0])
        # 03/12/2026: a diferença entre praças num lote de 1.000 sacas (R$ 9,70/sc → R$ 9.700).
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / 'fontes').mkdir()
            (pasta / 'fontes/f.json').write_text(json.dumps({'a': 145.5, 'b': 135.8}))
            linhas = [dict(id=k, numero=v, json_campo=dict(arquivo='fontes/f.json', caminho=[k]))
                      for k, v in (('a', 145.5), ('b', 135.8))]
            dif = dict(id='dif', de=['a', 'b'], formula='A - B', valor=9.7)
            for lote, aprova in ((dict(id='lote', de=['dif'], formula='DIF * 1000', valor=9700.0), True),
                                 (dict(id='lote', de=['dif'], formula='DIF * 1000', valor=9701.0), False),
                                 (dict(id='lote', de=['dif'], formula='DIF * 37', valor=358.9), False),
                                 (dict(id='lote', de=['a', 'b'], formula='A * 1000', valor=145500.0), False)):
                with self.subTest(lote=lote):
                    dossie = dict(linhas=linhas, derivados=[dif, lote])
                    (pasta / 'dossie.json').write_text(json.dumps(dossie))
                    self.assertEqual(self._g1(pasta, '--travar').returncode == 0, aprova)
                    self.assertEqual(conferir_derivados(dossie) == [], aprova)

    def test_ritmo_do_episodio_de_preco(self):
        # 02/12/2026 refeito: 9 s na mesma tela de abertura, 4 cotações faladas no gráfico e a 2ª cena
        # gasta com "confira o câmbio do dia, a praça e o frete".
        ex = json.loads((ROOT / 'exemplos/2026-11-24-dolar-soja/episodio.json').read_text())
        cenas = {c['id']: c for c in ex['cenas']}
        trechos = {t[0]: t for t in ex['roteiro']}
        intro = dict(cenas['intro'], titulo='O dólar subiu mais que a soja')
        curto = ['intro', '[gancho]O dólar subiu *{4,2%|quatro vírgula dois por cento}* em uma semana.', 0.15]
        bom = dict(ex, data='2026-12-03', cenas=[intro, cenas['pracas'], cenas['conta'], cenas['fecho']],
                   roteiro=[curto, trechos['pracas'], trechos['conta'], trechos['fecho']],
                   numeros_chave=[ex['numeros_chave'][0], *(dict(ex['numeros_chave'][2], numero=n) for n in (145.5, 135.8, 9.7))])
        validar_forma(bom)
        # 2º crítico da PR 40: todo R$ das 3 primeiras cenas é provado, não só um deles.
        with self.assertRaisesRegex(ValueError, 'R\\$ 135.8 '):
            validar_forma(dict(bom, numeros_chave=[n for n in bom['numeros_chave'] if n['numero'] != 135.8]))
        # 3º crítico: o R$ do título (e de apoio/rótulo) também; e "dia 23" solto e "145,50–135,80" contam certo.
        titulo_novo = dict(cenas['pracas'], titulo='R$ 99,00 dentro de MT')
        with self.assertRaisesRegex(ValueError, 'R\\$ 99 '):
            validar_forma(dict(bom, cenas=[intro, titulo_novo, *bom['cenas'][2:]]))
        # 4º crítico: data seguida de vírgula ("Em 23/11,") também não conta.
        for fala_, n in (('No dia 23, *{R$ 9,70|nove e setenta}* e *{R$ 8,00|oito reais}*.', None),
                         ('Em 23/11, *{R$ 9,70|nove e setenta}* e *{R$ 8,00|oito reais}*.', None),
                         # 5º crítico: safra "2025/26", ano solto e "dias 23 e 24" são data.
                         ('Safra 2025/26, de 2026: *{R$ 9,70|nove e setenta}* e *{R$ 8,00|oito reais}*.', None),
                         ('Nos dias 23 e 24, *{R$ 9,70|nove e setenta}* e *{R$ 8,00|oito reais}*.', None),
                         ('No dia 23 a 5,45, *{R$ 9,70|nove e setenta}* e *{R$ 2050|dois mil e cinquenta}*.', 3),
                         # 6º crítico: "23 de novembro", "dia 1º", "maio/27" e "de 23 a 27/11" são data.
                         ('Em 23 de novembro, desde o dia 1º, *{R$ 9,70|nove e setenta}* e *{R$ 8,00|oito reais}*.', None),
                         ('Contrato de maio/27, de 23 a 27/11: *{US$ 11,50|onze e cinquenta}* e *{R$ 60|sessenta}*.', None),
                         ('Em 2000 sacas, 100% do lote: *{R$ 9,70|nove e setenta}* e *{R$ 8,00|oito reais}*.', 3),
                         ('Rondonópolis e Querência: 145,50–135,80, e a média *{R$ 140|cento e quarenta}*.', 3)):
            with self.subTest(fala_):
                ep = dict(bom, roteiro=[curto, ['pracas', fala_, 0.15], trechos['conta'], trechos['fecho']])
                if n is None:
                    validar_forma(ep)
                else:
                    with self.assertRaisesRegex(ValueError, f'pracas: {n} números'):
                        validar_forma(ep)
        # Crítico da PR 40: destaque nu (*5,45*) também é número falado; data e tamanho de lote não contam.
        nu = ['pracas', 'Hoje *5,45*, ontem *5,50*, antes {5,52|cinco e cinquenta e dois} e 5,60.', 0.15]
        with self.assertRaisesRegex(ValueError, 'pracas: 4 números'):
            validar_forma(dict(bom, roteiro=[curto, nu, trechos['conta'], trechos['fecho']]))
        lote = ['pracas', 'No {dia 23|dia vinte e três}, *{R$ 9,70|nove e setenta}* por saca: em 1.000 sacas, '
                '*{R$ 9.700|nove mil e setecentos reais}*.', 0.15]
        validar_forma(dict(bom, roteiro=[curto, lote, trechos['conta'], trechos['fecho']]))
        # O R$ da tela tem de estar em numeros_chave (o G1 prova contra o dossiê): R$ 9.250 sem derivado não passa.
        with self.assertRaisesRegex(ValueError, 'numeros_chave: o valor em R\\$'):
            validar_forma(dict(bom, numeros_chave=ex['numeros_chave'][:1]))
        # Clima que cita a cultura, sem fonte de cotação, segue a regra antiga (ação até a 3ª cena).
        soja_clima = [dict(c, fonte='INMET · avisos de 02/12') for c in (intro, cenas['acao'], cenas['fecho'])]
        validar_forma(dict(bom, tema='Chuva e janela de plantio da soja', cenas=soja_clima,
                           numeros_chave=bom['numeros_chave'][:1]))
        # 4º crítico: safra da soja com fonte IMEA e sem valor em moeda na tela não é preço.
        acao_safra = json.loads(json.dumps(cenas['acao'], ensure_ascii=False)
                                .replace('PTAX de hoje: R$ 5,8573 (−1,90%).', 'Semeadura em 45% da área.'))
        safra = [dict(c, fonte='IMEA · semeadura de 28/11') for c in (intro, acao_safra, cenas['fecho'])]
        self.assertFalse(any('$' in t for t in textos(safra)))
        validar_forma(dict(bom, tema='Plantio da soja chega a 45%', cenas=safra, numeros_chave=bom['numeros_chave'][:1]))
        validar_forma(dict(bom, data='2026-12-02', cenas=[intro, cenas['acao'], *bom['cenas'][1:]]))  # antes da regra
        for nome, ep, erro in (
                ('abertura longa', dict(bom, roteiro=[trechos['intro'], *bom['roteiro'][1:]]), 'abertura com 22'),
                ('4 números', dict(bom, roteiro=[*bom['roteiro'], trechos['serie']]), 'serie: 3 números'),
                ('abertura em 2 trechos', dict(bom, roteiro=[curto, curto, *bom['roteiro'][1:]]), 'abertura com 22'),
                ('dica genérica', dict(bom, cenas=[intro, cenas['acao'], *bom['cenas'][1:]]), 'conta em reais'),
                ('sem reais até 12 s', dict(bom, cenas=[intro, cenas['conta'], cenas['serie'], cenas['pracas'],
                                                       cenas['fecho']]), 'sem valor em R\\$')):
            with self.subTest(nome):
                with self.assertRaisesRegex(ValueError, erro):
                    validar_forma(ep)
        # Fora de preço (clima), a ação continua até a 3ª cena.
        clima = dict(bom, pauta_id='chuva-janela-0312', tema='Chuva e janela de aplicação', titulo='Chuva na quinta',
                     cenas=[dict(c, fonte='ECMWF · rodada de 02/12') for c in (intro, cenas['acao'], cenas['fecho'])],
                     numeros_chave=bom['numeros_chave'][:1])
        validar_forma(clima)
        with self.assertRaisesRegex(ValueError, 'regra 4'):
            validar_forma(dict(clima, cenas=[clima['cenas'][0], clima['cenas'][2]]))

    def test_montar_exige_hashes_da_sintese(self):
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / 'audio'
            audio.mkdir()
            roteiro = [['intro', 'Texto.', 0.1]]
            (audio / 'roteiro.json').write_text(json.dumps(roteiro))
            (Path(tmp) / 'dossie.json').write_text(json.dumps({'linhas': []}))
            (audio / 'sintese.json').write_text(json.dumps(CANON_VOZ))
            r = subprocess.run([sys.executable, str(ROOT / 'audio/montar.py'), str(audio), str(Path(tmp) / 'pub'),
                                'auto', str(audio / 'roteiro.json')], capture_output=True, text=True, cwd=ROOT)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn('segmentos_sha256', r.stderr)

    def _dolar(self):
        return json.loads((ROOT / 'exemplos/2026-11-24-dolar-soja/episodio.json').read_text())

    def test_gancho_abre_pelo_numero(self):
        ep = self._dolar()
        validar(ep)
        ep['roteiro'][0][1] = '[gancho]Em uma semana inteira, o dólar subiu *{4,2%|quatro vírgula dois por cento}*.'
        with self.assertRaisesRegex(ValueError, 'gancho'):
            validar(ep)
        ep['roteiro'][0][1] = '[gancho]O dólar subiu muito nesta semana.'
        with self.assertRaisesRegex(ValueError, 'gancho'):
            validar(ep)
        ep['roteiro'][0][1] = '[gancho]*{Pulso News|Pulso News}* mostra o dólar.'  # destaque sem número
        with self.assertRaisesRegex(ValueError, 'gancho'):
            validar(ep)

    def test_clipe_da_cultura_errada(self):
        ep = self._dolar()
        ep['cenas'][-1]['clipe'] = 'cena06_graos'  # milho, num episódio de soja
        with self.assertRaisesRegex(ValueError, 'cena06_graos mostra milho'):
            validar(ep)
        ep['cenas'][-1]['clipe'] = 'soja03_vagens'
        ep['tema'], ep['titulo'] = 'Câmbio', 'Dólar sobe na semana'  # sem cultura: clipe de soja também sai
        with self.assertRaisesRegex(ValueError, 'soja03_vagens mostra soja'):
            validar(ep)

    def test_clipe_repetido(self):
        ep = self._dolar()
        ep['cenas'][1]['clipe'] = ep['cenas'][0]['clipe']
        with self.assertRaisesRegex(ValueError, 'clipe repetido'):
            validar(ep)

    def test_barra_honesta(self):
        ep = self._dolar()
        ep['cenas'][0]['percentual'] = 100  # +4,2% desenhado como barra cheia
        with self.assertRaisesRegex(ValueError, 'barra só para %'):
            validar(ep)
        for numero, pct in (('R$ 145', 80), ('−2,48%', 2.48)):  # não é % de um todo; sinal perdido na barra
            ep['cenas'][0].update(numero=numero, percentual=pct)
            with self.assertRaisesRegex(ValueError, 'barra só para %'):
                validar(ep)
        ep['cenas'][0].update(numero='+4,2%', percentual=4.2)
        validar(ep)
        conta = next(c for c in ep['cenas'] if c['tipo'] == 'barras')
        conta['itens'][0]['numero'] = 'subiu'
        with self.assertRaisesRegex(ValueError, 'cada barra precisa de número'):
            validar(ep)

    def test_trilha_bordas(self):
        import numpy as np
        import soundfile as sf
        from audio import trilha
        with tempfile.TemporaryDirectory() as tmp:
            curta = Path(tmp) / 'curta.wav'
            sf.write(curta, np.zeros((1, 2), dtype='float32'), 44100)
            with self.assertRaisesRegex(ValueError, 'menos de 2 amostras'):
                trilha.musica(curta, 44100, 44100)  # antes: laço infinito
            efeito = Path(tmp) / 'efeito.wav'
            sf.write(efeito, np.full((4410, 2), 0.1, dtype='float32'), 44100)
            arquivos = {k: efeito for k in trilha.NIVEL}
            tl = {'cenas': {'a': {'s': 0}, 'fecho': {'s': 5.0}}, 'palavras': []}  # fecho depois do fim (n = 1 s)
            pista, usados = trilha.efeitos(arquivos, tl, 44100, 44100)
            self.assertEqual(pista.shape, (44100, 2))
            self.assertEqual([u['efeito'] for u in usados], ['riser_abertura'])

    def test_formato(self):
        video = dict(width=1080, height=1920, avg_frame_rate='30/1', r_frame_rate='30/1')
        ep = dict(legenda_instagram='Legenda', cenas=[{'tipo': 'fecho_app'}])
        self.assertEqual(checar_formato(video, 60, -14, -1, ep), [])
        self.assertEqual(len(checar_formato(dict(video, width=720, avg_frame_rate='24/1'), 61, -17, 0,
                                    dict(ep, legenda_instagram=' ', cenas=[]))), 7)
