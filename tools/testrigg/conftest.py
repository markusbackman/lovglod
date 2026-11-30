"""Fixturer för testriggen. Se docs/TESTA.md.

    uv run pytest -m smoke                 # före varje rc, ~5 min
    uv run pytest -m "not slow"            # allt utom de långa
    uv run pytest --sim -m "smoke or render or stress"   # riggen själv, utan lampa
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rigg import config, halsa, plugg, rapport  # noqa: E402
from rigg.lampa import Lamp, find_port  # noqa: E402
from rigg.webb import Web  # noqa: E402

RIGG = Path(__file__).resolve().parent


def pytest_addoption(parser):
    g = parser.getgroup("testrigg")
    g.addoption("--sim", action="store_true", help="låtsaslampa på en pseudoterminal")
    g.addoption("--port", default=None, help="serieport (annars rigg.toml / auto)")
    g.addoption("--rigg", default=None, help="annan rigg.toml")
    g.addoption("--uppdatera-referens", action="store_true",
                help="skriv om referensbildrutorna i referens/ i stället för att jämföra")
    g.addoption("--kandidat", default=None, help="release att prova i OTA-testerna (tagg)")
    g.addoption("--matcher", default=None, help="kommaseparerade inspelningar (mappnamn)")
    g.addoption("--fart", type=float, default=0.0, help="uppspelningstakt, 0 = så fort det går")
    g.addoption("--cykler", type=int, default=10, help="antal strömavbrott i strömtesterna")
    g.addoption("--jamfor-med", default="version", metavar="KÖRNING",
                help="vad rapporten jämförs med: version (senaste körningen av en annan "
                     "firmware, standard), senaste, en version som 1.9.0-rc4 eller en katalog")


# ── Session ─────────────────────────────────────────────────────────────────
@pytest.fixture(scope="session")
def cfg(request) -> config.Config:
    p = request.config.getoption("--rigg")
    return config.load(Path(p) if p else None)


@pytest.fixture(scope="session")
def out_dir(request) -> Path:
    return request.config._rigg_out


@pytest.fixture(scope="session")
def sim(request):
    if not request.config.getoption("--sim"):
        yield None
        return
    from rigg.sim import SimLamp
    s = SimLamp()
    yield s
    s.close()


@pytest.fixture(scope="session")
def lamp(request, cfg, out_dir, sim) -> Lamp:
    port = sim.port if sim else (request.config.getoption("--port") or find_port(cfg.port))
    lp = Lamp(port, out_dir / "serie.log")
    request.config._rigg_lamp = lp
    time.sleep(0.3)
    ready = None if sim else lp.wait_ready()
    if lp.has_protocol():
        lp.enable_test()
        s = lp.status()
        request.config._rigg_meta.update(fw=s["fw"], port=port)
        st = lp.try_cmd("settings") or {}
        request.config._rigg_meta.update(strip=st.get("strip"), count=st.get("count"))
        request.config._rigg_sampler = Sampler(lp)
    else:
        # Äldre firmware (1.8.0, de släppta rc:erna): versionen ur tangenten i,
        # så att körningen sparas och jämförs under rätt version.
        try:
            info = ready or lp.legacy_info()
            request.config._rigg_meta.update(fw=info["fw"], port=port, protocol=False,
                                             strip=info.get("strip"), count=info.get("count"))
        except Exception:  # noqa: BLE001
            request.config._rigg_meta.update(fw="okand", port=port, protocol=False)
    request.config._rigg_limits = dict(cfg.granser)
    yield lp
    if getattr(request.config, "_rigg_sampler", None):
        request.config._rigg_sampler.stop()
    lp.want_test = False
    for c in ("pattern off", "clock run", "mode off", "hog 0", "test off"):
        lp.try_cmd(c)
    lp.close()


@pytest.fixture(scope="session")
def proto(lamp):
    """Lampan, och testet kräver #-protokollet."""
    if not lamp.has_protocol():
        pytest.skip("firmwaren saknar testriggens #-protokoll (äldre än testrigg-bygget)")
    return lamp


@pytest.fixture(scope="session")
def web(cfg, lamp, sim) -> Web:
    if sim:
        pytest.skip("låtsaslampan har ingen webbserver")
    ip = cfg.ip
    if not ip:
        s = lamp.try_cmd("status")
        ip = s["ip"] if s else lamp.legacy_info()["ip"]
    w = Web(ip)
    if not w.alive():
        pytest.skip(f"lampans webbserver svarar inte på {ip}")
    return w


