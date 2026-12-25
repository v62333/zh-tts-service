"""worker.py <版本> <埠>：一個版本一個獨立行程，當掉不會拖垮別人。一次做一句（MLX 需固定在主執行緒）。"""
import sys, json, numpy as np
from http.server import HTTPServer, BaseHTTPRequestHandler
from runner import Runner
r = Runner(sys.argv[1])
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
    def do_POST(self):
        text = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["text"]
        self.send_response(200); self.send_header("Transfer-Encoding", "chunked"); self.send_header("Connection", "close"); self.end_headers(); self.close_connection = True
        g = r.stream(text)
        try:
            for a in g:
                b = (np.clip(a, -1, 1) * 32767).astype("<i2").tobytes(); self.wfile.write(b"%x\r\n" % len(b) + b + b"\r\n"); self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError): g.close()
HTTPServer(("127.0.0.1", int(sys.argv[2])), H).serve_forever()
