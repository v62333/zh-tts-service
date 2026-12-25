import sys; sys.path.insert(0, ".")   # 從 repo 根目錄執行
import torch,soundfile as sf,os,mlx_whisper
from qwen_tts import Qwen3TTSModel
from normalize import normalize
m=Qwen3TTSModel.from_pretrained("./model",device_map="mps",dtype=torch.bfloat16,attn_implementation="sdpa")
os.makedirs("audio/final",exist_ok=True); torch.manual_seed(1)
w,sr=m.generate_custom_voice(text=normalize("您好，這裡是客服中心，很高興為您服務。我先幫您查詢一下資料，請您稍等。"),language="Chinese",speaker="serena",instruct=normalize("用專業客服人員平穩、親切的語氣說，語速適中。"),temperature=0.3,subtalker_temperature=0.3,max_new_tokens=200)
sf.write("audio/final/ref.wav",w[0],sr); print("RES ref",mlx_whisper.transcribe("audio/final/ref.wav",path_or_hf_repo="mlx-community/whisper-large-v3-turbo",language="zh")["text"])
