"""Kameran tittar på den färdiga lampan. Fångar det firmwaren inte kan se om
sig själv: döda dioder, fel färgordning, spänningsfall längs listen, och att
det som skickas ut faktiskt är det som lyser.

Kameran ska stå still och se hela listen. Rummet så mörkt det går, och samma
ljus genom hela körningen — kartan görs i början och gäller sedan."""

import time

import numpy as np
import pytest

from rigg.kamera import correlation, luminance
from lagen import ALL, MAY_BE_DARK
from test_render import SEED

pytestmark = pytest.mark.visual


def test_alla_dioder_syns(mapped_camera, proto, shot, note):
    spots = mapped_camera.spots
    dead = [i for i, s in enumerate(spots) if not s.signal]
    weak = sorted(spots[i].signal for i in range(len(spots)) if spots[i].signal)
    note(f"{len(spots) - len(dead)} av {len(spots)} dioder syns; svagaste signal "
         f"{weak[0]:.0f}× bruset" if weak else "inga dioder syns")
    proto.cmd("fill ffffff 40")
    shot("alla_vita", mapped_camera.grab())
    proto.cmd("pattern off")
    assert not dead, f"syns inte: diod {dead}"


@pytest.mark.parametrize("color,channel", [("ff0000", 0), ("00ff00", 1), ("0000ff", 2)])
def test_fargordningen(mapped_camera, proto, shot, color, channel):
    """Fel ordning (RGB i stället för GRB) syns som fel kanal."""
    proto.cmd(f"fill {color} 50")
    img = mapped_camera.grab()
    shot(color, img)
    proto.cmd("pattern off")
    rgb = mapped_camera.sample(img)
    ok = ~np.isnan(rgb[:, 0])
    winner = np.argmax(rgb[ok], axis=1)
    wrong = [int(i) for i, w in zip(np.nonzero(ok)[0], winner) if w != channel]
    assert not wrong, f"{color}: fel kanal starkast i diod {wrong}"


