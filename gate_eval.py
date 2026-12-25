"""gate_eval.py <版本> <輸出資料夾>：逐句串流，存音檔與到貨時間（由 gate.py 以獨立行程呼叫）"""
import sys, json, time, os, numpy as np, soundfile as sf, mlx.core as mx
from runner import Runner
name, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True)
ids = ["T01","T14","T27","T45"] + [f"T{i}" for i in range(57, 81)]
S = {s["id"]: s["text"] for s in json.load(open("test80.json"))}
r = Runner(name); mx.reset_peak_memory()
with open(f"{out}/rows.jsonl", "w") as f:
    for i in ids:
        t = time.perf_counter(); ch = []; w = []
        for a in r.stream(S[i]): ch.append((time.perf_counter() - t, len(a))); w.append(a)
        w = np.concatenate(w); sf.write(f"{out}/{i}.wav", w, r.sr)
        f.write(json.dumps(dict(id=i, ch=ch, audio=len(w) / r.sr, sr=r.sr, peak=mx.get_peak_memory() / 1e9)) + "\n"); f.flush()
