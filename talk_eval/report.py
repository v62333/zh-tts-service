"""talk_eval/report.py <資料夾>：講完判斷的成績，跟「固定安靜幾秒就接話」比"""
import sys, json, numpy as np; sys.path.insert(0, ".")
from turn import patience, CHECK
R = json.load(open(f"{sys.argv[1]}/scores.json")); d = np.array([r["done"] for r in R]); w = np.array([max(CHECK, patience(r["heard"], r["content"] or 0, r["tone"])) for r in R])
auc = lambda k: np.mean([[(a > x) + .5 * (a == x) for x in np.array([r[k] or 0 for r in R])[~d]] for a in np.array([r[k] or 0 for r in R])[d]])
print(f"講完 {d.sum()} 句、沒講完 {(~d).sum()} 句；鑑別力 語氣 {auc('tone'):.2f} 內容 {auc('content'):.2f}（0.5＝亂猜，1＝全對）")
print("講完的句子平均多等", w[d].mean().round(2), "秒；立刻接話", f"{(w[d] < .3).mean():.0%}", "等滿 2 秒", f"{(w[d] >= 2).mean():.0%}")
for p in (0.6, 0.9, 1.5): print(f"話說到一半停 {p} 秒會被搶話：本作法 {(w[~d] < p).mean():.0%}（{(w[~d] < p).sum()} 句）", "固定 0.5 秒 100%", f"固定 1.0 秒 {100 if p > 1 else 0}%")
print("只用語氣模型（>0.5 就接話）：搶話", f"{np.mean([r['tone'] > .5 for r in R if not r['done']]):.0%}", "講完卻沒接", f"{np.mean([r['tone'] <= .5 for r in R if r['done']]):.0%}")
for r, x in zip(R, w):
    if (not r["done"] and x < .3) or (r["done"] and x >= 1): print("  ", "搶話" if not r["done"] else "多等", x, r["content"], r["voice"][:4], r["heard"], "｜", r["text"])
