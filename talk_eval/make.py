"""talk_eval/make.py <dev|test> <聲音...>：產生「講完／沒講完」測試音檔。沒講完＝念完整句，在逗號停頓處切斷，語調是句中的語調。
聲音用 macOS 內建中文語音，跟本專案的語音模型無關。題目在 <組>/text.json，輸出 <組>/wav/ 與標準答案 <組>/set.json"""
import json, os, subprocess, sys, numpy as np, soundfile as sf
D = f"talk_eval/{sys.argv[1]}"; Q = json.load(open(f"{D}/text.json")); P, S = Q["pairs"], Q["short"]; os.makedirs(f"{D}/wav", exist_ok=True)
# pairs＝(前半, 後半)：念「前半，後半。」；前半單獨是沒講完，整句是講完。short＝完整的短句，容易被誤判成沒講完
rows = []
def speak(voice, text, f):
    subprocess.run(["say", "-v", voice, "-o", f, "--file-format=WAVE", "--data-format=LEI16@16000", text], check=True); return sf.read(f, dtype="float32")[0]
def trim(a):
    i = np.flatnonzero(np.abs(a) > 0.01); return a[max(i[0] - 1600, 0): i[-1] + 480]
def cut(a):
    """找中間最長的安靜段（逗號停頓），切在它的開頭"""
    w = 160; e = np.array([np.abs(a[i:i + w]).max() for i in range(0, len(a) - w, w)]); q = e < 0.01; best = (0, 0); i = 0
    while i < len(q):
        j = i
        while j < len(q) and q[j]: j += 1
        if j - i > best[0] and len(q) * .15 < i < len(q) * .92: best = (j - i, i)
        i = max(j, i + 1)
    return None if best[0] < 8 else a[:best[1] * w + 480]
def add(id, a, done, text, voice):
    sf.write(f"{D}/wav/{id}.wav", a, 16000); rows.append(dict(id=id, done=done, text=text, voice=voice, sec=round(len(a) / 16000, 2)))
for v in sys.argv[2:]:
    for i, (x, y) in enumerate(P):
        a = trim(speak(v, f"{x}，{y}。", f"{D}/wav/tmp.wav")); c = cut(a); add(f"{v}_p{i}_full", a, True, x + "，" + y, v)
        if c is None: print("找不到停頓", v, x); continue
        add(f"{v}_p{i}_part", c, False, x, v)
    for i, x in enumerate(S): add(f"{v}_s{i}", trim(speak(v, x + "。", f"{D}/wav/tmp.wav")), True, x, v)
os.remove(f"{D}/wav/tmp.wav"); json.dump(rows, open(f"{D}/set.json", "w"), ensure_ascii=False, indent=1); print(len(rows), sum(r["done"] for r in rows))
