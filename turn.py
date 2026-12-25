"""輪到誰說話的規則：什麼時候算開口、停多久算講完、插話是真的還是附和。純規則、不需要模型，可單獨測試。"""
import re
FRAME = 512; SR = 16000; DT = FRAME / SR          # 每格 0.032 秒
CHECK = 0.22                                       # 安靜這麼久就開始判斷
HOLD = 0.8                                         # 插話超過這麼久就不等文字，直接當成真的插話
BLIP = 0.35                                        # 比這更短的一聲：先接著說，背景再確認
NOW, UNSURE, WAIT = 0.0, 1.0, 2.0                  # 最後一個字之後要安靜幾秒才接話：講完、不確定、沒講完
YES, NO = 0.25, 0.05                               # 內容分數門檻（用 talk_eval/dev 調，之後沒再改）
strip = lambda t: re.sub(r"[^\w]", "", t)
SHORT = {"好", "好的", "好啊", "好喔", "對", "對啊", "對的", "是", "是的", "不是", "不要", "不用", "可以", "沒有", "有", "嗯", "你好", "您好", "哈囉", "謝謝", "謝謝你", "再見", "掰掰", "再說一次", "等一下", "為什麼", "真的嗎", "沒關係", "不知道"}
NOD = re.compile(r"(嗯|恩|喔|哦|噢|啊|欸|對|好|是|了解|瞭解|知道|沒錯|原來如此|這樣啊|呀|哈)+")
REAL = re.compile(r"^不|等|停|別|為什麼|什麼|我要|我想|請|幫|再說|錯")
def nod(t): return bool(NOD.fullmatch(strip(t)))   # 附和：「嗯嗯」「對對對」，不算插話
def aside(text, spoken):
    """它在說話時你出了聲：True＝附和或雜音，繼續說；False＝真的插話。單獨一聲「嗯」常被聽寫亂編，所以很短又沒有明確字眼的都當附和"""
    s = strip(text); return not s or nod(s) or (spoken < 0.55 and not REAL.search(s))
def patience(text, content, tone=0.5):
    """回傳要等到安靜幾秒才接話"""
    s = strip(text); d = re.search(r"(?<!\d)0\d*$", re.sub(r"[-\s]", "", text.strip("，。？！ ")))      # 結尾是 0 開頭的號碼：當成電話，數位數
    if d: return NOW if len(d[0]) >= (10 if d[0].startswith("09") else 9) else WAIT
    if s in SHORT or nod(text): return NOW
    if content >= YES: return NOW
    if content < NO: return WAIT
    return UNSURE - 0.3 if tone > 0.7 else UNSURE

class Turn:
    """每格餵一次「有人聲的機率」，回傳事件：start 開口、check 剛安靜下來該判斷了。"""
    def __init__(self): self.reset()
    def reset(self): self.on = False; self.up = 0; self.quiet = 0; self.voiced = 0; self.checked = False
    def feed(self, p):
        v = p > (0.35 if self.on else 0.5)
        if not self.on:
            self.up = self.up + 1 if v else 0
            if self.up < 4: return None
            self.on = True; self.quiet = 0; self.voiced = self.up; self.checked = False; return "start"
        if v:
            self.voiced += 1; self.up += 1
            if self.up >= 3: self.quiet = 0; self.checked = False       # 連續 0.1 秒才算又開口，避免一聲雜音就重算
            return "again" if self.up == 3 else None
        self.up = 0; self.quiet += 1
        if self.silence >= CHECK and not self.checked: self.checked = True; return "check"
    @property
    def silence(self): return self.quiet * DT
    @property
    def spoken(self): return self.voiced * DT

def sentences(buf, final=False):
    """從還在生成的文字切出完整句子。回傳 (可以先念的句子們, 剩下的)"""
    out = []
    while m := re.match(r"\s*(.{5,}?[。！？!?\n]+)", buf, re.S): out.append(m[1].strip()); buf = buf[m.end():]
    if final and buf.strip(): out.append(buf.strip()); buf = ""
    return [x for x in out if re.search(r"\w", x)], buf
def clean(t): return re.sub(r"[*#`_~>|]|[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]|^\s*(?:[-•]|\d+\.)\s+", "", t, flags=re.M)      # 不該念出來的符號
def heard_part(items, played):
    """被插話時，只記住對方真的聽到的部分。items=[(句子, 秒數)]"""
    o = ""
    for t, s in items:
        if played <= 0: break
        if played >= s - 0.05: o += t
        else: o += t[:max(1, int(len(t) * played / s))] + "……"
        played -= s
    return o
