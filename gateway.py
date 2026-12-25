"""對外入口：把請求分給正式版與新版，新版變差就自動退回。只綁本機 127.0.0.1:8770"""
import asyncio, json, os, subprocess, time, socket, random, wave, re
from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel, Field
from gate import fp
from stream_bench import play
from rollout import decide, too_long
SR = 24000; S = dict(stable=None, canary=None, share=0.0); W = {}; LOG = []; EV = []; ROWS = []; lock = asyncio.Lock(); tasks = set(); asrp = None
def ev(m): EV.append(dict(t=time.strftime("%T"), msg=m)); print("EV", m, flush=True)
def bg(c): t = asyncio.create_task(c); tasks.add(t); t.add_done_callback(tasks.discard)
def save(): json.dump(dict(stable=S["stable"]), open("state.json.tmp", "w")); os.replace("state.json.tmp", "state.json")
def port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]
async def start(v):
    p = port(); proc = subprocess.Popen([".venv-mlx/bin/python", "worker.py", v, str(p)], stdout=subprocess.DEVNULL, stderr=open(f"worker_{v}.log", "w")); t = time.time()
    async with httpx.AsyncClient() as c:
        while time.time() - t < 90:
            if proc.poll() is not None: raise RuntimeError(f"{v} 啟動失敗")
            try:
                await c.get(f"http://127.0.0.1:{p}/", timeout=1); W[v] = (proc, p); return
            except httpx.HTTPError: await asyncio.sleep(0.5)
    proc.kill(); raise RuntimeError(f"{v} 啟動逾時")
def stop(v):
    w = W.pop(v, None)
    if w: w[0].kill(); w[0].wait()
async def act():
    v = S["canary"]
    if not v: return
    a, why = decide(ROWS)
    if a == "rollback": S.update(canary=None, share=0.0); stop(v); ev(f"⛔ {v} 已自動退回：{why}（共接了 {len(ROWS)} 個請求）")
    elif a == "promote": old = S["stable"]; S.update(stable=v, canary=None, share=0.0); save(); stop(old); ev(f"✅ {v} 轉為正式版：{why}")
