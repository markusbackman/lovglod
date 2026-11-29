#!/usr/bin/env python3
"""Exempelrapport med påhittade men rimliga mätvärden, för att kunna se och
diskutera rapportens form utan en lampa på bänken.

    uv run python exempel.py            # skriver exempel/rapport.html och jamforelse.html

Ingenting här är uppmätt. Körningen är en tänkt "uv run pytest" mot en
rc: två tester faller (en ändrad referensbild och en match med
straffläggning), krasch- och strömtesterna startar om lampan med flit.
"""

from __future__ import annotations

import random
import time
from pathlib import Path

import json

import jamfor
from rigg import matvarden, rapport

random.seed(26)
OUT = Path(__file__).resolve().parent / "exempel"

MODES = ["boot", "portal", "portal_retry", "connecting", "working", "standby", "live", "goal",
         "victory", "updating", "error", "intermission", "overtime", "dance", "walkon_blocks",
         "walkon_line", "countdown"]
CASES = MODES + ["live_lika", "live_leder", "live_under"]
MATCHES = [("2026-09-19-DIF-IFB", 0, 0), ("2026-09-24-OHK-IFB", 4, 3), ("2026-09-26-IFB-FBK", 0, 5),
           ("2026-09-29-IFB-HV71", 4, 2), ("2026-10-01-IFB-VLH", 4, 2), ("2026-10-03-LHC-IFB", 3, 2),
           ("2026-10-08-BIF-IFB", 1, 4), ("2026-10-17-TIK-IFB", 0, 3), ("2026-10-29-LHF-IFB", 0, 4),
           ("2026-10-31-SAIK-IFB", 3, 5), ("2026-11-14-IFB-BIF", 1, 4), ("2026-11-19-VLH-IFB", 1, 3),
           ("2026-11-26-FHC-IFB", 2, 5), ("2026-11-28-HV71-IFB", 1, 3)]


