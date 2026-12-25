"""觀察新版的每個請求，決定：繼續觀察 / 轉正 / 退回。純邏輯，不碰模型，方便測試。"""
FIRST, SLOW_N, WINDOW, PROMOTE = 0.8, 2, 3, 10
def too_long(audio_s, chars): return audio_s > 3 + 0.6 * chars     # 正常約每字 0.2 秒；明顯超過＝卡在重複念
def decide(rows):
    """rows：新版的請求紀錄 {status, first, gaps, long, err, n}；err/n 是念對檢查，可為 None"""
    if not rows: return "watch", ""
    r = rows[-1]
    if r["status"] != "ok" and not r.get("long"): return "rollback", "當掉或沒有回應"
    if any(x.get("long") for x in rows): return "rollback", "聲音異常長，像是卡住重複念"
    if any(x.get("err") is not None and x["err"] >= 3 and x["err"] / x["n"] > 0.2 for x in rows): return "rollback", "念錯太多"
    if sum(x["first"] > FIRST or x["gaps"] > 0 for x in rows[-WINDOW:]) >= SLOW_N: return "rollback", "太慢（開口慢或播放中斷）"
    if sum(x.get("err") is not None for x in rows) >= PROMOTE: return "promote", f"連續 {PROMOTE} 個請求正常"
    return "watch", ""
if __name__ == "__main__":
    g = dict(status="ok", first=.5, gaps=0, long=False, err=0, n=15); d = lambda *r: decide([{**g, **x} for x in r])[0]
    assert d({}) == "watch" and d(*[{}] * 10) == "promote" and d(*[{}] * 9, {"err": None}) == "watch"
    assert d({"status": "error"}) == "rollback" and d({"long": True, "status": "cut"}) == "rollback" and d({"err": 8}) == "rollback" and d({"err": 2}) == "watch"
    assert d({"first": 1}) == "watch" and d({"first": 1}, {}, {"gaps": 1}) == "rollback" and d({"first": 1}, {}, {}, {"first": 1}) == "watch"
    assert not too_long(4, 15) and too_long(20, 15); print("rollout tests ok")
