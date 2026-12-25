"""gate_asr.py <資料夾>...：把音檔聽回文字，算念錯音節數（用 .venv 執行）"""
import sys, json, re, os, mlx_whisper
from score80 import py, plain, dist, judge
from mlx_whisper.tokenizer import get_tokenizer
S = {s["id"]: s for s in json.load(open("test80.json"))}
tk = get_tokenizer(True, num_languages=100, language="zh", task="transcribe"); bad = [-1] + [i for i in range(tk.eot) if re.search(r"[0-9%$]", tk.decode([i]))]
for d in sys.argv[1:]:
    o = {}
    for f in sorted(os.listdir(d)):
        if f.endswith(".wav"):
            i = f[:-4]; h = mlx_whisper.transcribe(f"{d}/{f}", path_or_hf_repo="mlx-community/whisper-large-v3-turbo", language="zh", suppress_tokens=bad)["text"]
            a, b = py(plain(S[i]["text"])), py(plain(h)); o[i] = dict(heard=h[:120], err=min(dist(a, b), len(a)), n=len(a), why=judge(S[i], h))
    json.dump(o, open(f"{d}/asr.json", "w"), ensure_ascii=False, indent=1)
