"""stream_bench.py <名稱> <設定JSON> <mode:interval,...>  用實際到貨時間算開口延遲與播放中斷"""
import sys, json, time, os, numpy as np
T = ["您好，這裡是客服中心，很高興為您服務。請問今天有什麼可以幫您的嗎？",
"您的訂單已經出貨了。預計一月二十日送達，到時候會有專人跟您聯絡。",
"請您先登入會員中心，選擇帳務管理，再點選付款設定。完成後系統會寄送確認通知給您。",
"很抱歉造成您的不便。我們已經通知工程師處理，預計兩個小時內會恢復正常。",
"目前的活存利率是 0.85%。如果您想了解定存方案，可以撥打 0800-123-456。",
"為了保障您的權益，本次通話將會全程錄音。如果您同意，請繼續為我說明問題。",
"您的帳單金額是 NT$1,250。繳費期限到這個月底，逾期會產生違約金。",
"這個問題需要另外的部門協助。我先幫您轉接，請您在線上稍等一下。"]
def play(ch, sr, pre):
    """ch=[(到貨時間, 樣本數)]；累積到 pre 秒或全部到齊才開播。回傳 開口時間, 中斷次數, 中斷總秒數"""
    have = 0
    for t, n in ch:
        have += n / sr
        if have >= pre: break
    start = t; clock = start; ur = 0; gap = 0.0
    for t, n in ch:
        if t > clock + 1e-9 and clock > start: ur += 1; gap += t - clock; clock = t
        clock = max(clock, start) + n / sr
    return start, ur, gap
if __name__ == "__main__":
    import soundfile as sf
    from engine import Engine
    assert play([(1, 10), (1.5, 10)], 10, 0) == (1, 0, 0.0) and play([(1, 10), (2.5, 10)], 10, 0) == (1, 1, 0.5) and play([(1, 5), (2, 5), (9, 1)], 10, 1)[0] == 2
    name, cfg = sys.argv[1], json.loads(sys.argv[2]); e = Engine(cfg); out = {}
    for v in sys.argv[3].split(","):
        mode, iv = v.split(":"); runs = []; os.makedirs(f"audio/stream/{name}_{mode}{iv}", exist_ok=True)
        for i, t in enumerate(T):
            t0 = time.perf_counter(); ch = []; w = []
            for a in e.stream(t, float(iv), mode): ch.append((time.perf_counter() - t0, len(a))); w.append(a)
            w = np.concatenate(w); sf.write(f"audio/stream/{name}_{mode}{iv}/{i}.wav", w, e.sr); runs.append(dict(ch=ch, audio=len(w) / e.sr))
        for pre in (0, 0.3, 0.6):
            r = [play(x["ch"], e.sr, pre) for x in runs]; f = [x[0] for x in r]
            print("RES", name, v, f"預存{pre}s 開口中位 {np.median(f):.2f} 最慢 {max(f):.2f} 中斷 {sum(x[1] for x in r)} 次 共 {sum(x[2] for x in r):.2f}s 比值 {sum(x['ch'][-1][0] for x in runs)/sum(x['audio'] for x in runs):.2f}", flush=True)
        out[v] = runs
    os.makedirs("results/stream", exist_ok=True); json.dump(out, open(f"results/stream/{name}.json", "w"))
