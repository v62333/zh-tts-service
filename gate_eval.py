"""gate_eval.py <版本> <輸出資料夾>：逐句串流，存音檔與到貨時間（由 gate.py 以獨立行程呼叫）
載入完回報 @@ready，之後從標準輸入收到一個題號就念一句、念完回報 @@done；這樣 gate.py 才能讓兩個版本輪流念。"""
import sys, json, time, os, numpy as np, soundfile as sf, mlx.core as mx
from runner import Runner
name, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True)
S = {s["id"]: s["text"] for s in json.load(open("test80.json"))}
r = Runner(name); mx.reset_peak_memory(); print("@@ready", flush=True)
with open(f"{out}/rows.jsonl", "w") as f:
    for i in map(str.strip, sys.stdin):
        if i == "warm":                           # 暖身不列入成績，也不算進故障計數
            for _ in r.e.stream("您好，這裡是客服中心。"): pass
            print("@@done", flush=True); continue
        t = time.perf_counter(); ch = []; w = []
        for a in r.stream(S[i]): ch.append((time.perf_counter() - t, len(a))); w.append(a)
        w = np.concatenate(w); sf.write(f"{out}/{i}.wav", w, r.sr)
        f.write(json.dumps(dict(id=i, ch=ch, audio=len(w) / r.sr, sr=r.sr, peak=mx.get_peak_memory() / 1e9)) + "\n"); f.flush(); print("@@done", flush=True)
