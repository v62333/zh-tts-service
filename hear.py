"""聽成文字的獨立行程（用 .venv 執行）。每行輸入 {"id","wav"}，輸出 HEAR {"id","text"}
Whisper 原本不管多短都當 30 秒算；這裡只算實際長度（至少 20 秒），錯字沒有變多、時間少約四成。再短就會開始重複跳針。"""
import sys, json, re, numpy as np, soundfile as sf, mlx.core as mx, mlx_whisper
from mlx_whisper.audio import log_mel_spectrogram
from mlx_whisper.decoding import decode, DecodingOptions
from mlx_whisper.transcribe import ModelHolder
from opencc import OpenCC
M = "mlx-community/whisper-large-v3-turbo"; cc = OpenCC("s2tw"); HINT = "以下是繁體中文的電話對話。"
GHOST = re.compile(r"字幕|謝謝(大家)?(的)?(觀看|收看)|訂閱|按讚|點贊|明鏡|Amara|索蘭婭|下期再見|以下是.{0,10}對話")     # Whisper 聽到雜音時常編出的字
def loop(t): t = re.sub(r"\W", "", t); return bool(re.search(r"(.{2,})\1\1|(.{5,})\2|(.)\3{4}", t))
def short(a, least):
    m = ModelHolder.get_model(M, mx.float16); full = m.encoder._positional_embedding; n = int(np.ceil(max(least, len(a) / 16000 + 4) * 50)) * 2
    mel = log_mel_spectrogram(np.pad(a, (0, n * 160 - len(a))), n_mels=m.dims.n_mels)[:n].astype(mx.float16); m.encoder._positional_embedding = full[:n // 2]
    try: r = decode(m, mel, DecodingOptions(language="zh", temperature=0.0, prompt=HINT, without_timestamps=True, sample_len=120))
    finally: m.encoder._positional_embedding = full
    return "" if r.no_speech_prob > 0.6 and r.avg_logprob < -0.8 else r.text
def whole(a):
    r = mlx_whisper.transcribe(a, path_or_hf_repo=M, language="zh", temperature=0.0, condition_on_previous_text=False, initial_prompt=HINT)
    return "".join(s["text"] for s in r["segments"] if not (s["no_speech_prob"] > 0.6 and s["avg_logprob"] < -0.8) and s["compression_ratio"] < 2.4)
def hear(wav):
    a = sf.read(wav, dtype="float32")[0] if isinstance(wav, str) else wav; t = short(a, 20) if len(a) < 26 * 16000 else whole(a)
    if loop(t): t = whole(a)
    t = cc.convert(t).replace("臺", "台").strip(); t = re.sub(r",\s*", "，", t).replace("?", "？").replace("!", "！"); return "" if GHOST.search(t) or not re.search(r"\w", t) else t
if __name__ == "__main__":
    hear(np.zeros(16000, np.float32)); print('HEAR {"id": "ready"}', flush=True)
    for line in sys.stdin:
        q = json.loads(line)
        try: o = dict(id=q["id"], text=hear(q["wav"]))
        except Exception as e: o = dict(id=q["id"], text="", error=repr(e)[:200]); print(o, file=sys.stderr, flush=True)
        print("HEAR " + json.dumps(o, ensure_ascii=False), flush=True)