def plan() -> list[dict]:
    """(namn, grupp, sekunder, utfall, anteckningar, effekt) i körordning."""
    P = []

    def t(name, group, secs, outcome="passed", notes=(), fx=None, message="", restart=False,
          low_heap=False):
        P.append(dict(name=name, group=group, secs=secs, outcome=outcome, notes=list(notes),
                      fx=fx or {}, message=message, restart=restart, low_heap=low_heap))

    t("test_smoke.py::test_lampan_svarar", "smoke", 1,
      notes=["firmware 1.9.0-rc6, uppe 412 s, senaste omstart: strömpåslag"])
    t("test_smoke.py::test_halsa_i_vila", "smoke", 1,
      notes=["heap 172 kB (lägst 151 kB), största block 108 kB, stack led 2 912 / loop 9 640 B"])
    t("test_smoke.py::test_alla_lagen_ritar", "smoke", 9, fx={"stack": -180},
      notes=["rendertaskens stack efter alla lägen: 2 732 B kvar"])
    t("test_smoke.py::test_mal_tands_och_tar_slut", "smoke", 8, fx={"goals": 1})
    t("test_smoke.py::test_suck", "smoke", 1, fx={"sighs": 1})
    t("test_smoke.py::test_webben_svarar", "smoke", 1)
    for c in CASES:
        t(f"test_render.py::test_deterministisk[{c}]", "render", 3)
    for c in CASES:
        if c == "dance":
            t(f"test_render.py::test_referens[{c}]", "render", 2, "failed",
              message="dance steg 240: 6 dioder skiljer ([11, 12, 13, 14, 15, 16])",
              notes=["Ändrades segerdansen med flit? Kör med --uppdatera-referens och checka in."])
        else:
            t(f"test_render.py::test_referens[{c}]", "render", 2)
    t("test_render.py::test_takten_haller", "render", 10,
      notes=["119.8 fps, längsta bildruta 3 410 µs, längsta show() 1 180 µs, sena 0"])
    t("test_render.py::test_stromtaket", "render", 1,
      notes=["30 dioder, ljusstyrka 255 → 255 efter strömtaket, ≈ 1 290 mA"])
    t("test_visual.py::test_alla_dioder_syns", "visual", 16,
      notes=["30 av 30 dioder syns; svagaste signal 41× bruset"])
    for col in ("ff0000", "00ff00", "0000ff"):
        t(f"test_visual.py::test_fargordningen[{col}]", "visual", 2)
    t("test_visual.py::test_jamnt_ljus_langs_listen", "visual", 2,
      notes=["början 182, slutet 161, svagaste 149, median 175"])
    for c in [c for c in CASES if c not in ("boot", "error", "portal", "portal_retry", "intermission")]:
        t(f"test_visual.py::test_kameran_ser_det_firmwaren_ritar[{c}]", "visual", 4,
          notes=[f"korrelation firmware–kamera: {random.uniform(.86, .97):.2f}, {random.uniform(.84, .96):.2f}"])
    for m in ("connecting", "live", "dance", "walkon_line"):
        t(f"test_visual.py::test_animationen_ror_sig[{m}]", "visual", 6)
    t("test_visual.py::test_bilden_gar_medan_loopen_star", "visual", 6, notes=["rörelse medan loopen stod: 14.2"])
    t("test_visual.py::test_malet_blixtrar", "visual", 5, fx={"goals": 1},
      notes=["88 kamerabilder, ljusets sving 1.74"])
    t("test_stress.py::test_malregn", "stress", 62, fx={"goals": 49, "frame": 5200, "late": 3})
    t("test_stress.py::test_lagesbyten", "stress", 24, notes=["500 lägesbyten på 23.8 s"], fx={"frame": 4100})
    t("test_stress.py::test_trasiga_kommandon", "stress", 5)
    t("test_stress.py::test_seriell_flod", "stress", 9)
    t("test_stress.py::test_loopen_star_bilden_gar", "stress", 6,
      notes=["597 bildrutor ritade medan loopen stod i 5 s"])
    t("test_stress.py::test_ont_om_minne", "stress", 14, fx={"hog": True}, low_heap=True,
      notes=["höll undan 140 kB, 31 204 B kvar"])
    t("test_stress.py::test_webbflod", "stress", 36, fx={"web": True, "frame": 6300},
      notes=["3 fel av 200 anrop; heap 171 204 → 170 880 B"])
    t("test_stress.py::test_pushflod", "stress", 21, fx={"web": True})
    t("test_faults.py::test_wifi_borta_en_stund", "fault", 44, fx={"wifi": 20},
      notes=["tillbaka efter 31 s, lägen: connecting → working → standby"])
    t("test_faults.py::test_live_strommen_bryts", "fault", 0, "skipped",
      message="ingen live-ström uppe (bara under matchfönstret)")
    t("test_faults.py::test_krasch_panik", "fault", 38, fx={"boot": "panic"}, restart=True,
      notes=["panic: omstart som 'panic' (KRASCH — undantag i koden), onormala 0 → 1"])
    t("test_faults.py::test_krasch_abort", "fault", 37, fx={"boot": "panic"}, restart=True,
      notes=["abort: omstart som 'panic' (KRASCH — undantag i koden), onormala 1 → 2"])
    t("test_faults.py::test_vakthunden_tar_rendertasken", "fault", 44, fx={"boot": "task_wdt", "stall": 5},
      restart=True, notes=["render: omstart som 'task_wdt' (WATCHDOG — task svarade inte), onormala 2 → 3"])
    t("test_faults.py::test_omstarter_behaller_installningarna", "fault", 70, fx={"boots": 5}, restart=True)
    t("test_power.py::test_kallstart", "power", 38, fx={"power": [5]}, restart=True,
      notes=["online 21 s efter att strömmen kom tillbaka"])
    t("test_power.py::test_manga_stromavbrott", "power", 260,
      fx={"power": [0.2, 3, 0.5, 8, 1, 2]}, restart=True,
      notes=["6 avbrott, omstartsorsaker: {'poweron': 5, 'brownout': 1}"])
    t("test_power.py::test_avbrott_mitt_i_sparandet", "power", 150,
      fx={"power": [2, 2, 2, 2, 2, 2]}, restart=True)
    t("test_power.py::test_full_vit_effekt", "power", 34, fx={"web": True, "frame": 3900},
      notes=["effekt 8.9–9.6 W, medel 9.3 W"])
    t("test_power.py::test_vilolage_effekt", "power", 8, notes=["standby: 1.42 W"])
    for name, ours, theirs in MATCHES:
        secs = 55 + 6 * (ours + theirs) + random.randint(0, 15)
        if name == "2026-09-24-OHK-IFB":
            t(f"test_replay.py::test_match[{name}]", "replay", secs, "failed",
              fx={"goals": 5, "sighs": 3},
              message="5 mål tändes, Björklöven gjorde 4",
              notes=["OHK–IFB 3–4: lampan tände 5 mål och 3 suckar, dansade (71 s)",
                     "Avgjordes på straffar — räknar lampan det avgörande straffmålet som ett mål?"])
        else:
            note = f"{name[11:]}: lampan tände {ours} mål och {theirs} suckar" + (", dansade" if ours > theirs else "")
            if name == "2026-09-19-DIF-IFB":
                note += "; slutsignalen saknas i inspelningen — segerdansen döms inte"
            t(f"test_replay.py::test_match[{name}]", "replay", secs, fx={"goals": ours, "sighs": theirs},
              notes=[note])
    t("test_ota.py::test_kandidaten_kor", "ota", 1, notes=["lampan kör 1.9.0-rc6, kandidaten är v1.9.0-rc6"])
    for mode, msg in (("bad_sha", "sha256 stämmer inte — nedladdningen är skadad"),
                      ("bad_sig", "Signaturen stämmer inte — installationen avbruten"),
                      ("truncate", "Nedladdningen bröts efter 655360 av 1310720 byte")):
        t(f"test_ota.py::test_vagrar_trasig_release[{mode}]", "ota", 42 if mode != "truncate" else 31,
          fx={"ota": True}, notes=[f"[ota] misslyckades: {msg}"])
    t("test_ota.py::test_ned_till_gammal_och_upp_igen", "ota", 0, "skipped",
      message="deselected: slow — kör med -m slow före stabil")
    t("test_ota.py::test_strom_bryts_mitt_i_nedladdningen", "ota", 0, "skipped",
      message="deselected: slow — kör med -m slow före stabil")
    return P


