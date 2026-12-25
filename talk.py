"""第二版：用網頁麥克風跟它說話。只綁本機 127.0.0.1:8771，全程離線。
麥克風 → 人聲偵測 → 講完沒（內容＋語氣）→ 聽寫 → 對話模型 → 第一版的語音服務（gateway.py）→ 喇叭"""
import asyncio, json, os, struct, subprocess, tempfile, time, wave
from contextlib import asynccontextmanager
import httpx, numpy as np, mlx.core as mx
mx.set_default_device(mx.cpu)          # 人聲偵測與語氣判斷很小，放 CPU，不跟語音模型搶顯示晶片
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from mlx_audio.vad import load
from gateway import port
from turn import Turn, patience, aside, sentences, clean, heard_part, FRAME, SR, HOLD, BLIP
TTS = os.environ.get("TTS_URL", "http://127.0.0.1:8770"); OUT = 24000; ORIGIN = {"http://127.0.0.1:8771", "http://localhost:8771"}
SYSTEM = """你是中文語音助理，正在跟對方講電話。用台灣口語回答，每次只說一到兩句，三十字左右，像真人聊天。
不要條列、不要表情符號、不要括號說明，也不要夾英文單字。聽不清楚就請對方再說一次；不知道的事就說不知道，不要編造。
你完全離線：不能上網、不能查訂單或帳戶、不能替對方辦任何事，也不知道現在的時間、天氣和新聞。被問到就直說。"""
P = {}; busy = False
async def ready(url, proc=None, limit=180):
    t = time.time()
    async with httpx.AsyncClient() as c:
        while time.time() - t < limit:
            if proc and proc.poll() is not None: raise RuntimeError("子程式啟動失敗，請看 talk_*.log")
            try: await c.get(url, timeout=2); return
            except httpx.HTTPError: await asyncio.sleep(0.5)
    raise RuntimeError(f"{url} 啟動逾時")
async def start_brain():
    n = port(); P["brain"] = f"http://127.0.0.1:{n}"; P["proc"] = subprocess.Popen([".venv-mlx/bin/python", "brain.py", str(n)], stdout=subprocess.DEVNULL, stderr=open("talk_brain.log", "w")); await ready(P["brain"], P["proc"])
    async with P["http"].stream("POST", f"{P['brain']}/chat", json=dict(messages=[dict(role="system", content=SYSTEM), dict(role="user", content="你好")]), timeout=60) as r: await r.aread()      # 先算好固定的開場指示，第一句才不會慢
