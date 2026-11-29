"""Inspelade matcher genom lampans /push, med facit.

Återanvänder tools/spela_upp.py för att plocka ramarna ur lampa.jsonl, men
driver uppspelningen själv så att testet vet exakt när den är klar och kan
jämföra det lampan tände med vad som hände i matchen:

    vårt mål        → en "goal"-händelse
    motståndarmål   → en "sigh"-händelse
    vinst           → segerdans ("dance")

Facit räknas ur samma inspelning: den högsta ställningen strömmen eller
pollningen nådde. En ställning som går bakåt (omsändning, bortdömt mål) får
inte tända något nytt, och det är just det skyddet som provas.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import REPO
from .webb import Web

RECORDINGS = REPO / "mock" / "recordings"


def _spela_upp():
    spec = importlib.util.spec_from_file_location("spela_upp", REPO / "tools" / "spela_upp.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SP = _spela_upp()


@dataclass
class Facit:
    home: str
    away: str
    us_home: bool
    final: tuple[int, int]
    decided: bool             # slutsignalen finns med i inspelningen

    @property
    def ours(self) -> int:
        return self.final[0] if self.us_home else self.final[1]

    @property
    def theirs(self) -> int:
        return self.final[1] if self.us_home else self.final[0]

    @property
    def won(self) -> bool:
        return self.ours > self.theirs


def recordings() -> list[Path]:
    return sorted(p for p in RECORDINGS.iterdir() if p.is_dir())


def ensure_preprocessed(rec: Path) -> Path:
    """lampa.jsonl finns inte i alla inspelningar — gör den med forbehandla.py."""
    f = rec / "lampa.jsonl"
    if not f.exists():
        subprocess.run([sys.executable, str(REPO / "tools" / "forbehandla.py"), str(rec)],
                       check=True, capture_output=True)
    return f


def facit(head: dict, rows: list[dict], stream: str) -> Facit:
    best = (0, 0)
    decided = any(r.get("state") in ("decided", "GameEnded") for r in rows
                  if r["src"] in (stream, "poll"))
    for r in rows:
        if r["src"] not in (stream, "poll") or not r.get("score"):
            continue
        sc = tuple(r["score"])
        if sum(sc) > sum(best):
            best = sc
    return Facit(head.get("home", "?"), head.get("away", "?"), head.get("us") == "home", best,
                 decided)


def our_goal_times(head: dict, rows: list[dict], stream: str) -> list[str]:
    """Tiderna då Björklövens mål först syns i strömmen eller i pollningen."""
    us = 0 if head.get("us") == "home" else 1
    best, out = 0, []
    for r in rows:
        if r["src"] in (stream, "poll") and r.get("score") and r["score"][us] > best:
            best = r["score"][us]
            out.append(r["t"])
    return out


def play(web: Web, rec: Path, speed: float = 0.0, stream: str = "sse1", pace_s: float = 0.03,
         hold_s: float = 30.0, log=print, before_goal=None, after_goal=None) -> Facit:
    """Spelar upp hela matchen. speed 0 = så fort lampan hinner ta emot.

    before_goal() och after_goal(t_skickad) anropas runt varje sändning som
    innehåller ett Björklövenmål — så kan testet låta lampan landa först och
    sedan ta tiden till målet tänds."""
    head, rows = SP.load(ensure_preprocessed(rec))
    streams = sorted({r["src"] for r in rows if r["src"].startswith("sse")})
    if stream not in streams:
        if not streams:
            raise RuntimeError(f"{rec.name}: ingen SSE-ström i lampa.jsonl")
        stream = streams[0]
    boot, timeline = SP.plan(rows, stream, True, None, None)
    fac = facit(head, rows, stream)
    goals = our_goal_times(head, rows, stream) if (before_goal or after_goal) else []
    nxt = {"home": fac.home, "away": fac.away, "homeIsUs": fac.us_home,
           "text": f"{fac.home} – {fac.away} (testrigg)"}

    def push(frames, live=True):
        code, body = web.push({"next": nxt, "live": live, "frames": frames})
        if code != 200:
            raise RuntimeError(f"/push svarade {code}: {body[:120]}")

    push(boot)
    t_first = datetime.fromisoformat(timeline[0][0]) if timeline else None
    wall0 = time.monotonic()
    i = 0
    while i < len(timeline):
        t = timeline[i][0]
        if speed > 0:
            due = wall0 + (datetime.fromisoformat(t) - t_first).total_seconds() / speed
            # Långa uppehåll (pauserna) med hjärtslag, så att push-leasen
            # (PUSH_LEASE_MS) inte löper ut och lampan börjar hämta själv.
            while (wait := due - time.monotonic()) > 0:
                time.sleep(min(wait, 60))
                if due - time.monotonic() > 0:
                    push([])
        j = i + 1
        while j < len(timeline) and (datetime.fromisoformat(timeline[j][0])
                                     - datetime.fromisoformat(t)).total_seconds() < SP.BATCH_S:
            j += 1
        hit = False
        while goals and goals[0] <= timeline[j - 1][0]:
            goals.pop(0)
            hit = True
        if hit and before_goal:
            before_goal()
        t_send = time.time()
        push([f for e in timeline[i:j] for f in e[1]])
        if hit and after_goal:
            after_goal(t_send)
        if speed == 0:
            time.sleep(pace_s)
        i = j
    log(f"  {rec.name}: {len(timeline)} ramar skickade, facit {fac.final[0]}–{fac.final[1]}")
    # Matchfönstret hålls öppet så att tv-fördröjningen och segerdansen hinner.
    end = time.monotonic() + hold_s
    while time.monotonic() < end:
        time.sleep(min(20, max(0.1, end - time.monotonic())))
        push([])
    push([], live=False)
    return fac
