"""強制 whisper 輸出國字 → 轉讀音 → 與正確念法比對。只標「可疑」，最後由人聽。"""
import json,re,sys,os,random
from pypinyin import lazy_pinyin,Style
from opencc import OpenCC
cc=OpenCC("t2s"); EQ=str.maketrans({"两":"二","兩":"二","幺":"一","〇":"零"})
def py(t,tone=False):
    t="".join(re.findall(r"[\u4e00-\u9fff]",cc.convert(t).translate(EQ))).translate(EQ)
    return lazy_pinyin(t,style=Style.TONE3 if tone else Style.NORMAL)
def has(sub,full): n=len(sub); return any(full[i:i+n]==sub for i in range(len(full)-n+1))
NUM=r"[零一二三四五六七八九十百千万亿两幺〇\d]"
def plain(t):
    t=cc.convert(t); t=re.sub(r"NT\$|新台币|百分之","",t)
    t=re.sub(NUM+r"+(?:点"+NUM+r"+)?","",t); return re.sub(r"[年月日号点分元折点钟]","",t)
def dist(a,b):
    d=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        p,d[0]=d[0],i
        for j,y in enumerate(b,1): p,d[j]=d[j],min(d[j]+1,d[j-1]+1,p+(x!=y))
    return d[-1]
def judge(s,h):
    why=[]; H=py(h)
    for f in s["say"]:
        if py(f) and not has(py(f),H): why.append(f"沒聽到「{f}」")
        for L in re.findall("[A-Z]+","".join(re.findall("[A-Z ]",f)).replace(" ","")):
            if L.lower() not in re.sub("[^a-z]","",h.lower()): why.append(f"沒聽到字母 {L}")
    a,b=py(plain(s["text"])),py(plain(h)); k=dist(a,b)
    if k: why.append(f"有 {k} 個字的讀音不同")
    if not s["say"]:
        for w in re.findall(r"[A-Za-z]{2,}",s["text"]):
            if w.lower() not in re.sub("[^a-z]","",h.lower()): why.append(f"沒聽到 {w}")
    return why
if __name__=="__main__" and "--test" in sys.argv:
    s=dict(text="緊急狀況請撥 110 或 119。",say=["一一零","一一九"])
    assert judge(s,"紧急状况请播幺幺零或幺幺九")==[]; assert judge(s,"紧急状况请拨一百一十或一百一十九")
    s=dict(text="這筆交易金額為 NT$250，請問是您本人操作的嗎？",say=["新台幣兩百五十元"])
    assert judge(s,"这笔交易金额为新台币二百五十元请问是您本人操作的吗")==[],judge(s,"这笔交易金额为新台币二百五十元请问是您本人操作的吗")
    assert judge(dict(text="請確認 VPN 已經關閉",say=[]),"请插印VPN已经关闭"); print("score tests ok"); sys.exit()
if __name__=="__main__":
    import mlx_whisper
    from mlx_whisper.tokenizer import get_tokenizer
    tk=get_tokenizer(True,num_languages=100,language="zh",task="transcribe")
    bad=[-1]+[i for i in range(tk.eot) if re.search(r"[0-9%$]",tk.decode([i]))]
    S=json.load(open("test80.json")); R={}
    for s in S:
        for v in ("A_raw","B_norm"):
            h=mlx_whisper.transcribe(f"audio/t80/{v}/{s['id']}.wav",path_or_hf_repo="mlx-community/whisper-large-v3-turbo",language="zh",suppress_tokens=bad)["text"]
            R[f"{v}/{s['id']}"]=dict(heard=h,why=judge(s,h))
    json.dump(R,open("t80_score.json","w"),ensure_ascii=False,indent=1)
    for v in ("A_raw","B_norm"): print("SCORE",v,"suspect",sum(bool(r["why"]) for k,r in R.items() if k.startswith(v)),"/ 80")
