"""網頁測試（talk.py 要先啟動）：開一個獨立、靜音的 Chrome，把錄好的聲音當成麥克風，走完「問答→插話→再回答→掛斷」。
browser_check.py [截圖存放資料夾]"""
import asyncio, base64, json, os, subprocess, sys, tempfile, time, httpx, websockets
sys.path.insert(0, os.path.dirname(__file__)); from talk_check import tts, LONG
CH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"; OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
async def main():
    d = tempfile.mkdtemp(); [tts(x) for x in (LONG, "等一下，我想問的是台北有哪些夜市？")]
    b64 = lambda a: base64.b64encode((a * 32767).astype("<i2").tobytes()).decode()
    fake = """window.__c=new AudioContext({sampleRate:16000});window.__d=__c.createMediaStreamDestination();navigator.mediaDevices.getUserMedia=async()=>{await __c.resume();return __d.stream};
    window.__say=b=>{const i=new Int16Array(Uint8Array.from(atob(b),c=>c.charCodeAt(0)).buffer),f=__c.createBuffer(1,i.length,16000);f.copyToChannel(Float32Array.from(i,x=>x/32768),0);const s=__c.createBufferSource();s.buffer=f;s.connect(__d);s.start()}"""
    p = subprocess.Popen([CH, "--headless=new", f"--user-data-dir={d}/u", "--remote-debugging-port=9333", "--mute-audio", "--no-first-run", "--window-size=900,900", "http://127.0.0.1:8771"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try: t = [x for x in httpx.get("http://127.0.0.1:9333/json").json() if x["type"] == "page"][0]; break
            except (httpx.HTTPError, IndexError): await asyncio.sleep(.5)
        async with websockets.connect(t["webSocketDebuggerUrl"], max_size=None) as w:
            n = 0; errs = []
            async def cmd(m, **k):
                nonlocal n; n += 1; await w.send(json.dumps(dict(id=n, method=m, params=k)))
                while True:
                    r = json.loads(await w.recv())
                    if r.get("method") == "Runtime.exceptionThrown": errs.append(r["params"]["exceptionDetails"].get("exception", {}).get("description"))
                    if r.get("id") == n: assert "error" not in r, r; return r["result"]
            async def js(e): return (await cmd("Runtime.evaluate", expression=e, awaitPromise=True, returnByValue=True, userGesture=True))["result"].get("value")
            async def shot(f): open(f"{OUT}/{f}.png", "wb").write(base64.b64decode((await cmd("Page.captureScreenshot"))["data"]))
            await cmd("Runtime.enable"); await cmd("Page.enable"); await asyncio.sleep(1); await js(fake); await js("document.getElementById('go').click()"); await asyncio.sleep(1); await js(f"__say('{b64(tts(LONG))}')"); cut = 0; seen = []; t0 = time.time(); pic = 0
            while time.time() - t0 < 75:
                s = await js("[document.getElementById('s').textContent,document.getElementById('n').textContent,[...document.querySelectorAll('li')].map(e=>e.className+'|'+e.innerText.replace(/\\n/g,' / '))]")
                if not seen or s[:2] != seen[-1]: seen.append(s[:2]); print(f"  {time.time()-t0:5.1f}", *s[:2], "音量", round(await js("+document.getElementById('m').value"), 3), flush=True)
                if s[0] == "正在說" and not cut: cut = 1; await asyncio.sleep(1.5); await js(f"__say('{b64(tts('等一下，我想問的是台北有哪些夜市？'))}')")
                if len(s[2]) >= 4 and s[0] == "請說話": break
                await asyncio.sleep(.1)
            print("\n".join(s[2])); await shot("desktop"); assert len(s[2]) >= 4 and any("cut" in x.split("|")[0] for x in s[2]), "沒有走完插話流程"
            await cmd("Emulation.setDeviceMetricsOverride", width=375, height=740, deviceScaleFactor=2, mobile=True); assert await js("document.documentElement.scrollWidth<=innerWidth"), "手機寬度超出畫面"; await shot("mobile")
            await js("document.getElementById('end').click()"); await asyncio.sleep(.5); assert await js("document.getElementById('s').textContent") == "已掛斷" and not errs, errs; print("OK 網頁：問答、插話、手機寬度、掛斷，沒有程式錯誤")
    finally: p.terminate(); p.wait()
asyncio.run(main())
