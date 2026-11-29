"""Röktest: lever lampan, svarar den, ritar den alla lägen. Före varje rc."""

import time

import pytest

from rigg import halsa
from lagen import MAY_BE_DARK, MODES

pytestmark = pytest.mark.smoke


def test_lampan_svarar(proto, note):
    p = proto.cmd("ping")
    assert p["test"], "testläget gick inte att slå på"
    s = proto.status()
    note(f"firmware {s['fw']}, uppe {s['up'] / 1000:.0f} s, senaste omstart: {s['resetText'] if 'resetText' in s else s['reset']}")
    assert s["fw"] == p["fw"]


def test_halsa_i_vila(proto, cfg, note):
    s = proto.status()
    note(f"heap {s['heap']} B (lägst {s['heapMin']}), största block {s['heapBlock']} B, "
         f"stack led {s['stackLed']} / loop {s['stackLoop']} B")
    probs = halsa.problems(s, cfg)
    assert not probs, "; ".join(probs)
    assert s["wifi"], "lampan är inte ansluten till WiFi"


def test_alla_lagen_ritar(proto, cfg, note):
    proto.cmd("stats reset")
    before = proto.status()
    dark = []
    for mode, mood in MODES.items():
        if mood:
            proto.cmd(f"mood {mood}")
        proto.cmd(f"mode {mode}")
        lit = False
        for _ in range(4):
            time.sleep(0.25)
            f = proto.frame()
            assert f["mode"] in (mode, "standby"), f"bad om {mode}, listen ritar {f['mode']}"
            if any(any(px) for px in f["rgb"]):
                lit = True
                break
        if not lit and mode not in MAY_BE_DARK:
            dark.append(mode)
    proto.cmd("mode off")
    after = proto.status()
    assert after["frames"] > before["frames"], "rendertasken ritar inte"
    note(f"rendertaskens stack efter alla lägen: {after['stackLed']} B kvar")
    assert not dark, f"helt svart i: {', '.join(dark)}"
    probs = halsa.problems(after, cfg, before)
    assert not probs, "; ".join(probs)


def test_mal_tands_och_tar_slut(proto):
    t0 = time.time()
    proto.cmd("goal 0")                         # vikt 0: det kortaste fyrverkeriet
    proto.wait_event("goal", 3, since=t0)
    proto.wait_event("mode", 3, since=t0, mode="goal")
    # GOAL_MIN_MS är 7 s; därefter tillbaka till det app-logiken vill visa.
    proto.wait(lambda: proto.status()["mode"] != "goal", 20, "att målfyrverkeriet tar slut")


def test_suck(proto):
    t0 = time.time()
    proto.cmd("sigh")
    proto.wait_event("sigh", 3, since=t0)


def test_webben_svarar(web, metric):
    for path, name in (("/", "nat.webb_ms"), ("/debug", "nat.webb_debug_ms")):
        for _ in range(5):
            t0 = time.time()
            code, page = web.get(path)
            metric(name, (time.time() - t0) * 1000)
            assert code == 200, f"{path} svarade {code}"
            if path == "/":
                assert "LövGlöd" in page
