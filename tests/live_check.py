"""實機功能測試（服務要先啟動）：正常念、錯誤輸入、中途關掉、正式版當掉後補念、沒過關不准上線"""
import httpx, os, signal, subprocess, time
c = httpx.Client(base_url="http://127.0.0.1:8770", timeout=120); T = "您好，這裡是客服中心，很高興為您服務。"
say = lambda t=T: c.post("/tts", json=dict(text=t))
log = lambda: c.get("/state").json()["log"][-1]
r = say(); assert r.status_code == 200 and 1.5 < len(r.content) / 48000 < 8 and log()["status"] == "ok"; print("OK 正常念", round(len(r.content) / 48000, 1), "秒")
assert [say(x).status_code for x in ("", "。。！", "字" * 301)] == [422] * 3; print("OK 空白、只有標點、太長都拒絕")
with c.stream("POST", "/tts", json=dict(text=T * 4)) as s: next(s.iter_raw())
assert say().content and [x["status"] for x in c.get("/state").json()["log"][-2:]] == ["left", "ok"]; print("OK 中途關掉後，下一句照常")
me = subprocess.run(["pgrep", "-f", r"python worker\.py v1-4bit"], capture_output=True, text=True).stdout.split(); assert len(me) == 1, me
os.kill(int(me[0]), signal.SIGKILL); t = time.time(); r = say(); assert len(r.content) > 48000, "正式版當掉後沒有補念"; print("OK 正式版當掉，自動重啟並補念", round(time.time() - t, 1), "秒")
assert c.post("/canary", json=dict(version="bad-crash")).status_code == 403 and c.post("/canary", json=dict(version="沒有")).status_code == 404 and c.post("/canary", json=dict(version="v1-4bit")).status_code == 409; print("OK 沒過關、不存在、重複的版本都拒絕")
