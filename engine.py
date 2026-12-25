"""中文語音引擎：載入模型、依設定量化、邊生成邊吐出聲音。"""
import numpy as np, mlx.core as mx, mlx.nn as nn
import mlx_audio.tts.models.qwen3_tts.qwen3_tts as _q
from mlx_audio.tts.utils import load_model
from normalize import normalize, split_sentences

REF_WAV = "audio/final/ref.wav"
REF_TEXT = "您好，這裡是客服中心，很高興為您服務。我先幫您查詢一下資料，請您稍等。"

def part(p):
    if "code_predictor" in p: return "code_predictor"
    if p.startswith("talker"): return "talker"

class Engine:
    def __init__(self, cfg):
        orig = mx.compile; mx.compile = lambda f, *a, **k: f   # 解碼器要保留 streaming_step，不編譯
        try: self.m = load_model("./model_base")
        finally: mx.compile = orig
        def pred(p, m):
            b = cfg.get(part(p))
            return {"group_size": 64, "bits": b} if b and isinstance(m, nn.Linear) and m.weight.shape[-1] % 64 == 0 else False
        nn.quantize(self.m, class_predicate=pred); mx.eval(self.m.parameters())
        self.sr = self.m.sample_rate; self.ref = normalize(REF_TEXT)
        for t in ("暖身一下，請您稍等。", "這是第二次暖身，請您稍等一下。"): list(self.stream(t))

    def _gen(self, text, **k):
        mx.random.seed(1)
        return self.m.generate(text=text, lang_code="chinese", ref_audio=REF_WAV, ref_text=self.ref, temperature=0.3, max_tokens=250, **k)

    def stream(self, text, interval=0.32, mode="frame"):
        """mode=frame 句子做到一半就送出；mode=sentence 整句做完才送（英文專案的做法）"""
        for s in split_sentences(text):
            s = normalize(s)
            it = self._gen(s, stream=True, streaming_interval=interval) if mode == "frame" else self._gen(s)
            for r in it:
                a = np.array(r.audio, dtype=np.float32).reshape(-1)
                if len(a): yield a
