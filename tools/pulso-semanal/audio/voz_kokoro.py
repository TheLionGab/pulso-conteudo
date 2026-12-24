"""Voz local e sem custo (Kokoro 82M, pm_alex, tom baixado ~2,6 semitons): um seg_NNN.wav por trecho.
O dono pediu voz masculina grave (27/10): pm_alex sai com F0 ~135 Hz; asetrate x0,86 leva a ~116 Hz
sem mudar a duração (atempo compensa). É a voz do episódio editorial; a do caminho de reserva é a do Gemini (diario/voz.mjs).
Uso: voz_kokoro.py <pasta_audio> <pasta_modelo> <roteiro.json>
"""
import hashlib, json, os, subprocess, sys, tempfile
import soundfile as sf
from kokoro_onnx import Kokoro

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from roteiro_parse import parse  # noqa: E402

A, W = sys.argv[1], sys.argv[2]
with open(sys.argv[3], encoding="utf-8") as entrada:
    ROTEIRO = json.load(entrada)
SR = 24000
GRAVE = 0.86
k = Kokoro(f"{W}/kokoro-v1.0.onnx", f"{W}/voices-v1.0.bin")
os.makedirs(f"{A}/segs", exist_ok=True)
for i, (_, texto, _) in enumerate(ROTEIRO):
    fala = " ".join(u["fala"] for u in parse(texto))
    a, sr = k.create(fala, voice="pm_alex", speed=1.12, lang="pt-br")
    tmp = os.path.join(tempfile.gettempdir(), f"kk_{i:03d}.wav")
    sf.write(tmp, a, sr)
    filtro = f"asetrate={sr}*{GRAVE},aresample={SR},atempo={1 / GRAVE:.4f},equalizer=f=140:t=q:w=1:g=2"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-af", filtro, "-ar", str(SR), "-ac", "1",
                    f"{A}/segs/seg_{i:03d}.wav"], check=True)
    print(f"seg {i:03d} ok", flush=True)
json.dump({"provedor": "kokoro", "modelo": "kokoro-82m", "voz": f"pm_alex grave x{GRAVE}", "segmentos": len(ROTEIRO),
           "roteiro_sha256": hashlib.sha256(json.dumps(ROTEIRO, ensure_ascii=False).encode()).hexdigest()},
          open(f"{A}/sintese.json", "w"), ensure_ascii=False, indent=1)
