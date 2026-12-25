"""talk_eval/score.py <題目資料夾>：每個音檔接 0.22 秒安靜，記下語氣分數、聽成的文字、內容分數 → scores.json（.venv-mlx 執行）"""
import sys, json, subprocess, time, numpy as np, soundfile as sf; sys.path.insert(0, ".")
import mlx.core as mx
from mlx_audio.vad import load
from brain import Brain
D = sys.argv[1]; R = json.load(open(f"{D}/set.json")); rng = np.random.default_rng(0)
h = subprocess.Popen([".venv/bin/python", "hear.py"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
def out():
    while not (l := h.stdout.readline()).startswith("HEAR "): assert l, "聽寫程式停止了"
    return json.loads(l[5:])
out(); T = load("models/smart-turn")
for r in R:
    a = sf.read(f"{D}/wav/{r['id']}.wav", dtype="float32")[0]; n = len(a) + 3520; a = np.pad(a, (0, 3520)) + rng.normal(0, .0005, n).astype(np.float32)
    r["tone"] = round(T.predict_endpoint(a).probability, 3); sf.write(f"{D}/tmp.wav", a, 16000)
    t = time.time(); print(json.dumps(dict(id=r["id"], wav=f"{D}/tmp.wav")), file=h.stdin, flush=True); r["heard"] = out()["text"]; r["asr_s"] = round(time.time() - t, 2)
h.kill(); B = Brain()
for r in R: t = time.time(); r["content"] = round(B.judge(r["heard"]), 4) if r["heard"] else None; r["judge_s"] = round(time.time() - t, 3)
json.dump(R, open(f"{D}/scores.json", "w"), ensure_ascii=False, indent=1); print("DONE", len(R), "聽寫中位", np.median([r["asr_s"] for r in R]), "內容判斷中位", np.median([r["judge_s"] for r in R]))
