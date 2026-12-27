"""守門員：gate.py <候選版本> [--base 正式版]
候選與正式版在同一台電腦逐句輪流量測；全部通過才寫入 approved.json，服務只接受名單內的版本。結束碼 0＝放行、1＝擋下、2＝電腦狀況不適合量測，不算。"""
import sys, json, os, subprocess, time, shutil, hashlib, select, numpy as np
from stream_bench import play
IDS = ["T01", "T14", "T27", "T45"] + [f"T{i}" for i in range(57, 81)]; N = len(IDS)
TH = dict(first_p95=0.8, ratio_med=0.8, ratio_max=1.0, gaps=0, err_extra=3, words_extra=1, first_rel=1.25, ratio_rel=1.25, mem_rel=1.15)
def fp(v):
    """指紋＝版本設定＋會影響聲音的程式；任何一個改了就要重新過關"""
    h = hashlib.sha256(json.dumps(json.load(open("versions.json"))[v], sort_keys=True).encode())
    for f in ("engine.py", "normalize.py", "runner.py", "worker.py"): h.update(open(f, "rb").read())
    return h.hexdigest()[:12]
class Reader:
    """一個版本一個行程，叫它念一句才念一句。當掉或逾時就記下來，不影響另一個版本"""
    def __init__(self, v, d, cmd=None):
        shutil.rmtree(d, ignore_errors=True); os.makedirs(d); self.code = None; self.buf = b""
        self.p = subprocess.Popen(cmd or [".venv-mlx/bin/python", "gate_eval.py", v, d], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(f"{d}/err.log", "w"))
        self.wait("@@ready", 180)
    def wait(self, word, sec):
        end = time.time() + sec
        while self.code is None:
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                if line.strip() == word.encode(): return
            left = end - time.time()
            if left <= 0 or not select.select([self.p.stdout], [], [], left)[0]: self.p.kill(); self.p.wait(); self.code = "逾時"; return
            x = os.read(self.p.stdout.fileno(), 65536)
            if not x: self.code = self.p.wait() or "提早結束"
            self.buf += x
    def say(self, i):
        if self.code is not None: return
        try: self.p.stdin.write(f"{i}\n".encode()); self.p.stdin.flush()
        except OSError: pass
        self.wait("@@done", 60)
    def close(self):
        if self.code is None:
            self.p.stdin.close()
            try: self.code = self.p.wait(30)
            except subprocess.TimeoutExpired: self.p.kill(); self.p.wait(); self.code = "逾時"
        return self.code
def measure(pairs, first=0):
    """逐句輪流念，每句對調先後：電腦中途變忙時兩邊一起變慢，才不會只怪到其中一個"""
    R = []
    try:
        for v, d in pairs: R.append(Reader(v, d))
        for r in R: r.say("warm")      # 先載入的要等後載入的，第一句會慢好幾秒；兩邊都暖身才公平
        for n, i in enumerate(IDS):
            for r in R[::1 if (n + first) % 2 == 0 else -1]: r.say(i)
        return [r.close() for r in R]
    finally:
        for r in R:
            if r.p.poll() is None: r.p.kill(); r.p.wait()
