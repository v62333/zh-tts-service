"""第二版實機測試（talk.py 要先啟動）：用程式假裝成一個人即時說話，也假裝成瀏覽器在播放。
聲音來自 macOS 內建中文語音。tests/talk_check.py [只跑名稱含這些字的項目...]"""
import asyncio, json, os, struct, subprocess, sys, tempfile, time, numpy as np, soundfile as sf, websockets
URL = "ws://127.0.0.1:8771/ws"; O = "http://127.0.0.1:8771"; rng = np.random.default_rng(0)
MEMO = {}
def tts(t, v="Meijia"):
    if (t, v) not in MEMO: MEMO[t, v] = _tts(t, v)
    return MEMO[t, v]
def _tts(t, v):
    f = tempfile.mktemp(suffix=".wav"); subprocess.run(["say", "-v", v, "-o", f, "--file-format=WAVE", "--data-format=LEI16@16000", t], check=True); a = sf.read(f, dtype="float32")[0]; os.remove(f)
    i = np.flatnonzero(np.abs(a) > .01); return a[max(i[0] - 480, 0):i[-1] + 480]
class Person:
    async def __aenter__(self): self.ws = await websockets.connect(URL, origin=O, max_size=None); self.q = np.zeros(0, np.float32); self.ev = []; self.rid = None; self.got = 0; self.start = None; self.paused = 0; self.pa = None; self.done = False; self.gaps = 0; self.t = [asyncio.create_task(self.mic()), asyncio.create_task(self.recv())]; return self
    async def __aexit__(self, *a): [t.cancel() for t in self.t]; await self.ws.close()
    def played(self): return 0 if self.start is None else max(0, min(self.got, (self.pa or time.time()) - self.start - self.paused))
    async def mic(self):
        n = 0; t0 = time.time()
        while True:
            x, self.q = self.q[:512], self.q[512:]; x = np.pad(x, (0, 512 - len(x))) + rng.normal(0, .0005, 512); await self.ws.send((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()); n += 1
            if n % 3 == 0 and self.start: await self.ws.send(json.dumps(dict(type="played", id=self.rid, sec=self.played())))
            if self.done and self.start and not self.pa and self.played() >= self.got - .01: self.done = False; await self.ws.send(json.dumps(dict(type="ended", id=self.rid, sec=self.got))); self.start = None; self.ev.append((time.time(), dict(type="_ended")))
            await asyncio.sleep(max(0, t0 + n * .032 - time.time()))
    async def recv(self):
        async for m in self.ws:
            now = time.time()
            if isinstance(m, bytes):
                if struct.unpack("<I", m[:4])[0] != self.rid: continue
                if self.start and not self.pa and now - self.start - self.paused > self.got: self.gaps += 1; self.paused = now - self.start - self.got      # 播完了下一段還沒到＝斷音
                self.got += (len(m) - 4) / 48000
                if self.start is None and self.got >= .3: self.start = now; self.ev.append((now, dict(type="_sound")))
                continue
            q = json.loads(m); self.ev.append((now, q)); k = q["type"]
            if k == "user": self.rid = q["id"]; self.got = 0; self.start = self.pa = None; self.paused = 0; self.done = False
            if k == "pause": self.pa = now
            if k == "resume" and self.pa: self.paused += now - self.pa; self.pa = None
            if k == "stop": self.start = self.pa = None; self.rid = -1; self.done = False
            if k == "done": self.done = True
    def say(self, a): self.q = np.concatenate([self.q, a]); return time.time() + len(self.q) / 16000      # 回傳說完的時間
    async def until(self, k, since=0, limit=40):
        t = time.time()
        while time.time() - t < limit:
            for x in self.ev:
                if x[1]["type"] == k and x[0] >= since: return x
            await asyncio.sleep(.01)
        raise AssertionError(f"等不到 {k}；" + json.dumps([e for _, e in self.ev[-8:]], ensure_ascii=False))
    def all(self, k, since=0): return [x for x in self.ev if x[1]["type"] == k and x[0] >= since]
LONG = "請用三句話介紹一下台灣的夜市有什麼特色"
async def t_問答():
    async with Person() as p:
        for t in ("你好，請問你可以幫我做什麼？", "什麼是資料備份？", "我想查一下我的訂單到哪裡了。", "今天天氣怎麼樣？", "謝謝你，沒有其他問題了。"):
            a = tts(t); s = time.time(); end = p.say(a); snd = await p.until("_sound", s); await p.until("_ended", s); st = p.all("stats", s)[0][1]
            print("   ", json.dumps(dict(說=t, 聽到=p.all("user", s)[0][1]["text"], 回答="".join(x[1]["text"] for x in p.all("bot", s)), 停下到出聲=round(snd[0] - end, 2), 斷音=p.gaps, 細項={k: st[k] for k in ("wait", "asr", "judge", "llm", "tts")}), ensure_ascii=False), flush=True); p.gaps = 0
async def t_話說一半停頓():
    n = 0; Q = [("我想要改一下地址", "改成台北市信義路五段"), ("如果我現在取消的話", "會不會被扣錢"), ("我的電話是零九一二三四五", "六七八"), ("我想問一下那個", "你們幾點關門"), ("你可不可以幫我", "查一下這個包裹到哪裡了"), ("我們公司大概有", "三十個人要報名")]
    for a, b in Q:
        tts(a + "，"); tts(b + "。")
        async with Person() as p:
            s = time.time(); p.say(np.concatenate([tts(a + "，"), np.zeros(int(16000 * PAUSE), np.float32)])); mid = time.time() + len(p.q) / 16000; p.say(tts(b + "。")); snd = await p.until("_sound", s); last = p.all("user", s)[-1][1]["text"]; ok = snd[0] > mid; n += ok
            print("   ", "沒搶話" if ok else "搶話", "｜", a, f"…停 {PAUSE} 秒…", b, "｜ 最後聽到：", last, "｜ 判斷", [(x[1]["content"], x[1]["wait"]) for x in p.all("heard", s)], flush=True)
    print("   沒搶話", n, "/", len(Q)); assert n >= len(Q) - 1
PAUSE = float(os.environ.get("PAUSE", "0.9"))
async def begin(p):
    a = tts(LONG); s = time.time(); p.say(a); await p.until("_sound", s); await asyncio.sleep(1.2); return time.time()
async def t_附和不中斷():
    for w in ("嗯", "嗯嗯", "對", "對對對", "好"):
        tts(w); tts(LONG)
        async with Person() as p:
            s = await begin(p); p.say(tts(w)); await p.until("_ended", s); assert not p.all("stop", s), w; a, r = p.all("pause", s), p.all("resume", s)
            print("   ", w, "→", f"暫停 {r[0][0] - a[0][0]:.2f} 秒後繼續說完：{r[0][1]['note']}" if a else "太短，完全沒打斷")
async def t_插話就停():
    tts("等一下，我想問的是台北有哪些夜市？"); tts(LONG)
    async with Person() as p:
        s = await begin(p); p.say(tts("等一下，我想問的是台北有哪些夜市？")); a = await p.until("pause", s); b = await p.until("stop", s); u = await p.until("user", s); await p.until("_ended", s)
        print("    開口後", round(a[0] - s, 2), "秒安靜下來，", round(b[0] - s, 2), "秒確定是插話；聽到：", u[1]["text"], "→", "".join(x[1]["text"] for x in p.all("bot", u[0]))); assert a[0] - s < .5
    async with Person() as p:
        a = tts("不是。"); s = await begin(p); p.say(a); u = await p.until("user", s); await p.until("_sound", u[0]); print("    短插話「不是」→", round(u[0] - s, 2), "秒後停下來；聽到：", u[1]["text"])
async def t_雜音():
    async with Person() as p:
        s = await begin(p); p.say(np.concatenate([(rng.normal(0, .3, 800) * np.exp(-np.arange(800) / 150)).astype(np.float32), np.zeros(8000, np.float32)] * 3)); await p.until("_ended", s); assert not p.all("stop", s); print("    三聲敲擊，暫停", len(p.all("pause", s)), "次，有說完")
    async with Person() as p:
        p.say(rng.normal(0, .02, 16000 * 4).astype(np.float32)); await asyncio.sleep(7); assert not p.all("user"); print("    4 秒環境噪音，沒有亂回答")
async def t_連線():
    async with Person() as p:
        await p.until("status")
        async with websockets.connect(URL, origin=O) as w: assert json.loads(await w.recv())["type"] == "error"
        try: await websockets.connect(URL, origin="http://evil.example"); raise AssertionError("別的網站連得進來")
        except websockets.exceptions.InvalidStatus: pass
        s = time.time(); await p.ws.send(json.dumps(dict(type="text", text="用一句話介紹你自己"))); await p.until("_sound", s)
    await asyncio.sleep(.5)
    async with Person() as p: s = time.time(); await p.ws.send(json.dumps(dict(type="text", text="你好"))); await p.until("_ended", s); print("    第二個視窗與別的網站被拒絕；打字可用；說到一半斷線後能重新開始")
async def t_當掉():
    for name in ("brain.py", "hear.py"):
        ps = subprocess.run(["pgrep", "-f", rf"python {name}"], capture_output=True, text=True).stdout.split(); assert len(ps) == 1, ps; os.kill(int(ps[0]), 9)
        async with Person() as p:
            for k in range(3):
                s = time.time(); p.say(tts("什麼是資料備份？"))
                try: await p.until("_sound", s, 12); break
                except AssertionError: await p.until("status", s, 40); await asyncio.sleep(12)
            else: raise AssertionError("沒有恢復")
            print("   ", name, "當掉後，第", k + 1, "次說話恢復")
async def main():
    bad = 0
    for k, f in [(k[2:], f) for k, f in globals().items() if k.startswith("t_")]:
        if len(sys.argv) > 1 and not any(x in k for x in sys.argv[1:]): continue
        print("==", k, flush=True)
        try: await f(); print("OK", k, flush=True)
        except Exception as e: bad += 1; print("FAIL", k, repr(e)[:900], flush=True)
        await asyncio.sleep(.5)
    sys.exit(bad)
if __name__ == "__main__": asyncio.run(main())
