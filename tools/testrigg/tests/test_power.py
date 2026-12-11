"""Strömmen via smarta pluggen: kallstarter, korta avbrott, avbrott mitt i en
NVS-skrivning, och vad lampan faktiskt drar på full vit.

Kräver att ESP32:an inte också matas från USB — se rigg/plugg.py."""

import random
import threading
import time

import pytest

from rigg import uppstart

pytestmark = pytest.mark.power

VOLATILE = {"otaPending", "victoryUntil"}


def power_cycle(lamp, plug, off_s: float, boot_timeout: float | None = None):
    """Bryter strömmen off_s sekunder. Ger starten, eller None om ESP32:an
    klarade sig igenom avbrottet på nätdelens kondensatorer (bara över nätet,
    där ingen USB-kabel kan hålla den vid liv)."""
    # Över nätet syns startraden först när lampan är tillbaka på WiFi.
    boot_timeout = boot_timeout or (60 if lamp.over_net else 25)
    t0 = time.time()
    plug.off()
    time.sleep(off_s)
    plug.on()
    try:
        return lamp.wait_boot(boot_timeout, since=t0)
    except Exception:  # noqa: BLE001
        s = lamp.try_cmd("status")
        if s and s["up"] > (time.time() - t0) * 1000:
            if lamp.over_net:
                return None
            pytest.skip("ESP32:an startade inte om — den matas från USB. "
                        "Sätt en USB-adapter som bryter VBUS mellan datorn och lampan.")
        raise


def test_kallstart(lamp, plug, web, cfg, note, metric):
    """Tre kallstarter, mätta från att strömmen kommer tillbaka. Går även på
    1.8.0 (loggraderna), så att uppstarten kan jämföras bakåt."""
    proto = lamp.has_protocol()
    limit = cfg.grans("uppkoppling_max_s", 60)
    for _ in range(3):
        plug.off()
        time.sleep(5)
        t_on = time.time()
        plug.on()
        boot = lamp.wait_boot(25, since=t_on)
        metric("strom.till_banner_ms", (boot.t - t_on) * 1000)
        vals = uppstart.record_boot(lamp, boot, metric, protocol=proto, timeout=limit + 30)
        if "logg.schema_ms" in vals:
            metric("strom.till_online_s", boot.t - t_on + vals["logg.schema_ms"] / 1000)
        deadline = time.time() + limit
        while time.time() < deadline:
            try:
                if web.get("/", timeout=2)[0] == 200:
                    metric("strom.till_webb_s", time.time() - t_on)
                    break
            except Exception:  # noqa: BLE001
                time.sleep(0.5)
        if proto:
            lamp.enable_test()
            s = lamp.status()
            assert s["reset"] in ("poweron", "brownout"), s["reset"]
        note(f"banner {(boot.t - t_on) * 1000:.0f} ms, {uppstart.fmt(vals)}")


@pytest.mark.slow
def test_manga_stromavbrott(proto, plug, cfg, request, note):
    """Avbrott från 0,2 s (som ett glapp i kontakten) till 8 s, om och om igen.
    Lampan ska komma tillbaka varje gång, med inställningarna orörda."""
    n = request.config.getoption("--cykler")
    before = {k: v for k, v in proto.settings().items() if k not in VOLATILE}
    reasons: dict[str, int] = {}
    for i in range(n):
        off = random.choice([0.2, 0.5, 1, 2, 3, 8])
        if power_cycle(proto, plug, off) is None:
            reasons["överlevde"] = reasons.get("överlevde", 0) + 1
            continue
        s = proto.wait_alive(20)
        reasons[s["reset"]] = reasons.get(s["reset"], 0) + 1
        # Ibland strömmen igen mitt i uppkopplingen, innan den hunnit klart.
        if i % 3 == 2:
            time.sleep(random.uniform(0.5, 3))
            continue
        proto.wait_online(cfg.grans("uppkoppling_max_s", 60))
    proto.wait_online(cfg.grans("uppkoppling_max_s", 60) + 30)
    note(f"{n} avbrott, omstartsorsaker: {reasons}")
    after = {k: v for k, v in proto.settings().items() if k not in VOLATILE}
    assert before == after, "inställningarna ändrades av strömavbrotten"
    assert set(reasons) <= {"poweron", "brownout", "överlevde"}, f"oväntade omstarter: {reasons}"


