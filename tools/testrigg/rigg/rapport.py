"""Testriggens rapport — samma format för varje körning.

Indata är en session (se SESSION nedan). Den skrivs som session.json bredvid
rapport.html, så att två körningar kan jämföras eller ritas om senare. HTML-
filen är fristående: data, stil och ritkod i en fil, inga beroenden, och
den fungerar utan nät.

    SESSION = {
      "meta":    {"fw", "started", "ended", "port", "strip", "count", "args", "markers"},
      "limits":  {"heap_min_byte": 40000, ...}           # gränserna ur rigg.toml
      "samples": [{"t", "heap", "heapMin", "heapBlock", "stackLed", "stackLoop",
                   "frames", "late", "frameMaxUs", "showMaxUs", "rssi", "mode",
                   "wifi", "boots", "up"}]               # #status, varannan sekund
      "events":  [{"t", "kind", "text"}]                 # boot, crash, goal, sigh, mode,
                                                         # power_off, power_on, wifi_drop, note
      "tests":   [{"id", "name", "group", "outcome", "t0", "t1", "notes",
                   "images", "message", "longrepr", "expect_restart",
                   "expect_low_heap"}]
    }

Tiderna är epoch-sekunder. Sammanfattningen (summary()) räknas här och
inte i webbläsaren, så att terminalen och rapporten säger samma sak.
"""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

from . import matvarden

# Gruppernas ordning och namn i rapporten, efter pytest-markören.
GROUPS = [("smoke", "Röktest"), ("boot", "Uppstart"), ("render", "Bildrutor"), ("visual", "Kameran"),
          ("stress", "Stress"), ("fault", "Fel"), ("power", "Ström"),
          ("replay", "Matcher"), ("ota", "Uppdateringar"), ("soak", "Långkörning")]


def group_of(markers: list[str]) -> str:
    for key, _ in GROUPS:
        if key in markers:
            return key
    return "ovrigt"


SAMPLE_KEYS = ("heap", "heapMin", "heapBlock", "stackLed", "stackLoop", "frames", "late",
               "frameMaxUs", "showMaxUs", "showTimeouts", "rssi", "mode", "wifi", "boots", "up",
               "sseReconnects", "httpErrors", "fetches", "fetchMs", "fetchMaxMs",
               "teleOk", "teleFail", "teleMs", "tempC", "cpu0", "cpu1", "wifiDisc", "wifiReason",
               "nvsWrites", "nvsFree")


def sample(status: dict, t: float | None = None) -> dict:
    """En rad i samples ur ett #status-svar."""
    return {"t": time.time() if t is None else t, **{k: status.get(k) for k in SAMPLE_KEYS}}


def lamp_events(lp) -> list[dict]:
    """Händelserna lampan själv berättade om: starter, krascher, #evt, WiFi-avbrott."""
    if lp is None:
        return []
    ev = [{"t": b.t, "kind": "boot", "text": f"start v{b.version}"} for b in lp.boots]
    ev += [{"t": c.t, "kind": "crash", "text": c.text[:200]} for c in lp.crashes]
    for e in lp.events:
        if e.kind == "goal":
            ev.append({"t": e.t, "kind": "goal", "text": f"mål, styrka {e.data.get('imp', '?')}"})
        elif e.kind == "sigh":
            ev.append({"t": e.t, "kind": "sigh", "text": "suck"})
        elif e.kind == "mode":
            ev.append({"t": e.t, "kind": "mode", "text": str(e.data.get("mode", ""))})
    for ln in lp.lines:
        if ln.text.startswith("[rigg] wifi drop"):
            ev.append({"t": ln.t, "kind": "wifi_drop", "text": ln.text[7:]})
    return ev


def fps_series(samples: list[dict]) -> list[tuple[float, float | None]]:
    out = []
    for a, b in zip(samples, samples[1:]):
        dt = b["t"] - a["t"]
        if b.get("boots") != a.get("boots") or b["frames"] < a["frames"] or dt <= 0:
            out.append((b["t"], None))
        else:
            out.append((b["t"], (b["frames"] - a["frames"]) / dt))
    return out


