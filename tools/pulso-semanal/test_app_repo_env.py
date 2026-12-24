import importlib
import os
from pathlib import Path
import unittest
from unittest import mock

import app
import promessa_app
import render

PADRAO = Path.home() / 'Developer/Pulso-Do-Campo'
CASOS = (
    (promessa_app, 'REPO_APP', ''),
    (app, 'PUBLICADOR', 'scripts/pulso-news/publicar.mjs'),
)


def recarregar(modulo, env):
    base = {k: v for k, v in os.environ.items() if k != 'PULSO_APP_REPO'}
    base.update(env)
    with mock.patch.dict(os.environ, base, clear=True):
        importlib.reload(modulo)
        return getattr(modulo, NOME[modulo.__name__])


NOME = {'promessa_app': 'REPO_APP', 'app': 'PUBLICADOR'}


class AppRepoEnvTest(unittest.TestCase):
    def tearDown(self):
        # restaura os módulos com o ambiente real
        for modulo, _, _ in CASOS:
            importlib.reload(modulo)

    def test_env_definida(self):
        for modulo, _, sufixo in CASOS:
            with self.subTest(modulo.__name__):
                self.assertEqual(recarregar(modulo, {'PULSO_APP_REPO': '/tmp/outro-app'}),
                                 Path('/tmp/outro-app') / sufixo)

    def test_env_ausente_ou_vazia_usa_padrao(self):
        for modulo, _, sufixo in CASOS:
            for env in ({}, {'PULSO_APP_REPO': ''}):
                with self.subTest(modulo.__name__, env=env):
                    self.assertEqual(recarregar(modulo, env), PADRAO / sufixo)

    def test_sem_env_valor_identico_ao_anterior(self):
        home = Path.home()
        anterior = {
            'promessa_app': home / 'Developer/Pulso-Do-Campo',
            'app': home / 'Developer/Pulso-Do-Campo/scripts/pulso-news/publicar.mjs',
        }
        for modulo, _, _ in CASOS:
            with self.subTest(modulo.__name__):
                self.assertEqual(recarregar(modulo, {}), anterior[modulo.__name__])

    def test_voz_mora_neste_repo(self):
        # O app apagou a pasta de voz (Pulso-Do-Campo#1591): não pode voltar a depender dele.
        with mock.patch.dict(os.environ, {'PULSO_APP_REPO': '/tmp/outro-app'}):
            importlib.reload(render)
        self.assertEqual(render.AUDIO, Path(render.__file__).resolve().parent / 'audio')
        for nome in ('voz_elevenlabs.py', 'voz_kokoro.py', 'roteiro_parse.py'):
            self.assertTrue((render.AUDIO / nome).is_file(), nome)


if __name__ == '__main__':
    unittest.main()