class Ears:
    """聽寫行程；每個請求有編號，取消了也不會對錯答案"""
    async def start(self):
        self.p = await asyncio.create_subprocess_exec(".venv/bin/python", "hear.py", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=open("talk_hear.log", "w")); self.w = {}; self.n = 0; self.up = asyncio.get_running_loop().create_future(); self.t = asyncio.create_task(self.read())
    async def read(self):
        while l := await self.p.stdout.readline():
            if not l.startswith(b"HEAR "): continue
            r = json.loads(l[5:])
            if r["id"] == "ready": self.up.set_result(1); continue
            f = self.w.pop(r["id"], None); os.path.exists(r["id"]) and os.remove(r["id"])
            if f and not f.done(): f.set_result(r["text"])
        for f in [self.up, *self.w.values()]: f.done() or f.set_exception(RuntimeError("聽寫程式停止了"))
        self.w.clear()
    async def hear(self, a):
        if self.p.returncode is not None or self.t.done(): await self.start()
        await asyncio.wait_for(asyncio.shield(self.up), 120)
        fd, f = tempfile.mkstemp(suffix=".wav"); os.close(fd)
        with wave.open(f, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
        r = self.w[f] = asyncio.get_running_loop().create_future(); self.p.stdin.write((json.dumps(dict(id=f, wav=f)) + "\n").encode()); await self.p.stdin.drain()
        return await asyncio.wait_for(r, 30)
class Talk:
    def __init__(self, ws): self.ws = ws; self.hist = []; self.turn = Turn(); self.st = P["vad"].initial_state(sample_rate=SR); self.pre = []; self.buf = []; self.odd = b""; self.think = self.reply = None; self.rid = 0; self.playing = False; self.played = 0.0; self.barge = False; self.items = []; self.judged = None; self.stats = {}; self.user = ""; self.send_lock = asyncio.Lock()
    async def say(self, **k):
        async with self.send_lock: await self.ws.send_text(json.dumps(k, ensure_ascii=False))
    async def audio(self, b):
        async with self.send_lock: await self.ws.send_bytes(b)
    # ---- 耳朵：每 0.032 秒一格 ----
    async def frame(self, x):
        p, self.st = P["vad"].feed(x, self.st, sample_rate=SR); e = self.turn.feed(float(p.item()))
        self.pre = (self.pre + [x])[-12:]                   # 留住開口前 0.4 秒，免得第一個字被切掉
        if e == "start": self.buf += self.pre
        elif self.turn.on: self.buf.append(x)
        self.buf = self.buf[-int(60 * SR / FRAME):]
        if e == "start": await self.opened()
        elif e == "again": await self.opened()
        elif e == "check": self.check()
        if self.barge and self.turn.spoken > HOLD: await self.interrupt()
        if self.judged and self.turn.on and not self.barge and self.turn.silence >= self.judged[1]: await self.finish()
    async def opened(self):
        """聽到人聲"""
        self.judged = None
        if self.think: self.think.cancel(); self.think = None
        if self.playing:                                    # 正在說話：先暫停播放，再看是不是真的插話
            if not self.barge: self.barge = True; await self.say(type="pause")
        elif self.reply: await self.stop(); await self.say(type="status", v="listen", note="你還沒講完，我繼續聽")      # 還沒出聲就又開口：接著聽，跟前面的話合在一起
        else: await self.say(type="status", v="listen")
    def check(self):
        a = np.concatenate(self.buf)
        self.think = asyncio.create_task(self.guard(self.judge, a, time.perf_counter() - self.turn.silence))
    async def guard(self, f, *a):
        try: await f(*a)
        except asyncio.CancelledError: raise
        except (WebSocketDisconnect, RuntimeError, httpx.HTTPError, asyncio.TimeoutError) as e:
            print("ERR", repr(e), flush=True)
            try:
                await self.reset_all(); await self.say(type="error", v="剛剛出了點問題，請稍等")
                if P["proc"].poll() is not None: await start_brain()      # 對話模型當掉就重開
                await self.say(type="status", v="idle", note="可以了，請再說一次")
            except (WebSocketDisconnect, RuntimeError): pass
    async def judge(self, a, t_end):
        if self.barge:
            n = self.turn.spoken; blip = n < BLIP
            if blip: await self.resume()
            text = await P["ears"].hear(a)
            if aside(text, n): return None if blip else await self.resume(text)
            await self.interrupt()
            if blip: self.stats = {}; return await self.answer(text)
        tone = P["tone"].predict_endpoint(a).probability; t0 = time.perf_counter(); text = await P["ears"].hear(a); t1 = time.perf_counter()
        if not text: self.quiet(); await self.say(type="status", v="idle"); return
        r = await P["http"].post(f"{P['brain']}/judge", json=dict(text=text), timeout=20); c = r.json()["p"]; w = patience(text, c, tone)
        self.stats = dict(t_end=t_end, asr=round(t1 - t0, 2), judge=round(time.perf_counter() - t1, 2), content=round(c, 2), tone=round(tone, 2), wait=w)
        await self.say(type="heard", text=text, content=round(c, 2), tone=round(tone, 2), wait=w); self.judged = (text, w)
    def quiet(self): self.turn.reset(); self.buf = []; self.judged = None
    async def finish(self):
        """確定講完：開始回答。聲音先留著，萬一還沒出聲對方又開口，就接在一起重聽"""
        text = self.judged[0]; self.judged = None; self.turn.reset(); self.user = text; await self.answer(text)
    async def answer(self, text):
        self.rid += 1; self.items = []; self.played = 0.0; await self.say(type="user", text=text, id=self.rid); self.reply = asyncio.create_task(self.guard(self.speak, text, self.rid))
    # ---- 嘴巴 ----
    async def speak(self, text, rid):
        q = asyncio.Queue(); t0 = time.perf_counter(); s = self.stats; self.stats = {}
        async def think():
            buf = ""; n = 0; msgs = [dict(role="system", content=SYSTEM)] + self.hist[-12:] + [dict(role="user", content=text)]
            try:
                async with P["http"].stream("POST", f"{P['brain']}/chat", json=dict(messages=msgs), timeout=60) as r:
                    async for t in r.aiter_text():
                        out, buf = sentences(buf + t)
                        for x in out: await q.put(x)
                for x in sentences(buf, True)[0]: await q.put(x)
            finally: q.put_nowait(None)
        th = asyncio.create_task(think()); first = None
        try:
            while True:
                x = await q.get()
                if x is None: await th; break
                x = P["cc"].convert(clean(x)).replace("臺", "台")
                if not any(ch.isalnum() for ch in x): continue
                llm = time.perf_counter() - t0; n = 0; item = None
                async with P["http"].stream("POST", f"{TTS}/tts", json=dict(text=x[:300]), timeout=60) as r:
                    r.raise_for_status()
                    async for b in r.aiter_raw():
                        n += len(b); await self.audio(struct.pack("<I", rid) + b)
                        if item is None:
                            item = len(self.items); self.items.append((x, len(x) * 0.22)); await self.say(type="bot", text=x, id=rid)
                        if first is None and n >= OUT * 2 * 0.3:
                            first = time.perf_counter(); self.commit(text)
                            if s: await self.say(type="stats", id=rid, total=round(first - s["t_end"], 2), llm=round(llm, 2), tts=round(first - t0 - llm, 2), **{k: s[k] for k in ("asr", "judge", "content", "tone", "wait")})
                if item is not None: self.items[item] = (x, n / 2 / OUT)
            if self.items and first is None: self.commit(text)
            if not self.items: raise RuntimeError("沒有產生回答")
            await self.say(type="done", id=rid)
        finally: th.cancel()
    def commit(self, text): self.playing = True; self.buf = [] if not self.turn.on else self.buf; self.hist.append(dict(role="user", content=text))
    def remember(self, full):
        t = "".join(x for x, _ in self.items) if full else heard_part(self.items, self.played)
        if self.playing: self.hist.append(dict(role="assistant", content=t or "……"))
        self.items = []; self.playing = False
    async def stop(self):
        if self.reply: r, self.reply = self.reply, None; r.cancel(); await asyncio.gather(r, return_exceptions=True)
    async def interrupt(self):
        """真的插話：停止回答，只記住對方聽到的部分"""
        self.barge = False; r = self.rid; self.rid += 1; await self.stop(); self.remember(False); await self.say(type="stop", id=r); await self.say(type="status", v="listen", note="聽到你插話，我停下來了")
    async def resume(self, text=""): self.barge = False; self.quiet(); await self.say(type="resume", note=f"聽到「{text.strip('，。？！')}」，當成附和，繼續說" if text else "很短的一聲，先繼續說")
    async def ended(self, rid):
        if rid == self.rid and self.playing: self.barge = False; self.remember(True); self.reply = None; await self.say(type="status", v="listen" if self.turn.on else "idle")
    async def reset_all(self):
        me = asyncio.current_task(); self.barge = False
        for t in (self.think, self.reply):
            if t and t is not me: t.cancel()
        self.think = self.reply = None; r = self.rid; self.rid += 1; self.remember(False); self.quiet(); await self.say(type="stop", id=r); await self.say(type="status", v="idle")
    async def run(self):
        await self.say(type="status", v="idle")
        try:
            while True:
                m = await self.ws.receive()
                if m["type"] == "websocket.disconnect": return
                if b := m.get("bytes"):
                    self.odd += b
                    while len(self.odd) >= FRAME * 2: x = np.frombuffer(self.odd[:FRAME * 2], "<i2").astype(np.float32) / 32768; self.odd = self.odd[FRAME * 2:]; await self.frame(x)
                elif m.get("text"):
                    q = json.loads(m["text"]); k = q.get("type")
                    if k == "played" and q["id"] == self.rid: self.played = float(q["sec"])
                    elif k == "ended": self.played = float(q["sec"]) if q["id"] == self.rid else self.played; await self.ended(q["id"])
                    elif k == "text" and str(q["text"]).strip():
                        if self.playing: await self.interrupt()
                        await self.stop(); self.quiet(); await self.answer(str(q["text"]).strip()[:200])
        finally:
            for t in (self.think, self.reply):
                if t: t.cancel()
@asynccontextmanager
async def life(app):
    kids = []
    try:
        P.update(vad=load("models/silero-vad"), tone=load("models/smart-turn"), http=httpx.AsyncClient(), ears=Ears()); P["tone"].predict_endpoint(np.zeros(SR, np.float32))
        from opencc import OpenCC; P["cc"] = OpenCC("s2twp")
        try: await P["http"].get(f"{TTS}/state", timeout=2)
        except httpx.HTTPError: kids.append(subprocess.Popen([".venv-mlx/bin/python", "gateway.py"], stdout=open("gateway.log", "w"), stderr=subprocess.STDOUT))
        await P["ears"].start(); await start_brain(); await ready(f"{TTS}/state", kids[0] if kids else None); await P["ears"].up
        print("好了，打開 http://127.0.0.1:8771", flush=True); yield
    finally:
        if "proc" in P: kids.append(P["proc"])
        for k in kids: k.terminate()
        for k in kids:
            try: k.wait(10)
            except subprocess.TimeoutExpired: k.kill()
        if getattr(P.get("ears"), "p", None) and P["ears"].p.returncode is None: P["ears"].p.kill()
app = FastAPI(lifespan=life)
@app.get("/")
def page(): return FileResponse("talk.html")
@app.websocket("/ws")
async def ws(s: WebSocket):
    global busy
    if s.headers.get("origin") not in ORIGIN: await s.close(1008); return      # 別的網站不能偷偷連進來
    await s.accept()
    if busy: await s.send_text(json.dumps(dict(type="error", v="已經有另一個視窗在通話", fatal=True), ensure_ascii=False)); await s.close(); return
    busy = True
    try: await Talk(s).run()
    except (WebSocketDisconnect, RuntimeError) as e: print("WS", repr(e), flush=True)
    finally: busy = False
if __name__ == "__main__":
    import uvicorn; uvicorn.run(app, host="127.0.0.1", port=8771, log_level="warning")
