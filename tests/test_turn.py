from turn import *
def run(ps):
    t = Turn(); return [(i, e) for i, p in enumerate(ps) if (e := t.feed(p))], t
def test_start_needs_a_few_frames(): assert run([.9, .1, .9, .1] * 5)[0] == [] and run([.9] * 4)[0] == [(3, "start")]
def test_check_once_after_quiet():
    ev, t = run([.9] * 20 + [0] * 40); assert [e for _, e in ev] == ["start", "check"] and .2 < (ev[1][0] - 19) * DT < .26 and t.silence > 1.2
def test_blip_does_not_restart_silence(): ev, t = run([.9] * 20 + [0] * 10 + [.9] + [0] * 10); assert [e for _, e in ev] == ["start", "check"] and t.quiet == 20
def test_speaking_again_rechecks(): assert [e for _, e in run([.9] * 20 + [0] * 10 + [.9] * 10 + [0] * 10)[0]] == ["start", "check", "again", "check"]
def test_phone_number():
    for t, w in (("我的電話是0912345", WAIT), ("我的手機是0912-345-678。", NOW), ("電話是02-2345-6789", NOW), ("02-23", WAIT)): assert patience(t, .9) == w, t
def test_long_id_is_not_a_phone(): assert patience("訂單編號是583210", .5) == NOW
def test_patience(): assert patience("如果我現在取消的話", .001) == WAIT and patience("現在幾點了？", .99) == NOW and patience("好。", .01) == NOW and patience("我想查", .1, .9) < patience("我想查", .1, .1)
def test_aside():
    for t, s in (("嗯嗯", .5), ("對對對。", 1.5), ("", .3), ("我們", .29), ("Amen", .42)): assert aside(t, s), t
    for t, s in (("不是。", .2), ("等一下", .5), ("為什麼？", .4), ("我要退貨", .7), ("台北有哪些夜市", 1.4)): assert not aside(t, s), t
def test_sentences(): assert sentences("好的。我幫你看一下。然後") == (["好的。我幫你看一下。"], "然後") and sentences("然後", True) == (["然後"], "") and sentences("。。", True)[0] == []
def test_clean(): assert clean("**你好** 😀\n- 第一") == "你好 \n第一"
def test_heard_part(): I = [("第一句話。", 2), ("第二句話很長。", 4)]; assert heard_part(I, 0) == "" and heard_part(I, 2) == "第一句話。" and heard_part(I, 4) == "第一句話。第二句……" and heard_part(I, 9) == "第一句話。第二句話很長。"