def test_jamnt_ljus_langs_listen(mapped_camera, proto, shot, note):
    """Spänningsfall syns som en list som mörknar mot slutet."""
    proto.cmd("fill ffffff 120")
    img = mapped_camera.grab()
    shot("vit_120", img)
    proto.cmd("pattern off")
    lum = luminance(mapped_camera.sample(img))
    ok = lum[~np.isnan(lum)]
    n = max(3, len(ok) // 5)
    head, tail = float(np.median(ok[:n])), float(np.median(ok[-n:]))
    note(f"början {head:.0f}, slutet {tail:.0f}, svagaste {ok.min():.0f}, median {np.median(ok):.0f}")
    assert tail >= 0.6 * head, "slutet av listen är mycket mörkare än början — spänningsfall?"
    assert ok.min() >= 0.4 * np.median(ok), "en diod lyser mycket svagare än de andra"


@pytest.mark.parametrize("case", [c for c in ALL if c not in MAY_BE_DARK])
def test_kameran_ser_det_firmwaren_ritar(mapped_camera, proto, shot, case, note):
    """Fryst bildruta: #frame säger exakt vad som lyser. Kameran ska se samma
    mönster — samma dioder ljusa och mörka — oavsett exponering."""
    mode, mood = ALL[case]
    proto.cmd("clock freeze")
    if mood:
        proto.cmd(f"mood {mood}")
    proto.cmd(f"mode {mode}")
    proto.cmd(f"reset {SEED}")
    results = []
    try:
        for step in (60, 300):
            proto.cmd(f"clock step {step}", timeout=20)
            f = proto.frame()
            want = luminance(np.array(f["rgb"], dtype=np.float32))
            if np.std(want) < 4:
                continue                     # jämn bild: inget mönster att jämföra
            img = mapped_camera.grab()
            shot(f"steg{step}", img)
            seen = luminance(mapped_camera.sample(img))
            results.append(correlation(want, seen))
    finally:
        proto.cmd("clock run")
    if not results:
        pytest.skip(f"{case}: bildrutorna är jämna, inget mönster att känna igen")
    note(f"korrelation firmware–kamera: {', '.join(f'{r:.2f}' for r in results)}")
    assert min(results) > 0.7, f"kameran ser inte det firmwaren ritar (r = {min(results):.2f})"


@pytest.mark.parametrize("mode,mood", [("connecting", None), ("live", "0 230 0"),
                                       ("dance", None), ("walkon_line", None)])
def test_animationen_ror_sig(mapped_camera, proto, mode, mood, note):
    if mood:
        proto.cmd(f"mood {mood}")
    proto.cmd(f"mode {mode}")
    time.sleep(0.5)
    moving = mapped_camera.motion(mapped_camera.grab_many(3))
    proto.cmd("mode off")
    proto.cmd("fill 000000 0")
    still = mapped_camera.motion(mapped_camera.grab_many(2))
    proto.cmd("pattern off")
    note(f"{mode}: rörelse {moving:.1f}, stilla svart {still:.1f}")
    assert moving > 3 * still + 1, f"{mode} rör sig inte i kameran"


def test_bilden_gar_medan_loopen_star(mapped_camera, proto, note):
    proto.cmd("mode connecting")
    time.sleep(0.5)
    proto.cmd("stall 4000", timeout=6)
    moving = mapped_camera.motion(mapped_camera.grab_many(3))
    time.sleep(1.5)
    note(f"rörelse medan loopen stod: {moving:.1f}")
    assert moving > 2, "listen stod still när loopen blockerade"


def test_malet_blixtrar(mapped_camera, proto, shot, note):
    """Målets stroboskop: stora svängningar i ljuset de första sekunderna."""
    proto.cmd("mode standby")
    proto.cmd("mode off")
    time.sleep(0.5)
    t0 = time.time()
    proto.cmd("goal 255")
    frames = mapped_camera.grab_many(3)
    proto.wait_event("goal", 2, since=t0)
    lum = [float(np.nanmean(luminance(mapped_camera.sample(f)))) for f in frames]
    if frames:
        shot("mal", frames[len(frames) // 2])
    swing = (max(lum) - min(lum)) / (np.mean(lum) + 1)
    note(f"{len(frames)} kamerabilder, ljusets sving {swing:.2f}")
    assert swing > 0.3, "inget stroboskop syntes"


def test_ljuset_kommer_fram(mapped_camera, proto, metric, note):
    """Från kommandot till att kameran ser ljuset, tio gånger. Kamerans egen
    fördröjning (oftast 50–150 ms) ingår — siffran är till för att jämföra
    versioner på samma rigg, inte för att stå för sig själv.

    Hela bildens medelljus, inte mätytorna: de tar för lång tid per bild och
    skulle själva bli en del av fördröjningen."""
    cam = mapped_camera
    proto.cmd("fill ffffff 80")
    lit = float(cam.grab().mean())
    proto.cmd("fill 000000 0")
    dark = float(cam.grab().mean())
    assert lit - dark > 5, f"kameran ser knappt skillnad på släckt och tänt ({dark:.1f} / {lit:.1f})"
    threshold = (dark + lit) / 2
    lat = []
    for _ in range(10):
        proto.cmd("fill 000000 0")
        cam.grab()                                    # mörkt, bufferten tömd
        t0 = time.time()
        proto.cmd("fill ffffff 80")
        end = t0 + 2
        while time.time() < end:
            ok, img = cam.cap.read()
            if ok and float(img.mean()) > threshold:
                lat.append((time.time() - t0) * 1000)
                break
    proto.cmd("pattern off")
    assert len(lat) >= 8, f"kameran såg ljuset bara {len(lat)} av 10 gånger"
    for v in lat:
        metric("render.ljus_ms", v)
    note(f"kommando → syns: median {sorted(lat)[len(lat) // 2]:.0f} ms, "
         f"{min(lat):.0f}–{max(lat):.0f} ms")
