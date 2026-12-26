"""Traz o publicador do app (publicar.mjs e frescor.mjs) do bucket privado e monta a origin/main que o G5 lê.

Uso: python3 -I obter_publicador.py <pasta_nova>
Os dois arquivos moram no repositório privado do app. O workflow lia de lá com uma chave do GitHub que vence, e em
25/12/2026 a recusa dela parou o vídeo. O bucket pulso-acervo já é lido com a chave do acervo, então não há outra
chave para vencer. Cada arquivo só vale com o sha256 de assets/publicador.json.
<pasta_nova> vira um repositório git só com esses arquivos em refs/remotes/origin/main: pulso-brasil.sh, o G5 e o
job publicar seguem lendo `origin/main:scripts/pulso-news/<arquivo>`, igual ao Mac.
Ambiente: SUPABASE_SERVICE_ROLE_KEY (nunca impressa) e SUPABASE_URL (padrão: projeto do Pulso).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assets import baixar_acervo  # noqa: E402

MANIFESTO = ROOT / "assets/publicador.json"
PASTA_NO_APP = "scripts/pulso-news"


def git(repo, *args):
    # Sem a configuração da máquina: assinatura de commit e hooks do dono não entram aqui.
    ambiente = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(repo),
                "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=ambiente)
    if r.returncode != 0:
        raise RuntimeError(f"git {args[0]}: {r.stderr.strip()[:200]}")


def montar(repo, baixados):
    """Repositório novo em `repo`, com os arquivos de `baixados` ({nome: caminho}) na origin/main."""
    repo.mkdir(parents=True)  # pasta que já existe é erro: nunca escreve sobre um checkout
    destino = repo / PASTA_NO_APP
    destino.mkdir(parents=True)
    for nome, caminho in baixados.items():
        shutil.copyfile(caminho, destino / nome)
    git(repo, "init", "-q")
    git(repo, "add", "--", PASTA_NO_APP)
    git(repo, "-c", "user.name=pulso-brasil", "-c", "user.email=pulso-brasil@localhost",
        "commit", "-q", "-m", "publicador do app")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")


def main(argv):
    repo = Path(argv[0]).resolve()
    base, chave = baixar_acervo.conexao()
    itens = json.loads(MANIFESTO.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        for item in itens.values():
            baixar_acervo.baixar_item(base, chave, Path(tmp), item)
        montar(repo, {nome: Path(tmp) / item["origem"] for nome, item in itens.items()})
    print("publicador ok: " + ", ".join(f"{nome} {item['sha256'][:12]}" for nome, item in itens.items()))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (RuntimeError, ValueError, OSError, IndexError) as erro:
        sys.exit(f"obter_publicador: {erro}")
