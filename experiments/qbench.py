"""qbench.py <名稱> <規則JSON>  規則: {"talker":4,"code_predictor":8,"decoder_linear":8,"decoder_conv_fake":8,"keep":["路徑片段"]}
沒列出的部分維持原精度。decoder_conv_fake＝把卷積權重四捨五入成 N 位元再存回原格式：只能看品質，不會變快。"""
import sys; sys.path.insert(0, ".")   # 從 repo 根目錄執行
import sys,json,time,os,re
import mlx.core as mx, mlx.nn as nn, numpy as np, soundfile as sf
from mlx.utils import tree_flatten,tree_unflatten
from mlx_audio.tts.utils import load_model
from normalize import normalize
name,cfg=sys.argv[1],json.loads(sys.argv[2]); keep=cfg.get("keep",[])
def part(p):
    if "code_predictor" in p: return "code_predictor"
    if p.startswith("talker"): return "talker"
    if "speech_tokenizer.decoder" in p: return "decoder_linear"
def pred(p,m):
    b=cfg.get(part(p)); 
    if not b or not isinstance(m,nn.Linear) or m.weight.shape[-1]%64 or any(k in p for k in keep): return False
    g=re.search(r"^talker\.model\.layers\.(\d+)\.",p)
    if g and int(g[1]) in cfg.get("layers3",[]): b=3
    return {"group_size":64,"bits":b}
import mlx_audio.tts.models.qwen3_tts.qwen3_tts as _q
_c=mx.compile; mx.compile=lambda f,*a,**k:f      # 載入時先不編譯解碼器，量化完再編譯
m=load_model("./model_base"); mx.compile=_c
assert isinstance(m.speech_tokenizer.decoder,nn.Module)
nn.quantize(m,class_predicate=pred)
nq=sum(isinstance(x,nn.QuantizedLinear) for _,x in m.named_modules())
b=cfg.get("decoder_conv_fake"); nc=0
if b:
    ups=[]
    for p,x in m.named_modules():
        if "speech_tokenizer.decoder" in p and type(x) in (nn.Conv1d,nn.ConvTranspose1d) and not any(k in p for k in keep):
            w=x.weight; ax=tuple(range(1,w.ndim)); s=mx.maximum(mx.abs(w).max(axis=ax,keepdims=True),1e-8)/(2**(b-1)-1)
            x.weight=(mx.round(w/s)*s).astype(w.dtype); nc+=1
    assert nc
mx.eval(m.parameters())
gb=lambda f:sum(v.nbytes for k,v in tree_flatten(m.parameters()) if f(k))/1e9
size={"talker":round(gb(lambda k:part(k)=="talker"),2),"code_predictor":round(gb(lambda k:part(k)=="code_predictor"),2),"decoder":round(gb(lambda k:part(k)=="decoder_linear"),2)}
m.speech_tokenizer.decoder=mx.compile(m.speech_tokenizer.decoder)
REF=normalize("您好，這裡是客服中心，很高興為您服務。我先幫您查詢一下資料，請您稍等。")
ids=(sys.argv[3].split(",") if len(sys.argv)>3 else ["T01","T14","T27","T45"]+[f"T{i}" for i in range(57,81)])
S={s["id"]:s for s in json.load(open("test80.json"))}
def gen(t):
    mx.random.seed(1); a=time.perf_counter()
    r=list(m.generate(text=normalize(t),lang_code="chinese",ref_audio="audio/final/ref.wav",ref_text=REF,temperature=0.3,max_tokens=250))
    w=np.concatenate([np.array(x.audio) for x in r]); return w,time.perf_counter()-a
gen("暖身一下，請稍等。"); gen("這是第二次暖身，請您稍等一下。"); mx.reset_peak_memory(); rows=[]
os.makedirs(f"audio/q/{name}",exist_ok=True)
for i in ids:
    w,g=gen(S[i]["text"]); d=len(w)/m.sample_rate; sf.write(f"audio/q/{name}/{i}.wav",w,m.sample_rate); rows.append(dict(id=i,gen=round(g,3),audio=round(d,2)))
r=[x["gen"]/x["audio"] for x in rows]
out=dict(name=name,cfg=cfg,n_quant=nq,n_conv=nc,size=size,ratio_med=round(float(np.median(r)),3),ratio_max=round(max(r),3),audio_total=round(sum(x["audio"] for x in rows),1),peak_gb=round(mx.get_peak_memory()/1e9,2),rows=rows)
os.makedirs("results/quant",exist_ok=True); json.dump(out,open(f"results/quant/{name}.json","w"),ensure_ascii=False)
print("RES",{k:v for k,v in out.items() if k!="rows"},flush=True)