def build() -> dict:
    start = time.mktime((2026, 11, 29, 19, 12, 4, 0, 0, -1))
    t = start
    samples, events, tests = [], [], []
    st = dict(heap=172000, block=108000, stackLed=2912, stackLoop=9640, frames=49000, late=0,
              boots=14, up=412.0, mode="standby", rssi=-58)
    heap_floor = 151000
    down_until = 0.0

    def sample(now, extra=None):
        nonlocal heap_floor
        if now < down_until:
            return
        x = extra or {}
        heap = st["heap"] + x.get("dheap", 0) + random.gauss(0, 900)
        block = st["block"] + x.get("dblock", 0) + random.gauss(0, 500)
        heap_floor = min(heap_floor, heap)
        samples.append({
            "t": round(now, 2), "heap": int(heap), "heapMin": int(heap_floor), "heapBlock": int(min(block, heap * 0.66)),
            "stackLed": st["stackLed"], "stackLoop": st["stackLoop"], "frames": int(st["frames"]),
            "late": st["late"], "frameMaxUs": int(x.get("frame", 2100 + random.gauss(0, 120))),
            "showMaxUs": int(x.get("show", 1150 + random.gauss(0, 40))),
            "rssi": None if x.get("nowifi") else int(st["rssi"] + random.gauss(0, 0.7)),
            "mode": x.get("mode", st["mode"]), "wifi": not x.get("nowifi"), "boots": st["boots"],
            "up": int(st["up"] * 1000),
            # Kärna 1 bär rendertasken: mer last när det ritas mycket per bildruta.
            "cpu1": round(min(95, 22 + x.get("frame", 2100) / 8333 * 40 + random.gauss(0, 1.2)), 1),
            "cpu0": round(max(1, (14 if x.get("web") else 5) + random.gauss(0, 1.0)), 1),
            "wifiDisc": st.get("wifiDisc", 0), "nvsWrites": st.get("nvs", 1), "nvsFree": 569,
            "tempC": round(51 + random.gauss(0, 0.4), 1)})

    def run(secs, extra=None, fps=119.8):
        nonlocal t
        end = t + secs
        while t < end:
            dt = min(2.0, end - t)
            t += dt
            if t >= down_until:
                st["frames"] += fps * dt
                st["up"] += dt
            sample(t, extra(t) if callable(extra) else extra)

    def reboot(reason, down=7.0):
        nonlocal down_until, heap_floor
        events.append({"t": t, "kind": "boot", "text": reason})
        down_until = t + down
        st.update(frames=0, up=-down, boots=st["boots"] + 1, stackLed=3100, stackLoop=11800, heap=178000,
                  block=112000)
        heap_floor = 176000

    run(6)
    for p in plan():
        t0 = t
        fx = p["fx"]
        if p["outcome"] == "skipped":
            tests.append(dict(id=p["name"], name=p["name"], group=p["group"], outcome="skipped",
                              t0=t, t1=t + 0.05, notes=p["notes"], images=[], message=p["message"],
                              longrepr="", expect_restart=False, expect_low_heap=False))
            t += 0.05
            continue
        secs = p["secs"]
        if "stack" in fx:
            st["stackLed"] += fx["stack"]
        n_goal, n_sigh = fx.get("goals", 0), fx.get("sighs", 0)
        for i in range(n_goal):
            events.append({"t": t0 + secs * (i + 1) / (n_goal + 1), "kind": "goal", "text": f"vikt {random.randint(40, 255)}"})
        for i in range(n_sigh):
            events.append({"t": t0 + secs * (i + 0.6) / (n_sigh + 0.6), "kind": "sigh", "text": ""})
        if fx.get("hog"):
            run(2)
            run(secs - 4, {"dheap": -140000, "dblock": -84000})
            run(2)
            st["stackLoop"] = min(st["stackLoop"], 8350)
        elif fx.get("web"):
            run(secs, lambda now: {"dheap": -random.uniform(14000, 30000), "dblock": -random.uniform(8000, 22000),
                                   "frame": fx.get("frame", 2400) * random.uniform(.6, 1)})
            st["stackLoop"] = min(st["stackLoop"], 8920)
        elif fx.get("wifi"):
            st["wifiDisc"] = st.get("wifiDisc", 0) + 1
            run(3)
            events.append({"t": t, "kind": "wifi_drop", "text": f"{fx['wifi']} s"})
            run(fx["wifi"] + 8, {"nowifi": True, "mode": "connecting", "dheap": 9000})
            run(secs - fx["wifi"] - 11)
        elif "boot" in fx:
            run(4)
            if fx.get("stall"):
                run(fx["stall"], fps=0)
            events.append({"t": t, "kind": "crash", "text": {"panic": "Guru Meditation Error: LoadStoreError",
                                                              "task_wdt": "Task watchdog got triggered"}[fx["boot"]]})
            reboot(fx["boot"])
            run(secs - 4 - fx.get("stall", 0))
        elif "boots" in fx:
            for _ in range(fx["boots"]):
                run(4)
                reboot("sw", 6)
                run(secs / fx["boots"] - 4)
        elif "power" in fx:
            per = secs / len(fx["power"])
            for off in fx["power"]:
                run(3)
                events.append({"t": t, "kind": "power_off", "text": f"{off} s"})
                t += off
                events.append({"t": t, "kind": "power_on", "text": ""})
                reboot("brownout" if off < 0.3 else "poweron", 6)
                run(max(8, per - 3 - off))
        elif "ota" in fx:
            run(secs, lambda now: {"dheap": -46000 if now - t0 > 8 else -random.uniform(0, 3000),
                                   "dblock": -38000 if now - t0 > 8 else 0, "frame": 3400 if now - t0 > 8 else 2100})
            st["stackLoop"] = min(st["stackLoop"], 7180)
        elif p["group"] == "replay":
            run(secs, lambda now: {"mode": "live", "dheap": -random.uniform(2000, 7000),
                                   "frame": 2600 + random.gauss(0, 200)})
        elif fx.get("goals"):
            run(secs, lambda now: {"mode": "goal", "frame": fx.get("frame", 3300) * random.uniform(.7, 1),
                                   "show": 1320 + random.gauss(0, 60)})
            st["late"] += fx.get("late", 0)
        else:
            run(secs, {"frame": fx["frame"]} if "frame" in fx else None)
        # Heapen kryper ner ett par hundra byte per timme mellan omstarterna.
        st["heap"] -= 0.06 * secs
        images = []
        tests.append(dict(id=p["name"], name=p["name"], group=p["group"], outcome=p["outcome"],
                          t0=t0, t1=t, notes=p["notes"], images=images, message=p["message"],
                          longrepr=(f"AssertionError: {p['message']}" if p["outcome"] == "failed" else ""),
                          expect_restart=p["restart"], expect_low_heap=p["low_heap"]))
        run(1)
    events.sort(key=lambda e: e["t"])
    return {
        "meta": {"fw": "1.9.0-rc6", "strip": "WS2812B", "count": 30, "port": "/dev/cu.usbserial-0001",
                 "started": time.strftime("%Y-%m-%d %H:%M", time.localtime(start)),
                 "ended": time.strftime("%Y-%m-%d %H:%M", time.localtime(t)),
                 "args": "uv run pytest --cykler 6  (EXEMPEL — påhittade värden)", "markers": ""},
        "limits": {"heap_min_byte": 40000, "heap_block_min_byte": 20000, "stack_led_min_byte": 1024,
                   "stack_loop_min_byte": 2048, "bildruta_max_us": 8000, "show_max_us": 6000,
                   "sena_bildrutor_andel": 0.01},
        "samples": samples, "events": events, "tests": tests,
    }


