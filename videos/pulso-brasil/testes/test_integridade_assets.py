"""assets/integridade.py: nenhum asset entra no vídeo sem a soma de verificação do manifesto."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest import mock

from assets import integridade

ROOT = Path(__file__).resolve().parents[1]


def sha(conteudo):
    return hashlib.sha256(conteudo).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.acervo, self.destino = self.tmp / "acervo", self.tmp / "destino"
        (self.acervo / "ep/cenas").mkdir(parents=True)
        self.destino.mkdir()
        self.manifesto = self.tmp / "manifest.json"
        patch = mock.patch.object(integridade, "MANIFESTO", self.manifesto)
        patch.start()
        self.addCleanup(patch.stop)

    def escreve_manifesto(self, itens):
        self.manifesto.write_text(json.dumps(itens), encoding="utf-8")

    def item(self, nome, conteudo, hash_=None):
        (self.acervo / f"ep/cenas/{nome}.mp4").write_bytes(conteudo)
        return {"origem": f"ep/cenas/{nome}.mp4", "destino": f"cenas/{nome}.mp4",
                "sha256": hash_ or sha(conteudo)}


class Verificar(Base):
    def test_devolve_o_arquivo_quando_a_soma_confere(self):
        arquivo = self.tmp / "a.bin"
        arquivo.write_bytes(b"abc")
        self.assertEqual(integridade.verificar(arquivo, sha(b"abc")), arquivo)

    def test_soma_diferente_reprova_citando_so_o_nome(self):
        arquivo = self.tmp / "a.bin"
        arquivo.write_bytes(b"abc")
        with self.assertRaisesRegex(ValueError, r"SHA-256 divergente: a\.bin") as ctx:
            integridade.verificar(arquivo, sha(b"outro"))
        self.assertNotIn(str(self.tmp), str(ctx.exception))

    def test_arquivo_inexistente_e_erro_de_leitura(self):
        with self.assertRaises(OSError):
            integridade.verificar(self.tmp / "nao-existe", sha(b""))


class Caminhos(Base):
    def test_sem_acervo_so_confere_o_que_ja_esta_no_destino(self):
        self.escreve_manifesto({"c1": self.item("c1", b"video-1")})
        (self.destino / "cenas").mkdir()
        (self.destino / "cenas/c1.mp4").write_bytes(b"video-1")
        self.assertEqual(integridade.caminhos(self.destino), {"c1": self.destino / "cenas/c1.mp4"})

    def test_sem_acervo_arquivo_adulterado_reprova(self):
        self.escreve_manifesto({"c1": self.item("c1", b"video-1")})
        (self.destino / "cenas").mkdir()
        (self.destino / "cenas/c1.mp4").write_bytes(b"adulterado")
        with self.assertRaisesRegex(ValueError, "divergente"):
            integridade.caminhos(self.destino)

    def test_sem_acervo_arquivo_ausente_e_erro(self):
        self.escreve_manifesto({"c1": self.item("c1", b"video-1")})
        with self.assertRaises(OSError):
            integridade.caminhos(self.destino)

    def test_obter_copia_do_acervo_criando_as_pastas_e_confere_o_resultado(self):
        self.escreve_manifesto({"c1": self.item("c1", b"video-1"), "c2": self.item("c2", b"video-2")})
        saida = integridade.caminhos(self.destino, self.acervo)
        self.assertEqual(set(saida), {"c1", "c2"})
        self.assertEqual((self.destino / "cenas/c1.mp4").read_bytes(), b"video-1")
        self.assertEqual((self.destino / "cenas/c2.mp4").read_bytes(), b"video-2")
        self.assertEqual(sorted(p.name for p in (self.destino / "cenas").iterdir()), ["c1.mp4", "c2.mp4"])

    def test_obter_recusa_origem_adulterada_e_nao_cria_o_destino(self):
        self.escreve_manifesto({"c1": self.item("c1", b"corrompido", hash_=sha(b"video-1"))})
        with self.assertRaisesRegex(ValueError, "divergente: c1.mp4"):
            integridade.caminhos(self.destino, self.acervo)
        self.assertFalse((self.destino / "cenas/c1.mp4").exists())

    def test_obter_nao_deixa_temporario_quando_a_copia_sai_corrompida(self):
        self.escreve_manifesto({"c1": self.item("c1", b"video-1")})
        with mock.patch.object(integridade.shutil, "copyfile",
                               lambda origem, destino: Path(destino).write_bytes(b"truncado")):
            with self.assertRaisesRegex(ValueError, "divergente"):
                integridade.caminhos(self.destino, self.acervo)
        self.assertEqual(list((self.destino / "cenas").iterdir()), [])

    def test_obter_sobrescreve_arquivo_antigo_so_depois_de_conferir(self):
        self.escreve_manifesto({"c1": self.item("c1", b"video-1")})
        (self.destino / "cenas").mkdir()
        (self.destino / "cenas/c1.mp4").write_bytes(b"versao-velha")
        integridade.caminhos(self.destino, self.acervo)
        self.assertEqual((self.destino / "cenas/c1.mp4").read_bytes(), b"video-1")

    def test_origem_ruim_nao_toca_no_arquivo_que_ja_estava_no_destino(self):
        self.escreve_manifesto({"c1": self.item("c1", b"corrompido", hash_=sha(b"video-1"))})
        (self.destino / "cenas").mkdir()
        (self.destino / "cenas/c1.mp4").write_bytes(b"bom-ate-agora")
        with self.assertRaises(ValueError):
            integridade.caminhos(self.destino, self.acervo)
        self.assertEqual((self.destino / "cenas/c1.mp4").read_bytes(), b"bom-ate-agora")


class LinhaDeComando(Base):
    def roda(self, *args, env=None, script=None):
        saida, erro = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["integridade.py", *args]), \
                mock.patch.dict("os.environ", env or {}), \
                contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            try:
                runpy.run_path(str(script or ROOT / "assets/integridade.py"), run_name="__main__")
                codigo = 0
            except SystemExit as e:
                codigo = e.code
        return codigo, saida.getvalue(), erro.getvalue()

    def copia_do_script(self, itens):
        """Cópia do script ao lado de um manifesto de teste (o script lê o manifesto vizinho)."""
        pasta = self.tmp / "script"
        pasta.mkdir()
        (pasta / "integridade.py").write_text((ROOT / "assets/integridade.py").read_text(encoding="utf-8"),
                                              encoding="utf-8")
        (pasta / "manifest.json").write_text(json.dumps(itens), encoding="utf-8")
        return pasta / "integridade.py"

    def test_conferir_com_tudo_certo_imprime_a_confirmacao(self):
        (self.destino / "cenas").mkdir()
        (self.destino / "cenas/c1.mp4").write_bytes(b"video-1")
        script = self.copia_do_script({"c1": self.item("c1", b"video-1")})
        codigo, saida, _ = self.roda("conferir", str(self.destino), script=script)
        self.assertEqual((codigo, saida), (0, "Assets canônicos conferidos\n"))

    def test_obter_copia_do_acervo_do_ambiente_e_confirma(self):
        script = self.copia_do_script({"c1": self.item("c1", b"video-1")})
        codigo, saida, _ = self.roda("obter", str(self.destino), env={"PULSO_ACERVO": str(self.acervo)},
                                     script=script)
        self.assertEqual((codigo, saida), (0, "Assets canônicos conferidos\n"))
        self.assertEqual((self.destino / "cenas/c1.mp4").read_bytes(), b"video-1")

    def test_conferir_sem_manifesto_valido_sai_com_mensagem_de_assets(self):
        # O módulo executado como script lê o manifesto real, ao lado do arquivo; destino vazio => erro.
        codigo, saida, _ = self.roda("conferir", str(self.destino))
        self.assertIsInstance(codigo, str)
        self.assertTrue(codigo.startswith("Assets: "), codigo)
        self.assertEqual(saida, "")

    def test_obter_usa_o_acervo_do_ambiente_e_reprova_se_estiver_vazio(self):
        codigo, saida, _ = self.roda("obter", str(self.destino), env={"PULSO_ACERVO": str(self.acervo)})
        self.assertTrue(str(codigo).startswith("Assets: "), codigo)
        self.assertEqual(saida, "")


if __name__ == "__main__":
    unittest.main()
