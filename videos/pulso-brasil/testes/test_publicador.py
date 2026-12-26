"""Publicador do app vindo do bucket (diario/obter_publicador.py) e o aviso que diz qual passo parou."""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
sys.path.insert(0, str(ROOT / "diario"))
import obter_publicador  # noqa: E402

WORKFLOW = (REPO / ".github/workflows/pulso-brasil-diario.yml").read_text(encoding="utf-8")
CONTEUDO = {"publicar.mjs": b"// publicar\n", "frescor.mjs": b"// frescor\n"}


def passo(nome):
    """O bloco do workflow como está no arquivo, do `name:` até o passo seguinte."""
    return [p for p in re.split(r"\n      - (?=name:|uses:)", WORKFLOW) if p.startswith(f"name: {nome}")]


class ObterPublicador(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "app"
        itens = {nome: {"origem": f"publicador/{nome}", "sha256": hashlib.sha256(c).hexdigest()} for nome, c in CONTEUDO.items()}
        manifesto = self.tmp / "publicador.json"
        manifesto.write_text(json.dumps(itens), encoding="utf-8")
        self.bucket = {f"publicador/{nome}": c for nome, c in CONTEUDO.items()}
        self.pedidos = []
        for alvo in (mock.patch.object(obter_publicador, "MANIFESTO", manifesto),
                     mock.patch.object(obter_publicador.baixar_acervo, "urlopen", self.urlopen),
                     mock.patch.object(obter_publicador.baixar_acervo.time, "sleep"),
                     mock.patch.dict(os.environ, {"SUPABASE_SERVICE_ROLE_KEY": "chave-de-teste", "SUPABASE_URL": "https://exemplo.test"})):
            alvo.start()
            self.addCleanup(alvo.stop)

    def urlopen(self, pedido, timeout):
        self.pedidos.append(pedido.full_url)
        origem = pedido.full_url.split("/pulso-acervo/", 1)[1]
        if origem not in self.bucket:
            raise HTTPError(pedido.full_url, 404, "Not Found", {}, None)
        return contextlib.closing(io.BytesIO(self.bucket[origem]))

    def obter(self):
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            obter_publicador.main([str(self.repo)])
        return saida.getvalue()

    def test_monta_a_origin_main_que_o_g5_le(self):
        saida = self.obter()
        for nome, conteudo in CONTEUDO.items():
            lido = subprocess.run(["git", "-C", str(self.repo), "show", f"origin/main:scripts/pulso-news/{nome}"], capture_output=True, check=True)
            self.assertEqual(lido.stdout, conteudo)
        self.assertIn("publicador ok: publicar.mjs ", saida)
        self.assertNotIn("chave-de-teste", saida)
        self.assertEqual(len(self.pedidos), 2)

    def test_arquivo_trocado_no_bucket_nao_monta_nada(self):
        self.bucket["publicador/publicar.mjs"] = b"// adulterado\n"
        with self.assertRaisesRegex(RuntimeError, "publicador/publicar.mjs: sha256 diferente do manifesto"):
            self.obter()
        self.assertFalse(self.repo.exists())

    def test_arquivo_ausente_no_bucket_diz_o_codigo_sem_a_chave(self):
        del self.bucket["publicador/frescor.mjs"]
        with self.assertRaises(RuntimeError) as erro:
            self.obter()
        self.assertEqual(str(erro.exception), "publicador/frescor.mjs: HTTP 404")
        self.assertFalse(self.repo.exists())

    def test_nao_escreve_sobre_pasta_que_ja_existe(self):
        self.repo.mkdir()
        (self.repo / "de-alguem").write_text("x", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self.obter()
        self.assertEqual([p.name for p in self.repo.iterdir()], ["de-alguem"])

    def test_isolado_como_no_workflow_acha_os_modulos_e_exige_a_chave(self):
        r = subprocess.run([sys.executable, "-I", str(ROOT / "diario/obter_publicador.py"), str(self.repo)],
                           capture_output=True, text=True, env={"PATH": os.environ["PATH"]})
        self.assertEqual((r.returncode, r.stderr), (1, "obter_publicador: falta SUPABASE_SERVICE_ROLE_KEY\n"))


class Contrato(unittest.TestCase):
    def test_manifesto_fixa_os_dois_arquivos_pelo_conteudo(self):
        itens = json.loads((ROOT / "assets/publicador.json").read_text(encoding="utf-8"))
        self.assertEqual(set(itens), {"publicar.mjs", "frescor.mjs"})
        for nome, item in itens.items():
            self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")
            self.assertEqual(item["origem"], f"publicador/{Path(nome).stem}-{item['sha256'][:12]}.mjs")

    def test_workflow_nao_depende_de_chave_do_github_que_vence(self):
        self.assertNotIn("APP_REPO_TOKEN", WORKFLOW)
        self.assertNotIn("repository: TheLionGab/Pulso-Do-Campo", WORKFLOW)
        passos = passo("Publicador do app")
        self.assertEqual(len(passos), 2)  # gerar (G5) e publicar
        for p in passos:
            self.assertIn('obter_publicador.py "$GITHUB_WORKSPACE/app"', p)


class Aviso(unittest.TestCase):
    """O passo do aviso roda como está no workflow, com um `gh` de mentira que guarda o texto da issue."""

    def avisar(self, api):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "bin").mkdir()
        gh = tmp / "bin/gh"
        gh.write_text(textwrap.dedent(f"""\
            #!/bin/bash
            case "$1 $2" in
              "api "*) {api} ;;
              "issue list") echo 19 ;;
              "issue comment") printf '%s' "${{@: -1}}" > "$SAIDA" ;;
            esac
            """), encoding="utf-8")
        gh.chmod(0o755)
        script = textwrap.dedent(passo("Abrir ou comentar a issue")[0].split("        run: |\n", 1)[1])
        ambiente = {"PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "RUNNER_TEMP": str(tmp), "SAIDA": str(tmp / "corpo"),
                    "GITHUB_REPOSITORY": "dono/repo", "GITHUB_RUN_ID": "1", "GITHUB_RUN_ATTEMPT": "1", "RUN_URL": "https://exemplo.test/run",
                    "DIA": "2026-12-26", "CONTEXTO": "success", "GERAR": "failure", "PUBLICAR": "skipped", "PUBLICADO": "", "ORIGEM": ""}
        r = subprocess.run(["bash", "-eo", "pipefail", "-c", script], env=ambiente, cwd=REPO, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return (tmp / "corpo").read_text(encoding="utf-8")

    def test_falha_antes_do_primeiro_log_diz_o_passo(self):
        corpo = self.avisar("echo 'gerar: Publicador do app'")
        self.assertIn("Passo que parou: gerar: Publicador do app.", corpo)
        self.assertIn("(sem log guardado: abra o run acima)", corpo)

    def test_sem_resposta_da_api_o_aviso_sai_do_mesmo_jeito(self):
        # Com erro HTTP o `gh api` escreve o corpo da resposta na saída normal e sai com 1.
        for api in ("exit 1", """echo '{"message":"Not Found","status":"404"}'; exit 1"""):
            corpo = self.avisar(api)
            self.assertIn("o vídeo não passou da geração (job gerar: failure).", corpo)
            self.assertNotIn("Passo que parou", corpo)
            self.assertNotIn("Not Found", corpo)


if __name__ == "__main__":
    unittest.main()