# Det testerna själva mäter (uppstart, ström, webb, OTA). Fem omstarter ger fem värden.
MEASURED = {
    "uppstart.leds_ms": (410, 15), "uppstart.wifi_ms": (2850, 250), "uppstart.online_ms": (4300, 260),
    "uppstart.tid_ms": (4750, 300), "uppstart.schema_ms": (6900, 400), "uppstart.ota_s": (61.2, .4),
    "uppstart.flotta_s": (301.8, .5), "logg.wifi_ms": (2600, 240), "logg.schema_ms": (6650, 400),
    "strom.till_banner_ms": (385, 20), "strom.till_online_s": (7.4, .4), "strom.till_webb_s": (4.9, .3),
    "strom.vila_w": (0.92, .02), "strom.max_w": (14.8, .3), "minne.efter_start_kb": (171.5, 1),
    "nat.webb_ms": (86, 12), "nat.webb_debug_ms": (142, 15), "nat.wifi_tillbaka_s": (6.1, .8),
    "flotta.skicka_ms": (1180, 90), "ota.till_omstart_s": (48, 3), "ota.till_kvitterad_s": (63, 1),
    "ota.storlek_kb": (1224.4, 0), "mal.latens_ms": (118, 22), "mal.latens_max_ms": (171, 0),
    "render.ljus_ms": (96, 12),
}

