import sys; sys.path.insert(0, ".")   # 從 repo 根目錄執行
import json,shutil,os,sys
import normalize as n2
from experiments import normalize_v1 as n1
S=json.load(open("test80.json")); ch=[s for s in S if n1.normalize(s["text"])!=n2.normalize(s["text"])]
for s in ch: print("CH",s["id"],n2.normalize(s["text"]))
if "--go" not in sys.argv: sys.exit()
os.makedirs("audio/t80/C_norm2",exist_ok=True)
for s in S: shutil.copy(f"audio/t80/B_norm/{s['id']}.wav","audio/t80/C_norm2/")
import torch,soundfile as sf,mlx_whisper,re
from qwen_tts import Qwen3TTSModel
from score80 import judge
m=Qwen3TTSModel.from_pretrained("./model_base",device_map="mps",dtype=torch.bfloat16,attn_implementation="sdpa")
pr=m.create_voice_clone_prompt(ref_audio="audio/final/ref.wav",ref_text=n2.normalize("您好，這裡是客服中心，很高興為您服務。我先幫您查詢一下資料，請您稍等。"))
from mlx_whisper.tokenizer import get_tokenizer
tk=get_tokenizer(True,num_languages=100,language="zh",task="transcribe"); bad=[-1]+[i for i in range(tk.eot) if re.search(r"[0-9%$]",tk.decode([i]))]
R=json.load(open("t80_score.json"))
for s in S: R["C_norm2/"+s["id"]]=R["B_norm/"+s["id"]]
for s in ch:
    torch.manual_seed(1); w,sr=m.generate_voice_clone(text=n2.normalize(s["text"]),language="Chinese",voice_clone_prompt=pr,temperature=0.3,subtalker_temperature=0.3,max_new_tokens=300)
    p=f"audio/t80/C_norm2/{s['id']}.wav"; sf.write(p,w[0],sr)
    h=mlx_whisper.transcribe(p,path_or_hf_repo="mlx-community/whisper-large-v3-turbo",language="zh",suppress_tokens=bad)["text"]
    R["C_norm2/"+s["id"]]=dict(heard=h,why=judge(s,h)); print("RES",s["id"],h[:70],R["C_norm2/"+s["id"]]["why"],flush=True)
json.dump(R,open("t80_score.json","w"),ensure_ascii=False,indent=1)
for v in ("A_raw","B_norm","C_norm2"): print("SCORE",v,sum(bool(r["why"]) for k,r in R.items() if k.startswith(v)))
