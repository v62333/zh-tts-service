"""把 results/quant 內每組音檔聽回文字，算念錯字數與聲音相似度；已評過的跳過"""
import sys; sys.path.insert(0, ".")   # 從 repo 根目錄執行
import json,glob,os,sys,re
import numpy as np, torch, librosa, mlx_whisper
from score80 import judge,py,plain,dist
S={s["id"]:s for s in json.load(open("test80.json"))}
from mlx_whisper.tokenizer import get_tokenizer
tk=get_tokenizer(True,num_languages=100,language="zh",task="transcribe"); bad=[-1]+[i for i in range(tk.eot) if re.search(r"[0-9%$]",tk.decode([i]))]
from qwen_tts import Qwen3TTSModel
q=Qwen3TTSModel.from_pretrained("./model_base",device_map="cpu",dtype=torch.float32).model
def emb(p):
    y,_=librosa.load(p,sr=24000); e=q.extract_speaker_embedding(audio=y,sr=24000).float().flatten().numpy(); return e/np.linalg.norm(e)
ref=emb("audio/final/ref.wav")
for f in sorted(glob.glob("results/quant/*.json"),key=os.path.getmtime):
    r=json.load(open(f))
    if "syl_err" not in r:
        E=N=0; sus=[]; sim=[]
        for x in r["rows"]:
            p=f"audio/q/{r['name']}/{x['id']}.wav"; s=S[x["id"]]
            h=mlx_whisper.transcribe(p,path_or_hf_repo="mlx-community/whisper-large-v3-turbo",language="zh",suppress_tokens=bad)["text"]
            a,b=py(plain(s["text"])),py(plain(h)); x["heard"]=h; x["err"]=min(dist(a,b),len(a)); x["why"]=judge(s,h); E+=x["err"]; N+=len(a)
            if x["why"]: sus.append(x["id"])
            x["sim"]=float(emb(p)@ref); sim.append(x["sim"])
        r.update(syl_err=E,syl_n=N,suspects=sus,sim_mean=round(float(np.mean(sim)),4),sim_min=round(float(np.min(sim)),4)); json.dump(r,open(f,"w"),ensure_ascii=False)
    print("EV",f"{r['name']:<10} 速度 {r['ratio_med']:.2f}/{r['ratio_max']:.2f} 記憶體 {r['peak_gb']}GB 錯字 {r['syl_err']}/{r['syl_n']} 可疑 {len(r['suspects'])} {r['suspects']} 相似 {r['sim_mean']}/{r['sim_min']} 總長 {r['audio_total']}",flush=True)