def summary(s: dict) -> dict:
    tests, samples, ev, lim = s["tests"], s["samples"], s["events"], s.get("limits", {})
    count = {k: sum(t["outcome"] == k for t in tests) for k in ("passed", "failed", "skipped")}
    boots = [e for e in ev if e["kind"] == "boot"]
    # En omstart är väntad om den sker inne i ett test som bad om den
    # (krasch- och strömtester). Alla andra är fel, var de än händer.
    expected = [t for t in tests if t.get("expect_restart")]
    # Att öppna serieporten startar om lampan (macOS, trots låg DTR/RTS), och
    # fixturen väntar ut den innan första testet. Den första uppstarten före
    # första testet är alltså riggens egen — bara den, inte fler.
    first_t0 = min((t["t0"] for t in tests if t["outcome"] != "skipped"), default=None)
    # Testets t0 sätts innan fixturen öppnar porten, så uppstarten loggas en
    # bit efter t0 — räkna den första uppstarten inom 15 s från t0 som riggens.
    opening = next((b for b in boots if first_t0 is not None and b["t"] < first_t0 + 15), None)
    unexpected = [b for b in boots if b is not opening
                  and not any(t["t0"] <= b["t"] <= t["t1"] + 5 for t in expected)]
    fps = [v for _, v in fps_series(samples) if v is not None]
    frames = samples[-1]["frames"] - samples[0]["frames"] if len(samples) > 1 else 0
    late = sum(max(0, b["late"] - a["late"]) for a, b in zip(samples, samples[1:])
               if b.get("boots") == a.get("boots"))

    # Tester som tömmer heapen med flit (#hog) räknas inte in i lägstavärdena —
    # där är det testets eget krav att lampan klarar sig, inte ett fynd.
    deliberate = [t for t in tests if t.get("expect_low_heap")]

    def lo(key):
        vals = [x for x in samples if x.get(key) is not None
                and not any(t["t0"] <= x["t"] <= t["t1"] + 2 for t in deliberate)]
        if not vals:
            return None, None
        m = min(vals, key=lambda x: x[key])
        where = next((t["name"] for t in tests if t["t0"] <= m["t"] <= t["t1"]), None)
        return m[key], where

    verdict = "godkand" if count["failed"] == 0 and not unexpected else "underkand"
    return {
        "verdict": verdict, "count": count, "total": len(tests),
        "boots": len(boots), "unexpected_boots": len(unexpected),
        "crashes": sum(e["kind"] == "crash" for e in ev),
        "heap_min": lo("heap")[0], "heap_min_at": lo("heap")[1],
        "block_min": lo("heapBlock")[0], "block_min_at": lo("heapBlock")[1],
        "stack_led_min": lo("stackLed")[0], "stack_loop_min": lo("stackLoop")[0],
        "deliberate_low_heap": [t["name"] for t in deliberate],
        "fps_median": statistics.median(fps) if fps else None,
        "fps_p1": sorted(fps)[max(0, len(fps) // 100)] if fps else None,
        "late_share": late / frames if frames > 0 else None,
        "duration": (samples[-1]["t"] - samples[0]["t"]) if len(samples) > 1 else 0,
        "limits": lim,
    }


def write(out: Path, session: dict, results: Path | None = None, baseline: str = "version") -> Path:
    """Skriver session.json och rapport.html i out. Med results (katalogen
    med historik.jsonl) jämförs körningen med en tidigare — se
    matvarden.baseline_for() för baseline — och läggs sedan till i historiken."""
    session = dict(session)
    session["summary"] = summary(session)
    session["groups"] = GROUPS
    session["metrics"] = matvarden.merge(session.get("metrics", {}),
                                         matvarden.derive(session, session["summary"]))
    med = matvarden.medians(session["metrics"])
    session["metric_defs"] = {k: matvarden.defn(k).__dict__ for k in med}
    meta = session.get("meta", {})
    entry = {"dir": str(out.relative_to(results)) if results else out.name,
             "fw": meta.get("fw", "?"), "started": meta.get("started", ""),
             "ended": meta.get("ended", ""), "sim": bool(meta.get("sim")),
             "markers": meta.get("markers", ""), "verdict": session["summary"]["verdict"],
             "count": session["summary"]["count"], "metrics": med}
    if results is not None:
        hist = matvarden.load_history(results)
        base = matvarden.baseline_for(hist, entry, baseline)
        if base:
            session["baseline"] = {"fw": base["fw"], "started": base["started"], "dir": base["dir"],
                                   "rows": matvarden.compare(med, base["metrics"])}
        same = [h for h in hist if h.get("sim") == entry["sim"] and h["dir"] != entry["dir"]]
        session["trend"] = [{"fw": h["fw"], "started": h["started"], "metrics": h["metrics"]}
                            for h in same[-15:]] + [{"fw": entry["fw"], "started": entry["started"],
                                                     "metrics": med, "current": True}]
        matvarden.append_history(results, entry)
    (out / "session.json").write_text(json.dumps(session, ensure_ascii=False))
    data = json.dumps(session, ensure_ascii=False).replace("</", "<\\/")
    page = TEMPLATE.replace("/*__DATA__*/null", data)
    p = out / "rapport.html"
    p.write_text(page, encoding="utf-8")
    return p


TEMPLATE = r"""<!doctype html>
<html lang="sv"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LövGlöd testrigg</title>
<style>
.viz-root{color-scheme:light;
  --page:#f9f9f7;--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--muted:#898781;
  --grid:#e1e0d9;--axis:#c3c2b7;--ring:rgba(11,11,11,.10);--wash:rgba(11,11,11,.04);
  --s1:#2a78d6;--s2:#eb6834;
  --good:#0ca30c;--warn:#fab219;--serious:#ec835a;--crit:#d03b3b;--goodtext:#006300;
  --skip:#c3c2b7}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
  --page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--muted:#898781;
  --grid:#2c2c2a;--axis:#383835;--ring:rgba(255,255,255,.10);--wash:rgba(255,255,255,.05);
  --s1:#3987e5;--s2:#d95926;--goodtext:#0ca30c;--skip:#52514e}}
:root[data-theme="dark"] .viz-root{color-scheme:dark;
  --page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--muted:#898781;
  --grid:#2c2c2a;--axis:#383835;--ring:rgba(255,255,255,.10);--wash:rgba(255,255,255,.05);
  --s1:#3987e5;--s2:#d95926;--goodtext:#0ca30c;--skip:#52514e}
*{box-sizing:border-box}
html,body{margin:0}
.viz-root{background:var(--page);color:var(--ink);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;min-height:100vh}
.wrap{max-width:1180px;margin:0 auto;padding:28px 24px 64px}
h1{font-size:22px;margin:0;font-weight:600}
h2{font-size:16px;margin:36px 0 12px;font-weight:600}
h3{font-size:13px;margin:0;font-weight:600}
.sub{color:var(--ink2);margin-top:4px}
.muted{color:var(--muted)}
.card{background:var(--surface);border:1px solid var(--ring);border-radius:10px}
header{display:flex;gap:16px;align-items:flex-start;justify-content:space-between;flex-wrap:wrap}
.verdict{display:inline-flex;align-items:center;gap:8px;padding:8px 14px;border-radius:999px;font-weight:600;border:1px solid var(--ring);background:var(--surface)}
.verdict .ic{width:20px;height:20px;border-radius:50%;display:grid;place-items:center;color:#fff;font-size:12px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:12px;margin-top:22px}
.tile{padding:14px 16px}
.tile .lbl{color:var(--ink2);font-size:12px}
.tile .val{font-size:24px;font-weight:600;margin-top:2px}
.tile .val small{font-size:13px;font-weight:500;color:var(--ink2)}
.tile .foot{font-size:12px;color:var(--muted);margin-top:4px;display:flex;gap:6px;align-items:center}
.seg{display:flex;height:8px;gap:2px;margin-top:10px}
.seg span{border-radius:2px}
.badge{display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--ink2);white-space:nowrap}
.dot{width:8px;height:8px;border-radius:50%;display:inline-block;flex:none}
.st{display:inline-flex;align-items:center;gap:6px;font-size:12px;white-space:nowrap}
.st i{font-style:normal;width:16px;height:16px;border-radius:50%;display:grid;place-items:center;color:#fff;font-size:10px;font-weight:700}
.fails .card{padding:12px 16px;margin-bottom:8px;border-left:3px solid var(--crit)}
.fails .msg{margin-top:4px;color:var(--ink2)}
.toolbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px}
button{font:inherit;font-size:12px;color:var(--ink);background:var(--surface);border:1px solid var(--ring);border-radius:6px;padding:4px 10px;cursor:pointer}
button:hover{background:var(--wash)}
.timeline{padding:12px 12px 6px}
.row{display:grid;grid-template-columns:150px 1fr;align-items:stretch;border-top:1px solid var(--grid)}
.row:first-child{border-top:0}
.row .name{padding:10px 8px 6px 4px}
.row .name .legend{display:flex;flex-direction:column;gap:3px;margin-top:6px}
.key{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--ink2)}
.key b{width:14px;height:2px;border-radius:1px;display:inline-block}
svg{display:block;width:100%;overflow:visible}
svg text{fill:var(--muted);font-size:11px;font-variant-numeric:tabular-nums}
table.metrics tr.grp td{font-weight:600;padding-top:14px;color:var(--ink);border-bottom:1px solid var(--grid)}
table.metrics td{vertical-align:middle}
.tip{position:fixed;pointer-events:none;background:var(--surface);border:1px solid var(--ring);border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 4px 18px rgba(0,0,0,.12);min-width:190px;z-index:10;display:none}
.tip .t{color:var(--muted);margin-bottom:4px}
.tip .r{display:flex;align-items:center;gap:8px;justify-content:space-between}
.tip .r span{color:var(--ink2);display:inline-flex;align-items:center;gap:6px}
.tip .r strong{font-variant-numeric:tabular-nums}
.tip .r b{width:12px;height:2px;display:inline-block;border-radius:1px}
table{border-collapse:collapse;width:100%}
th{font-size:12px;color:var(--muted);font-weight:500;text-align:left;padding:8px 10px;border-bottom:1px solid var(--grid)}
td{padding:9px 10px;border-top:1px solid var(--grid);vertical-align:top}
th.num{text-align:right}
td.num{font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}
tr.test{cursor:pointer}
tr.test:hover td{background:var(--wash)}
.notes{margin:4px 0 0;padding-left:16px;color:var(--ink2);font-size:12px}
.detail td{background:var(--wash)}
pre{font-size:12px;white-space:pre-wrap;margin:0;max-height:280px;overflow:auto}
.imgs{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
.imgs img{height:120px;border-radius:6px;border:1px solid var(--ring)}
.group{margin-bottom:14px;overflow:hidden}
.group h3{padding:12px 14px 0;display:flex;gap:10px;align-items:baseline}
details summary{cursor:pointer;color:var(--ink2)}
.zoomnote{font-size:12px;color:var(--ink2)}
</style></head>
<body><div class="viz-root"><div class="wrap" id="app"></div><div class="tip" id="tip"></div></div>
<script id="data" type="application/json">/*__DATA__*/null</script>
<script>
"use strict";
const S = JSON.parse(document.getElementById("data").textContent);
const sum = S.summary, L = sum.limits || {};
const T0 = S.samples.length ? S.samples[0].t : (S.tests[0] || {t0: 0}).t0;
const T1 = S.samples.length ? S.samples[S.samples.length - 1].t : T0 + 1;
const app = document.getElementById("app"), tip = document.getElementById("tip");
// Omstarter och krascher utanför de tester som bad om dem är fel; de får egen rad.
for (const e of S.events) if ((e.kind === "boot" || e.kind === "crash") &&
  !S.tests.some(x => x.expect_restart && x.t0 <= e.t && e.t <= x.t1 + 5)) e.kind += "_bad";
const OUT = {passed: ["Godkänd", "var(--good)", "✓"], failed: ["Föll", "var(--crit)", "✕"],
             skipped: ["Hoppades över", "var(--skip)", "–"]};
const EV = {boot_bad: ["Oväntad omstart", "var(--crit)"], crash_bad: ["Oväntad krasch", "var(--crit)"],
            boot: ["Väntad omstart", "var(--ink2)"], crash: ["Väntad krasch", "var(--ink2)"],
            power_off: ["Ström av", "var(--ink2)"], wifi_drop: ["WiFi borta", "var(--ink2)"],
            goal: ["Mål tänt", "var(--muted)"], sigh: ["Suck tänd", "var(--muted)"]};

// ── hjälp ───────────────────────────────────────────────────────────────
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v; else if (k === "style") e.style.cssText = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null) e.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return e;
}
const NS = "http://www.w3.org/2000/svg";
function sv(tag, attrs) { const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v); return e; }
const fmtInt = n => n == null ? "—" : Math.round(n).toLocaleString("sv-SE");
const kB = n => n == null ? "—" : (n / 1000).toLocaleString("sv-SE", {maximumFractionDigits: n < 10000 ? 1 : 0}) + " kB";
function dur(s) { s = Math.round(s); if (s < 60) return s + " s"; const m = Math.floor(s / 60);
  if (m < 60) return m + " min " + (s % 60) + " s"; return Math.floor(m / 60) + " h " + (m % 60) + " min"; }
function rel(t) { const s = Math.max(0, Math.round(t - T0)), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s % 60).padStart(2, "0"); }
const clock = t => new Date(t * 1000).toLocaleTimeString("sv-SE");
function status(o) { const [l, c, i] = OUT[o] || [o, "var(--muted)", "?"];
  return el("span", {class: "st"}, el("i", {style: `background:${c}`}, i), l); }
function niceStep(range, n) { const raw = range / n, p = Math.pow(10, Math.floor(Math.log10(raw)));
  for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= raw) return m * p; return 10 * p; }

// ── huvudet ─────────────────────────────────────────────────────────────
const M = S.meta || {};
const ok = sum.verdict === "godkand";
app.append(el("header", {},
  el("div", {}, el("h1", {}, "LövGlöd testrigg"),
    el("div", {class: "sub"}, `Firmware ${M.fw || "?"} · ${M.strip || "?"}, ${M.count || "?"} dioder · ${M.started || ""} · ${dur(sum.duration)}`),
    el("div", {class: "muted", style: "font-size:12px;margin-top:2px"}, M.args || "")),
  el("div", {class: "verdict"}, el("span", {class: "ic", style: `background:${ok ? "var(--good)" : "var(--crit)"}`}, ok ? "✓" : "✕"),
    ok ? "Godkänd" : "Underkänd")));

// ── nyckeltal ───────────────────────────────────────────────────────────
function tile(label, value, foot, extra) {
  return el("div", {class: "card tile"}, el("div", {class: "lbl"}, label), el("div", {class: "val"}, value),
    extra || null, foot ? el("div", {class: "foot"}, foot) : null);
}
function where(name) {
  if (!name) return null;
  const short = name.split("::").pop();
  return el("div", {class: "foot", style: "margin-top:2px;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis", title: name}, "i " + short);
}
function limitFoot(v, lim, fmt, higherIsBetter = true) {
  if (v == null || lim == null) return null;
  const bad = higherIsBetter ? v < lim : v > lim;
  return [el("span", {class: "dot", style: `background:${bad ? "var(--crit)" : "var(--good)"}`}),
          (bad ? "under gränsen " : "gräns ") + fmt(lim)];
}
const c = sum.count;
const segbar = el("div", {class: "seg"}, ...["passed", "failed", "skipped"].filter(k => c[k]).map(k =>
  el("span", {style: `flex:${c[k]};background:${OUT[k][1]}`, title: `${OUT[k][0]}: ${c[k]}`})));
const tiles = el("div", {class: "tiles"},
  tile("Tester", el("span", {}, c.passed, el("small", {}, ` av ${sum.total} godkända`)),
    el("span", {}, `${c.failed} föll · ${c.skipped} hoppades över`), segbar),
  tile("Oväntade omstarter", String(sum.unexpected_boots),
    [el("span", {class: "dot", style: `background:${sum.unexpected_boots ? "var(--crit)" : "var(--good)"}`}),
     `${sum.boots} omstarter totalt, ${sum.boots - sum.unexpected_boots} väntade`]),
  tile("Lägsta lediga heap", kB(sum.heap_min), limitFoot(sum.heap_min, L.heap_min_byte, kB), where(sum.heap_min_at)),
  tile("Minsta största block", kB(sum.block_min), limitFoot(sum.block_min, L.heap_block_min_byte, kB), where(sum.block_min_at)),
  tile("Stack kvar, rendertask", fmtInt(sum.stack_led_min) + " B", limitFoot(sum.stack_led_min, L.stack_led_min_byte, v => v + " B")),
  tile("Stack kvar, loop", fmtInt(sum.stack_loop_min) + " B", limitFoot(sum.stack_loop_min, L.stack_loop_min_byte, v => v + " B")),
  tile("Bildtakt", sum.fps_median == null ? "—" : el("span", {}, sum.fps_median.toFixed(0), el("small", {}, " fps")),
    sum.fps_p1 == null ? null : `sämsta procenten ${sum.fps_p1.toFixed(0)} fps · mål 120`),
  tile("Sena bildrutor", sum.late_share == null ? "—" : (sum.late_share * 100).toLocaleString("sv-SE", {maximumFractionDigits: 2}) + " %",
    limitFoot(sum.late_share, L.sena_bildrutor_andel, v => (v * 100) + " %", false)));
app.append(tiles);

// ── det som föll ────────────────────────────────────────────────────────
const failed = S.tests.filter(t => t.outcome === "failed");
if (failed.length) {
  app.append(el("h2", {}, `Det som föll (${failed.length})`));
  app.append(el("div", {class: "fails"}, ...failed.map(t => el("div", {class: "card"},
    el("div", {style: "display:flex;justify-content:space-between;gap:12px;align-items:center"},
      el("h3", {}, t.name), el("button", {onclick: () => { zoom(t.t0, t.t1, t.name); document.getElementById("tidslinje").scrollIntoView({behavior: "smooth"}); }}, "Visa i tidslinjen")),
    el("div", {class: "msg"}, t.message || ""),
    (t.notes || []).length ? el("ul", {class: "notes"}, ...t.notes.map(n => el("li", {}, n))) : null))));
}

// ── mätvärdena mot förra versionen ──────────────────────────────────────
const MD = S.metric_defs || {}, BASE = S.baseline, TREND = S.trend || [];
const medOf = k => { const v = ((S.metrics || {})[k] || []).map(x => x.v).filter(x => x != null).sort((a, b) => a - b);
  return v.length ? (v.length % 2 ? v[(v.length - 1) / 2] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2) : null; };
function num(v, unit) {
  if (v == null) return "—";
  const a = Math.abs(v), d = a >= 100 || Number.isInteger(v) ? 0 : a >= 10 ? 1 : a >= 1 ? 2 : 3;
  return v.toLocaleString("sv-SE", {maximumFractionDigits: d}) + (unit ? " " + unit : "");
}
const VERD = {worse: ["Sämre", "var(--serious)", "↓"], better: ["Bättre", "var(--good)", "↑"],
              same: ["Oförändrat", "var(--muted)", "="], info: ["Bara info", "var(--muted)", "·"],
              new: ["Ny", "var(--muted)", "+"], gone: ["Saknas nu", "var(--warn)", "–"]};
function verdictBadge(v) { const [l, c, i] = VERD[v] || VERD.info;
  return el("span", {class: "st"}, el("i", {style: `background:${c}`}, i), l); }
function trendSpark(k) {
  const pts = TREND.map((r, i) => ({i, v: r.metrics[k], fw: r.fw, cur: r.current})).filter(p => p.v != null);
  if (pts.length < 2) return el("span", {class: "muted"}, "—");
  const w = 120, h = 26, n = TREND.length - 1;
  let lo = Math.min(...pts.map(p => p.v)), hi = Math.max(...pts.map(p => p.v));
  // Minst toleransen åt båda hållen: brus inom den ska se platt ut, inte som ett ras.
  const d = MD[k] || {}, mid = (lo + hi) / 2, tol = Math.max(d.tol_abs || 0, (d.tol_rel || 0) * Math.abs(mid));
  if (hi - lo < 2 * tol) { lo = mid - tol; hi = mid + tol; }
  const X = i => 4 + i / Math.max(1, n) * (w - 8), Y = v => hi === lo ? h / 2 : h - 4 - (v - lo) / (hi - lo) * (h - 8);
  const svg = sv("svg", {viewBox: `0 0 ${w} ${h}`, width: w, height: h, style: "width:120px;height:26px"});
  svg.append(sv("polyline", {points: pts.map(p => `${X(p.i)},${Y(p.v)}`).join(" "), fill: "none", stroke: "var(--s1)", "stroke-width": 1.5}));
  for (const p of pts) { const c = sv("circle", {cx: X(p.i), cy: Y(p.v), r: p.cur ? 3.5 : 2, fill: p.cur ? "var(--s1)" : "var(--surface)", stroke: "var(--s1)", "stroke-width": 1.5});
    const tt = sv("title", {}); tt.textContent = `${p.fw}: ${num(p.v, (MD[k] || {}).unit)}`; c.append(tt); svg.append(c); }
  return svg;
}
{
  const names = Object.keys(MD);
  const rows = BASE ? BASE.rows : names.map(k => ({name: k, label: MD[k].label, unit: MD[k].unit, group: MD[k].group, help: MD[k].help, new: medOf(k), verdict: "new"}));
  const rowOf = Object.fromEntries(rows.map(r => [r.name, r]));
  const worse = rows.filter(r => r.verdict === "worse"), better = rows.filter(r => r.verdict === "better");
  tiles.append(tile(BASE ? `Mot ${BASE.fw}` : "Jämförelse",
    BASE ? el("span", {}, String(worse.length), el("small", {}, " sämre")) : "—",
    BASE ? [el("span", {class: "dot", style: `background:${worse.length ? "var(--serious)" : "var(--good)"}`}),
            `${better.length} bättre · ${rows.filter(r => r.verdict === "same").length} oförändrade`]
         : "ingen tidigare körning i historiken"));
  if (rows.length) {
    app.append(el("h2", {id: "matvarden"}, BASE ? `Mätvärden mot ${BASE.fw} (${BASE.started.slice(0, 10)})` : "Mätvärden"));
    if (BASE && worse.length) app.append(el("div", {class: "card fails", style: "padding:10px 14px;margin-bottom:10px;border-left:3px solid var(--serious)"},
      el("b", {}, "Sämre än förra versionen: "), worse.map(r => `${r.label} ${num(r.old, r.unit)} → ${num(r.new, r.unit)}`).join(" · ")));
    const groups = [...new Set(rows.map(r => r.group))];
    const head = el("tr", {}, el("th", {}, "Mätvärde"), el("th", {class: "num"}, "Nu"),
      el("th", {class: "num"}, BASE ? BASE.fw : ""), el("th", {class: "num"}, "Ändring"), el("th", {}, "Bedömning"),
      el("th", {}, TREND.length > 1 ? `Senaste ${TREND.length} körningarna` : ""));
    const body = [];
    for (const g of groups) {
      body.push(el("tr", {class: "grp"}, el("td", {colspan: 6}, g)));
      for (const r of rows.filter(r => r.group === g)) {
        const ch = !r.delta ? "" : (r.delta > 0 ? "+" : "") + num(r.delta, r.unit) + (r.rel != null && isFinite(r.rel) ? ` (${r.rel > 0 ? "+" : ""}${(r.rel * 100).toFixed(0)} %)` : "");
        body.push(el("tr", {}, el("td", {title: r.help || ""}, r.label, r.help ? el("div", {class: "muted", style: "font-size:11px"}, r.help) : null),
          el("td", {class: "num"}, num(r.new, r.unit)), el("td", {class: "num muted"}, num(r.old, r.unit)),
          el("td", {class: r.verdict === "worse" || r.verdict === "better" ? "num" : "num muted"}, ch), el("td", {}, verdictBadge(r.verdict)), el("td", {}, trendSpark(r.name))));
      }
    }
    app.append(el("div", {class: "card", style: "padding:4px 14px 10px;overflow:auto"}, el("table", {class: "metrics"}, el("thead", {}, head), el("tbody", {}, ...body))));
  }
}

// ── tidslinjen ──────────────────────────────────────────────────────────
const fps = (() => { const out = []; const s = S.samples;
  for (let i = 1; i < s.length; i++) { const a = s[i - 1], b = s[i], dt = b.t - a.t;
    out.push({t: b.t, v: (b.boots !== a.boots || b.frames < a.frames || dt <= 0) ? null : (b.frames - a.frames) / dt}); }
  return out; })();
const series = (k, div = 1) => S.samples.map(x => ({t: x.t, v: x[k] == null ? null : x[k] / div}));
const CHARTS = [
  {id: "heap", title: "Heap", unit: "kB", fmt: v => v == null ? "—" : v.toFixed(1) + " kB", axis: v => v.toFixed(0),
   series: [{label: "Ledig", color: "var(--s1)", data: series("heap", 1000)},
            {label: "Största block", color: "var(--s2)", data: series("heapBlock", 1000)}],
   limits: [[L.heap_min_byte / 1000, "gräns ledig"], [L.heap_block_min_byte / 1000, "gräns block"]], zero: true},
  {id: "fps", title: "Bildtakt", unit: "fps", fmt: v => v == null ? "—" : v.toFixed(1) + " fps", axis: v => v.toFixed(0),
   series: [{label: "Bildrutor per sekund", color: "var(--s1)", data: fps}], limits: [[120, "mål"]], zero: true, max: 130},
  {id: "frame", title: "Bildrutans tid", unit: "µs", fmt: v => v == null ? "—" : fmtInt(v) + " µs", axis: v => fmtInt(v),
   series: [{label: "Längsta bildruta", color: "var(--s1)", data: series("frameMaxUs")},
            {label: "Längsta show()", color: "var(--s2)", data: series("showMaxUs")}],
   limits: [[L.bildruta_max_us, "gräns bildruta"]], zero: true},
  {id: "cpu", title: "CPU-last", unit: "%", fmt: v => v == null ? "—" : v.toFixed(1) + " %", axis: v => v.toFixed(0),
   series: [{label: "Kärna 1: loop, rendering", color: "var(--s1)", data: series("cpu1")},
            {label: "Kärna 0: WiFi, system", color: "var(--s2)", data: series("cpu0")}], limits: [], zero: true, max: 100},
  {id: "stack", title: "Stack kvar", unit: "B", fmt: v => v == null ? "—" : fmtInt(v) + " B", axis: v => fmtInt(v),
   series: [{label: "Rendertask", color: "var(--s1)", data: series("stackLed")},
            {label: "Loop", color: "var(--s2)", data: series("stackLoop")}],
   limits: [[L.stack_led_min_byte, "gräns rendertask"]], zero: true},
  {id: "rssi", title: "WiFi-signal", unit: "dBm", fmt: v => v == null ? "—" : v + " dBm", axis: v => v.toFixed(0),
   series: [{label: "RSSI", color: "var(--s1)", data: series("rssi").map(p => ({t: p.t, v: p.v === 0 ? null : p.v}))}], limits: []},
];
let view = [T0, T1];
const W = () => Math.max(300, tl.clientWidth - 150 - 24);
const PAD = {l: 46, r: 8};

const section = el("section", {id: "tidslinje"});
section.append(el("h2", {}, "Tidslinje"));
const zoomNote = el("span", {class: "zoomnote"});
const resetBtn = el("button", {onclick: () => zoom(T0, T1), style: "display:none"}, "Visa hela körningen");
section.append(el("div", {class: "toolbar"}, el("span", {class: "muted", style: "font-size:12px"},
  "Håll pekaren över ett diagram för värden. Klicka på ett test för att zooma in."), resetBtn, zoomNote));
const tl = el("div", {class: "card timeline"});
section.append(tl);
app.append(section);

const rows = [];       // {svg, draw(), cross}
function addRow(name, legend, height, draw) {
  const svg = sv("svg", {height});
  const row = el("div", {class: "row"}, el("div", {class: "name"}, el("h3", {}, name), legend), el("div", {}, svg));
  tl.append(row);
  const r = {svg, height, draw};
  rows.push(r);
  svg.addEventListener("pointermove", e => hover(e, svg));
  svg.addEventListener("pointerleave", () => { tip.style.display = "none"; rows.forEach(x => x.cross && x.cross.setAttribute("opacity", 0)); });
  return r;
}
const X = t => PAD.l + (t - view[0]) / (view[1] - view[0]) * (W() - PAD.l - PAD.r);
const tAt = x => view[0] + (x - PAD.l) / (W() - PAD.l - PAD.r) * (view[1] - view[0]);

function xTicks(svg, h, labels) {
  const span = view[1] - view[0], step = [10, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 21600, 43200]
    .find(s => span / s <= 8) || 86400;
  for (let t = Math.ceil((view[0] - T0) / step) * step + T0; t <= view[1]; t += step) {
    svg.append(sv("line", {x1: X(t), x2: X(t), y1: 0, y2: h, stroke: "var(--grid)", "stroke-width": 1}));
    if (labels) { const tx = sv("text", {x: X(t), y: h + 14, "text-anchor": "middle"}); tx.textContent = rel(t); svg.append(tx); }
  }
}
function testBands(svg, h) {
  for (const t of S.tests) if (t.outcome === "failed" && t.t1 >= view[0] && t.t0 <= view[1])
    svg.append(sv("rect", {x: X(t.t0), y: 0, width: Math.max(2, X(t.t1) - X(t.t0)), height: h, fill: "var(--crit)", opacity: .07}));
  for (const e of S.events) if (e.kind === "boot" && e.t >= view[0] && e.t <= view[1]) {
    const bad = !expectedAt(e.t);
    svg.append(sv("line", {x1: X(e.t), x2: X(e.t), y1: 0, y2: h, stroke: bad ? "var(--crit)" : "var(--muted)",
      "stroke-width": bad ? 1.5 : 1, opacity: bad ? .9 : .35}));
  }
  for (const p of powerOff()) if (p[1] >= view[0] && p[0] <= view[1])
    svg.append(sv("rect", {x: X(p[0]), y: 0, width: Math.max(2, X(p[1]) - X(p[0])), height: h, fill: "var(--ink2)", opacity: .10}));
}
// Omstarten skedde i ett test som bad om den (krasch, strömavbrott).
function expectedAt(t) { return S.tests.some(x => x.expect_restart && x.t0 <= t && t <= x.t1 + 5); }
function powerOff() { const out = []; let off = null;
  for (const e of S.events) { if (e.kind === "power_off") off = e.t; if (e.kind === "power_on" && off != null) { out.push([off, e.t]); off = null; } }
  return out; }

// Testbanan: ett block per test i körordning, färgat efter utfallet, med
// gruppernas namn ovanför där gruppen börjar.
const groupName0 = Object.fromEntries(S.groups);
addRow("Tester", el("div", {class: "legend"},
  ...["passed", "failed", "skipped"].map(k => el("span", {class: "key"}, el("span", {class: "dot", style: `background:${OUT[k][1]}`}), OUT[k][0]))), 46,
  function () {
    const svg = this.svg; svg.replaceChildren(); svg.setAttribute("width", W());
    xTicks(svg, 46, false);
    let prevGroup = null, lastLabelEnd = -Infinity;
    for (const t of S.tests) {
      if (t.t1 < view[0] || t.t0 > view[1]) { prevGroup = t.group; continue; }
      const x = X(Math.max(t.t0, view[0])), w = Math.max(2, X(Math.min(t.t1, view[1])) - x - 2);
      if (t.group !== prevGroup) {
        const name = groupName0[t.group] || "Övrigt";
        if (x > lastLabelEnd + 6) {
          svg.append(sv("line", {x1: x, x2: x, y1: 4, y2: 42, stroke: "var(--axis)", "stroke-width": 1}));
          const wide = name.length * 6.2, end = x + 4 + wide > W() - PAD.r;
          const tx = sv("text", end ? {x: W() - PAD.r, y: 14, "text-anchor": "end"} : {x: x + 4, y: 14});
          tx.textContent = name; svg.append(tx);
          lastLabelEnd = x + 8 + wide;
        }
        prevGroup = t.group;
      }
      const r = sv("rect", {x, y: 22, width: w, height: 16, rx: 2,
        fill: OUT[t.outcome] ? OUT[t.outcome][1] : "var(--muted)", style: "cursor:pointer"});
      r.addEventListener("click", () => zoom(t.t0, t.t1, t.name));
      svg.append(r);
    }
    this.cross = sv("line", {y1: 0, y2: 46, stroke: "var(--ink2)", "stroke-width": 1, opacity: 0}); svg.append(this.cross);
  });

// Händelsebanan: en rad per sort, i höjd med sin etikett till vänster.
const evKinds = Object.keys(EV).filter(k => S.events.some(e => e.kind === k));
const evKeys = evKinds.map(k => el("span", {class: "key", style: "height:16px"},
  el("span", {class: "dot", style: `background:${EV[k][1]}`}), EV[k][0]));
addRow("Händelser", el("div", {class: "legend", style: "gap:2px"}, ...evKeys), 30 + evKinds.length * 18,
  function () {
    const svg = this.svg, h = Math.max(30, this.svg.parentNode.parentNode.getBoundingClientRect().height);
    svg.setAttribute("height", h);
    svg.replaceChildren(); svg.setAttribute("width", W());
    xTicks(svg, h, false);
    for (const p of powerOff()) svg.append(sv("rect", {x: X(p[0]), y: 0, width: Math.max(2, X(p[1]) - X(p[0])), height: h, fill: "var(--ink2)", opacity: .10}));
    const top = svg.getBoundingClientRect().top;
    evKinds.forEach((k, i) => {
      const kb = evKeys[i].getBoundingClientRect(), y = kb.top + kb.height / 2 - top;
      svg.append(sv("line", {x1: PAD.l, x2: W() - PAD.r, y1: y, y2: y, stroke: "var(--grid)", "stroke-width": 1}));
      for (const e of S.events) if (e.kind === k && e.t >= view[0] && e.t <= view[1])
        svg.append(sv("circle", {cx: X(e.t), cy: y, r: 4, fill: EV[k][1], stroke: "var(--surface)", "stroke-width": 2}));
    });
    this.cross = sv("line", {y1: 0, y2: h, stroke: "var(--ink2)", "stroke-width": 1, opacity: 0}); svg.append(this.cross);
  });

// Mätvärdena: ett diagram per storhet, en axel var.
for (const [ci, C] of CHARTS.entries()) {
  const last = ci === CHARTS.length - 1, H = 110, h = H - (last ? 0 : 0);
  const legend = C.series.length > 1 ? el("div", {class: "legend"}, ...C.series.map(s =>
    el("span", {class: "key"}, el("b", {style: `background:${s.color}`}), s.label))) : el("div", {class: "muted", style: "font-size:12px"}, C.series[0].label);
  const r = addRow(C.title, legend, H + (last ? 18 : 6), function () {
    const svg = this.svg; svg.replaceChildren(); svg.setAttribute("width", W());
    const pts = C.series.flatMap(s => s.data.filter(p => p.v != null && p.t >= view[0] && p.t <= view[1]).map(p => p.v));
    const lims = C.limits.filter(l => l[0] != null);
    let lo = C.zero ? 0 : Math.min(...pts, ...lims.map(l => l[0]));
    let hi = Math.max(...pts, ...lims.map(l => l[0]), C.max || -Infinity);
    if (!isFinite(lo) || !isFinite(hi)) { lo = 0; hi = 1; }
    if (hi === lo) hi = lo + 1;
    const step = niceStep(hi - lo, 3); lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
    const Y = v => 6 + (1 - (v - lo) / (hi - lo)) * (h - 12);
    xTicks(svg, h, last);
    for (let v = lo; v <= hi + 1e-9; v += step) {
      svg.append(sv("line", {x1: PAD.l, x2: W() - PAD.r, y1: Y(v), y2: Y(v), stroke: v === lo ? "var(--axis)" : "var(--grid)", "stroke-width": 1}));
      const tx = sv("text", {x: PAD.l - 6, y: Y(v) + 4, "text-anchor": "end"}); tx.textContent = C.axis(v); svg.append(tx);
    }
    testBands(svg, h);
    lims.forEach(([v, label], i) => {
      svg.append(sv("line", {x1: PAD.l, x2: W() - PAD.r, y1: Y(v), y2: Y(v), stroke: "var(--crit)", "stroke-width": 1, opacity: .7}));
      // Två gränser nära varandra: den övre etiketten ovanför linjen, den undre under.
      const below = i > 0 && Math.abs(Y(v) - Y(lims[i - 1][0])) < 14 && v < lims[i - 1][0];
      const tx = sv("text", {x: W() - PAD.r, y: below ? Y(v) + 12 : Y(v) - 4, "text-anchor": "end"});
      tx.textContent = label + " " + C.axis(v) + " " + C.unit; svg.append(tx);
    });
    const gapS = Math.max(6, 3 * medianStep());
    for (const s of C.series) {
      let d = "", prev = null;
      for (const p of s.data) {
        if (p.t < view[0] - gapS || p.t > view[1] + gapS) { prev = null; continue; }
        if (p.v == null) { prev = null; continue; }
        d += (prev && p.t - prev.t <= gapS ? "L" : "M") + X(p.t).toFixed(1) + "," + Y(p.v).toFixed(1);
        prev = p;
      }
      svg.append(sv("path", {d, fill: "none", stroke: s.color, "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round"}));
    }
    this.cross = sv("line", {y1: 0, y2: h, stroke: "var(--ink2)", "stroke-width": 1, opacity: 0}); svg.append(this.cross);
    this.dots = C.series.map(s => { const c = sv("circle", {r: 4, fill: s.color, stroke: "var(--surface)", "stroke-width": 2, opacity: 0}); svg.append(c); return c; });
    this.Y = Y;
  });
  r.chart = C;
}
function medianStep() { const s = S.samples; if (s.length < 3) return 2;
  const d = s.slice(1).map((x, i) => x.t - s[i].t).sort((a, b) => a - b); return d[d.length >> 1]; }

function nearest(data, t) { let best = null, bd = Infinity;
  for (const p of data) { const d = Math.abs(p.t - t); if (d < bd) { bd = d; best = p; } }
  return bd <= Math.max(6, 3 * medianStep()) ? best : null; }

function hover(e, svg) {
  const box = svg.getBoundingClientRect(), x = e.clientX - box.left;
  if (x < PAD.l || x > W() - PAD.r) return;
  const t = tAt(x);
  const tip_rows = [];
  for (const r of rows) {
    if (r.cross) { r.cross.setAttribute("x1", x); r.cross.setAttribute("x2", x); r.cross.setAttribute("opacity", .5); }
    if (r.chart) r.chart.series.forEach((s, i) => {
      const p = nearest(s.data, t);
      if (p && p.v != null) { r.dots[i].setAttribute("cx", X(p.t)); r.dots[i].setAttribute("cy", r.Y(p.v)); r.dots[i].setAttribute("opacity", 1); }
      else r.dots[i].setAttribute("opacity", 0);
      tip_rows.push([s.color, r.chart.series.length > 1 ? `${r.chart.title}: ${s.label}` : r.chart.title, p ? r.chart.fmt(p.v) : "—"]);
    });
  }
  const test = S.tests.find(x => x.t0 <= t && t <= x.t1);
  const evs = S.events.filter(ev => EV[ev.kind] && Math.abs(ev.t - t) <= (view[1] - view[0]) / 150);
  tip.replaceChildren(el("div", {class: "t"}, `${rel(t)} in i körningen · ${clock(t)}`),
    test ? el("div", {style: "margin-bottom:6px;display:flex;gap:6px;align-items:center"}, status(test.outcome), el("span", {style: "color:var(--ink)"}, test.name)) : null,
    ...tip_rows.map(([c, l, v]) => el("div", {class: "r"}, el("span", {}, el("b", {style: `background:${c}`}), l), el("strong", {}, v))),
    ...evs.map(ev => el("div", {style: "margin-top:4px;color:var(--ink2)"}, `${EV[ev.kind][0]}: ${ev.text || ""}`)));
  tip.style.display = "block";
  const tw = tip.offsetWidth, left = e.clientX + 16 + tw > innerWidth ? e.clientX - tw - 16 : e.clientX + 16;
  tip.style.left = left + "px"; tip.style.top = Math.min(e.clientY + 12, innerHeight - tip.offsetHeight - 8) + "px";
}

function zoom(a, b, name) {
  const pad = Math.max(5, (b - a) * 0.15);
  view = name ? [Math.max(T0, a - pad), Math.min(T1, b + pad)] : [T0, T1];
  resetBtn.style.display = name ? "" : "none";
  zoomNote.textContent = name ? `Visar ${name}` : "";
  redraw();
}
function redraw() { rows.forEach(r => r.draw.call(r)); }
addEventListener("resize", redraw);
redraw();

// ── testerna, per grupp ─────────────────────────────────────────────────
app.append(el("h2", {}, "Testerna"));
const groupName = Object.fromEntries(S.groups);
const byGroup = {};
for (const t of S.tests) (byGroup[t.group] = byGroup[t.group] || []).push(t);
for (const [g] of [...S.groups, ["ovrigt", "Övrigt"]]) {
  const list = byGroup[g]; if (!list) continue;
  const n = k => list.filter(t => t.outcome === k).length;
  const tbody = el("tbody");
  for (const t of list) {
    const tr = el("tr", {class: "test"},
      el("td", {}, status(t.outcome)),
      el("td", {}, el("div", {}, t.name), (t.notes || []).length ? el("ul", {class: "notes"}, ...t.notes.map(x => el("li", {}, x))) : null),
      el("td", {}, spark(t)),
      el("td", {class: "num"}, dur(t.t1 - t.t0)));
    const detail = el("tr", {class: "detail", style: "display:none"}, el("td", {colspan: 4},
      t.message ? el("div", {style: "margin-bottom:6px"}, t.message) : null,
      t.longrepr ? el("details", {}, el("summary", {}, "Hela felet"), el("pre", {}, t.longrepr)) : null,
      (t.images || []).length ? el("div", {class: "imgs"}, ...t.images.map(src => el("a", {href: src}, el("img", {src, alt: src})))) : null,
      el("div", {style: "margin-top:8px"}, el("button", {onclick: ev => { ev.stopPropagation(); zoom(t.t0, t.t1, t.name); document.getElementById("tidslinje").scrollIntoView({behavior: "smooth"}); }}, "Visa i tidslinjen"))));
    tr.addEventListener("click", () => { detail.style.display = detail.style.display === "none" ? "" : "none"; });
    tbody.append(tr, detail);
  }
  app.append(el("div", {class: "card group"},
    el("h3", {}, groupName[g] || "Övrigt", el("span", {class: "muted", style: "font-weight:400;font-size:12px"},
      `${n("passed")} godkända · ${n("failed")} föll · ${n("skipped")} hoppades över`)),
    el("table", {}, el("thead", {}, el("tr", {}, el("th", {style: "width:130px"}, "Utfall"), el("th", {}, "Test"),
      el("th", {style: "width:190px"}, "Ledig heap under testet"), el("th", {style: "width:90px;text-align:right"}, "Tid"))), tbody)));
}

// Liten kurva över heapen under testets egen tid.
function spark(t) {
  const pts = S.samples.filter(s => s.t >= t.t0 - 1 && s.t <= t.t1 + 1 && s.heap != null);
  if (pts.length < 2) return el("span", {class: "muted", style: "font-size:12px"}, "—");
  const w = 120, h = 26, lo = Math.min(...pts.map(p => p.heap)), hi = Math.max(...pts.map(p => p.heap));
  const svg = sv("svg", {width: w, height: h, style: "width:120px"});
  const x = p => (p.t - pts[0].t) / Math.max(1, pts[pts.length - 1].t - pts[0].t) * (w - 6) + 3;
  const y = p => 3 + (1 - (p.heap - lo) / Math.max(1, hi - lo)) * (h - 6);
  svg.append(sv("path", {d: pts.map((p, i) => (i ? "L" : "M") + x(p).toFixed(1) + "," + y(p).toFixed(1)).join(""),
    fill: "none", stroke: "var(--muted)", "stroke-width": 1.5}));
  const m = pts.reduce((a, b) => b.heap < a.heap ? b : a);
  svg.append(sv("circle", {cx: x(m), cy: y(m), r: 3, fill: "var(--s1)", stroke: "var(--surface)", "stroke-width": 1.5}));
  return el("div", {style: "display:flex;align-items:center;gap:6px"}, svg, el("span", {class: "muted", style: "font-size:11px;white-space:nowrap"}, "lägst " + kB(m.heap)));
}

// ── tabellen ────────────────────────────────────────────────────────────
const cols = ["t", "mode", "heap", "heapBlock", "stackLed", "stackLoop", "frames", "late", "frameMaxUs", "showMaxUs", "cpu0", "cpu1", "rssi", "wifiDisc", "wifiReason", "fetchMs", "httpErrors", "sseReconnects", "teleOk", "teleFail", "nvsWrites", "nvsFree", "tempC"];
const csv = [cols.join(",")].concat(S.samples.map(s => cols.map(k => k === "t" ? rel(s.t) : (s[k] ?? "")).join(","))).join("\n");
const table = el("table", {}, el("thead", {}, el("tr", {}, ...cols.map(k => el("th", {}, k === "t" ? "tid" : k)))),
  el("tbody", {}, ...S.samples.slice(0, 2000).map(s => el("tr", {}, ...cols.map(k => el("td", {class: k === "mode" ? "" : "num"}, k === "t" ? rel(s.t) : (s[k] ?? "")))))));
app.append(el("h2", {}, "Rådata"), el("details", {class: "card", style: "padding:12px 14px"},
  el("summary", {}, `Alla ${S.samples.length} mätningar som tabell`),
  el("div", {style: "margin:10px 0"}, el("a", {href: "data:text/csv;charset=utf-8," + encodeURIComponent(csv), download: "matvarden.csv"}, "Ladda ner som CSV"),
    " · ", el("a", {href: "session.json"}, "session.json"), " · ", el("a", {href: "serie.log"}, "serie.log")),
  el("div", {style: "max-height:420px;overflow:auto"}, table)));
</script></body></html>
"""
