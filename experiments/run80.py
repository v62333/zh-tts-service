import sys; sys.path.insert(0, ".")   # 從 repo 根目錄執行
import json,torch,soundfile as sf,time,os,sys
from qwen_tts import Qwen3TTSModel
from normalize import normalize
m=Qwen3TTSModel.from_pretrained("./model_base",device_map="mps",dtype=torch.bfloat16,attn_implementation="sdpa")
pr=m.create_voice_clone_prompt(ref_audio="audio/final/ref.wav",ref_text=normalize("您好，這裡是客服中心，很高興為您服務。我先幫您查詢一下資料，請您稍等。"))
m.generate_voice_clone(text="暖身。",language="Chinese",voice_clone_prompt=pr,max_new_tokens=50)
S=json.load(open("test80.json"))
for s in S:
    for v,t in (("A_raw",s["text"]),("B_norm",normalize(s["text"]))):   # 交錯跑，避免發熱變慢只影響其中一輪
        p=f"audio/t80/{v}/{s['id']}.wav"
        if os.path.exists(p): continue
        os.makedirs(os.path.dirname(p),exist_ok=True); torch.manual_seed(1); a=time.time()
        w,sr=m.generate_voice_clone(text=t,language="Chinese",voice_clone_prompt=pr,temperature=0.3,subtalker_temperature=0.3,max_new_tokens=300)
        g=time.time()-a; sf.write(p,w[0],sr)
        open("t80_log.jsonl","a").write(json.dumps(dict(id=s["id"],v=v,input=t,gen_s=round(g,2),audio_s=round(len(w[0])/sr,2)),ensure_ascii=False)+"\n")
print("GEN DONE",flush=True)
import mlx_whisper
out={}
for s in S:
    for v in ("A_raw","B_norm"):
        out[f"{v}/{s['id']}"]=mlx_whisper.transcribe(f"audio/t80/{v}/{s['id']}.wav",path_or_hf_repo="mlx-community/whisper-large-v3-turbo",language="zh")["text"]
json.dump(out,open("t80_asr.json","w"),ensure_ascii=False,indent=1); print("ASR DONE",len(out))
