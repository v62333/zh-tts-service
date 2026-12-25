"""念之前的文字前處理：數字改成適合念的國字，再轉簡體（只給模型看，畫面仍是繁體）"""
import re
from opencc import OpenCC
_cc=OpenCC("t2s"); D="零一二三四五六七八九"
def digits(s): return "".join(D[int(c)] for c in s if c.isdigit())
def num(n):
    n=int(n)
    if n==0: return "零"
    def sec(x):
        o="";z=False
        for u,name in ((1000,"千"),(100,"百"),(10,"十"),(1,"")):
            q=x//u; x%=u
            if q:
                if z and o: o+="零"
                o+=("兩" if q==2 and u>=100 else D[q])+name; z=False
            else: z=True
        return o
    o="";prev=False
    for u,name in ((10**8,"億"),(10**4,"萬"),(1,"")):
        q=n//u; n%=u
        if q:
            t="兩" if q==2 and name else sec(q)
            o+=("零" if o and q<1000 else "")+t+name
    return re.sub("^一十","十",o)
def dec(s):
    a,_,b=s.partition("."); return num(a)+("點"+digits(b) if b else "")
def normalize(t):
    t=re.sub(r"(\d{4})/(\d{1,2})/(\d{1,2})",lambda m:f"{digits(m[1])}年{num(m[2])}月{num(m[3])}日",t)
    t=re.sub(r"(\d{1,2}):(\d{2})",lambda m:num(m[1])+"點"+("" if m[2]=="00" else ("零" if m[2][0]=="0" else "")+num(m[2])+"分"),t)
    t=re.sub(r"\s*(0\d{1,3}(?:-\d{3,4}){1,2})",lambda m:"，"+"，".join(digits(x) for x in m[1].split("-")),t)
    t=re.sub(r"NT\$\s*([\d,]*\d)",lambda m:"新台幣"+num(m[1].replace(",",""))+"元",t)
    t=re.sub(r"(\d+(?:\.\d+)?)%",lambda m:"百分之"+dec(m[1]),t)
    t=re.sub(r"([A-Z])(\d{3,})",lambda m:m[1]+"，"+digits(m[2]),t)
    # 第 2 版新增：手機、月/日、折扣、要逐字念的號碼
    t=re.sub(r"\s*(?<!\d)(09\d{2})(\d{3})(\d{3})(?!\d)",lambda m:"，"+"，".join(digits(x) for x in m.groups()),t)
    t=re.sub(r"(?<![\d/])(1[0-2]|0?[1-9])/(3[01]|[12]\d|0?[1-9])(?![\d/])",lambda m:f"{num(m[1])}月{num(m[2])}日",t)
    t=re.sub(r"(?<!\d)(\d{2})(?=\s*折)",lambda m:digits(m[1]) if m[1][1]!="0" else D[int(m[1][0])],t)
    KW=r"((?:撥|專線|驗證碼|末四碼|末三碼|分機|統一編號|郵遞區號)[^\d，。]{0,4})(\d+(?:\s*[或、]\s*\d+)*)(?!\d|[,.]\d)"
    t=re.sub(KW,lambda m:m[1]+re.sub(r"\d+",lambda k:digits(k[0]),m[2]),t)
    t=re.sub(r"(?<![\d,.])(?:0\d+|\d{6,})(?![\d,.]\d)",lambda m:digits(m[0]),t)
    t=re.sub(r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?",lambda m:dec(m[0].replace(",","")),t)
    t=re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])","",t)
    return _cc.convert(t)
def split_sentences(text):
    """長文切句；太短的句子併到下一句，避免頻繁停頓"""
    out, buf = [], ""
    for p in re.findall(r"[^。！？!?\n]+[。！？!?]*", text):
        buf += p.strip()
        if len(buf) >= 6: out.append(buf); buf = ""
    if buf:
        if out: out[-1] += buf
        else: out.append(buf)
    return out

if __name__=="__main__":
    import json
    for a,b in {"12345":"一萬兩千三百四十五","1200":"一千兩百","100":"一百","18":"十八","30":"三十","10005":"一萬零五","20000":"兩萬","105":"一百零五","1050":"一千零五十","22":"二十二","120000":"十二萬","1000000":"一百萬"}.items(): assert num(a)==b,(a,num(a),b)
    for s in json.load(open("sentences.json")): print(s["id"],normalize(s["text"]))
