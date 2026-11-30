"""Uppstartens tider: hur lång tid det tar från omstart till WiFi, till att
lampan vet nästa match, och till första rapporten till flottan.

Siffrorna dömer inte testet (gränsen för att alls komma upp ligger i
uppkoppling_max_s) — de hamnar i historiken, och jamfor.py säger till om en
version blir långsammare än den förra.
"""

import time

import pytest

from rigg import uppstart
from rigg.config import firmware_define

pytestmark = pytest.mark.boot


def test_uppstart_mjuk(lamp, metric, cfg, note):
    """Tre mjuka omstarter, som den nattliga omstarten och en OTA. Mäter varje
    uppstart. Går på alla versioner: firmware med testriggen startas om med
    #crash restart och mäts även med milstolparna, äldre (1.8.0 och de
    släppta rc:erna) med tangenten r och mäts ur loggen. Ingen plugg behövs."""
    proto = lamp.has_protocol()
    limit = cfg.grans("uppkoppling_max_s", 60)
    rounds = []
    for _ in range(3):
        t0 = time.time()
        if proto:
            lamp.cmd("crash restart")
        else:
            t0 = lamp.legacy_restart()
        boot = lamp.wait_boot(20, since=t0)
        vals = uppstart.record_boot(lamp, boot, metric, protocol=proto, timeout=limit + 30)
        assert "logg.schema_ms" in vals or "uppstart.schema_ms" in vals, \
            f"lampan kom inte fram till nästa match inom {limit + 30} s efter omstarten"
        rounds.append(uppstart.fmt(vals))
        if proto:
            lamp.wait_online(limit)
        else:
            time.sleep(5)                      # låt första hämtningen landa
    for r in rounds:
        note(r)


@pytest.mark.slow
def test_forsta_rapporten_till_flottan(proto, metric, note):
    """Från omstart till att telemetrin nått Workern, och till första
    OTA-kollen. TELEMETRY_FIRST_MS (5 min) är det mesta av väntan; det som
    mäts är att rapporten faktiskt går fram, och hur lång tid den tar."""
    st = proto.settings()
    if not st.get("teleAvail"):
        pytest.skip("bygget har ingen telemetrimottagare")
    if not st.get("teleBasic"):
        pytest.skip("statistiken är avslagen på lampan")
    first_s = firmware_define("TELEMETRY_FIRST_MS", 300000) / 1000
    t0 = time.time()
    proto.cmd("crash restart")
    proto.wait_boot(20, since=t0)
    m = uppstart.marks(proto, ("fleet",), first_s + 240)
    s = proto.status()
    metric("uppstart.flotta_s", m["fleet"] / 1000)
    metric("flotta.skicka_ms", s["teleMs"])
    if "ota_check" in m:
        metric("uppstart.ota_s", m["ota_check"] / 1000)
    note(f"rapporten gick fram {m['fleet'] / 1000:.0f} s efter omstarten och tog {s['teleMs']} ms"
         f" ({s['teleOk']} lyckade, {s['teleFail']} misslyckade)")
    assert s["teleFail"] == 0, "en rapport till flottan misslyckades först"
