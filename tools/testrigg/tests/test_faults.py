"""Felinjektion: WiFi som försvinner, live-strömmen som bryts, krascher och
vakthunden. Lampan ska komma tillbaka av sig själv, varje gång, och veta
varför den startade om."""

import time

import pytest

from rigg.config import firmware_define

pytestmark = pytest.mark.fault

VOLATILE = {"otaPending", "victoryUntil"}


def test_wifi_borta_en_stund(proto, cfg, note, metric):
    """Routern borta i 20 s — kortare än WIFI_CONNECT_TIMEOUT_MS, så lampan
    ska hitta tillbaka utan att gå till portalen."""
    s0 = proto.status()
    t0 = time.time()
    proto.cmd("wifi drop 20")
    proto.wait_event("mode", 15, since=t0, mode="connecting")
    s = proto.wait_online(20 + cfg.grans("uppkoppling_max_s", 60))
    metric("nat.wifi_tillbaka_s", max(0.0, time.time() - t0 - 20))
    modes = [e.data["mode"] for e in proto.events_since(t0) if e.kind == "mode"]
    note(f"tillbaka efter {time.time() - t0:.0f} s, lägen: {' → '.join(modes)}")
    assert "portal_retry" not in modes
    assert s["boots"] == s0["boots"]


@pytest.mark.slow
def test_wifi_borta_lange(proto, note):
    """Routern borta längre än tidsgränsen: röd portalpuls, och sedan ett
    nytt försök efter PORTAL_RETRY_MS som lyckas."""
    timeout_s = firmware_define("WIFI_CONNECT_TIMEOUT_MS", 25000) / 1000
    retry_s = firmware_define("PORTAL_RETRY_MS", 300000) / 1000
    t0 = time.time()
    proto.cmd(f"wifi drop {int(timeout_s + 30)}")
    proto.wait_event("mode", timeout_s + 20, since=t0, mode="portal_retry")
    proto.wait_online(timeout_s + retry_s + 120)
    note(f"tillbaka efter {time.time() - t0:.0f} s")


def test_live_strommen_bryts(proto):
    s = proto.status()
    if not s["sse"]:
        pytest.skip("ingen live-ström uppe (bara under matchfönstret)")
    proto.cmd("sse drop")
    proto.wait(lambda: proto.status()["sse"], 60, "att live-strömmen kopplar upp igen")


def _crash_and_recover(lamp, how, expect_reset, cfg, note):
    s0 = lamp.status()
    t0 = time.time()
    lamp.cmd(f"crash {how}", timeout=3)
    lamp.wait_boot(30, since=t0)
    s = lamp.wait_alive(30)
    note(f"{how}: omstart som '{s['reset']}' ({s['resetText']}), "
         f"onormala {s0['abnormal']} → {s['abnormal']}")
    assert s["reset"] == expect_reset
    assert s["boots"] == s0["boots"] + 1
    s = lamp.wait_online(cfg.grans("uppkoppling_max_s", 60) + 30)
    return s0, s


@pytest.mark.expect_crash
def test_krasch_panik(proto, cfg, note):
    s0, s = _crash_and_recover(proto, "panic", "panic", cfg, note)
    assert s["abnormal"] == s0["abnormal"] + 1, "kraschen räknades inte som onormal"
    assert proto.crashes_since(time.time() - 120), "panikutskriften syntes inte i loggen"


@pytest.mark.expect_crash
def test_krasch_abort(proto, cfg, note):
    _crash_and_recover(proto, "abort", "panic", cfg, note)


@pytest.mark.expect_crash
def test_vakthunden_tar_rendertasken(proto, cfg, note):
    """Rendertasken står still på listens lås — samma som ett show() som
    hänger. Vakthunden ska ta det inom några sekunder."""
    _crash_and_recover(proto, "render", "task_wdt", cfg, note)


@pytest.mark.expect_crash
def test_omstarter_behaller_installningarna(proto, cfg):
    before = {k: v for k, v in proto.settings().items() if k not in VOLATILE}
    for _ in range(5):
        t0 = time.time()
        proto.cmd("crash restart", timeout=3)
        proto.wait_boot(20, since=t0)
        proto.wait_alive(30)
    after = {k: v for k, v in proto.settings().items() if k not in VOLATILE}
    changed = {k: (before[k], after.get(k)) for k in before if before[k] != after.get(k)}
    assert not changed, f"ändrades av omstarterna: {changed}"
    proto.wait_online(cfg.grans("uppkoppling_max_s", 60) + 30)
