"""Testes dos gates G4 (manifesto) e G5 (ep.json + dry-run do publicar.mjs).

Sem rede, sem chave: mídia mínima gerada com ffmpeg (lavfi) e publicar.mjs falso num repo git temporário.
Pulam se ffmpeg/ffprobe/node/git não estiverem no PATH, exceto no CI (CI=true): lá a falta deles reprova,
para o teste não sumir em silêncio.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
G4 = ROOT / "gates/g4_manifesto.py"
G5 = ROOT / "gates/g5_ep_json.py"
VOZ = json.loads((ROOT / "config/voz.json").read_text(encoding="utf-8"))
NO_CI = os.environ.get("CI") == "true"
TEM_FFMPEG = NO_CI or bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def gerar_video(destino, segundos, com_audio=True):
    entradas = ["-f", "lavfi", "-i", f"color=c=gray:s=1080x1920:r=30:d={segundos}"]
    saida = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-r", "30"]
    if com_audio:
        # seno de 1/8 + 7 dB (pico -11 dBFS): fica perto de -14 LUFS integrado, com pico bem abaixo de -1 dBTP
        entradas += ["-f", "lavfi", "-i", f"sine=frequency=1000:duration={segundos}:sample_rate=48000", "-af", "volume=7dB"]
        saida += ["-c:a", "aac", "-b:a", "128k"]
    ffmpeg(*entradas, *saida, "-t", str(segundos), str(destino))


def gerar_capa(destino, largura=1080, altura=1920):
    ffmpeg("-f", "lavfi", "-i", f"color=c=gray:s={largura}x{altura}", "-frames:v", "1", "-update", "1", str(destino))


def rodar(script, *args, **kw):
    return subprocess.run([sys.executable, "-I", str(script), *map(str, args)], capture_output=True, text=True, **kw)


@unittest.skipUnless(TEM_FFMPEG, "ffmpeg/ffprobe ausentes")
class G4Manifesto(unittest.TestCase):
    DUR = 31  # faixa antiga (30–60 s) para episódios anteriores a 2026-12-04

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls._tmp.name)
        cls.video = cls.base / "pulso-brasil.mp4"
        cls.capa = cls.base / "capa.jpg"
        gerar_video(cls.video, cls.DUR)
        gerar_capa(cls.capa)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def episodio(self, duracao_timeline=None, voz=None, capa=None):
        ep = Path(tempfile.mkdtemp(dir=self.base))
        for sub in ("video/public", "audio", "out"):
            (ep / sub).mkdir(parents=True)
        (ep / "episodio.json").write_text(json.dumps({
            "data": "2026-11-01", "cenas": [{"tipo": "abertura"}, {"tipo": "fecho_app"}], "legenda_instagram": "Legenda."}),
            encoding="utf-8")
        (ep / "audio/sintese.json").write_text(json.dumps(voz or VOZ), encoding="utf-8")
        (ep / "video/public/timeline.json").write_text(json.dumps({
            "duracao": duracao_timeline if duracao_timeline is not None else self.DUR,
            "voz": f"{VOZ['modelo']}/{VOZ['voz']}"}), encoding="utf-8")
        return ep, capa or self.capa

    def test_valido_grava_manifesto(self):
        ep, capa = self.episodio()
        r = rodar(G4, ep, self.video, capa)
        self.assertEqual(r.returncode, 0, r.stderr)
        manifesto = json.loads((ep / "out/manifesto.json").read_text(encoding="utf-8"))
        self.assertEqual(manifesto["episodio"], ep.name)
        self.assertEqual(manifesto["video"]["largura"], 1080)
        self.assertEqual(len(manifesto["video"]["sha256"]), 64)
        self.assertEqual(manifesto["voz"]["voz"], VOZ["voz"])
        self.assertIn("episodio.json", manifesto["entradas_sha256"])
        self.assertGreaterEqual(manifesto["video"]["lufs_integrado"], -15)
        self.assertLessEqual(manifesto["video"]["lufs_integrado"], -13)

    def test_duracao_diferente_da_timeline_reprova_sem_gravar(self):
        ep, capa = self.episodio(duracao_timeline=45)
        r = rodar(G4, ep, self.video, capa)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("difere da timeline", r.stderr)
        self.assertIn("manifesto não gravado", r.stderr)
        self.assertFalse((ep / "out/manifesto.json").exists())

    def test_voz_fora_da_canonica_reprova(self):
        ep, capa = self.episodio(voz={**VOZ, "voz": "outra-voz"})
        r = rodar(G4, ep, self.video, capa)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("g_voz", r.stderr)
        self.assertFalse((ep / "out/manifesto.json").exists())

    def test_capa_com_tamanho_errado_reprova(self):
        pequena = self.base / "capa-pequena.jpg"
        gerar_capa(pequena, 320, 568)
        ep, capa = self.episodio(capa=pequena)
        r = rodar(G4, ep, self.video, capa)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("capa não é jpeg 1080x1920", r.stderr)
        self.assertFalse((ep / "out/manifesto.json").exists())


FAKE_PUBLICAR = """import fs from 'node:fs';
const a = process.argv.slice(2);
const meta = JSON.parse(fs.readFileSync(a[a.indexOf('--meta') + 1], 'utf8'));
if (a[0] !== 'rascunho' || !a.includes('--dry-run') || !meta.titulo || process.env.FAKE_REPROVA) {
  console.error('reprovado pelo falso');
  process.exit(1);
}
console.log('Validação OK (dry-run) ' + meta.id);
"""


def repo_falso(base, com_origin_main=True):
    repo = Path(tempfile.mkdtemp(dir=base))
    pasta = repo / "scripts/pulso-news"
    pasta.mkdir(parents=True)
    (pasta / "publicar.mjs").write_text(FAKE_PUBLICAR, encoding="utf-8")
    (pasta / "frescor.mjs").write_text("export const frescor = true;\n", encoding="utf-8")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "scripts"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "fake"], check=True)
    if com_origin_main:
        subprocess.run([*git, "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
    return repo


@unittest.skipUnless(NO_CI or (TEM_FFMPEG and shutil.which("node") and shutil.which("git")), "ffmpeg/node/git ausentes")
class G5EpJson(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls._tmp.name)
        cls.video = cls.base / "v.mp4"
        cls.capa = cls.base / "c.jpg"
        gerar_video(cls.video, 2, com_audio=False)
        gerar_capa(cls.capa)
        cls.repo = repo_falso(cls.base)
        cls.repo_sem_origin = repo_falso(cls.base, com_origin_main=False)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def episodio(self, **extra_episodio):
        ep = Path(tempfile.mkdtemp(dir=self.base))
        (ep / "out").mkdir()
        episodio = {"titulo": "Soja sobe", "resumo": "Resumo curto.", "push": {"titulo": "Soja", "corpo": "Veja."},
                    "fontes": [{"nome": "Conab", "url": "https://www.conab.gov.br", "data": "2026-11-01"}],
                    "legenda_instagram": "  Legenda do dia.  "}
        episodio.update(extra_episodio)
        (ep / "episodio.json").write_text(json.dumps(episodio, ensure_ascii=False), encoding="utf-8")
        (ep / "dossie.json").write_text(json.dumps({"episodio": "pulso-brasil-2026-11-01", "data": "2026-11-01"}), encoding="utf-8")
        return ep

    def rodar(self, ep, repo=None, **env):
        return rodar(G5, ep, self.video, self.capa, env={**os.environ, "PULSO_APP_REPO": str(repo or self.repo), **env})

    def test_valido_grava_ep_json_e_legenda(self):
        ep = self.episodio()
        r = self.rodar(ep)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("G5 aprovado", r.stdout)
        meta = json.loads((ep / "out/ep.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["id"], "pulso-brasil-2026-11-01")
        self.assertEqual(meta["titulo"], "Soja sobe")
        self.assertEqual(meta["push_corpo"], "Veja.")
        self.assertEqual(meta["duracao_seg"], 2)
        self.assertEqual(meta["fontes"][0]["nome"], "Conab")
        self.assertEqual((ep / "out/legenda-instagram.txt").read_text(encoding="utf-8"), "Legenda do dia.\n")

    def test_dry_run_reprovado_nao_grava_ep_json(self):
        ep = self.episodio()
        # o gate roda o node com env mínimo; o falso reprova pelo meta sem título
        (ep / "episodio.json").write_text(json.dumps({
            "titulo": "", "resumo": "r", "push": {"titulo": "t", "corpo": "c"}, "fontes": [], "legenda_instagram": "l"}),
            encoding="utf-8")
        r = self.rodar(ep)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("G5 reprovado", r.stderr)
        self.assertFalse((ep / "out/ep.json").exists())

    def test_sem_origin_main_reprova(self):
        ep = self.episodio()
        r = self.rodar(ep, repo=self.repo_sem_origin)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("não li o publicar.mjs da origin/main", r.stderr)
        self.assertFalse((ep / "out/ep.json").exists())

    def test_legado_sem_titulo_entre_aspas_reprova(self):
        ep = self.episodio()
        (ep / "episodio.json").unlink()
        (ep / "roteiro.md").write_text("# Episódio sem aspas\n", encoding="utf-8")
        r = self.rodar(ep)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("título entre aspas", r.stderr)


if __name__ == "__main__":
    unittest.main()