def test_avbrott_mitt_i_sparandet(proto, web, plug, cfg, note):
    """Strömmen bryts 0–300 ms efter att en inställning sparats. Efteråt ska
    värdet vara det gamla eller det nya — aldrig skräp, aldrig en lampa som
    inte startar."""
    orig = proto.settings()["bright"]
    try:
        for i in range(6):
            old = proto.settings()["bright"]
            new = 90 + i * 20
            threading.Thread(target=web.settings, kwargs={"bright": str(new)}, daemon=True).start()
            time.sleep(random.uniform(0, 0.3))
            power_cycle(proto, plug, 2)
            proto.wait_alive(20)
            got = proto.settings()["bright"]
            assert got in (old, new), f"ljusstyrkan blev {got} (gammal {old}, ny {new})"
            proto.wait_online(cfg.grans("uppkoppling_max_s", 60))
    finally:
        web.settings(bright=str(orig))


def test_full_vit_effekt(proto, web, plug, cfg, note, metric):
    """Värsta lasten: full vit på högsta ljusstyrkan medan webbservern
    hamras. Ingen brownout, och effekten under taket."""
    if not plug.measures:
        pytest.skip(f"pluggen ({plug.name}) mäter inte effekt")
    s0 = proto.status()
    proto.cmd("fill ffffff 255")
    watts, stop = [], threading.Event()

    def hammer():
        while not stop.is_set():
            try:
                web.get("/debug", timeout=5)
            except Exception:  # noqa: BLE001
                pass

    t = threading.Thread(target=hammer, daemon=True)
    t.start()
    try:
        end = time.time() + 30
        while time.time() < end:
            w = plug.power_w()
            if w is not None:
                watts.append(w)
            time.sleep(1)
    finally:
        stop.set()
        proto.cmd("pattern off")
    s1 = proto.status()
    note(f"effekt {min(watts):.1f}–{max(watts):.1f} W, medel {sum(watts) / len(watts):.1f} W")
    metric("strom.max_w", max(watts))
    assert s1["boots"] == s0["boots"], f"lampan startade om under full last ({s1['reset']})"
    assert max(watts) <= cfg.grans("effekt_max_w", 20.0)


def test_vilolage_effekt(proto, plug, note, metric):
    """Standbyglöden ska dra lite. Inget krav — siffran hamnar i rapporten."""
    if not plug.measures:
        pytest.skip("pluggen mäter inte effekt")
    proto.cmd("mode standby")
    time.sleep(3)
    w = [x for x in (plug.power_w() for _ in range(5) if not time.sleep(1)) if x]
    if w:
        metric("strom.vila_w", sum(w) / len(w))
    note(f"standby: {sum(w) / max(1, len(w)):.2f} W")


@pytest.mark.slow
def test_svacka_under_uppstarten(proto, plug, cfg, note):
    """Ett halvsekundsavbrott medan lampan startar (lysdioderna tänds, WiFi
    sänder): nätdelen sjunker då djupare än annars. Med brownoutgränsen på
    kärnans nivå 0 slutade flashen fungera före brownoutvakten, och lampan
    hängde tills en vakthund startade om den. Sedan v1.9.1-rc4 höjer setup()
    gränsen, och en task_wdt (lampan hängde i vår kod) underkänner testet.

    wdt noteras men underkänner inte: det är bootloaderns vakthund. Kommer
    strömmen tillbaka för tidigt efter avbrottet får ESP32:an ingen ren
    återställning på EN, och den hänger innan setup() hunnit höja gränsen.
    Det kräver hårdvara (en spänningsvakt på EN); vakthunden räddar lampan
    efter ~10 s med inställningarna orörda."""
    reasons: dict[str, int] = {}
    for _ in range(8):
        power_cycle(proto, plug, 2)
        time.sleep(random.uniform(0.5, 1.5))
        plug.cycle(0.5)
        s = proto.wait_alive(60)
        reasons[s["reset"]] = reasons.get(s["reset"], 0) + 1
        if s.get("wdtNote"):
            note(f"vakthunden: {s['wdtNote']}")
        proto.wait_online(cfg.grans("uppkoppling_max_s", 60))
    note(f"omstartsorsaker efter svackan: {reasons}, brownoutgräns nivå {s.get('bod', '?')}")
    if reasons.get("wdt"):
        note(f"{reasons['wdt']} av 8 hängde i uppstarten före setup() (bootloaderns "
             "vakthund) — hårdvara, se docstringen")
    assert set(reasons) <= {"poweron", "brownout", "wdt"}, f"lampan hängde i koden: {reasons}"