# Historien bakåt: (version, dagar sedan, vad som skilde sig från den här körningen).
# Berättelsen: rc3 snabbade upp WiFi-anslutningen, rc6 (den här) tappade ~6 kB
# heap och blev en dryg sekund långsammare till schemat.
HISTORY = [
    ("1.8.0", 61, {"uppstart.*": None, "nat.hamtning*": None, "flotta.*": None, "minne.efter_start_kb": None,
                   "logg.wifi_ms": 1.35, "logg.schema_ms": 1.05, "minne.heap_vila_kb": 1.06,
                   "minne.heap_min_kb": 1.08, "render.fps_median": 0.99, "ota.storlek_kb": 0.93}),
    ("1.8.1-rc1", 44, {"uppstart.*": None, "nat.hamtning*": None, "flotta.*": None, "minne.efter_start_kb": None,
                       "logg.wifi_ms": 1.33, "logg.schema_ms": 1.04, "minne.heap_vila_kb": 1.055,
                       "ota.storlek_kb": 0.94}),
    ("1.9.0-rc1", 30, {"uppstart.wifi_ms": 1.32, "logg.wifi_ms": 1.31, "uppstart.schema_ms": 0.86,
                       "logg.schema_ms": 0.87, "minne.heap_vila_kb": 1.04, "ota.storlek_kb": 0.97}),
    ("1.9.0-rc2", 22, {"uppstart.wifi_ms": 1.30, "logg.wifi_ms": 1.29, "uppstart.schema_ms": 0.85,
                       "logg.schema_ms": 0.85, "minne.heap_vila_kb": 1.038, "ota.storlek_kb": 0.98}),
    ("1.9.0-rc3", 14, {"uppstart.wifi_ms": 1.02, "logg.wifi_ms": 1.01, "uppstart.schema_ms": 0.83,
                       "logg.schema_ms": 0.83, "minne.heap_vila_kb": 1.037, "ota.storlek_kb": 0.99}),
    ("1.9.0-rc4", 8, {"uppstart.schema_ms": 0.82, "logg.schema_ms": 0.82, "minne.heap_vila_kb": 1.036,
                      "minne.efter_start_kb": 1.035, "ota.storlek_kb": 0.995}),
    ("1.9.0-rc5", 3, {"uppstart.schema_ms": 0.81, "logg.schema_ms": 0.81, "strom.till_online_s": 0.84,
                      "minne.heap_vila_kb": 1.037, "minne.efter_start_kb": 1.036, "nat.webb_ms": 0.8,
                      "ota.storlek_kb": 0.998, "stabil.underkanda": 0}),
]


