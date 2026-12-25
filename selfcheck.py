"""正式版跟自己比 5 次（完整流程，含重測），看會不會誤擋"""
import json
import sys
from gate import compare, BadEnvironment
out = []
for i in range(5):
    try: ok, r = compare("v1-4bit", "v1-4bit", f"gate_runs/self{i}")
    except BadEnvironment as e: print("SELF", i + 1, "不算：電腦狀況不適合量測", e); sys.exit(2)
    out.append(dict(ok=ok, rounds=r))
    print("SELF", i + 1, "放行" if ok else "誤擋", f"{len(r)} 輪", [[f"{x[0]} {x[1]} {x[2]}" for x in q["checks"] if not x[3]] for q in r], flush=True)
    json.dump(out, open("gate_runs/self.json", "w"), ensure_ascii=False, indent=1)
