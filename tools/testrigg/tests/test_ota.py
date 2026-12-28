"""Uppdateringar med riktiga, CI-signerade releaser från en server på datorn.

    uv run pytest -m ota --kandidat v1.9.0-rc6

Kandidaten är releasen som ska ut i flottan (en rc-tagg). Den äldsta versionen
i flottan står i rigg.toml (ota.gammal, 1.8.0).

Lampan installerar bara nyare versioner, och versionen är signerad
(manifest_sig). Testerna delar sig därför efter vad lampan kör:

- Kandidaten: nedgraderingar och förfalskade manifest ska vägras.
- Något äldre än kandidaten (gammal eller ett lokalt bygge, flashat över
  USB): trasiga nedladdningar ska vägras utan att kandidaten svartlistas, och
  sedan ska kandidaten installeras — det flottan gör.

Lampan hämtar från datorn, så macOS brandvägg måste släppa in anslutningar
till Python på ota.port. Inget av det här rör lampans riktiga
uppdateringskälla längre än testet pågår: den återställs efteråt.
"""

import shutil
import time

import pytest

from rigg import halsa, ota

pytestmark = pytest.mark.ota

VALIDATE_S = 3 * 60 + 90            # OTA_VALIDATE_AFTER_MS + marginal
SAME = ("strip", "count", "bright", "lampMode", "leadMin", "idleFx", "idleCycle", "idleSet",
        "idleDwell", "countdown", "goalDelay", "teleBasic", "teleExt", "wifi")


@pytest.fixture(scope="module")
def releases(request, cfg):
    if not shutil.which("gh"):
        pytest.skip("gh saknas — behövs för att hämta releaserna")
    cand = request.config.getoption("--kandidat") or cfg.ota_kandidat or ota.latest_prerelease()
    return {"kandidat": cand, "gammal": cfg.ota_gammal,
            cand: ota.fetch(cand), cfg.ota_gammal: ota.fetch(cfg.ota_gammal)}


@pytest.fixture(scope="module")
def server(cfg):
    s = ota.OtaServer(cfg.ota_port)
    yield s
    s.close()


@pytest.fixture(scope="module")
def pointed(proto, web, server):
    """Lampans uppdateringskälla pekad mot datorn, och tillbaka efteråt."""
    orig = proto.settings()
    web.settings(otasrc=server.manifest_url, otabeta="0")
    yield orig
    try:
        web.settings(otasrc=orig["otaSource"], otabeta="1" if orig["otaBeta"] else "0")
    except Exception:  # noqa: BLE001
        pass


def _install(lamp, web, server, release, version, mode="ok", timeout=300):
    """Serverar release, trycker på "Sök uppdatering nu" och väntar in
    omstarten i den nya versionen."""
    server.serve(release, mode)
    t0 = time.time()
    web.update_now()
    boot = lamp.wait_boot(timeout, since=t0)
    assert boot.version == version.lstrip("v"), f"startade i {boot.version}, väntade {version}"
    return t0


def _needs_older(proto, releases):
    fw = proto.status()["fw"]
    if not ota.older(fw, releases["kandidat"]):
        pytest.skip(f"lampan kör {fw} — flasha {releases['gammal']} eller ett lokalt bygge "
                    f"över USB för att prova installationen av {releases['kandidat']}")
    return fw


def _refused(proto, web, server, release, expect, cfg, note, mode="ok", version=None):
    """Serverar release och väntar in vägran. Lampan ska inte ha laddat ner
    binären och inte ha startat om."""
    s0 = proto.status()
    server.serve(release, mode, version=version)
    m0 = proto.mark()
    t0 = time.time()
    web.update_now()
    m = proto.wait_line(expect, 180, since=m0)
    note(m.group(0))
    time.sleep(15)
    assert not any(p.endswith("firmware.bin") for t, p in server.requests if t >= t0), \
        "lampan hämtade binären fast manifestet skulle ha vägrats"
    assert not proto.boots_since(t0), "lampan startade om"
    s1 = proto.status()
    assert s1["fw"] == s0["fw"]
    assert not halsa.problems(s1, cfg, s0)


def test_kandidaten_kor(proto, releases, note):
    s = proto.status()
    note(f"lampan kör {s['fw']}, kandidaten är {releases['kandidat']}")
    if s["fw"] != releases["kandidat"].lstrip("v"):
        pytest.skip(f"lampan kör {s['fw']}, inte kandidaten {releases['kandidat']}")