def fake_history(cur: dict[str, float], start: float) -> list[dict]:
    out = []
    for fw, days, diff in HISTORY:
        m = {}
        for k, v in cur.items():
            rule = next((r for pat, r in diff.items() if pat == k or
                         (pat.endswith("*") and k.startswith(pat[:-1]))), 1.0)
            if rule is None:
                continue
            noise = 1 + random.gauss(0, 0.004) if matvarden.defn(k).better and v and k != "ota.storlek_kb" else 1
            m[k] = v * rule * noise if k not in ("stabil.underkanda",) else rule if diff.get(k) is not None else v
        for k in ("stabil.ovantade_omstarter", "stabil.krascher", "stabil.show_timeouts",
                  "stabil.underkanda", "nat.http_fel", "nat.sse_ater", "flotta.fel"):
            if k in m:
                m[k] = 0
        t = start - days * 86400
        out.append({"dir": f"resultat/{fw}/exempel", "fw": fw, "sim": False, "markers": "",
                    "started": time.strftime("%Y-%m-%d %H:%M", time.localtime(t)),
                    "ended": time.strftime("%Y-%m-%d %H:%M", time.localtime(t + 3000)),
                    "verdict": "godkand", "count": {"passed": 120, "failed": 0, "skipped": 7},
                    "metrics": m})
    return out


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    s = build()
    start = s["samples"][0]["t"]
    s["metrics"] = {k: [{"v": max(0, random.gauss(mu, sd))} for _ in range(5)] for k, (mu, sd) in MEASURED.items()}
    cur = matvarden.medians(matvarden.merge(s["metrics"], matvarden.derive(s, rapport.summary(s))))
    (OUT / "historik.jsonl").write_text("".join(json.dumps(h, ensure_ascii=False) + "\n"
                                                for h in fake_history(cur, start)))
    p = rapport.write(OUT, s, results=OUT)
    print(f"{len(s['samples'])} mätningar, {len(s['tests'])} tester, {len(s['events'])} händelser → {p}")
    import sys
    sys.argv = ["jamfor.py", "--resultat", str(OUT)]
    jamfor.main()
