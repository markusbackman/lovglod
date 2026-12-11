"""Bildrutorna: samma start ger samma bild, referenserna håller, och takten
håller. Det här är vad firmwaren själv säger att den ritar."""

import json
import time

import pytest

from rigg import halsa
from rigg.config import RIGG, firmware_define
from lagen import ALL

pytestmark = pytest.mark.render

STEPS = (1, 60, 240, 960)            # bildrutor in i läget: 8 ms, 0,5 s, 2 s, 8 s
SEED = 7


def render(lamp, mode, mood, steps=STEPS):
    """Fryst klocka, samma frö, samma start — bildrutornas CRC vid varje steg."""
    lamp.cmd("clock freeze")
    if mood:
        lamp.cmd(f"mood {mood}")
    lamp.cmd(f"mode {mode}")
    lamp.cmd(f"reset {SEED}")
    out, done = [], 0
    for s in steps:
        lamp.cmd(f"clock step {s - done}", timeout=20)
        done = s
        f = lamp.frame()
        out.append({"step": s, "crc": f["crc"], "px": f["px"]})
    lamp.cmd("clock run")
    return out


@pytest.mark.parametrize("case", list(ALL))
def test_deterministisk(proto, case):
    mode, mood = ALL[case]
    a = render(proto, mode, mood)
    b = render(proto, mode, mood)
    diff = [x["step"] for x, y in zip(a, b) if x["crc"] != y["crc"]]
    assert not diff, (f"{case}: olika bildrutor från samma start vid steg {diff} — något i "
                      "effekten går inte genom listens klocka eller fröet")


def _ref_path(lamp):
    s = lamp.settings()
    return RIGG / "referens" / f"{s['strip'].split('/')[0].replace(' ', '')}-{s['count']}.json"


@pytest.mark.parametrize("case", list(ALL))
def test_referens(proto, case, request, note, sim):
    """Mot referensbildrutorna i referens/. En ändrad animation ska vara ett
    beslut: kör med --uppdatera-referens och checka in den nya filen."""
    if sim:
        pytest.skip("låtsaslampan ritar inte lampans riktiga effekter")
    mode, mood = ALL[case]
    got = render(proto, mode, mood)
    path = _ref_path(proto)
    refs = json.loads(path.read_text()) if path.exists() else {}
    if request.config.getoption("--uppdatera-referens"):
        refs[case] = got
        path.write_text(json.dumps(refs, indent=1, sort_keys=True) + "\n")
        note(f"referensen för {case} skriven till {path.name}")
        return
    if case not in refs:
        pytest.skip(f"ingen referens för {case} i {path.name} — kör med --uppdatera-referens")
    for want, have in zip(refs[case], got):
        if want["crc"] != have["crc"]:
            w, h = bytes.fromhex(want["px"]), bytes.fromhex(have["px"])
            leds = [i // 3 for i in range(0, min(len(w), len(h)), 3) if w[i:i + 3] != h[i:i + 3]]
            pytest.fail(f"{case} steg {want['step']}: {len(leds)} dioder skiljer "
                        f"({leds[:12]}{' …' if len(leds) > 12 else ''})", pytrace=False)


def test_takten_haller(proto, cfg, note):
    """Tyngsta matchljuset i tio sekunder: 120 fps, inga sena bildrutor."""
    proto.cmd("mood 1 255 60")
    proto.cmd("mode live")
    proto.cmd("stats reset")
    before = proto.status()
    time.sleep(10)
    after = proto.status()
    fps = (after["frames"] - before["frames"]) / ((after["up"] - before["up"]) / 1000)
    note(f"{fps:.1f} fps, längsta bildruta {after['frameMaxUs']} µs, längsta show() "
         f"{after['showMaxUs']} µs, sena {after['late']}")
    assert fps > 110, f"bara {fps:.1f} fps"
    probs = halsa.problems(after, cfg, before)
    assert not probs, "; ".join(probs)


def test_stromtaket(proto, note):
    """Full vit på högsta ljusstyrkan ska stanna under LED_MAX_MILLIAMPS
    enligt FastLEDs egen modell. Den verkliga effekten mäts i test_power."""
    proto.cmd("fill ffffff 255")
    time.sleep(0.2)
    f = proto.frame()
    max_ma = firmware_define("LED_MAX_MILLIAMPS", 3000)
    # FastLEDs modell (power_mgt.cpp): 16/11/15 mA per kanal vid 255, 1 mA i vila.
    ma = sum(r * 16 + g * 11 + b * 15 for r, g, b in f["rgb"]) / 255 * f["limited"] / 255 + f["n"]
    note(f"{f['n']} dioder, ljusstyrka {f['bri']} → {f['limited']} efter strömtaket, ≈ {ma:.0f} mA")
    assert ma <= max_ma * 1.02
