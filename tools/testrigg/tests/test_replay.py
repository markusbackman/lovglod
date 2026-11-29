"""Inspelade matcher genom /push, mot facit.

    uv run pytest -m replay                             # alla, så fort det går
    uv run pytest -m replay --matcher 2026-09-26-IFB-FBK --fart 1   # en, i verklig tid

I fart 0 skickas ramarna så fort lampan tar emot dem. Då provas tolkningen —
ställningar, omsändningar, mål åt rätt håll, segerdansen — men inte
matchljusets tider. Kör minst en match i fart 1 före en skarp release."""

import time

import pytest

from rigg import halsa, replay

pytestmark = pytest.mark.replay


def _selected(config):
    only = config.getoption("--matcher")
    recs = replay.recordings()
    if only:
        names = {n.strip() for n in only.split(",")}
        recs = [r for r in recs if r.name in names]
    return recs


def pytest_generate_tests(metafunc):
    if "recording" in metafunc.fixturenames:
        recs = _selected(metafunc.config)
        metafunc.parametrize("recording", recs, ids=[r.name for r in recs])


@pytest.fixture(scope="module")
def push_on(web, proto):
    """Felsökningsläget på (det är porten till /push) under modulen, och
    tillbaka som det var efteråt."""
    before = proto.settings()["dbgpush"]
    web.settings(dbgpush="1")
    yield
    web.settings(dbgpush="1" if before else "0")


def test_match(proto, web, push_on, recording, request, cfg, note, metric):
    st = proto.settings()
    if st.get("victoryUntil") and st["victoryUntil"] > time.time():
        pytest.skip("segerläget är aktivt och går före allt som trycks in")
    # Avsluta en segerdans från förra matchen: ett låst standby, sedan fritt.
    proto.cmd("mode standby")
    proto.cmd("mode off")
    proto.cmd("stats reset")
    s0 = proto.status()
    speed = request.config.getoption("--fart")
    t0 = time.time()
    delay_ms = st.get("goalDelay", 0) * 1000
    lat: list[float] = []

    def settle():
        # Förra målfyrverkeriet ska vara slut, annars mäts kön och inte vägen in.
        try:
            proto.wait(lambda: proto.status()["mode"] != "goal", 20, "att förra målet tar slut")
        except Exception:  # noqa: BLE001
            pass

    def timed(t_send):
        try:
            e = proto.wait_event("goal", 10 + delay_ms / 1000, since=t_send)
            lat.append((e.t - t_send) * 1000 - delay_ms)
        except Exception:  # noqa: BLE001
            pass                              # att målet saknas dömer räkningen nedan
    fac = replay.play(web, recording, speed=speed, hold_s=st.get("goalDelay", 0) + 45,
                      log=lambda m: None, before_goal=settle, after_goal=timed)
    for v in lat:
        metric("mal.latens_ms", v)
    if lat:
        metric("mal.latens_max_ms", max(lat))
        note(f"ställning in → mål tänt: {', '.join(f'{v:.0f}' for v in lat)} ms")
    evs = proto.events_since(t0)
    goals = sum(e.kind == "goal" for e in evs)
    sighs = sum(e.kind == "sigh" for e in evs)
    danced = any(e.kind == "mode" and e.data.get("mode") == "dance" for e in evs)
    note(f"{fac.home}–{fac.away} {fac.final[0]}–{fac.final[1]}: lampan tände {goals} mål och "
         f"{sighs} suckar{', dansade' if danced else ''} ({time.time() - t0:.0f} s)")
    assert goals == fac.ours, f"{goals} mål tändes, Björklöven gjorde {fac.ours}"
    assert sighs == fac.theirs, f"{sighs} suckar, motståndaren gjorde {fac.theirs}"
    if fac.decided:
        assert danced == fac.won, "segerdans utan vinst" if danced else "vinst utan segerdans"
    else:
        note("slutsignalen saknas i inspelningen — segerdansen döms inte")
    probs = halsa.problems(proto.status(), cfg, s0)
    assert not probs, "; ".join(probs)
