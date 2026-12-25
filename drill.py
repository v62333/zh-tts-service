"""演練：把版本混進一半請求，記錄多久退回、影響幾個請求。drill.py <版本>...（服務要先啟動）"""
import sys, json, time, httpx
from stream_bench import T
B = "http://127.0.0.1:8770"; c = httpx.Client(base_url=B, timeout=120); out = []
for v in sys.argv[1:]:
    if not v.startswith("v"): assert c.post("/canary", json=dict(version=v)).status_code == 403, "沒過守門員卻放行"
    n0 = len(c.get("/state").json()["events"]); c.post("/canary", json=dict(version=v, share=.5, skip_gate=v.startswith("bad"))).raise_for_status(); t = time.time(); sent = silent = 0
    while c.get("/state").json()["canary"] and sent < 40:
        a = c.post("/tts", json=dict(text=T[sent % len(T)])).content; sent += 1; silent += not a; time.sleep(0.3)
    for _ in range(60):
        s = c.get("/state").json()
        if not s["canary"]: break
        time.sleep(1)
    r = [x for x in s["log"] if x["version"] == v]; bad = [x for x in r if x["status"] != "ok" or (x["first"] or 0) > .8 or x["gaps"] or (x["err"] or 0) >= 3]
    o = dict(version=v, seconds=round(time.time() - t, 1), sent=sent, canary_requests=len(r), bad_requests=len(bad), bad_heard=sum(x["heard_by_user"] for x in bad), silent=silent, stable=s["stable"], canary=s["canary"], event=s["events"][-1]["msg"], rows=[{k: x[k] for k in ("status", "first", "gaps", "err", "heard_by_user")} for x in r])
    out.append(o); print("DRILL", json.dumps({k: x for k, x in o.items() if k != "rows"}, ensure_ascii=False), flush=True)
json.dump(out, open(f"drill_{int(time.time())}.json", "w"), ensure_ascii=False, indent=1)
