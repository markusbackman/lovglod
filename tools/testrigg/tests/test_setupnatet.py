"""Setup-nätet är öppet, och /save där byter WiFi utan att fråga efter det
gamla. Det får därför bara starta av sig självt när lampan inte har något nät
som fungerat — annars räcker det att störa ut WiFi i WIFI_CONNECT_TIMEOUT_MS
för att vem som helst inom radioräckhåll ska kunna flytta lampan till sitt eget
nät. Den som byter router öppnar det med sladden: SETUP_POWER_CYCLES snabba
strömpåslag i rad."""

from __future__ import annotations

import time
from urllib.parse import urlencode

import pytest

from rigg.config import firmware_define

def _verified(proto) -> dict:
    st = proto.settings()
    if "wifiOk" not in st:
        pytest.skip("firmwaren öppnar setup-nätet när WiFi försvinner (före wifiOk)")
    assert st["wifiOk"], "lampan är online men har inte sparat nätet som beprövat"
    return st


@pytest.mark.smoke
@pytest.mark.fault
def test_wifi_borta_oppnar_inte_setupnatet(proto, cfg, note):
    """Routern borta längre än tidsgränsen: röd puls och nya försök mot det
    sparade nätet — men inget setup-nät, varken medan nätet är borta eller
    efteråt. Lampan hittar tillbaka själv när routern kommer igen."""
    _verified(proto)
    timeout_s = firmware_define("WIFI_CONNECT_TIMEOUT_MS", 25000) / 1000
    drop_s = int(timeout_s + 10)
    s0 = proto.status()
    m0 = proto.mark()
    t0 = time.time()
    proto.cmd(f"wifi drop {drop_s}")

    ap_seen = []
    if not proto.over_net:
        # Över serieporten går det att fråga medan WiFi är borta.
        while time.time() < t0 + drop_s - 1:
            s = proto.try_cmd("status", timeout=2)
            if s and s.get("ap"):
                ap_seen.append(round(time.time() - t0))
            time.sleep(1)
    proto.wait_event("mode", timeout_s + 20 + (drop_s + 60 if proto.over_net else 0),
                     since=t0, mode="portal_retry")
    s = proto.wait_online(drop_s + cfg.grans("uppkoppling_max_s", 60))

    modes = [e.data["mode"] for e in proto.events_since(t0) if e.kind == "mode"]
    ap_lines = [ln.text for ln in proto.lines_since(m0) if "AP igång" in ln.text]
    note(f"tillbaka efter {time.time() - t0:.0f} s, lägen: {' → '.join(modes)}")
    assert not ap_seen, f"setup-nätet sände {ap_seen} s efter att WiFi försvann"
    assert not ap_lines, f"setup-nätet startade: {ap_lines}"
    assert "portal" not in modes, "lampan gick till setup-läget"
    assert not s["ap"], "setup-nätet sänder fortfarande"
    assert s["boots"] == s0["boots"]


@pytest.mark.smoke
@pytest.mark.portal
def test_save_nas_inte_fran_hemnatet(web, proto):
    """/save hör bara till setup-nätet. På hemnätet skulle ett påhittat nät
    göra uppgifterna obeprövade, och då öppnas setup-nätet när det inte svarar."""
    before = _verified(proto)
    code, _ = web.call("/save", urlencode({"ssid": "inte-mitt-nat", "pass": "x" * 12}).encode(),
                       "application/x-www-form-urlencoded")
    assert code == 404, f"/save svarade {code} i stationsläget"
    assert proto.settings()["wifiOk"] == before["wifiOk"]
    assert proto.status()["wifi"]


@pytest.mark.power
def test_tre_snabba_strompaslag_oppnar_setupnatet(proto, plug, cfg, note):
    """Vägen till ett nytt nät när det gamla är borta: dra ur och sätt i
    sladden SETUP_POWER_CYCLES gånger, de första gångerna inom
    SETUP_POWER_WINDOW_MS. Ett ensamt strömavbrott öppnar ingenting."""
    if proto.over_net:
        pytest.skip("i setup-läget är lampan inte på hemnätet — kräver serieport")
    _verified(proto)
    cycles = firmware_define("SETUP_POWER_CYCLES", 3)
    window_s = firmware_define("SETUP_POWER_WINDOW_MS", 10000) / 1000
    retry_s = firmware_define("PORTAL_RETRY_MS", 300000) / 1000

    def cycle() -> None:
        t = time.time()
        plug.off()
        time.sleep(3)
        plug.on()
        proto.wait_boot(25, since=t)

    # Ett vanligt strömavbrott: tillbaka på hemnätet, räknaren nollad.
    cycle()
    s = proto.wait_online(cfg.grans("uppkoppling_max_s", 60) + 30)
    assert not s["ap"], "ett enda strömavbrott öppnade setup-nätet"
    proto.wait(lambda: proto.settings()["quickPower"] == 0, window_s + 10, "att räknaren nollas")

    t0 = time.time()
    for i in range(cycles):
        cycle()
        if i < cycles - 1:
            time.sleep(min(2.0, window_s / 3))
    s = proto.wait(lambda: (lambda s: s if s and s.get("ap") else None)(proto.try_cmd("status")),
                   20, "setup-nätet")
    note(f"setup-nätet uppe {time.time() - t0:.0f} s efter första avbrottet, läge {s['mode']}")
    assert s["mode"] == "portal", f"läget är {s['mode']}, väntade grön setup-puls"
    assert proto.settings()["quickPower"] == 0
    # Ingen sparar något: lampan provar det sparade nätet igen och stänger setup-nätet.
    s = proto.wait_online(retry_s + cfg.grans("uppkoppling_max_s", 60) + 60)
    assert not s["ap"]
