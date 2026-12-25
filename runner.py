"""載入一個版本並套用故意的故障（只給測試用）。量測與正式服務共用，確保測的就是上線的。"""
import json, os, time
from engine import Engine
V = json.load(open("versions.json"))
class Runner:
    def __init__(self, name):
        self.v = V[name]; self.f = self.v.get("fault", {}); self.e = Engine(self.v["cfg"]); self.sr = self.e.sr; self.n = 0
    def stream(self, text):
        self.n += 1
        if self.n == self.f.get("crash_at"): os._exit(42)
        for a in self.e.stream(text):
            time.sleep(self.f.get("slow_s", 0)); yield a
