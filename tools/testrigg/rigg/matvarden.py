"""Mätvärdena: vad varje körning mäter, var de sparas och hur två körningar
jämförs.

Ett mätvärde är ett namn och ett eller flera värden under körningen
(uppstarten mäts t.ex. en gång per omstart). Jämförelsen tar medianen.
Testerna lägger till med fixturen metric("uppstart.wifi_ms", 1834); resten
räknas här ur kurvorna och händelserna när körningen är klar (derive()).

Varje värde har en riktning (lägre eller högre är bättre, eller ingen — som
WiFi-signalen, som beror på rummet och inte på firmwaren) och en tolerans:
hur mycket det får röra sig mellan två körningar innan det räknas som en
försämring. Toleransen är det största av ett absolut golv och en andel, så
att små tal inte larmar för brus.

Historiken är resultat/historik.jsonl, en rad per körning med medianerna.
Den skrivs av rapport.write() och läses av jamfor.py.
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass
from pathlib import Path

LOWER, HIGHER, NONE = "lower", "higher", None


@dataclass(frozen=True)
class Def:
    label: str
    unit: str
    better: str | None
    tol_abs: float
    tol_rel: float = 0.10
    group: str = "Övrigt"
    help: str = ""


G_BOOT, G_POWER, G_MEM, G_RENDER, G_GOAL, G_NET, G_FLEET, G_OTA, G_STAB, G_HW = (
    "Uppstart", "Ström", "Minne", "Rendering", "Mål", "Nät", "Flottan", "Uppdatering",
    "Stabilitet", "Hårdvara")

# Ordningen här är ordningen i rapporten och i jämförelsen.
DEFS: dict[str, Def] = {
    # Uppstarten, i ms sedan omstarten (lampans egen klocka, #marks).
    "uppstart.leds_ms":      Def("Första ljuset", "ms", LOWER, 100, group=G_BOOT,
                                 help="setup() har tänt listen"),
    "uppstart.wifi_ms":      Def("WiFi anslutet", "ms", LOWER, 500, 0.20, G_BOOT),
    "uppstart.online_ms":    Def("Ute ur uppstarten", "ms", LOWER, 500, 0.20, G_BOOT,
                                 "nätkoll, mDNS och webbserver klara — standby"),
    "uppstart.tid_ms":       Def("Klockan synkad", "ms", LOWER, 1000, 0.25, G_BOOT),
    "uppstart.schema_ms":    Def("Schemat hämtat", "ms", LOWER, 800, 0.15, G_BOOT,
                                 "första hämtningen från SHL klar — lampan vet nästa match"),
    "uppstart.ota_s":        Def("Första OTA-kollen", "s", LOWER, 10, group=G_BOOT),
    "uppstart.flotta_s":     Def("Första rapporten till flottan", "s", LOWER, 15, group=G_BOOT,
                                 help="telemetrin nådde Workern; TELEMETRY_FIRST_MS styr det mesta"),
    # Samma sak sett från loggen. Fungerar på alla versioner, även 1.8.0,
    # så det är de här som jämför bakåt.
    "logg.wifi_ms":          Def("Logg: start → WiFi", "ms", LOWER, 500, 0.20, G_BOOT,
                                 "från bannern till [wifi] ansluten"),
    "logg.schema_ms":        Def("Logg: start → nästa match", "ms", LOWER, 800, 0.15, G_BOOT,
                                 "från bannern till [shl] nästa"),
    # Från strömpåslaget (smarta pluggen), mätt av datorn.
    "strom.till_banner_ms":  Def("Ström på → första loggraden", "ms", LOWER, 300, 0.20, G_POWER),
    "strom.till_online_s":   Def("Ström på → online", "s", LOWER, 0.8, 0.15, G_POWER),
    "strom.till_webb_s":     Def("Ström på → webben svarar", "s", LOWER, 2, 0.20, G_POWER),
    "strom.vila_w":          Def("Effekt i standby", "W", LOWER, 0.15, 0.10, G_POWER),
    "strom.max_w":           Def("Effekt full vit", "W", NONE, 0.5, 0.10, G_POWER,
                                 "beror på strömtaket, inte på koden"),
    # Minnet.
    "minne.heap_vila_kb":    Def("Ledig heap i vila", "kB", HIGHER, 2, 0.015, G_MEM,
                                 "median under körningen, utom tester som tömmer heapen med flit"),
    "minne.heap_min_kb":     Def("Lägsta lediga heap", "kB", HIGHER, 3, 0.03, G_MEM),
    "minne.block_min_kb":    Def("Minsta största block", "kB", HIGHER, 4, 0.05, G_MEM),
    "minne.efter_start_kb":  Def("Ledig heap efter uppstart", "kB", HIGHER, 2, 0.015, G_MEM),
    "minne.fragmentering":   Def("Fragmentering", "%", LOWER, 5, 0, G_MEM,
                                 "1 − största block / ledig heap, median"),
    "minne.stack_led_b":     Def("Stack kvar, rendertask", "B", HIGHER, 128, 0.10, G_MEM),
    "minne.stack_loop_b":    Def("Stack kvar, loop", "B", HIGHER, 256, 0.10, G_MEM),
    "minne.nvs_ledigt":      Def("Lediga NVS-poster", "st", HIGHER, 10, 0.05, G_MEM,
                                 "inställningarnas utrymme i flashen; tar det slut går inget att spara"),
    "minne.nvs_per_h":       Def("NVS-skrivningar per timme", "st/h", LOWER, 2, 0.25, G_MEM,
                                 "i vanlig drift; varje skrivning nöter flashen"),
    # Renderingen.
    "render.fps_median":     Def("Bildtakt, median", "fps", HIGHER, 1, 0.01, G_RENDER),
    "render.fps_p1":         Def("Bildtakt, sämsta procenten", "fps", HIGHER, 3, 0.03, G_RENDER),
    "render.sena_andel":     Def("Sena bildrutor", "%", LOWER, 0.1, 0.25, G_RENDER),
    "render.bildruta_p99_us": Def("Längsta bildruta, p99", "µs", LOWER, 300, 0.15, G_RENDER),
    "render.show_p99_us":    Def("Längsta show(), p99", "µs", LOWER, 200, 0.15, G_RENDER),
    "render.cpu1":           Def("CPU-last, kärna 1", "%", LOWER, 3, 0.10, G_RENDER,
                                 "loop() och rendertasken, median"),
    "render.cpu1_p95":       Def("CPU-last, kärna 1, p95", "%", LOWER, 4, 0.10, G_RENDER),
    "render.ljus_ms":        Def("Kommando → kameran ser ljuset", "ms", LOWER, 40, 0.25, G_RENDER,
                                 "hela kedjan, kamerans egen fördröjning inräknad"),
    # Målet: från att ställningen kommer in till att lampan tänder.
    "mal.latens_ms":         Def("Ställning in → mål tänt", "ms", LOWER, 50, 0.25, G_GOAL,
                                 "/push med målet till #evt goal, median; tv-fördröjningen borträknad"),
    "mal.latens_max_ms":     Def("Ställning in → mål tänt, längsta", "ms", LOWER, 150, 0.30, G_GOAL),
    # Nätet.
    "nat.hamtning_ms":       Def("Schemahämtning, median", "ms", LOWER, 300, 0.25, G_NET),
    "nat.hamtning_max_ms":   Def("Schemahämtning, längsta", "ms", LOWER, 1000, 0.30, G_NET),
    "nat.http_fel":          Def("Misslyckade SHL-anrop", "st", LOWER, 0, 0, G_NET),
    "nat.sse_ater":          Def("SSE-återanslutningar", "st", LOWER, 1, 0, G_NET),
    "nat.webb_ms":           Def("Webbsidan svarar", "ms", LOWER, 100, 0.25, G_NET, "GET /"),
    "nat.webb_debug_ms":     Def("/debug svarar", "ms", LOWER, 150, 0.25, G_NET),
    "nat.wifi_tillbaka_s":   Def("Tillbaka efter WiFi-avbrott", "s", LOWER, 3, 0.20, G_NET,
                                 "från att routern kommer tillbaka till online"),
    "nat.cpu0":              Def("CPU-last, kärna 0", "%", LOWER, 3, 0.15, G_NET,
                                 "WiFi, lwIP och systemets tasks, median"),
    "nat.wifi_tapp":         Def("WiFi-avbrott", "st", LOWER, 0, 0, G_NET,
                                 "utanför felinjektionen; orsakskoderna står i rådatan"),
    "nat.rssi_dbm":          Def("WiFi-signal, median", "dBm", NONE, 5, 0, G_NET,
                                 "beror på rummet, inte på koden"),
    # Flottan.
    "flotta.skicka_ms":      Def("Rapport till flottan tar", "ms", LOWER, 500, 0.30, G_FLEET),
    "flotta.fel":            Def("Misslyckade rapporter", "st", LOWER, 0, 0, G_FLEET),
    # Uppdateringen.
    "ota.till_omstart_s":    Def("OTA: knapp → omstart", "s", LOWER, 10, 0.20, G_OTA,
                                 "kontroll, nedladdning, verifiering och skrivning"),
    "ota.till_kvitterad_s":  Def("OTA: omstart → kvitterad frisk", "s", LOWER, 10, 0.10, G_OTA),
    "ota.storlek_kb":        Def("Firmwarens storlek", "kB", LOWER, 8, 0.02, G_OTA),
    # Stabiliteten.
    "stabil.ovantade_omstarter": Def("Oväntade omstarter", "st", LOWER, 0, 0, G_STAB),
    "stabil.krascher":       Def("Kraschutskrifter utanför krasch-tester", "st", LOWER, 0, 0, G_STAB),
    "stabil.show_timeouts":  Def("show() som hängde", "st", LOWER, 0, 0, G_STAB),
    "stabil.underkanda":     Def("Underkända tester", "st", LOWER, 0, 0, G_STAB),
    # Hårdvaran — inget firmwaren styr, men bra att se om något ändras.
    "hw.temp_c":             Def("Chipets temperatur", "°C", NONE, 5, 0, G_HW,
                                 "ESP32:ans inbyggda givare, grov"),
}


def defn(name: str) -> Def:
    return DEFS.get(name) or Def(name, "", NONE, 0, 0.10, "Övrigt")


def median(vals: list[float]) -> float | None:
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else None


def _pct(vals: list[float], p: float) -> float | None:
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None
    return vals[min(len(vals) - 1, int(len(vals) * p))]


def derive(session: dict, summary: dict) -> dict[str, list[dict]]:
    """Mätvärdena som går att räkna ur kurvorna och händelserna."""
    tests, ev = session["tests"], session["events"]
    deliberate = [t for t in tests if t.get("expect_low_heap") or t.get("expect_restart")]
    # Tester som stör nätet eller flashen med flit: WiFi-avbrott, ström, OTA.
    rough = [t for t in tests if t.get("expect_restart") or t.get("group") in ("fault", "power",
                                                                              "boot", "ota")]

    def calm(x):          # ett prov utanför tester som stör minnet eller startar om
        return not any(t["t0"] <= x["t"] <= t["t1"] + 2 for t in deliberate)
    samples = [x for x in session["samples"] if calm(x)]
    out: dict[str, list[dict]] = {}

    def put(name, v):
        if v is not None:
            out[name] = [{"v": v}]

    idle = [x for x in samples if x.get("mode") == "standby"] or samples
    put("minne.heap_vila_kb", median([x["heap"] / 1000 for x in idle if x.get("heap")]))
    if summary.get("heap_min") is not None:
        put("minne.heap_min_kb", summary["heap_min"] / 1000)
    if summary.get("block_min") is not None:
        put("minne.block_min_kb", summary["block_min"] / 1000)
    put("minne.fragmentering", median([100 * (1 - x["heapBlock"] / x["heap"]) for x in samples
                                       if x.get("heap") and x.get("heapBlock")]))
    put("minne.stack_led_b", summary.get("stack_led_min"))
    put("minne.stack_loop_b", summary.get("stack_loop_min"))
    put("render.fps_median", summary.get("fps_median"))
    put("render.fps_p1", summary.get("fps_p1"))
    if summary.get("late_share") is not None:
        put("render.sena_andel", 100 * summary["late_share"])
    put("render.bildruta_p99_us", _pct([x.get("frameMaxUs") for x in samples], 0.99))
    put("render.show_p99_us", _pct([x.get("showMaxUs") for x in samples], 0.99))
    put("nat.rssi_dbm", median([x.get("rssi") for x in samples if x.get("wifi")]))
    put("hw.temp_c", median([x.get("tempC") for x in samples]))
    put("render.cpu1", median([x.get("cpu1") for x in samples]))
    put("render.cpu1_p95", _pct([x.get("cpu1") for x in samples], 0.95))
    put("nat.cpu0", median([x.get("cpu0") for x in samples]))
    free = [x.get("nvsFree") for x in session["samples"] if x.get("nvsFree") is not None]
    if free:
        put("minne.nvs_ledigt", min(free))
    fetch = [x.get("fetchMs") for x in session["samples"] if x.get("fetchMs")]
    if fetch:
        # Samma hämtning syns i många prov i rad; ta varje ny bara en gång.
        uniq = [b.get("fetchMs") for a, b in zip(session["samples"], session["samples"][1:])
                if b.get("fetches") and b.get("fetches") != a.get("fetches")]
        put("nat.hamtning_ms", median(uniq or fetch))
        put("nat.hamtning_max_ms", max(x.get("fetchMaxMs") or 0 for x in session["samples"]))

    # Räknare: ökningen under körningen, inom samma uppstart.
    def growth(key):
        s, total = session["samples"], 0
        for a, b in zip(s, s[1:]):
            if a.get(key) is not None and b.get(key) is not None and b.get("boots") == a.get("boots"):
                total += max(0, b[key] - a[key])
        return total if any(x.get(key) is not None for x in s) else None
    def growth_calm(key):
        s, total, secs = session["samples"], 0, 0.0
        for a, b in zip(s, s[1:]):
            if (a.get(key) is None or b.get(key) is None or b.get("boots") != a.get("boots")
                    or any(t["t0"] - 2 <= b["t"] and a["t"] <= t["t1"] + 10 for t in rough)):
                continue
            total += max(0, b[key] - a[key])
            secs += b["t"] - a["t"]
        return (total, secs) if secs else (None, 0)
    put("nat.wifi_tapp", growth_calm("wifiDisc")[0])
    n, secs = growth_calm("nvsWrites")
    if n is not None and secs >= 600:            # under tio minuter säger timtakten inget
        put("minne.nvs_per_h", n / secs * 3600)
    put("nat.http_fel", growth("httpErrors"))
    put("nat.sse_ater", growth("sseReconnects"))
    put("flotta.fel", growth("teleFail"))
    put("stabil.show_timeouts", growth("showTimeouts"))

    put("stabil.ovantade_omstarter", summary.get("unexpected_boots"))
    expected = [t for t in tests if t.get("expect_restart")]
    put("stabil.krascher", sum(1 for e in ev if e["kind"] == "crash"
                                and not any(t["t0"] <= e["t"] <= t["t1"] + 5 for t in expected)))
    put("stabil.underkanda", summary["count"]["failed"])
    return out


def merge(measured: dict[str, list[dict]], derived: dict[str, list[dict]]) -> dict[str, list[dict]]:
    out = {k: list(v) for k, v in derived.items()}
    for k, v in measured.items():
        out[k] = list(v)                  # det testerna mätte går före det räknade
    return out


def medians(metrics: dict[str, list[dict]]) -> dict[str, float]:
    return {k: median([x["v"] for x in v]) for k, v in metrics.items()
            if median([x["v"] for x in v]) is not None}


def ordered(names) -> list[str]:
    known = [k for k in DEFS if k in names]
    return known + sorted(k for k in names if k not in DEFS)


# ── Jämförelsen ─────────────────────────────────────────────────────────────
def compare(new: dict[str, float], old: dict[str, float]) -> list[dict]:
    """En rad per mätvärde som finns i någon av körningarna. verdict är
    worse, better, same, new, gone eller info (ingen riktning)."""
    rows = []
    for k in ordered(set(new) | set(old)):
        d = defn(k)
        a, b = old.get(k), new.get(k)
        row = {"name": k, "label": d.label, "unit": d.unit, "group": d.group, "help": d.help,
               "old": a, "new": b, "better": d.better, "delta": None, "rel": None}
        if a is None:
            row["verdict"] = "new"
        elif b is None:
            row["verdict"] = "gone"
        else:
            row["delta"] = b - a
            row["rel"] = (b - a) / abs(a) if a else None
            tol = max(d.tol_abs, d.tol_rel * abs(a))
            if d.better is None:
                row["verdict"] = "info"
            elif abs(b - a) <= tol:
                row["verdict"] = "same"
            elif (b < a) == (d.better == LOWER):
                row["verdict"] = "better"
            else:
                row["verdict"] = "worse"
        rows.append(row)
    return rows


# ── Historiken ──────────────────────────────────────────────────────────────
def history_path(results: Path, sim: bool = False) -> Path:
    """historik.jsonl är incheckad: den är versionernas minne. Körningarna mot
    låtsaslampan går till historik-sim.jsonl, som inte checkas in."""
    return results / ("historik-sim.jsonl" if sim else "historik.jsonl")


def append_history(results: Path, entry: dict) -> None:
    with open(history_path(results, entry.get("sim", False)), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def load_history(results: Path) -> list[dict]:
    lines = []
    for p in (history_path(results), history_path(results, True)):
        if p.exists():
            lines += p.read_text(encoding="utf-8").splitlines()
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return sorted(out, key=lambda e: e["started"])


def baseline_for(history: list[dict], run: dict, mode: str = "version") -> dict | None:
    """Körningen att jämföra med. version: senaste körningen med en annan
    firmware. senaste: körningen närmast före, vilken som helst. Annars en
    version ("1.9.0-rc4") eller en katalog."""
    earlier = [h for h in history if h["started"] < run["started"] and h.get("sim") == run.get("sim")
               and h["dir"] != run["dir"]]
    # Samma sorts körning i första hand (samma -m, eller soak mot soak): heapen i
    # vila efter 72 h är inte jämförbar med den under en stresskörning.
    alike = [h for h in earlier if h.get("markers", "") == run.get("markers", "")]
    earlier = alike or earlier
    if mode == "version":
        cands = [h for h in earlier if h["fw"] != run["fw"]]
    elif mode == "senaste":
        cands = earlier
    else:
        want = mode.lstrip("v")
        cands = [h for h in history if h["dir"] != run["dir"]
                 and (h["fw"] == want or h["dir"].endswith(mode))]
    return cands[-1] if cands else None
