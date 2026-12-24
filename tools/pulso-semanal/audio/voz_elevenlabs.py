"""Voz oficial do Pulso (ElevenLabs, voz escolhida pelo dono em 04/11/2026): um seg_NNN.wav por trecho.
Mesmos parâmetros do Studio (pulso-videos/elevenlabs/tts_elevenlabs.py), para o app e o Instagram soarem iguais.
Cache por trecho em <pasta_cache>: uma nova tentativa com menos notícias só paga a fala que mudou.
Sem nova tentativa automática: erro da API para o script e o render.mjs cai na voz local (Kokoro).
A chave vem só de ELEVENLABS_API_KEY no ambiente; nunca é impressa nem gravada.
Uso: voz_elevenlabs.py <pasta_audio> <pasta_cache> <roteiro.json>
"""
import base64, hashlib, json, os, sys, urllib.error, urllib.request, wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from roteiro_parse import parse  # noqa: E402

API = "https://api.elevenlabs.io"
VOZ = "A0vayB3pXPiiEvllfYw5"  # candidatas.json "I" do Studio
MODELO = "eleven_v4"
AJUSTES = {"stability": 0.5, "similarity_boost": 0.75}
SEED = 4242
FORMATO = "pcm_24000"
SR = 24000
TETO = int(os.environ.get("PULSO_NEWS_ELEVEN_TETO", "2500"))  # caracteres novos por execução; o episódio tem ~1300


def chave_cache(fala):
    return hashlib.sha256(json.dumps([fala, VOZ, MODELO, AJUSTES, SEED, FORMATO]).encode()).hexdigest()[:16]


def falas_do_roteiro(roteiro):
    return [" ".join(u["fala"] for u in parse(texto)) for _, texto, _ in roteiro]


def a_gerar(falas, cache):
    return [(i, f, chave_cache(f)) for i, f in enumerate(falas) if not os.path.exists(os.path.join(cache, f"{chave_cache(f)}.wav"))]


def sintetizar(chave_api, fala, anteriores):
    corpo = {"text": fala, "model_id": MODELO, "language_code": "pt", "voice_settings": AJUSTES, "seed": SEED}
    if anteriores:
        corpo["previous_request_ids"] = anteriores[-3:]
    req = urllib.request.Request(f"{API}/v1/text-to-speech/{VOZ}/with-timestamps?output_format={FORMATO}",
                                 data=json.dumps(corpo).encode(),
                                 headers={"xi-api-key": chave_api, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return base64.b64decode(json.load(r)["audio_base64"]), r.headers.get("request-id"), int(r.headers.get("character-cost") or 0)
    except urllib.error.HTTPError as e:
        sys.exit(f"ElevenLabs respondeu {e.code}: {e.read().decode(errors='replace')[:300]}")


def grava_wav(caminho, pcm):
    parcial = caminho + ".partial"
    with wave.open(parcial, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm)
    os.replace(parcial, caminho)


def main():
    audio, cache, caminho_roteiro = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(caminho_roteiro, encoding="utf-8") as entrada:
        roteiro = json.load(entrada)
    falas = falas_do_roteiro(roteiro)
    faltam = a_gerar(falas, cache)
    novos = sum(len(f) for _, f, _ in faltam)
    if novos > TETO:
        sys.exit(f"PARE: {novos} caracteres novos passam do teto de {TETO} (PULSO_NEWS_ELEVEN_TETO).")
    gasto = 0
    if faltam:
        chave_api = os.environ.get("ELEVENLABS_API_KEY", "").strip()
        if not chave_api:
            sys.exit("ELEVENLABS_API_KEY ausente no ambiente.")
        os.makedirs(cache, exist_ok=True)
        anteriores = []
        for i, fala, chave in faltam:
            pcm, rid, custo = sintetizar(chave_api, fala, anteriores)
            grava_wav(os.path.join(cache, f"{chave}.wav"), pcm)
            gasto += custo
            if rid:
                anteriores.append(rid)
            print(f"seg {i:03d} gerado (custo {custo})", flush=True)
    os.makedirs(os.path.join(audio, "segs"), exist_ok=True)
    for i, fala in enumerate(falas):
        with open(os.path.join(cache, f"{chave_cache(fala)}.wav"), "rb") as o, open(os.path.join(audio, "segs", f"seg_{i:03d}.wav"), "wb") as d:
            d.write(o.read())
    with open(os.path.join(audio, "sintese.json"), "w", encoding="utf-8") as s:
        json.dump({"provedor": "elevenlabs", "modelo": MODELO, "voz": VOZ, "ajustes": AJUSTES, "seed": SEED, "segmentos": len(roteiro),
                   "roteiro_sha256": hashlib.sha256(json.dumps(roteiro, ensure_ascii=False).encode()).hexdigest()},
                  s, ensure_ascii=False, indent=1)
    print(f"ElevenLabs: {len(falas)} trechos, {len(faltam)} gerados, {novos} caracteres, créditos {gasto}", flush=True)


if __name__ == "__main__":
    main()
