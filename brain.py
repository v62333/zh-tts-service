"""brain.py <埠>：對話模型的獨立行程（用 .venv-mlx 執行，一次處理一個請求）。
POST /judge {"text"} → {"p"}：這句話講完的機率。POST /chat {"messages"} → 邊想邊送出的純文字；對方斷線就停止。"""
import sys, json
from http.server import HTTPServer, BaseHTTPRequestHandler
import mlx.core as mx
from mlx_lm import load, stream_generate
from mlx_lm.models.cache import make_prompt_cache, can_trim_prompt_cache, trim_prompt_cache
from mlx_lm.sample_utils import make_sampler

class Brain:
    def __init__(self, path="models/qwen3-4b"):
        self.m, self.tk = load(path); self.last = ([], None)
        one = lambda cs: sorted({t[0] for t in (self.tk.encode(c, add_special_tokens=False) for c in cs) if len(t) == 1})
        self.stop, self.go = mx.array(one(["。", "？", "！", "?", "。\n", "？\n", "吗", "呢", "嗎", "<|im_end|>"])), mx.array(one(["，", ",", "、", "...", "……"]))
        self.judge("你好"); list(self.chat([dict(role="user", content="你好")], 2))
    def ids(self, msgs): return self.tk.apply_chat_template(msgs, add_generation_prompt=True, enable_thinking=False, tokenize=True, return_dict=False)
    def cache(self, ids):
        """沿用上次算過、開頭相同的部分，只算新增的字。回傳快取與還沒算的部分"""
        old, c = self.last; n = 0
        while n < min(len(old), len(ids) - 1) and old[n] == ids[n]: n += 1
        if c is None or not can_trim_prompt_cache(c): c, n = make_prompt_cache(self.m), 0
        else: trim_prompt_cache(c, c[0].offset - n)
        return c, ids[n:]
    def judge(self, text):
        """這句話講完的機率：看模型覺得下一個標點比較像句號（講完）還是逗號（還有下文）"""
        ids = self.tk.encode("<|im_start|>user\n" + text.strip("，。、？！?!,. …"), add_special_tokens=False)
        p = mx.softmax(self.m(mx.array(ids)[None])[0, -1].astype(mx.float32)); a, b = p[self.stop].sum().item(), p[self.go].sum().item()
        return a / (a + b)
    def chat(self, msgs, n=160):
        ids = self.ids(msgs); c, rest = self.cache(ids); done = list(ids)
        try:
            for r in stream_generate(self.m, self.tk, rest, max_tokens=n, sampler=make_sampler(temp=0.3, top_p=0.9), prompt_cache=c):
                done.append(r.token)
                if r.text: yield r.text
        finally: self.last = (done[:c[0].offset], c)

if __name__ == "__main__":
    b = Brain()
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def ok(self, body): self.send_response(200); self.send_header("Content-Length", str(len(body))); self.send_header("Connection", "close"); self.end_headers(); self.close_connection = True; self.wfile.write(body)
        def do_GET(self): self.ok(b"ok")
        def do_POST(self):
            q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/judge": return self.ok(json.dumps(dict(p=b.judge(q["text"]))).encode())
            self.send_response(200); self.send_header("Transfer-Encoding", "chunked"); self.send_header("Connection", "close"); self.end_headers(); self.close_connection = True
            g = b.chat(q["messages"])
            try:
                for t in g: d = t.encode(); self.wfile.write(b"%x\r\n" % len(d) + d + b"\r\n"); self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
            except (BrokenPipeError, ConnectionResetError): pass
            finally: g.close()
    HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
