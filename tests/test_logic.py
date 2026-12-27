"""不需要模型的測試：前處理、切句、評分、播放計算、守門員與退回規則"""
import json, os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..")); os.chdir(os.path.join(os.path.dirname(__file__), ".."))
import pytest
from normalize import normalize, num, split_sentences
from score80 import judge as score
from stream_bench import play
import gate
from gate import judge, fp, env_ok
from rollout import decide, too_long
@pytest.mark.parametrize("a,b", [("請撥 0800-123-456", "请拨，零八零零，一二三，四五六"), ("請直撥 0922333444。", "请直拨，零九二二，三三三，四四四。"), ("請撥 110 或 119。", "请拨一一零或一一九。"),
    ("金額是 NT$1,250。", "金额是新台币一千两百五十元。"), ("利率是 0.85%。", "利率是百分之零点八五。"), ("於 1/20 維護", "于一月二十日维护"), ("全館 75 折", "全馆七五折"),
    ("驗證碼 408813。", "验证码四零八八一三。"), ("2026/12/25", "二零二六年十二月二十五日"), ("統一編號 12345675 已登記", "统一编号一二三四五六七五已登记")])
def test_normalize(a, b): assert normalize(a).replace(" ", "") == b
def test_num(): assert [num(x) for x in (0, 18, 105, 1200, 12345, 20000, 120000)] == ["零", "十八", "一百零五", "一千兩百", "一萬兩千三百四十五", "兩萬", "十二萬"]
def test_split(): assert split_sentences("您好。很高興為您服務。請問需要什麼？") == ["您好。很高興為您服務。", "請問需要什麼？"] and split_sentences("好") == ["好"]
def test_testset_unchanged(): assert open("test80.sha256").read().split()[0] == hashlib.sha256(open("test80.json", "rb").read()).hexdigest()
def test_score():
    s = dict(text="緊急狀況請撥 110。", say=["一一零"]); assert score(s, "紧急状况请播幺幺零") == [] and score(s, "紧急状况请拨一百一十")
def test_play():
    assert play([(1, 10), (1.5, 10)], 10, 0) == (1, 0, 0.0) and play([(1, 10), (2.5, 10)], 10, 0) == (1, 1, 0.5) and play([(1, 5), (2, 5), (9, 1)], 10, 1)[0] == 2
G = dict(done=28, code=0, err=1, words=2, first_p95=.5, gaps=0, ratio_med=.55, ratio_max=.6, peak=6.)
@pytest.mark.parametrize("c,ok", [({}, 1), ({"err": 4}, 1), ({"err": 5}, 0), ({"words": 3}, 1), ({"words": 4}, 0), ({"first_p95": .7}, 0), ({"gaps": 1}, 0), ({"ratio_med": .75}, 0), ({"ratio_max": 1.1}, 0), ({"peak": 8}, 0), ({"done": 4}, 0), ({"code": 42}, 0)])
def test_gate(c, ok): assert all(x[3] for x in judge(G, {**G, **c})) == bool(ok)
def test_env(): assert env_ok(G) and not env_ok({**G, "ratio_med": 1.15}) and not env_ok({**G, "first_p95": 1.4}) and not env_ok({**G, "gaps": 1})
def test_gate_takes_turns(tmp_path, monkeypatch):
    """逐句輪流、每句對調先後；一邊當掉或卡住，另一邊仍要念完"""
    log = tmp_path / "order"; real = gate.Reader
    fake = "import sys,os,time\nv,log=sys.argv[1:]\nprint('@@ready',flush=True)\nn=-1\nfor i in sys.stdin:\n if i.strip()=='warm': print('@@done',flush=True); continue\n n+=1\n if v=='crash' and n==2: os._exit(42)\n if v=='hang' and n==1: time.sleep(99)\n open(log,'a').write(v[0]+i.strip()+' ')\n print('noise\\n@@done',flush=True)"
    class Fake(real):
        def __init__(self, v, d): super().__init__(v, d, [sys.executable, "-c", fake, v, str(log)])
        def wait(self, word, sec): super().wait(word, 1 if word == "@@done" else 20)
    monkeypatch.setattr(gate, "Reader", Fake); monkeypatch.setattr(gate, "IDS", ["1", "2", "3"])
    run = lambda c, first=0: (log.write_text(""), gate.measure([("base", str(tmp_path / "b")), (c, str(tmp_path / "c"))], first), log.read_text().split())[1:]
    assert run("new") == ([0, 0], ["b1", "n1", "n2", "b2", "b3", "n3"])
    assert run("new", 1) == ([0, 0], ["n1", "b1", "b2", "n2", "n3", "b3"])
    assert run("crash") == ([0, 42], ["b1", "c1", "c2", "b2", "b3"]) and run("hang") == ([0, "逾時"], ["b1", "h1", "b2", "b3"])
def test_fingerprint(): assert len({fp(v) for v in json.load(open("versions.json"))}) == len(json.load(open("versions.json")))
def d(*r): return decide([{**dict(status="ok", first=.5, gaps=0, long=False, err=0, n=15), **x} for x in r])[0]
def test_rollout():
    assert d({}) == "watch" and d(*[{}] * 10) == "promote" and d(*[{}] * 9, {"err": None}) == "watch"
    assert d({"status": "error"}) == d({"long": True, "status": "cut"}) == d({"err": 8}) == d({"first": 1}, {}, {"gaps": 1}) == "rollback"
    assert d({"err": 2}) == d({"first": 1}) == d({"first": 1}, {}, {}, {"first": 1}) == "watch" and not too_long(4, 15) and too_long(20, 15)
