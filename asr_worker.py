"""常駐的念對檢查：每行輸入 {"wav","text"}，輸出 {"err","n","heard"}（用 .venv 執行）"""
import sys, json, re, mlx_whisper
from score80 import py, plain, dist
from mlx_whisper.tokenizer import get_tokenizer
tk = get_tokenizer(True, num_languages=100, language="zh", task="transcribe"); bad = [-1] + [i for i in range(tk.eot) if re.search(r"[0-9%$]", tk.decode([i]))]
for line in sys.stdin:
    q = json.loads(line)
    try:
        h = mlx_whisper.transcribe(q["wav"], path_or_hf_repo="mlx-community/whisper-large-v3-turbo", language="zh", suppress_tokens=bad)["text"]
        a, b = py(plain(q["text"])), py(plain(h)); o = dict(err=min(dist(a, b), len(a)), n=len(a), heard=h[:100])
    except Exception as e: o = dict(error=repr(e))
    print("ASR " + json.dumps(o, ensure_ascii=False), flush=True)