def test_vagrar_nedgradering(proto, web, server, pointed, releases, cfg, note):
    """En äldre, äkta signerad release ska vägras. Före manifest_sig tog lampan
    allt som inte var exakt samma version, och den som satt mellan lampan och
    GitHub kunde rulla tillbaka den till en release med kända fel."""
    fw = proto.status()["fw"]
    if not ota.older(releases["gammal"], fw):
        pytest.skip(f"lampan kör {fw}, inte något nyare än {releases['gammal']}")
    # En gammal release utan manifest_sig vägras som osignerad, en nyare som
    # äldre. Båda innan binären hämtas.
    _refused(proto, web, server, releases[releases["gammal"]],
             r"\[ota\] .*(nedgradering vägras|saknar sha256 eller signatur)", cfg, note)


@pytest.mark.parametrize("which,mode,version", [
    ("gammal", "ok", "99.0.0"),          # gammal binär under ett nyare nummer
    ("kandidat", "ok", "99.0.0"),
    ("kandidat", "bad_sha", None),
])
def test_vagrar_forfalskat_manifest(proto, web, server, pointed, releases, which, mode,
                                    version, cfg, note):
    """Versionen, summan och storleken är signerade tillsammans. Ändras något
    av dem ska lampan vägra innan den laddar ner något."""
    _refused(proto, web, server, releases[releases[which]],
             r"\[ota\] .*(Manifestets signatur stämmer inte|saknar sha256 eller signatur)",
             cfg, note, mode=mode, version=version)


@pytest.mark.parametrize("mode,expect", [
    ("bad_bin", r"\[ota\] misslyckades: sha256 stämmer inte"),
    ("bad_sig", r"\[ota\] misslyckades: Signaturen stämmer inte"),
    ("truncate", r"\[ota\] misslyckades: Nedladdningen bröts"),
])
def test_vagrar_trasig_nedladdning(proto, web, server, pointed, releases, mode, expect, cfg,
                                   note):
    """Lampan ska vägra och köra vidare på det den har. Tre sådana fel i rad
    räcker inte för att svartlista kandidaten: dem kan vem som helst på vägen
    ordna. test_gammal_upp_till_kandidat visar att den fortfarande installeras."""
    _needs_older(proto, releases)
    s0 = proto.status()
    server.serve(releases[releases["kandidat"]], mode)
    m0 = proto.mark()
    t0 = time.time()
    web.update_now()
    m = proto.wait_line(expect, 180, since=m0)
    note(m.group(0))
    time.sleep(15)
    assert not proto.boots_since(t0), "lampan startade om efter en trasig release"
    s1 = proto.status()
    assert s1["fw"] == s0["fw"]
    assert not halsa.problems(s1, cfg, s0)


@pytest.mark.slow
def test_gammal_upp_till_kandidat(proto, web, server, pointed, releases, note, metric):
    """Äldre → kandidat över OTA, det flottan gör, och inställningarna ska
    överleva. Nedvägen finns inte längre över OTA, så lampan ska redan köra
    något äldre (flashat över USB)."""
    old = _needs_older(proto, releases)
    cand = releases["kandidat"]
    before = proto.settings()

    m = proto.mark()
    t1 = _install(proto, web, server, releases[cand], cand)
    boot = proto.boots_since(t1)[0]
    ok = proto.wait_line_at(r"\[ota\] kvitterad som frisk", VALIDATE_S, since=m)
    metric("ota.till_omstart_s", boot.t - t1)
    metric("ota.till_kvitterad_s", ok.t - boot.t)
    metric("ota.storlek_kb", (releases[cand] / "firmware.bin").stat().st_size / 1000)
    proto.wait_alive(30)
    proto.enable_test()
    after = proto.settings()
    changed = {k: (before.get(k), after.get(k)) for k in SAME if before.get(k) != after.get(k)}
    note(f"{old} → {cand} på {time.time() - t1:.0f} s")
    assert not changed, f"inställningar som inte överlevde: {changed}"


@pytest.mark.slow
def test_strom_bryts_mitt_i_nedladdningen(proto, web, server, pointed, plug, releases, note):
    """Strömmen går när halva binären är skriven. Lampan ska starta i den
    version den hade, inte i en halv."""
    _needs_older(proto, releases)
    s0 = proto.status()
    server.serve(releases[releases["kandidat"]], "slow")
    server.slow_bps = 30_000
    t0 = time.time()
    web.update_now()
    proto.wait(lambda: server.progress() > 0.4, 240, "att halva binären skickats")
    note(f"bröt vid {server.progress() * 100:.0f} %")
    plug.off()
    time.sleep(3)
    server.stop_serving()                 # inget mer att hämta
    plug.on()
    boot = proto.wait_boot(30, since=t0)
    assert boot.version == s0["fw"], f"startade i {boot.version}, inte {s0['fw']}"
    proto.wait_alive(30)
