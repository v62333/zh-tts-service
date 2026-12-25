"""同一組聲音代碼，只換解碼器的卷積權重 → 直接比波形的頻譜差。每次只壓一層，找敏感層。"""
import sys; sys.path.insert(0, ".")   # 從 repo 根目錄執行
import json,os,numpy as np,mlx.core as mx,mlx.nn as nn,soundfile as sf,librosa
import mlx_audio.tts.models.qwen3_tts.qwen3_tts as _q
from mlx_audio.tts.utils import load_model
from normalize import normalize
_c=mx.compile; mx.compile=lambda f,*a,**k:f; m=load_model("./model_base"); mx.compile=_c
dec=m.speech_tokenizer.decoder; REF=normalize("您好，這裡是客服中心，很高興為您服務。我先幫您查詢一下資料，請您稍等。")
S={s["id"]:s for s in json.load(open("test80.json"))}; cap=[]
T=type(dec); _call=T.__call__
def spy(self,*a,**k):
    if self is dec: cap.append((a,k))
    return _call(self,*a,**k)
T.__call__=spy; IN=[]
for i in ("T57","T65","T75","T80"):
    cap.clear(); mx.random.seed(1); list(m.generate(text=normalize(S[i]["text"]),lang_code="chinese",ref_audio="audio/final/ref.wav",ref_text=REF,temperature=0.3,max_tokens=250)); IN.append(max(cap,key=lambda c:c[0][0].size))
L=[(p,x) for p,x in dec.named_modules() if type(x) in (nn.Conv1d,nn.ConvTranspose1d)]; W={p:x.weight for p,x in L}
def fq(w,b):
    s=mx.maximum(mx.abs(w).max(axis=tuple(range(1,w.ndim)),keepdims=True),1e-8)/(2**(b-1)-1); return (mx.round(w/s)*s).astype(w.dtype)
def run():
    o=[]
    for a,k in IN: y=dec(*a,**k); o.append(np.array(y.astype(mx.float32)).flatten())
    return o
def mel(y): return np.log(librosa.feature.melspectrogram(y=y,sr=24000,n_fft=1024,hop_length=256,n_mels=80)+1e-5)
T.__call__=_call
base=run(); BM=[mel(y) for y in base]; assert all(np.abs(a-b).max()==0 for a,b in zip(base,run()))
def d(): return float(np.mean([np.abs(mel(y)-b).mean() for y,b in zip(run(),BM)]))
def setw(names,b):
    for p,x in L: x.weight=fq(W[p],b) if p in names else W[p]
R=[]
for p,x in L: setw({p},4); R.append((round(d(),4),p,type(x).__name__,W[p].size))
R.sort(reverse=True); al={p for p,_ in L}; out=dict(n=len(L),single4=R)
for b in (8,6,4): setw(al,b); out[f"all{b}"]=round(d(),4)
for k in (1,2,3,5,8,12): setw(al-{r[1] for r in R[:k]},4); out[f"all4_keep{k}"]=round(d(),4); out[f"keep{k}_share"]=round(sum(r[3] for r in R[:k])/sum(r[3] for r in R),3)
json.dump(out,open("results/conv_sens.json","w"),indent=1); print("RES",{k:v for k,v in out.items() if k!="single4"}); [print("L",*r) for r in R[:8]+R[-3:]]