@pytest.fixture(scope="session")
def plug(request, cfg, sim):
    if sim:
        pytest.skip("låtsaslampan har ingen plugg")
    p = plugg.make(cfg.plugg_typ, cfg.plugg_adress, cfg.plugg_entitet)
    if p is None:
        pytest.skip("ingen plugg i rigg.toml")
    p = plugg.Logged(p, request.config._rigg_events)
    p.on()
    yield p
    p.on()                                  # lämna aldrig lampan strömlös


@pytest.fixture(scope="session")
def camera(cfg, out_dir, sim):
    if sim:
        pytest.skip("låtsaslampan syns inte i någon kamera")
    if not cfg.kamera:
        pytest.skip("ingen kamera i rigg.toml")
    from rigg.kamera import Camera
    cam = Camera(cfg.kamera, cfg.kamera_bredd, cfg.kamera_hojd, cfg.kamera_insvangning, out_dir)
    yield cam
    cam.close()


@pytest.fixture(scope="session")
def mapped_camera(camera, proto):
    """Kameran med en mätyta per diod. Kalibreras en gång per körning."""
    n = proto.frame()["n"]
    camera.calibrate(lambda i: proto.cmd(f"px {i} ffffff 40"), n,
                     lambda: proto.cmd("fill 000000 0"))
    proto.cmd("pattern off")
    return camera


# ── Varje test ──────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def clean_lamp(request, lamp):
    """Samma utgångsläge för varje test, och en vakt efteråt: kraschar lampan
    i ett test som inte bad om det är testet fel, vad det än påstod."""
    t0 = time.time()
    if lamp.has_protocol():
        for c in ("pattern off", "clock run", "mode off", "hog 0"):
            lamp.try_cmd(c)
    request.node._rigg_notes = []
    yield
    # Strömtesterna kan ge en brownoututskrift när strömmen går — det är
    # avbrottet, inte ett fel. De dömer omstarterna själva.
    if any(request.node.get_closest_marker(m) for m in ("expect_crash", "power", "boot")):
        return
    crashes = lamp.crashes_since(t0)
    if crashes:
        pytest.fail("lampan kraschade under testet: " + crashes[0].text, pytrace=False)


@pytest.fixture
def metric(request):
    """metric("uppstart.wifi_ms", 1834) — ett mätvärde till rapporten och
    historiken. Samma namn flera gånger ger flera värden; jämförelsen tar
    medianen. Namnen och deras enheter står i rigg/matvarden.py."""
    store = request.config._rigg_metrics

    def put(name: str, value: float) -> None:
        if value is not None:
            store.setdefault(name, []).append({"v": float(value), "t": time.time(),
                                               "test": request.node.nodeid})
    return put


@pytest.fixture
def note(request):
    """note("text") hamnar under testet i rapporten."""
    return request.node._rigg_notes.append


@pytest.fixture
def shot(request, camera):
    """shot("namn", bild) sparar bilden under testets namn, så att rapporten
    visar den bredvid testet."""
    def save(name: str, img):
        return camera.save(f"{request.node.name}-{name}", img)
    return save


@pytest.fixture
def healthy(proto, cfg):
    """Kontrollera hälsan före och efter: healthy() returnerar problemen.
    Toppvärdena (längsta bildruta, sena bildrutor) nollas först, så att det är
    testets egna som döms."""
    proto.cmd("stats reset")
    before = proto.status()

    def check() -> list[str]:
        return halsa.problems(proto.status(), cfg, before)
    return check


# ── Körningen och rapporten ─────────────────────────────────────────────────
class Sampler:
    """Läser #status varannan sekund under hela körningen — det är kurvorna i
    rapporten. Ett uteblivet svar (omstart, strömavbrott) blir ett hål, inte
    ett fel: testerna dömer, provtagaren bara tittar."""

    def __init__(self, lamp: Lamp, every: float = 2.0) -> None:
        self.lamp, self.every = lamp, every
        self.samples: list[dict] = []
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, name="rigg-prov", daemon=True)
        self._t.start()

    def _run(self) -> None:
        while not self._stop.wait(self.every):
            s = self.lamp.try_cmd("status", timeout=1.5)
            if s:
                self.samples.append(rapport.sample(s))

    def stop(self) -> None:
        self._stop.set()
        self._t.join(timeout=3)