async def start_asr():
    global asrp
    asrp = await asyncio.create_subprocess_exec(".venv/bin/python", "asr_worker.py", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
async def ask_asr(q):
    asrp.stdin.write((json.dumps(q) + "\n").encode()); await asrp.stdin.drain()
    while True:
        l = await asyncio.wait_for(asrp.stdout.readline(), 90)
        if not l: raise RuntimeError("檢查程式停止了")
        if l.startswith(b"ASR "): return json.loads(l[4:])
async def check(row, pcm, text):
    """事後把新版的聲音聽回文字；跟生成共用同一把鎖，不干擾正在播放的請求"""
    f = f"gate_runs/live_{row['id']}.wav"
    with wave.open(f, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm)
    async with lock:
        if S["canary"] != row["version"]: os.remove(f); return      # 已經退回，不用再檢查
        try: r = await ask_asr(dict(wav=f, text=text))
        except (asyncio.TimeoutError, RuntimeError, OSError) as e:
            ev(f"念對檢查失敗，重新啟動檢查程式：{e!r}")
            if asrp.returncode is None: asrp.kill()
            await start_asr(); return
        finally: os.remove(f)
        if "error" in r: ev("念對檢查失敗：" + r["error"][:80]); return
        row.update(err=r["err"], n=r["n"], heard=r["heard"])
        if S["canary"] == row["version"] and row in ROWS: await act()
async def speak(text):
    async with lock:
        order = ([S["canary"]] if S["canary"] and random.random() < S["share"] else []) + [S["stable"]] * 2   # 正式版失敗會重啟再試一次
        t0 = time.perf_counter()
        for k, v in enumerate(order):
            row = dict(id=len(LOG), version=v, text=text, status="ok", first=None, gaps=0, long=False, err=None, n=None, fallback=k > 0, heard_by_user=False); ch = []; pcm = bytearray(); LOG.append(row); done = False
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(10, connect=2)) as c, c.stream("POST", f"http://127.0.0.1:{W[v][1]}/", json=dict(text=text)) as r:
                    r.raise_for_status(); odd = b""
                    async for b in r.aiter_raw():
                        b = odd + b; odd = b[len(b) // 2 * 2:]; b = b[:len(b) // 2 * 2]
                        if not b: continue
                        ch.append((time.perf_counter() - t0, len(b) // 2)); pcm += b; row["heard_by_user"] = True; yield b
                        if too_long(len(pcm) / 2 / SR, len(text)): row.update(long=True, status="cut"); break
                if not pcm: raise RuntimeError("沒有聲音")
                done = True
            except (httpx.HTTPError, RuntimeError, KeyError) as e: row.update(status="error", detail=repr(e)[:100])
            finally:
                if not done and row["status"] == "ok": row["status"] = "left"      # 使用者自己關掉，不算新版的錯
                if ch: row["first"], row["gaps"], _ = play(ch, SR, 0.3); row["audio"] = len(pcm) / 2 / SR
            if v == S["canary"] and row["status"] != "left":
                ROWS.append(row)
                if row["status"] == "ok": bg(check(row, bytes(pcm), text))
                await act()
            if v == S["stable"] and row["status"] == "error":
                ev(f"正式版 {v} 出錯，重新啟動"); stop(v)
                try: await start(v)
                except RuntimeError as e: ev(f"⛔ {e}"); return
            if pcm: return               # 已經出過聲就不重播，避免使用者聽到兩次
@asynccontextmanager
async def life(app):
    S["stable"] = json.load(open("state.json"))["stable"] if os.path.exists("state.json") else "v1-4bit"; os.makedirs("gate_runs", exist_ok=True)
    await start_asr()
    await start(S["stable"]); ev(f"正式版 {S['stable']} 已就緒"); yield
    for v in list(W): stop(v)
    if asrp.returncode is None: asrp.kill()
app = FastAPI(lifespan=life)
class Say(BaseModel): text: str = Field(min_length=1, max_length=300)
class Can(BaseModel): version: str; share: float = Field(0.2, gt=0, le=1); skip_gate: bool = False
@app.get("/")
def page(): return FileResponse("live.html")
@app.post("/tts")
async def tts(q: Say):
    if not re.search(r"\w", q.text): raise HTTPException(422, "沒有可以念的文字")
    return StreamingResponse(speak(q.text), media_type="application/octet-stream")
@app.post("/canary")
async def canary(q: Can):
    if q.version not in json.load(open("versions.json")): raise HTTPException(404, "沒有這個版本")
    if S["canary"] or q.version in W: raise HTTPException(409, "已有新版在觀察，或它就是正式版")
    A = json.load(open("approved.json")) if os.path.exists("approved.json") else {}
    if not q.skip_gate and A.get(q.version, {}).get("fingerprint") != fp(q.version): ev(f"🚫 {q.version} 沒通過守門員，不准上線"); raise HTTPException(403, "沒通過守門員，不准上線")
    async with lock:
        if S["canary"]: raise HTTPException(409, "已有新版在觀察")
        try: await start(q.version)
        except RuntimeError as e: ev(f"⛔ {e}"); raise HTTPException(500, str(e))
        ROWS.clear(); S.update(canary=q.version, share=q.share); ev(f"{q.version} 開始接 {q.share:.0%} 的請求" + ("（測試用：跳過守門員）" if q.skip_gate else ""))
    return S
@app.get("/state")
def state(): return dict(**S, events=EV[-30:], log=[{k: v for k, v in r.items()} for r in LOG[-50:]], versions={k: v["note"] for k, v in json.load(open("versions.json")).items()}, approved=list(json.load(open("approved.json"))) if os.path.exists("approved.json") else [])
if __name__ == "__main__":
    import uvicorn; uvicorn.run(app, host="127.0.0.1", port=8770, log_level="warning")
