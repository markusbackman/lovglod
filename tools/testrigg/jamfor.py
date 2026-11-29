#!/usr/bin/env python3
"""Jämför en körning med en tidigare, och visar varje mätvärde över versionerna.

    uv run python jamfor.py                    # senaste körningen mot förra versionen
    uv run python jamfor.py --mot senaste      # ... mot körningen närmast före
    uv run python jamfor.py --mot 1.9.0-rc4    # ... mot senaste körningen av 1.9.0-rc4
    uv run python jamfor.py --ny 1.9.0-rc5     # senaste körningen av en viss version
    uv run python jamfor.py --lista            # alla körningar i historiken

Skriver resultat/jamforelse.html (tabellen och en kurva per mätvärde över
alla versioner) och en tabell i terminalen. Avslutar med 1 om något blivit
sämre än toleransen i rigg/matvarden.py — så att den kan stå i ett skript
före en release.

Historiken är resultat/historik.jsonl; varje pytest-körning och soak-körning
lägger till en rad. --sim tar med körningarna mot låtsaslampan (annars hålls
de isär från de riktiga).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rigg import matvarden  # noqa: E402

RIGG = Path(__file__).resolve().parent
RESULTS = RIGG / "resultat"


def pick(history: list[dict], spec: str | None, sim: bool) -> dict | None:
    runs = [h for h in history if h.get("sim", False) == sim]
    if not runs:
        return None
    if not spec:
        return runs[-1]
    want = spec.lstrip("v")
    hits = [h for h in runs if h["fw"] == want or h["dir"] == spec or h["dir"].endswith(spec)]
    return hits[-1] if hits else None


def per_version(history: list[dict], sim: bool) -> list[dict]:
    """Medianen per version, i den ordning versionerna först kördes."""
    order: list[str] = []
    runs: dict[str, list[dict]] = {}
    for h in history:
        if h.get("sim", False) != sim:
            continue
        if h["fw"] not in runs:
            order.append(h["fw"])
            runs[h["fw"]] = []
        runs[h["fw"]].append(h)
    out = []
    for fw in order:
        names = {k for h in runs[fw] for k in h["metrics"]}
        out.append({"fw": fw, "runs": len(runs[fw]), "started": runs[fw][-1]["started"],
                    "metrics": {k: matvarden.median([h["metrics"].get(k) for h in runs[fw]])
                                for k in names}})
    return out


def fmt(v, unit=""):
    if v is None:
        return "—"
    a = abs(v)
    s = f"{v:,.0f}" if a >= 100 or float(v).is_integer() else f"{v:.1f}" if a >= 10 else f"{v:.2f}" if a >= 1 else f"{v:.3f}"
    return s.replace(",", " ") + (f" {unit}" if unit else "")


MARK = {"worse": ("SÄMRE", "\033[31m"), "better": ("bättre", "\033[32m"), "same": ("", ""),
        "info": ("info", "\033[2m"), "new": ("ny", "\033[2m"), "gone": ("saknas", "\033[33m")}


def print_table(rows: list[dict], new: dict, old: dict) -> None:
    color = sys.stdout.isatty()
    print(f"\n{new['fw']} ({new['started']})  mot  {old['fw']} ({old['started']})\n")
    w = max(len(r["label"]) for r in rows) + 2
    group = None
    for r in rows:
        if r["group"] != group:
            group = r["group"]
            print(f"  {group}")
        label, c = MARK[r["verdict"]]
        ch = ""
        if r["delta"] and r["verdict"] != "same":
            ch = ("+" if r["delta"] > 0 else "") + fmt(r["delta"], r["unit"])
            if r["rel"] is not None:
                ch += f" ({r['rel'] * 100:+.0f} %)"
        line = (f"    {r['label']:<{w}}{fmt(r['old'], r['unit']):>14}  →{fmt(r['new'], r['unit']):>14}"
                f"  {ch:<22}{label}")
        print(f"{c}{line}\033[0m" if color and c else line)
    worse = [r for r in rows if r["verdict"] == "worse"]
    print(f"\n  {len(worse)} sämre, {sum(r['verdict'] == 'better' for r in rows)} bättre, "
          f"{sum(r['verdict'] == 'same' for r in rows)} oförändrade\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ny", help="körningen att döma: version eller katalog (standard: senaste)")
    ap.add_argument("--mot", default="version",
                    help="version (standard), senaste, en version som 1.9.0-rc4 eller en katalog")
    ap.add_argument("--sim", action="store_true", help="körningarna mot låtsaslampan")
    ap.add_argument("--lista", action="store_true", help="visa historiken och sluta")
    ap.add_argument("--resultat", default=str(RESULTS), help=argparse.SUPPRESS)
    ap.add_argument("--open", action="store_true", help="öppna HTML-sidan")
    args = ap.parse_args()

    results = Path(args.resultat)
    history = matvarden.load_history(results)
    if not history:
        print(f"Ingen historik i {results}. Kör testerna först.")
        return 2
    if args.lista:
        for h in (h for h in history if h.get("sim", False) == args.sim):
            c = h.get("count", {})
            print(f"{h['started']}  {h['fw']:<16} {h['verdict']:<10} "
                  f"{c.get('passed', 0)}/{c.get('passed', 0) + c.get('failed', 0)} godkända  "
                  f"{'sim ' if h.get('sim') else ''}{h.get('markers') or 'alla'}  {h['dir']}")
        return 0

    new = pick(history, args.ny, args.sim)
    if not new:
        print("Hittar ingen sådan körning. --lista visar vad som finns.")
        return 2
    old = matvarden.baseline_for(history, new, args.mot)
    if not old:
        print(f"Inget att jämföra {new['fw']} med ({args.mot}). --lista visar vad som finns.")
        return 2
    rows = matvarden.compare(new["metrics"], old["metrics"])
    print_table(rows, new, old)

    page = TEMPLATE.replace("/*__DATA__*/null", json.dumps({
        "new": new, "old": old, "rows": rows, "versions": per_version(history, args.sim),
        "defs": {k: matvarden.defn(k).__dict__ for k in matvarden.ordered(
            {k for v in per_version(history, args.sim) for k in v["metrics"]})},
    }, ensure_ascii=False).replace("</", "<\\/"))
    out = results / "jamforelse.html"
    out.write_text(page, encoding="utf-8")
    print(f"  {out}\n")
    if args.open:
        os.system(f"open '{out}'")
    return 1 if any(r["verdict"] == "worse" for r in rows) else 0


TEMPLATE = r"""<!doctype html>
<html lang="sv"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LövGlöd — jämförelse</title>
<style>
.viz-root{color-scheme:light;--page:#f9f9f7;--surface:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--muted:#898781;
  --grid:#e1e0d9;--ring:rgba(11,11,11,.10);--wash:rgba(11,11,11,.04);--s1:#2a78d6;--s2:#eb6834;
  --good:#0ca30c;--warn:#fab219;--serious:#ec835a;--crit:#d03b3b}
@media (prefers-color-scheme:dark){.viz-root{color-scheme:dark;--page:#0d0d0d;--surface:#1a1a19;--ink:#f0efec;
  --ink2:#c3c2b7;--muted:#898781;--grid:#2c2c2a;--ring:rgba(255,255,255,.10);--wash:rgba(255,255,255,.05);
  --s1:#3987e5;--s2:#d95926}}
*{box-sizing:border-box}html,body{margin:0}
.viz-root{background:var(--page);color:var(--ink);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;min-height:100vh}
.wrap{max-width:1180px;margin:0 auto;padding:28px 24px 64px}
h1{font-size:22px;margin:0;font-weight:600}h2{font-size:16px;margin:32px 0 12px;font-weight:600}
.sub{color:var(--ink2);margin-top:4px}.muted{color:var(--muted)}
.card{background:var(--surface);border:1px solid var(--ring);border-radius:10px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:12px;margin-top:20px}
.tile{padding:14px 16px}.tile .lbl{color:var(--ink2);font-size:12px}.tile .val{font-size:24px;font-weight:600}
table{border-collapse:collapse;width:100%}
th{font-size:12px;color:var(--muted);font-weight:500;text-align:left;padding:8px 10px;border-bottom:1px solid var(--grid)}
th.num,td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td{padding:8px 10px;border-top:1px solid var(--grid)}
tr.grp td{font-weight:600;padding-top:14px}
.st{display:inline-flex;align-items:center;gap:6px;font-size:12px;white-space:nowrap}
.st i{font-style:normal;width:16px;height:16px;border-radius:50%;display:grid;place-items:center;color:#fff;font-size:10px;font-weight:700}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
.mini{padding:10px 12px}.mini h3{font-size:13px;margin:0;font-weight:600}.mini .u{font-size:11px;color:var(--muted)}
.mini.worse{border-color:var(--serious)}
svg{display:block;width:100%;overflow:visible}svg text{fill:var(--muted);font-size:10px}
.tip{position:fixed;pointer-events:none;background:var(--surface);border:1px solid var(--ring);border-radius:8px;padding:6px 9px;font-size:12px;box-shadow:0 4px 18px rgba(0,0,0,.12);display:none;z-index:9}
.toolbar{display:flex;gap:8px;margin-bottom:10px}
button{font:inherit;font-size:12px;color:var(--ink);background:var(--surface);border:1px solid var(--ring);border-radius:6px;padding:4px 10px;cursor:pointer}
button.on{background:var(--wash);font-weight:600}
</style></head>
<body class="viz-root"><div class="wrap" id="app"></div><div class="tip" id="tip"></div>
<script>
const D = /*__DATA__*/null;
const NS = "http://www.w3.org/2000/svg";
function el(t, a, ...k) { const e = document.createElement(t); for (const [n, v] of Object.entries(a || {})) { if (n.startsWith("on")) e[n] = v; else e.setAttribute(n, v); }
  for (const c of k.flat()) if (c != null) e.append(c.nodeType ? c : document.createTextNode(String(c))); return e; }
function sv(t, a) { const e = document.createElementNS(NS, t); for (const [n, v] of Object.entries(a || {})) e.setAttribute(n, v); return e; }
function num(v, u) { if (v == null) return "—"; const a = Math.abs(v), d = a >= 100 || Number.isInteger(v) ? 0 : a >= 10 ? 1 : a >= 1 ? 2 : 3;
  return v.toLocaleString("sv-SE", {maximumFractionDigits: d}) + (u ? " " + u : ""); }
const VERD = {worse: ["Sämre", "var(--serious)", "↓"], better: ["Bättre", "var(--good)", "↑"], same: ["Oförändrat", "var(--muted)", "="],
  info: ["Bara info", "var(--muted)", "·"], new: ["Ny", "var(--muted)", "+"], gone: ["Saknas nu", "var(--warn)", "–"]};
const badge = v => { const [l, c, i] = VERD[v]; return el("span", {class: "st"}, el("i", {style: `background:${c}`}, i), l); };
const app = document.getElementById("app"), tip = document.getElementById("tip");
const rows = D.rows, worse = rows.filter(r => r.verdict === "worse");
app.append(el("h1", {}, `${D.new.fw} mot ${D.old.fw}`),
  el("div", {class: "sub"}, `${D.new.started} mot ${D.old.started} · ${D.versions.length} versioner i historiken`));
const tile = (l, v, c) => el("div", {class: "card tile"}, el("div", {class: "lbl"}, l), el("div", {class: "val", style: c ? `color:${c}` : ""}, v));
app.append(el("div", {class: "tiles"},
  tile("Sämre", String(worse.length), worse.length ? "var(--serious)" : null),
  tile("Bättre", String(rows.filter(r => r.verdict === "better").length)),
  tile("Oförändrade", String(rows.filter(r => r.verdict === "same").length)),
  tile("Körningens dom", D.new.verdict === "godkand" ? "Godkänd" : "Underkänd", D.new.verdict === "godkand" ? null : "var(--crit)")));

// ── kurvorna över versionerna ─────────────────────────────────────────
app.append(el("h2", {}, "Över versionerna"));
const V = D.versions, verdictOf = Object.fromEntries(rows.map(r => [r.name, r.verdict]));
let onlyWorse = false;
const grid = el("div", {class: "grid"});
const bar = el("div", {class: "toolbar"});
const bAll = el("button", {class: "on", onclick: () => { onlyWorse = false; draw(); }}, "Alla");
const bWorse = el("button", {onclick: () => { onlyWorse = true; draw(); }}, "Bara de som blivit sämre");
bar.append(bAll, bWorse);
app.append(bar, grid);
function mini(k) {
  const d = D.defs[k], pts = V.map((v, i) => ({i, v: v.metrics[k], fw: v.fw, n: v.runs})).filter(p => p.v != null);
  const card = el("div", {class: "card mini" + (verdictOf[k] === "worse" ? " worse" : "")},
    el("div", {style: "display:flex;justify-content:space-between;gap:8px"}, el("h3", {title: d.help || ""}, d.label), verdictOf[k] ? badge(verdictOf[k]) : null),
    el("div", {class: "u"}, (d.better === "lower" ? "lägre är bättre" : d.better === "higher" ? "högre är bättre" : "ingen riktning") + (d.unit ? " · " + d.unit : "")));
  const w = 240, h = 90, pl = 40, pr = 6, pt = 8, pb = 18;
  let lo = Math.min(...pts.map(p => p.v)), hi = Math.max(...pts.map(p => p.v));
  // Minst toleransen åt båda hållen: brus inom den ska se platt ut, inte som ett ras.
  const mid = (lo + hi) / 2, tol = Math.max(d.tol_abs || 0, (d.tol_rel || 0) * Math.abs(mid));
  if (hi - lo < 2 * tol) { lo = mid - tol; hi = mid + tol; }
  if (hi === lo) { hi += 1; lo -= 1; }
  const n = Math.max(1, V.length - 1), X = i => pl + i / n * (w - pl - pr), Y = v => pt + (1 - (v - lo) / (hi - lo)) * (h - pt - pb);
  const svg = sv("svg", {viewBox: `0 0 ${w} ${h}`});
  for (const v of [lo, hi]) { svg.append(sv("line", {x1: pl, x2: w - pr, y1: Y(v), y2: Y(v), stroke: "var(--grid)"}));
    const t = sv("text", {x: pl - 4, y: Y(v) + 3, "text-anchor": "end"}); t.textContent = num(v); svg.append(t); }
  const first = sv("text", {x: X(0), y: h - 4}); first.textContent = V[0].fw; svg.append(first);
  const last = sv("text", {x: X(V.length - 1), y: h - 4, "text-anchor": "end"}); last.textContent = V[V.length - 1].fw; svg.append(last);
  svg.append(sv("polyline", {points: pts.map(p => `${X(p.i)},${Y(p.v)}`).join(" "), fill: "none", stroke: "var(--s1)", "stroke-width": 2}));
  for (const p of pts) {
    const isNew = p.fw === D.new.fw, isOld = p.fw === D.old.fw;
    const c = sv("circle", {cx: X(p.i), cy: Y(p.v), r: isNew || isOld ? 4.5 : 3, fill: isNew ? "var(--s1)" : "var(--surface)",
      stroke: isOld ? "var(--s2)" : "var(--s1)", "stroke-width": 2});
    svg.append(c);
    const hit = sv("circle", {cx: X(p.i), cy: Y(p.v), r: 10, fill: "transparent"});
    hit.addEventListener("pointermove", e => { tip.style.display = "block"; tip.style.left = e.clientX + 12 + "px"; tip.style.top = e.clientY + 12 + "px";
      tip.textContent = `${p.fw}: ${num(p.v, d.unit)}${p.n > 1 ? ` (median av ${p.n} körningar)` : ""}`; });
    hit.addEventListener("pointerleave", () => tip.style.display = "none");
    svg.append(hit);
  }
  card.append(svg);
  return card;
}
function draw() {
  bAll.className = onlyWorse ? "" : "on"; bWorse.className = onlyWorse ? "on" : "";
  grid.replaceChildren(...Object.keys(D.defs).filter(k => !onlyWorse || verdictOf[k] === "worse").map(mini));
}
draw();
app.append(el("div", {class: "muted", style: "font-size:12px;margin-top:8px"},
  "Varje punkt är en version (medianen av dess körningar). Fylld punkt: ", D.new.fw, ". Orange ring: ", D.old.fw, "."));

// ── tabellen ──────────────────────────────────────────────────────────
app.append(el("h2", {}, "Alla mätvärden"));
const body = [];
let g = null;
for (const r of rows) {
  if (r.group !== g) { g = r.group; body.push(el("tr", {class: "grp"}, el("td", {colspan: 5}, g))); }
  const ch = !r.delta ? "" : (r.delta > 0 ? "+" : "") + num(r.delta, r.unit) + (r.rel != null ? ` (${r.rel > 0 ? "+" : ""}${(r.rel * 100).toFixed(0)} %)` : "");
  body.push(el("tr", {}, el("td", {title: r.help || ""}, r.label), el("td", {class: "num muted"}, num(r.old, r.unit)),
    el("td", {class: "num"}, num(r.new, r.unit)), el("td", {class: r.verdict === "worse" || r.verdict === "better" ? "num" : "num muted"}, ch), el("td", {}, badge(r.verdict))));
}
app.append(el("div", {class: "card", style: "padding:4px 14px 10px"}, el("table", {},
  el("thead", {}, el("tr", {}, el("th", {}, "Mätvärde"), el("th", {class: "num"}, D.old.fw), el("th", {class: "num"}, D.new.fw),
    el("th", {class: "num"}, "Ändring"), el("th", {}, "Bedömning"))), el("tbody", {}, ...body))));
app.append(el("p", {class: "muted", style: "font-size:12px"}, "Körningarna: ",
  el("a", {href: D.old.dir + "/rapport.html"}, D.old.fw), " · ", el("a", {href: D.new.dir + "/rapport.html"}, D.new.fw)));
</script></body></html>
"""

if __name__ == "__main__":
    sys.exit(main())
