#!/usr/bin/env python3
"""Långkörning: lampan i vanlig drift i dygn, med en #status i minuten.

    uv run python soak.py --timmar 72
    uv run python soak.py --timmar 72 --plugg-var 6 --match-var 8 --webb-var 1

Ett fel är inte bara en krasch. Det som fäller en flotta efter några veckor är
det som sakta blir sämre: heapen som krymper, det största blocket som
fragmenteras, stacken som kryper mot kanten. Därför räknas lutningen på
kurvorna, inte bara det lägsta värdet.

Valfria påfrestningar under tiden:
    --plugg-var H   strömavbrott var H:e timme (smarta pluggen)
    --match-var H   en inspelad match genom /push var H:e timme, i fart 1
    --webb-var H    en minut av webbanrop var H:e timme

Allt hamnar i resultat/<tid>-soak/: rapport.html och session.json (samma
rapport som pytest-körningarna), status.jsonl och serie.log.
Ctrl-C avslutar och skriver rapporten för det som hunnit gå.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rigg import config, halsa, plugg, rapport, replay  # noqa: E402
from rigg.lampa import Lamp, find_port  # noqa: E402
from rigg.webb import Web  # noqa: E402

RIGG = Path(__file__).resolve().parent
def slope_per_hour(pts: list[tuple[float, float]]) -> float:
    if len(pts) < 10:
        return 0.0
    xs = [p[0] / 3600 for p in pts]
    ys = [p[1] for p in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0


def report(out: Path, rows: list[dict], lamp: Lamp, t_start: float, cfg, actions: list[dict],
           events: list[dict], fw: str, results: Path | None = None) -> list[str]:
    """Skriver rapporten i testriggens vanliga format. Varje påfrestning blir
    ett test i tidslinjen; domen över kurvorna blir ett sista test."""
    fails: list[str] = []
    abnormal = [r for r in rows if r.get("reset") not in ("poweron", "sw")]
    if abnormal:
        fails.append(f"onormal omstart: {abnormal[0].get('reset')} ({abnormal[0].get('resetText')})")
    # Lutningen räknas efter sista uppstarten — en omstart nollställer heapen.
    boots = [b.t for b in lamp.boots_since(t_start)]
    last_boot = max([t_start] + boots)
    notes = []
    for key, title in (("heap", "Ledig heap"), ("heapBlock", "Största block")):
        tail = [(r["_t"] - last_boot, r[key]) for r in rows if r["_t"] >= last_boot and key in r]
        sl = slope_per_hour(tail)
        hours = (tail[-1][0] - tail[0][0]) / 3600 if len(tail) > 1 else 0
        notes.append(f"{title}: {sl:+.0f} B/h över {hours:.1f} h")
        if hours >= 6 and sl < -200:
            fails.append(f"{title} sjunker {sl:.0f} B/h över {hours:.0f} h — läcka?")
    if rows:
        fails += halsa.problems(rows[-1], cfg)
    t_end = rows[-1]["_t"] if rows else time.time()
    tests = [{"id": f"soak::{a['name']}", "name": f"soak::{a['name']}", "group": "soak",
              "outcome": "failed" if a.get("error") else "passed", "t0": a["t0"], "t1": a["t1"],
              "notes": [], "images": [], "message": a.get("error", ""), "longrepr": "",
              "expect_restart": a["name"].startswith("strömavbrott"), "expect_low_heap": False}
             for a in actions]
    tests.append({"id": "soak::kurvorna", "name": "soak::kurvorna", "group": "soak",
                  "outcome": "failed" if fails else "passed", "t0": t_end, "t1": t_end,
                  "notes": notes, "images": [], "message": "; ".join(fails), "longrepr": "\n".join(fails),
                  "expect_restart": False, "expect_low_heap": False})
    rapport.write(out, {
        "meta": {"fw": fw, "started": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t_start)),
                 "ended": time.strftime("%Y-%m-%d %H:%M:%S"), "args": " ".join(sys.argv),
                 "markers": "soak"},
        "limits": dict(cfg.granser),
        "samples": [rapport.sample(r, r["_t"]) for r in rows],
        "events": sorted(rapport.lamp_events(lamp) + events, key=lambda e: e["t"]),
        "tests": tests,
    }, results=results)
    # Oväntade omstarter och krascher dömer rapporten; terminalen ska säga samma sak.
    sm = rapport.summary(json.loads((out / "session.json").read_text()))
    if sm["unexpected_boots"]:
        fails.insert(0, f"{sm['unexpected_boots']} oväntade omstarter")
    fails += [f"{a['name']} misslyckades: {a['error']}" for a in actions if a.get("error")]
    return fails


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--timmar", type=float, default=72)
    ap.add_argument("--intervall", type=float, default=60, help="sekunder mellan mätningarna")
    ap.add_argument("--plugg-var", type=float, default=0, metavar="H")
    ap.add_argument("--match-var", type=float, default=0, metavar="H")
    ap.add_argument("--webb-var", type=float, default=0, metavar="H")
    ap.add_argument("--port", default=None)
    ap.add_argument("--rigg", default=None)
    args = ap.parse_args()

    cfg = config.load(Path(args.rigg) if args.rigg else None)
    results = RIGG / "resultat"
    out = results / "_pagar" / (time.strftime("%Y%m%d-%H%M%S") + "-soak")
    out.mkdir(parents=True)
    lamp = Lamp(args.port or find_port(cfg.port), out / "serie.log")
    lamp.enable_test()
    s = lamp.status()
    # Som pytest-körningarna: under versionen som provas, resultat/<fw>/<tid>-soak/.
    # Loggfilen är redan öppen; en flytt inom samma disk tar den med sig.
    final = results / s["fw"] / out.name
    final.parent.mkdir(parents=True, exist_ok=True)
    out.rename(final)
    out = final
    web = Web(cfg.ip or s["ip"])
    events: list[dict] = []
    plug = plugg.make(cfg.plugg_typ, cfg.plugg_adress, cfg.plugg_entitet) if args.plugg_var else None
    if plug:
        plug = plugg.Logged(plug, events)
    print(f"Soak mot {s['fw']} i {args.timmar:g} h. Rapport: {out / 'rapport.html'}")

    t_start = time.time()
    end = t_start + args.timmar * 3600
    rows: list[dict] = []
    actions: list[dict] = []
    due = {"plugg": t_start + args.plugg_var * 3600, "match": t_start + args.match_var * 3600,
           "webb": t_start + args.webb_var * 3600}
    busy = threading.Event()

    def background(name, fn):
        def run():
            busy.set()
            a = {"name": name, "t0": time.time()}
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                a["error"] = str(e)[:300]
            finally:
                a["t1"] = time.time()
                actions.append(a)
                busy.clear()
        threading.Thread(target=run, daemon=True).start()

    def a_match():
        rec = random.choice(replay.recordings())
        before = lamp.settings()["dbgpush"]
        web.settings(dbgpush="1")
        try:
            replay.play(web, rec, speed=1.0, hold_s=120)
        finally:
            web.settings(dbgpush="1" if before else "0")

    def a_web():
        end_w = time.time() + 60
        while time.time() < end_w:
            for p in ("/", "/debug", "/ljus"):
                try:
                    web.get(p, timeout=10)
                except Exception:  # noqa: BLE001
                    pass

    try:
        with open(out / "status.jsonl", "a") as fh:
            while time.time() < end:
                r = lamp.try_cmd("status", timeout=5)
                if r:
                    r["_t"] = time.time()
                    rows.append(r)
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                    fh.flush()
                    print(f"\r{(r['_t'] - t_start) / 3600:6.2f} h  heap {r['heap']:>6}  block "
                          f"{r['heapBlock']:>6}  stack {r['stackLed']}/{r['stackLoop']}  "
                          f"omstarter {len(lamp.boots_since(t_start))}  {r['state'][:30]:<30}",
                          end="", flush=True)
                now = time.time()
                if not busy.is_set():
                    if plug and now >= due["plugg"]:
                        due["plugg"] = now + args.plugg_var * 3600
                        background("strömavbrott 5 s", lambda: plug.cycle(5))
                    elif args.match_var and now >= due["match"]:
                        due["match"] = now + args.match_var * 3600
                        background("inspelad match", a_match)
                    elif args.webb_var and now >= due["webb"]:
                        due["webb"] = now + args.webb_var * 3600
                        background("webbflod 60 s", a_web)
                time.sleep(args.intervall)
    except KeyboardInterrupt:
        print("\nAvbruten — skriver rapporten för det som hunnit gå.")
    finally:
        fails = report(out, rows, lamp, t_start, cfg, actions, events, s.get("fw", "?"), results)
        lamp.want_test = False
        lamp.try_cmd("test off")
        lamp.close()
    print(f"\n{'GODKÄND' if not fails else 'UNDERKÄND'}: {out / 'rapport.html'}")
    for f in fails:
        print("  · " + f)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