def pytest_configure(config):
    config.addinivalue_line("markers", "expect_crash: testet kraschar lampan med flit")
    config.addinivalue_line("markers", "low_heap: testet tömmer heapen med flit (#hog)")
    out = RIGG / "resultat" / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    config._rigg_out = out
    config._rigg_tests = []
    config._rigg_events = []
    config._rigg_limits = {}
    config._rigg_lamp = None
    config._rigg_sampler = None
    config._rigg_metrics = {}
    config._rigg_meta = {"started": time.strftime("%Y-%m-%d %H:%M:%S"),
                         "args": " ".join(config.invocation_params.args),
                         "markers": config.getoption("-m") or "",
                         "sim": bool(config.getoption("--sim"))}


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    item._rigg_t0 = time.time()
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "teardown" and rep.failed:
        # Krasch-vakten i clean_lamp dömer i teardown. Testet räknas som fallet.
        for t in reversed(item.config._rigg_tests):
            if t["id"] == item.nodeid:
                crash = getattr(rep.longrepr, "reprcrash", None)
                t.update(outcome="failed", t1=time.time(),
                         message=(crash.message if crash else str(rep.longrepr).splitlines()[-1])[:300],
                         longrepr=str(rep.longrepr)[-3000:])
                break
        return
    if rep.when == "call" or (rep.when == "setup" and rep.outcome != "passed"):
        out = item.config._rigg_out
        markers = sorted({m.name for m in item.iter_markers()} - {"parametrize", "usefixtures"})
        msg = ""
        if rep.skipped and isinstance(rep.longrepr, tuple):
            msg = rep.longrepr[2]                     # (fil, rad, skäl)
        elif rep.failed:
            crash = getattr(rep.longrepr, "reprcrash", None)
            msg = crash.message if crash else (str(rep.longrepr).splitlines() or [""])[-1]
        item.config._rigg_tests.append({
            "id": item.nodeid, "name": item.nodeid, "group": rapport.group_of(markers),
            "outcome": rep.outcome, "t0": getattr(item, "_rigg_t0", time.time() - rep.duration),
            "t1": time.time(),
            "notes": list(getattr(item, "_rigg_notes", [])),
            "images": sorted(p.name for p in out.glob(f"{item.name}*.png")),
            "message": str(msg)[:300],
            "longrepr": str(rep.longrepr)[-3000:] if rep.failed else "",
            "expect_restart": bool({"expect_crash", "power", "boot"} & set(markers)),
            "expect_low_heap": "low_heap" in markers,
        })


def pytest_sessionfinish(session, exitstatus):
    cfg = session.config
    lp, sampler = cfg._rigg_lamp, cfg._rigg_sampler
    if sampler:
        sampler.stop()
    meta = dict(cfg._rigg_meta, ended=time.strftime("%Y-%m-%d %H:%M:%S"))
    out, results = cfg._rigg_out, RIGG / "resultat"
    if not cfg._rigg_tests:
        return                                # inget kördes, inget att spara
    # Varje körning sparas under versionen den provade: resultat/<fw>/<tid>/.
    fw = str(meta.get("fw") or "okand").replace("/", "_").replace(" ", "_").strip("()") or "okand"
    target = results / fw / out.name
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        out.rename(target)
        out = cfg._rigg_out = target
    except OSError:
        pass
    p = rapport.write(out, {
        "meta": meta, "limits": cfg._rigg_limits,
        "samples": sampler.samples if sampler else [],
        "events": sorted(rapport.lamp_events(lp) + cfg._rigg_events, key=lambda e: e["t"]),
        "tests": cfg._rigg_tests, "metrics": cfg._rigg_metrics,
    }, results=results, baseline=cfg.getoption("--jamfor-med"))
    sess = json.loads((out / "session.json").read_text())
    s = sess["summary"]
    tr = cfg.pluginmanager.get_plugin("terminalreporter")
    if tr:
        tr.write_line(f"\nRapport: {p}")
        tr.write_line("Omstarter utanför krasch-/strömtester: "
                      f"{s['unexpected_boots']}   lägsta heap: "
                      f"{(s['heap_min'] or 0) / 1000:.0f} kB")
        base = sess.get("baseline")
        if base:
            worse = [r for r in base["rows"] if r["verdict"] == "worse"]
            tr.write_line(f"Mot {base['fw']}: {len(worse)} sämre, "
                          f"{sum(r['verdict'] == 'better' for r in base['rows'])} bättre"
                          + ("" if not worse else " — " + ", ".join(
                              f"{r['label']} {r['old']:.4g} → {r['new']:.4g} {r['unit']}"
                              for r in worse)), red=bool(worse))
            tr.write_line("Hela jämförelsen: uv run python jamfor.py")
    if os.environ.get("RIGG_OPEN") == "1":
        os.system(f"open '{p}'")