def asr(*ds): subprocess.run([".venv/bin/python", "gate_asr.py", *ds], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def load(d, code=0):
    rows = [json.loads(x) for x in open(f"{d}/rows.jsonl")] if os.path.exists(f"{d}/rows.jsonl") else []
    a = json.load(open(f"{d}/asr.json")); m = dict(done=len(rows), code=code, err=sum(x["err"] for x in a.values()), syl=sum(x["n"] for x in a.values()), words=sum(any(w.startswith("沒聽到") for w in x["why"]) for x in a.values()))
    if rows:
        p = [play(r["ch"], r["sr"], 0.3) for r in rows]; q = [r["ch"][-1][0] / r["audio"] for r in rows]
        m.update(first_p95=float(np.percentile([x[0] for x in p], 95)), gaps=sum(x[1] for x in p), ratio_med=float(np.median(q)), ratio_max=max(q), peak=rows[-1]["peak"])
    return m
class BadEnvironment(Exception): pass
def env_ok(b):
    """正式版自己都達不到絕對標準（例如低耗電模式、別的程式搶資源），量到的不是新版好壞，不能拿來判定"""
    return b["first_p95"] <= TH["first_p95"] and b["ratio_med"] <= TH["ratio_med"] and b["ratio_max"] <= TH["ratio_max"] and b["gaps"] <= TH["gaps"]
def judge(b, c):
    k = [("沒有當掉、全部做完", f"{c['done']}/{N}", f"{N}/{N}", c["done"] == N and c["code"] == 0)]
    if c["done"] < N or c["code"] != 0: return k
    k.append(("念錯字數", c["err"], f"≤ {b['err'] + TH['err_extra']}", c["err"] <= b["err"] + TH["err_extra"]))
    k.append(("號碼與英文念錯句數", c["words"], f"≤ {b['words'] + TH['words_extra']}", c["words"] <= b["words"] + TH["words_extra"]))
    lim = lambda key, rel: min(TH[key], b[key] * TH[rel])
    k.append(("開口時間（95%）", round(c["first_p95"], 2), f"≤ {lim('first_p95','first_rel'):.2f} 秒", c["first_p95"] <= lim("first_p95", "first_rel")))
    k.append(("播放中斷", c["gaps"], "0 次", c["gaps"] == 0))
    k.append(("速度中位數", round(c["ratio_med"], 2), f"≤ {lim('ratio_med','ratio_rel'):.2f}", c["ratio_med"] <= lim("ratio_med", "ratio_rel")))
    k.append(("速度最慢一句", round(c["ratio_max"], 2), f"≤ {TH['ratio_max']}", c["ratio_max"] <= TH["ratio_max"]))
    k.append(("記憶體峰值 GB", round(c["peak"], 2), f"≤ {b['peak'] * TH['mem_rel']:.2f}", c["peak"] <= b["peak"] * TH["mem_rel"]))
    return k
HARD = ("沒有當掉、全部做完", "念錯字數", "號碼與英文念錯句數")
def compare(v, base, root):
    """速度類會受電腦當下狀況影響：只有速度類不及格時，對調先後重測一次，重測全部通過才放行。念錯與當掉不重測。"""
    rounds = []
    for n in (1, 2):
        db, dc = f"{root}/{v}__base{n}", f"{root}/{v}__cand{n}"
        code = dict(zip((db, dc), measure([(base, db), (v, dc)], n - 1)))
        asr(db, dc); b, c = load(db, code[db]), load(dc, code[dc]); assert b["done"] == N and code[db] == 0, "正式版自己沒跑完，這次不算"
        k = judge(b, c)
        if not env_ok(b) and all(x[3] for x in k if x[0] in HARD): raise BadEnvironment(f"正式版這次開口 {b['first_p95']:.2f} 秒、速度 {b['ratio_med']:.2f}（最慢一句 {b['ratio_max']:.2f}）、中斷 {b['gaps']} 次")   # 念錯與當掉不受電腦快慢影響，照樣擋
        rounds.append(dict(checks=k, base=b, cand=c)); bad = [x[0] for x in k if not x[3]]
        if not bad or any(x in HARD for x in bad): break
    return not bad, rounds
def main():
    v = sys.argv[1]; base = sys.argv[3] if "--base" in sys.argv else json.load(open("state.json"))["stable"] if os.path.exists("state.json") else "v1-4bit"; t = time.time(); root = "gate_runs"
    A = json.load(open("approved.json")) if os.path.exists("approved.json") else {}
    A.pop(v, None); json.dump(A, open("approved.json", "w"), indent=1)      # 重測期間先取消資格
    try: ok, rounds = compare(v, base, root)
    except BadEnvironment as e: print(f"GATE {v} → 不算：電腦狀況不適合量測（{e}）。請接上電源、關掉低耗電模式與吃資源的程式再試"); sys.exit(2)
    if ok: A[v] = dict(fingerprint=fp(v), at=time.strftime("%F %T")); json.dump(A, open("approved.json", "w"), indent=1)
    json.dump(dict(version=v, passed=ok, rounds=rounds), open(f"{root}/{v}.json", "w"), ensure_ascii=False, indent=1)
    print(f"GATE {v} → {'放行' if ok else '擋下'}（{time.time()-t:.0f} 秒，量了 {len(rounds)} 輪）")
    for n, r in enumerate(rounds, 1): print(f"GATE  第 {n} 輪", "全過" if all(x[3] for x in r["checks"]) else "；".join(f"❌{x[0]} {x[1]} 門檻 {x[2]}" for x in r["checks"] if not x[3]))
    sys.exit(not ok)
if __name__ == "__main__": main()
