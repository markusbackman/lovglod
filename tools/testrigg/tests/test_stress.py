"""Hög last och missbruk. Lampan får bli långsam, men inte starta om, tappa
bilden eller läcka minne."""

import random
import threading
import time

import pytest

from rigg import halsa
from lagen import MODES

pytestmark = pytest.mark.stress


def test_malregn(proto, healthy):
    """40 mål på fyra sekunder, och sedan fler fördröjda än kön rymmer."""
    t0 = time.time()
    for _ in range(40):
        proto.cmd(f"goal {random.randint(0, 255)}")
        time.sleep(0.1)
    m0 = proto.mark()
    for _ in range(9):                       # GOAL_QUEUE_MAX är 6
        proto.cmd("goal 85 5")
    n = len([e for e in proto.events_since(t0) if e.kind == "goal"])
    assert n >= 40, f"bara {n} av 40 mål tändes"
    proto.wait_line(r"målkön full", 5, since=m0)
    proto.wait(lambda: proto.status()["mode"] != "goal", 60, "att fyrverkeriet tar slut")
    assert not healthy()


def test_lagesbyten(proto, healthy, note):
    modes = list(MODES)
    t0 = time.time()
    for _ in range(500):
        proto.cmd(f"mode {random.choice(modes)}")
    proto.cmd("mode off")
    note(f"500 lägesbyten på {time.time() - t0:.1f} s")
    assert not healthy()


def test_trasiga_kommandon(proto):
    bad = ["mode", "mode nej", "fill zz", "fill 12345", "px 9999 ffffff", "pixels abc",
           "clock step 5", "clock bakåt", "wifi", "crash", "nonsens"]
    for c in bad:
        assert proto.try_cmd(c) is None, f"#{c} borde ha gett #err"
    proto.write("#" + "a" * 3000 + "\n")     # över radtaket
    proto.write("#\x00\xff\xfe garbage\n")
    proto.write("#halv rad utan slut")       # tidsgränsen ska släppa den
    time.sleep(3.5)
    assert proto.cmd("ping")["test"]


def test_seriell_flod(proto, healthy):
    """200 #status rygg mot rygg utan att vänta — bufferten får rinna över,
    men lampan ska överleva och svara efteråt."""
    m0 = proto.mark()
    proto.write("#status\n" * 200)
    time.sleep(8)
    answered = sum(1 for ln in proto.lines_since(m0) if ln.text.startswith("#ok status"))
    assert answered >= 20, f"bara {answered} svar"
    # Över nätet tappas inget: TCP håller kvar resten av floden, så pingen
    # står i kö bakom den.
    assert proto.cmd("ping", timeout=40 if proto.over_net else 4)
    assert not healthy()


def test_loopen_star_bilden_gar(proto, note):
    """Rendertasken ska rita vidare medan loop() blockerar — det var hela
    poängen med att flytta den till en egen task."""
    proto.cmd("mode connecting")
    s0 = proto.status()
    proto.cmd("stall 5000", timeout=8)
    time.sleep(5.3)
    s1 = proto.status()
    drawn = s1["frames"] - s0["frames"]
    note(f"{drawn} bildrutor ritade medan loopen stod i 5 s")
    assert drawn > 0.85 * 120 * 5


@pytest.mark.low_heap
def test_ont_om_minne(proto, cfg, note):
    """Heapen nästan slut medan nätverkstestet och webbservern arbetar."""
    s0 = proto.status()
    kb = max(0, (s0["heap"] - 30000) // 1024)
    if proto.over_net:
        # Med heapen nästan slut tystnar WiFi och svaret når inte fram. Lampan
        # släpper minnet själv efter 12 s, sedan kommer kanalen tillbaka.
        proto.write(f"#hog {kb} 12000\n")
        proto.write("n")                     # nätverkstestet: DNS och TCP
        time.sleep(14)
        note(f"höll undan upp till {kb} kB i 12 s (över nätet)")
    else:
        h = proto.cmd(f"hog {kb} 30000")
        note(f"höll undan {h['kb']} kB, {h['heap']} B kvar")
        proto.key("n")                       # nätverkstestet: DNS och TCP
        time.sleep(10)
    proto.cmd("hog 0", timeout=30 if proto.over_net else 4)
    time.sleep(2)
    s1 = proto.status()
    assert s1["boots"] == s0["boots"], f"lampan startade om ({s1['reset']})"
    assert s1["heap"] > s0["heap"] - 8192, "heapen kom inte tillbaka"


def test_webbflod(proto, web, cfg, note):
    s0 = proto.status()
    errors = []

    def hammer(paths):
        for _ in range(40):
            for p in paths:
                try:
                    web.get(p, timeout=10)
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{p}: {e}")

    threads = [threading.Thread(target=hammer, args=(ps,)) for ps in
               (["/"], ["/debug"], ["/ljus"], ["/", "/strip"])]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    time.sleep(10)                           # låt anslutningarna städas
    s1 = proto.status()
    note(f"{len(errors)} fel av {4 * 40 * 1.25:.0f} anrop; heap {s0['heap']} → {s1['heap']} B")
    assert s1["boots"] == s0["boots"]
    assert s1["heap"] > s0["heap"] - 8192, "heapen kom inte tillbaka efter floden"
    assert len(errors) < 40
    assert not halsa.problems(s1, cfg, s0)


def test_pushflod(proto, web):
    """300 push i rad med samma ställning: ingenting ska tändas."""
    before = web.page_info()["dbgpush"]
    web.settings(dbgpush="1")
    t0 = time.time()
    try:
        nxt = {"home": "IFB", "away": "TST", "homeIsUs": True, "text": "testrigg"}
        for _ in range(300):
            code, _ = web.push({"next": nxt, "live": True, "score": {"home": 0, "away": 0}})
            assert code == 200
        web.push({"next": nxt, "live": False})
    finally:
        web.settings(dbgpush="1" if before else "0")
    goals = [e for e in proto.events_since(t0) if e.kind in ("goal", "sigh")]
    assert not goals, "oförändrad ställning tände ett mål"
