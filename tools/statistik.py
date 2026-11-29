#!/usr/bin/env python3
"""
Matchstatistik i terminalen: ställning, skott, räddningar, tekningar,
utvisningar, målen med assist och spelarnas siffror. Följer en match live
eller visar en inspelning från mock/recordings/.

    python3 tools/statistik.py                         # Björklövens match i dag, live
    python3 tools/statistik.py mwtzjf68g1              # en viss match, live
    python3 tools/statistik.py mock/recordings/2026-10-03-LHC-IFB
    python3 tools/statistik.py mock/recordings/2026-10-03-LHC-IFB --fart 60
    python3 tools/statistik.py mwtzjf68g1 --text       # skriv ut och avsluta, ingen TUI

Live läses samma SSE-ström som lampan (via tools/live.py). Klubbsajtens
play-by-play, game-overview, team-stats och player-stats hämtas var 30:e
sekund vid sidan av, så att allt från före starten kommer med och siffrorna
inte fastnar när strömmen släpar.

En inspelning är en mapp med sse1.jsonl(.gz) eller en sådan fil direkt, även
en --logg-fil från live.py. Utan --fart visas slutläget; med --fart spelas
ramarna upp i den takten (60 = en minut per sekund).

Det som ändras lyser gult i tio sekunder: ställningen, lagens siffror,
målvakterna, spelarnas rutor och nya händelser (●). Raden Nytt överst visar
de senaste ändringarna i klartext, vilken vy som än är vald.

Tangenter:
    1 2 3  Tab     översikt, spelare, händelser
    ↑ ↓ j k        rulla      PgUp PgDn  en sida
    s              visa skotten bland händelserna
    mellanslag     pausa uppspelningen     + -  dubbla/halvera farten
    q              avsluta

Inga beroenden utanför Pythons standardbibliotek.
"""

from __future__ import annotations

import argparse
import curses
import gzip
import json
import locale
import sys
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live  # noqa: E402 — samma SSE-klient och matchval som live.py

CLUB = "https://www.bjorkloven.com/api/gameday"
POLL_S = 30

OFFENCES = {
    "TRIP": "fällning", "HOLD": "fasthållning", "INTRF": "obstruktion", "HOOK": "hakning",
    "SLASH": "slashing", "CROSS": "crosscheck", "DELAY": "fördröjning", "ROUGH": "ruffighet",
    "HI-ST": "hög klubba", "IL-HEAD": "tackling mot huvudet", "KNEE": "knätackling",
    "TOO-M": "för många på isen", "P-SHOT": "straffslag", "BOARD": "boarding",
    "CHARG": "charging", "ELBOW": "armbåge", "UN-SP": "osportsligt", "FIGHT": "slagsmål",
    "ROUGH-H": "ruffighet", "INTRF-G": "obstruktion mot målvakt", "HOLD-S": "hålla klubba",
    "CHECK-B": "tackling bakifrån", "BUTT": "skallning", "SPEAR": "spearing",
}
GOAL_STATUS = {"EQ": "", "PP1": "PP", "PP2": "PP 5–3", "SH1": "SH", "SH2": "SH", "PS": "straff"}


def offence(code: str) -> str:
    return OFFENCES.get(code, code.lower() if code else "")


def num(v: object) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fmt_num(v: float | None, pct: bool = False) -> str:
    if v is None:
        return "–"
    if pct:
        return f"{v * 100:.1f} %"
    return str(int(v)) if v == int(v) else f"{v:.1f}"


def player_name(p: dict | None) -> str:
    if not p:
        return ""
    return f"{p.get('firstName', '')} {p.get('familyName', '')}".strip()


def short_name(p: dict | None) -> str:
    if not p:
        return ""
    first = p.get("firstName", "")
    return f"{first[:1]}. {p.get('familyName', '')}".strip(". ") if first else p.get("familyName", "")


def clock_key(e: dict) -> tuple[int, str]:
    return (int(e.get("period") or 0), str(e.get("time") or ""))


# ─────────────────────────────────────────────────────────────────────────────
#  Matchen, byggd ur ramarna
# ─────────────────────────────────────────────────────────────────────────────
class Match:
    def __init__(self) -> None:
        self.teams = {"home": {"code": "", "name": ""}, "away": {"code": "", "name": ""}}
        self.arena = ""
        self.attendance = 0
        self.start = ""
        self.events: dict[int, dict] = {}            # eventId → senaste revisionen
        self.team_stats: dict[str, dict[int, dict[str, object]]] = {"home": {}, "away": {}}
        self.players: dict[str, dict] = {}           # playerId → playerStatistics
        self.periods: dict[int, dict] = {}
        self.overview: dict = {}
        self.clock = ""
        self.live_state = ""
        self.last_rx = 0.0
        self.frames = 0
        self.version = 0
        self.first_seen: dict[int, float] = {}       # eventId → när händelsen kom hit första gången
        self.t_data = 0.0                            # när det första datat kom

    def touch(self) -> None:
        self.t_data = self.t_data or time.time()
        self.version += 1

    # Ramar ────────────────────────────────────────────────────────────────
    def feed(self, kind: str, body: dict, rx: float) -> None:
        self.frames += 1
        self.last_rx = max(self.last_rx, rx)
        if kind == "liveEvent":
            self.add_event(body)
        elif kind == "teamStatistics":
            place = body.get("place")
            if place in self.team_stats:
                self.set_team(place, body.get("teamCode") or body.get("teamId"), body.get("teamName"))
                for s in body.get("statistics") or []:
                    self.team_stats[place][int(s.get("period") or 0)] = {
                        c["caption"]: c.get("value") for c in s.get("parsedTotalStatistics") or []}
        elif kind == "playerStatistics":
            if body.get("playerId") is not None:
                self.players[str(body["playerId"])] = body
        elif kind == "gameTime":
            self.clock = f"P{body.get('period', '?')} {body.get('periodTime', '')}"
        elif kind == "gamePeriod":
            self.periods[int(body.get("period") or 0)] = body
        elif kind == "liveState":
            self.live_state = str(body.get("liveState", ""))
        elif kind == "gameOverview":
            self.set_overview(body)
        self.touch()

    def add_event(self, e: dict) -> None:
        try:
            eid = int(e["eventId"])
        except (KeyError, TypeError, ValueError):
            return
        old = self.events.get(eid)
        if old and (old.get("revision") or 0) > (e.get("revision") or 0):
            return
        self.first_seen.setdefault(eid, time.time())
        self.events[eid] = e
        for place in ("home", "away"):
            t = e.get(f"{place}Team") or {}
            self.set_team(place, t.get("teamCode") or t.get("teamId"), t.get("teamName"))
        self.arena = e.get("arena") or self.arena
        self.attendance = e.get("attendance") or self.attendance
        self.start = e.get("startDateAndTime") or self.start
        if e.get("type") == "period":
            self.periods[int(e.get("period") or 0)] = e
        self.touch()

    def load_team_stats(self, d: dict) -> None:
        """team-stats från klubbsajten: samma innehåll som teamStatistics, men key i stället för caption."""
        for place in ("home", "away"):
            t = d.get(place) or {}
            self.set_team(place, t.get("teamId"), t.get("teamName"))
            for s in t.get("statistics") or []:
                self.team_stats[place][int(s.get("period") or 0)] = {
                    c.get("key") or c.get("caption"): c.get("value") for c in s.get("parsedTotalStatistics") or []}
        self.touch()

    def load_player_stats(self, d: dict) -> None:
        """player-stats från klubbsajten, omgjord till samma form som playerStatistics i strömmen."""
        for rows_key, names_key, gk in (("stats", "players", False), ("gkStats", "goalkeepers", True)):
            for side, place in (("homeTeamValue", "home"), ("awayTeamValue", "away")):
                names = (d.get(names_key) or {}).get(side) or {}
                for r in (d.get(rows_key) or {}).get(side) or []:
                    info = r.get("info") or {}
                    if info.get("period", 0) != 0:
                        continue
                    pid = str(info.get("playerId"))
                    n = names.get(pid) or {}
                    skip = ("NR", "POS", "LINE", "info")
                    self.players[pid] = {
                        "playerId": pid, "team": place, "playerType": "goalkeeper" if gk else "player",
                        "playerInfo": {"firstName": n.get("firstName", ""), "familyName": n.get("lastName", ""),
                                       "jerseyToday": str(r.get("NR", "")),
                                       "lineup": {"position": r.get("POS", ""), "lineNumber": r.get("LINE"),
                                                  "starts": r.get("LINE") == 1}},
                        "statistics": {k: str(v) for k, v in r.items() if k not in skip},
                    }
        self.touch()

    def set_team(self, place: str, code: str | None, name: str | None) -> None:
        if code:
            self.teams[place]["code"] = code.replace(" Herr", "")
        if name:
            self.teams[place]["name"] = name

    def set_overview(self, o: dict) -> None:
        self.overview = o
        for place in ("home", "away"):
            t = o.get(f"{place}Team") or {}
            self.set_team(place, t.get("teamId"), t.get("teamName"))
        t = o.get("time") or {}
        if t.get("period"):
            self.clock = f"P{t['period']} {t.get('periodTime', '')}"
        self.version += 1

    # Härledda värden ──────────────────────────────────────────────────────
    def latest_event(self) -> dict | None:
        evs = [e for e in self.events.values() if e.get("updatedTime")]
        return max(evs, key=lambda e: e["updatedTime"]) if evs else None

    def score(self) -> tuple[int, int] | None:
        best = None
        e = self.latest_event()
        if e:
            h, a = (e.get("homeTeam") or {}).get("score"), (e.get("awayTeam") or {}).get("score")
            if h is not None and a is not None:
                best = (int(h), int(a))
        goals = self.goals()
        if goals:
            g = goals[-1]
            gs = (int(g.get("homeGoals", 0)), int(g.get("awayGoals", 0)))
            if best is None or sum(gs) > sum(best):
                best = gs
        o = self.overview
        if o.get("homeGoals") is not None and o.get("awayGoals") is not None:
            os_ = (int(o["homeGoals"]), int(o["awayGoals"]))
            if best is None or sum(os_) > sum(best):    # game-overview går ibland bakåt
                best = os_
        return best

    def state(self) -> str:
        e = self.latest_event()
        ov = self.overview.get("state", "")
        if ov in ("GameEnded",) or not e:
            return ov or self.live_state
        return e.get("gameState") or ov

    def of_type(self, *types: str) -> list[dict]:
        return sorted((e for e in self.events.values() if e.get("type") in types), key=clock_key)

    def goals(self) -> list[dict]:
        return self.of_type("goal")

    def stat(self, place: str, caption: str, period: int = 0) -> float | None:
        return num(self.team_stats[place].get(period, {}).get(caption))

    def shots_by_period(self, place: str) -> dict[int, int]:
        """Skott på mål per period ur teamStatistics. Utan den räknas skottförsöken
        ur händelserna; shot-händelserna är alla försök, inte bara skott på mål."""
        per = {p: int(v) for p in self.team_stats[place] if p
               for v in [num(self.team_stats[place][p].get("SOG"))] if v is not None}
        if per:
            return per
        for e in self.of_type("shot", "goal"):
            if (e.get("eventTeam") or {}).get("place") == place:
                p = int(e.get("period") or 0)
                per[p] = per.get(p, 0) + 1
        return per

    def roster(self, place: str, goalies: bool) -> list[dict]:
        rows = [p for p in self.players.values()
                if p.get("team") == place and (p.get("playerType") == "goalkeeper") == goalies]
        if goalies:
            return sorted(rows, key=lambda p: -(num(p["statistics"].get("SOGA")) or 0))

        def key(p: dict) -> tuple:
            s = p.get("statistics") or {}
            return (-(num(s.get("TP")) or 0), -(num(s.get("G")) or 0), -(num(s.get("SOG")) or 0),
                    -toi_s(s.get("TOI")))
        return sorted(rows, key=key)

    def code(self, place: str) -> str:
        return self.teams[place]["code"] or ("Hemma" if place == "home" else "Borta")


def save_pct(s: dict) -> str:
    """Räddningsprocent ur SVS/SOGA; SVS% kommer ibland avrundat till 0 eller 1."""
    shots, saves = num(s.get("SOGA")), num(s.get("SVS"))
    return fmt_num(saves / shots, True) if shots and saves is not None else "–"


def toi_s(v: object) -> int:
    try:
        m, s = str(v).split(":")
        return int(m) * 60 + int(s)
    except ValueError:
        return 0


# ─────────────────────────────────────────────────────────────────────────────
#  Källor: live eller inspelning
# ─────────────────────────────────────────────────────────────────────────────
class LiveSource:
    def __init__(self, uuid: str, label: str, match: Match, lock: threading.Lock) -> None:
        self.uuid, self.label, self.m, self.lock = uuid, label, match, lock
        self.st = live.State(game_uuid=uuid, label=label)
        self.stream = live.Stream(self.st, lock, None)
        self.stream.on_frame = self.on_frame
        self.poll_err = ""
        self.stop = threading.Event()

    def start(self) -> None:
        self.stream.start()
        threading.Thread(target=self.poll_loop, daemon=True).start()

    def on_frame(self, f: live.Frame) -> None:
        body = f.data.get(f.kind) if isinstance(f.data, dict) else None
        if isinstance(body, dict) and f.game_uuid in ("", self.uuid):
            with self.lock:
                self.m.feed(f.kind, body, f.rx)

    def poll_once(self) -> None:
        try:
            pbp = live.http_json(f"{CLUB}/play-by-play/{self.uuid}")
            ov = live.http_json(f"{CLUB}/game-overview/{self.uuid}")
            ts = live.http_json(f"{CLUB}/team-stats/{self.uuid}")
            ps = live.http_json(f"{CLUB}/player-stats/{self.uuid}")
            with self.lock:
                for e in pbp if isinstance(pbp, list) else []:
                    self.m.add_event(e)
                if isinstance(ov, dict):
                    self.m.set_overview(ov)
                if isinstance(ts, dict):
                    self.m.load_team_stats(ts)
                if isinstance(ps, dict):
                    self.m.load_player_stats(ps)
            self.poll_err = ""
        except Exception as e:  # noqa: BLE001 — försöker igen nästa varv
            self.poll_err = f"{type(e).__name__}: {e}"[:60]

    def poll_loop(self) -> None:
        while not self.stop.is_set():
            self.poll_once()
            self.stop.wait(POLL_S)

    def status(self) -> str:
        with self.lock:
            st = self.st
            age = f"{time.time() - st.last_rx:.0f} s sedan" if st.last_rx else "–"
            s = f"live · ström {st.status} · {st.total_frames} ramar · senaste {age}"
        if self.poll_err:
            s += f" · play-by-play: {self.poll_err}"
        return s

    def close(self) -> None:
        self.stop.set()
        self.stream.stop.set()
        self.stream.reconnect()


def recording_file(arg: str) -> Path | None:
    p = Path(arg)
    if p.is_dir():
        for name in ("sse1.jsonl.gz", "sse1.jsonl"):
            if (p / name).exists():
                return p / name
        raise SystemExit(f"Ingen sse1.jsonl(.gz) i {p}")
    return p if p.is_file() else None


def read_frames(path: Path) -> list[tuple[float, str, dict]]:
    opener = gzip.open if path.suffix == ".gz" else open
    frames = []
    with opener(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            try:
                row = json.loads(line)
                rx = datetime.fromisoformat(row["rx"]).timestamp()
            except (ValueError, KeyError):
                continue
            d = row.get("data")
            if isinstance(d, str):
                try:
                    d = json.loads(d)
                except json.JSONDecodeError:
                    continue
            if isinstance(d, dict) and len(d) == 1:
                kind, body = next(iter(d.items()))
                if isinstance(body, dict):
                    frames.append((rx, kind, body))
    return frames


class ReplaySource:
    def __init__(self, path: Path, match: Match, lock: threading.Lock, speed: float) -> None:
        self.path, self.m, self.lock, self.speed = path, match, lock, speed
        self.frames = read_frames(path)
        self.i = 0
        self.paused = False
        self.t = self.frames[0][0] if self.frames else 0.0
        self.label = path.parent.name if path.name.startswith("sse") else path.name

    def start(self) -> None:
        if not self.speed:
            self.advance(float("inf"))
        else:
            threading.Thread(target=self.loop, daemon=True).start()

    def advance(self, until: float) -> None:
        with self.lock:
            while self.i < len(self.frames) and self.frames[self.i][0] <= until:
                rx, kind, body = self.frames[self.i]
                self.m.feed(kind, body, rx)
                self.i += 1
            if self.i < len(self.frames) or until != float("inf"):
                self.t = min(until, self.frames[-1][0]) if self.frames else 0.0

    def loop(self) -> None:
        last = time.time()
        while self.i < len(self.frames):
            time.sleep(0.1)
            now = time.time()
            if not self.paused:
                self.t += (now - last) * self.speed
                self.advance(self.t)
            last = now

    def status(self) -> str:
        if not self.frames:
            return f"inspelning {self.label} · inga ramar"
        done = self.i >= len(self.frames)
        s = f"inspelning {self.label} · {self.i}/{len(self.frames)} ramar"
        if self.speed:
            s += f" · {datetime.fromtimestamp(self.t):%H:%M:%S} · {self.speed:g}×"
            s += " · klar" if done else (" · paus" if self.paused else "")
        return s

    def close(self) -> None:
        pass


# ─────────────────────────────────────────────────────────────────────────────
#  Rader att visa. En rad är en lista av (text, stil); stilarna mappas till
#  curses-attribut i TUI:t och ignoreras i textläget.
# ─────────────────────────────────────────────────────────────────────────────
Line = list[tuple[str, str]]

FLASH_S = 10          # så länge ett ändrat värde lyser


class Changes:
    """Minns vad som visades förra varvet, så att det som ändrats kan lysa upp
    och hamna i Nytt-raden. Alla vyer ritas varje varv, även de som inte syns,
    så att ändringar märks i samma stund som de kommer."""

    def __init__(self, clock=lambda: datetime.now().strftime("%H:%M:%S")) -> None:
        self.clock = clock
        self.prev: dict[str, tuple[object, str]] = {}
        self.when: dict[str, float] = {}
        self.ticked: set[int] = set()
        self.ticker: deque = deque(maxlen=30)     # (time.time(), text), nyast först
        self.primed_at = 0.0                      # första varvet som hade data att visa

    def prime(self, m: "Match") -> None:
        if m.t_data and not self.primed_at:
            self.primed_at = time.time()

    def style(self, key: str, raw: object, base: str, label: str | None = None,
              shown: str | None = None) -> str:
        now = time.time()
        shown = str(raw) if shown is None else shown
        old = self.prev.get(key)
        if raw not in (None, "") and old is not None and old[0] not in (None, "") and old[0] != raw:
            self.when[key] = now
            if label:
                self.ticker.appendleft((now, f"{self.clock()}  {label} {old[1]} → {shown}"))
        self.prev[key] = (raw, shown)
        return "new" if now - self.when.get(key, 0) < FLASH_S else base

    def event(self, m: "Match", e: dict, line: Line, whole: bool = False) -> Line:
        seen = m.first_seen.get(int(e.get("eventId", -1)), 0)
        if not self.primed_at or seen <= self.primed_at:   # fanns redan när TUI:t först visade data
            return line
        eid = int(e["eventId"])
        if eid not in self.ticked:
            self.ticked.add(eid)
            self.ticker.appendleft((seen, f"{self.clock()}  " + " ".join("".join(t for t, _ in line).split())))
        if time.time() - seen >= FLASH_S:
            return line
        first, *rest = line
        return [("● " + first[0][2:], "new")] + [(t, "new" if whole else st) for t, st in rest]


class NoChanges(Changes):
    """Textläget: inget lyser."""

    def style(self, key, raw, base, label=None, shown=None) -> str:
        return base

    def event(self, m, e, line, whole=False) -> Line:
        return line

    def prime(self, m) -> None:
        pass


TEAM_ROWS = [
    # (caption, etikett, procent)
    ("SOG", "Skott på mål", False),
    ("SPG", "Skott utanför", False),
    ("SiBk", "Skott som blockerades", False),
    ("Saves", "Räddningar", False),
    ("FOW", "Vunna tekningar", False),
    ("Hits", "Tacklingar", False),
    ("BkS", "Blockerade skott", False),
    ("PIM", "Utvisningsminuter", False),
    ("PPSOG", "Skott i powerplay", False),
]


def team_style(m: Match, place: str) -> str:
    return "ifb" if m.code(place) == live.TEAM_CODE else "opp"


def bar(h: float, a: float, width: int) -> tuple[str, str]:
    if h + a <= 0:
        return "·" * (width // 2), "·" * (width - width // 2)
    n = round(width * h / (h + a))
    return "█" * n, "▒" * (width - n)


def header_lines(m: Match, status: str, hl: Changes | None = None) -> list[Line]:
    hl = hl or NoChanges()
    sc = m.score()
    h, a = m.code("home"), m.code("away")
    score = f"{sc[0]} – {sc[1]}" if sc else "– –"
    state = {"NotStarted": "inte börjat", "Ongoing": "pågår", "Intermission": "paus",
             "PeriodBreak": "paus", "GameEnded": "slut", "OverTime": "förlängning",
             "Overtime": "förlängning", "ShootOut": "straffar"}.get(m.state(), m.state() or "")
    extra = " · ".join(x for x in (m.arena, f"{m.attendance} åskådare" if m.attendance else "",
                                    m.start.replace("T", " ")[:16]) if x)
    score_st = hl.style("score", sc, "bold", "Ställning", score)
    state_st = hl.style("state", state, "dim" if state != "pågår" else "live", "Läge", state)
    lines = [
        [(f"  {h} ", team_style(m, "home")), (score, score_st), (f" {a}  ", team_style(m, "away")),
         (f"  {state}", state_st), (f"  {m.clock}", "dim" if state != "pågår" else "live")],
        [(f"  {m.teams['home']['name']} – {m.teams['away']['name']}   {extra}", "dim")],
        [(f"  {status}", "dim")],
    ]
    if not isinstance(hl, NoChanges):
        news: Line = [("  Nytt  ", "head")]
        if not hl.ticker:
            news.append(("inget än", "dim"))
        for i, (t, text) in enumerate(list(hl.ticker)[:4]):
            news.append(("   ·   " if i else "", "dim"))
            news.append((text, "new" if time.time() - t < FLASH_S else ("bold" if i == 0 else "dim")))
        lines.append(news)
    return lines


def overview_lines(m: Match, width: int, hl: Changes | None = None) -> list[Line]:
    hl = hl or NoChanges()
    out: list[Line] = []
    hs, as_ = team_style(m, "home"), team_style(m, "away")
    label_w = 24
    bw = max(10, min(40, width - label_w - 20))
    hc, ac = m.code("home"), m.code("away")
    out.append([(f"  {'':<{label_w}}{hc:>7}  {'':<{bw}}  {ac:<6}", "head")])

    def row(label: str, hv: float | None, av: float | None, pct: bool = False, txt: tuple | None = None,
            raw: tuple | None = None):
        ht, at = txt or (fmt_num(hv, pct), fmt_num(av, pct))
        hb, ab = bar(hv or 0, av or 0, bw)
        hr, ar = raw or (ht if hv is not None else None, at if av is not None else None)
        h_st = hl.style(f"t:{label}:h", hr, hs, f"{label} {hc}", ht)
        a_st = hl.style(f"t:{label}:a", ar, as_, f"{label} {ac}", at)
        out.append([(f"  {label:<{label_w}}", "new" if "new" in (h_st, a_st) else ""),
                    (f"{ht:>7}", h_st), ("  ", ""), (hb, hs), (ab, as_), ("  ", ""), (f"{at:<6}", a_st)])

    sc = m.score()
    if sc:
        row("Mål", sc[0], sc[1])
    sog = (m.stat("home", "SOG"), m.stat("away", "SOG"))
    attempts = [sum(v for v in (m.stat(p, "SOG"), m.stat(p, "SPG"), m.stat(p, "SiBk")) if v is not None)
                for p in ("home", "away")]
    if any(attempts):
        row("Skottförsök", *attempts)
    for cap, label, pct in TEAM_ROWS:
        hv, av = m.stat("home", cap), m.stat("away", cap)
        if hv is None and av is None:
            if cap == "SOG" and sog == (None, None):
                per = (m.shots_by_period("home"), m.shots_by_period("away"))
                if any(per):
                    row("Skottförsök (händelser)", sum(per[0].values()), sum(per[1].values()))
            continue
        if cap == "FOW" and hv is not None and av is not None and hv + av:
            # lyser på antalet vunna, inte procenten, så att bara lagets som vann tekningen lyser
            row(label, hv, av, txt=(f"{hv / (hv + av) * 100:.0f} %", f"{av / (hv + av) * 100:.0f} %"),
                raw=(hv, av))
            continue
        row(label, hv, av, pct)
        if cap == "Saves":
            # SavesPerShot kommer avrundat till 0 eller 1, så procenten räknas här
            pct_ = [sv / sh if sv is not None and sh else None
                    for sv, sh in ((hv, m.stat("away", "SOG")), (av, m.stat("home", "SOG")))]
            if any(v is not None for v in pct_):
                row("Räddningsprocent", *pct_, pct=True)
    pp = [(m.stat(p, "PPG"), m.stat(p, "NumPP")) for p in ("home", "away")]
    if any(n is not None for _, n in pp):
        row("Powerplay (mål/lägen)", pp[0][1], pp[1][1],
            txt=tuple(f"{fmt_num(g)}/{fmt_num(n)}" for g, n in pp))

    # Skott per period
    per = (m.shots_by_period("home"), m.shots_by_period("away"))
    periods = sorted(set(per[0]) | set(per[1]))
    if periods:
        out.append([])
        names = "".join(f"{'P' + str(p) if p <= 3 else 'Fl':>6}" for p in periods)
        what = "Skott på mål per period" if any(m.team_stats[p] for p in ("home", "away")) else "Skottförsök per period"
        out.append([(f"  {what:<{label_w}}{names}", "head")])
        for i, (place, st) in enumerate((("home", hs), ("away", as_))):
            line: Line = [(f"  {m.code(place):<{label_w}}", st)]
            for p in periods:
                v = per[i].get(p, 0)
                line.append((f"{v:>6}", hl.style(f"per:{place}:{p}", v, st)))
            out.append(line)

    # Målen
    out.append([])
    goals = m.goals()
    out.append([(f"  Mål ({len(goals)})", "head")])
    if not goals:
        out.append([("  inga mål än", "dim")])
    for g in goals:
        out.append(hl.event(m, g, goal_line(m, g), whole=True))

    # Utvisningar
    pens = m.of_type("penalty")
    out.append([])
    out.append([(f"  Utvisningar ({len(pens)})", "head")])
    if not pens:
        out.append([("  inga utvisningar", "dim")])
    for p in pens:
        out.append(hl.event(m, p, penalty_line(m, p)))

    # Målvakter
    out.append([])
    out.append([("  Målvakter", "head"), ("            skott  räddn.  insl.   räddn. %", "dim")])
    for place in ("home", "away"):
        for gk in m.roster(place, goalies=True):
            s = gk.get("statistics") or {}
            if (num(s.get("SOGA")) or 0) == 0 and not (gk.get("playerInfo") or {}).get("lineup", {}).get("starts"):
                continue
            pi = gk.get("playerInfo") or {}
            name = f"{m.code(place):<5}#{pi.get('jerseyToday', ''):<3} {short_name(pi)}"
            vals = (s.get("SOGA"), s.get("SVS"), s.get("GA"))
            out.append([(f"  {name:<28}", team_style(m, place)),
                        (f"{fmt_num(num(s.get('SOGA'))):>5}{fmt_num(num(s.get('SVS'))):>8}"
                         f"{fmt_num(num(s.get('GA'))):>7}{save_pct(s):>11}",
                         hl.style(f"gk:{gk.get('playerId')}", vals, ""))])
    return out


def goal_line(m: Match, g: dict) -> Line:
    place = (g.get("eventTeam") or {}).get("place", "home")
    who = g.get("player") or {}
    ast = g.get("assists") or {}
    assists = ", ".join(short_name(ast[k]) for k in ("first", "second") if ast.get(k))
    status = GOAL_STATUS.get(g.get("goalStatus", ""), g.get("goalStatus", ""))
    tags = [t for t in (status, "tom kasse" if g.get("isEmptyNetGoal") else "",
                        "straffslag" if g.get("isPenaltyShot") else "") if t]
    return [(f"  P{g.get('period', '?')} {g.get('time', ''):>5}  ", "dim"),
            (f"{g.get('homeGoals', '?')}–{g.get('awayGoals', '?')}  ", "bold"),
            (f"{m.code(place):<5}", team_style(m, place)),
            (f"#{who.get('jerseyToday', ''):<3}{player_name(who)}", team_style(m, place)),
            (f"  ({assists})" if assists else "  (ingen assist)", "dim"),
            (f"  {' · '.join(tags)}" if tags else "", "live")]


def penalty_line(m: Match, p: dict) -> Line:
    place = (p.get("eventTeam") or {}).get("place", "home")
    who = p.get("player") or {}
    v = p.get("variant") or {}
    length = (v.get("description") or "").replace("Team Penalty", "").strip()
    name = f"#{who.get('jerseyToday', ''):<3}{player_name(who)}" if who else "lagstraff"
    return [(f"  P{p.get('period', '?')} {p.get('time', ''):>5}  ", "dim"),
            (f"{length:<9}", ""),
            (f"{m.code(place):<5}", team_style(m, place)),
            (f"{name:<26}", team_style(m, place)),
            (f"  {offence(p.get('offence', ''))}", "dim")]


PLAYER_COLS = [  # (rubrik, nyckel, bredd)
    ("G", "G", 3), ("A", "A", 3), ("P", "TP", 3), ("+/-", "+/-", 4), ("SOG", "SOG", 4),
    ("PIM", "PIM", 4), ("Hit", "Hits", 4), ("Blk", "BkS", 4), ("FO", "FO", 7), ("Istid", "TOI", 7),
]


def player_lines(m: Match, hl: Changes | None = None) -> list[Line]:
    hl = hl or NoChanges()
    out: list[Line] = []
    for place in ("home", "away"):
        st = team_style(m, place)
        rows = m.roster(place, goalies=False)
        cols = "".join(f"{h:>{w}}" for h, _, w in PLAYER_COLS)
        out.append([(f"  {m.teams[place]['name'] or m.code(place):<30}", st), (f"{'Pos':<5}{cols}", "head")])
        if not rows:
            out.append([("  ingen spelarstatistik än", "dim")])
        for p in rows:
            pi = p.get("playerInfo") or {}
            s = p.get("statistics") or {}
            pos = (pi.get("lineup") or {}).get("position", "")
            pts = (num(s.get("TP")) or 0) > 0
            cells: Line = []
            for _, key, w in PLAYER_COLS:
                if key == "FO":
                    tot = num(s.get("FO_tot")) or 0
                    v = f"{fmt_num(num(s.get('FOW')))}/{fmt_num(tot)}" if tot else ""
                    raw = (s.get("FOW"), s.get("FO_tot"))
                else:
                    v = raw = str(s.get(key, ""))
                    if v == "0" and key not in ("G", "A", "TP"):
                        v = "·"
                # istiden tickar hela tiden och skulle lysa jämt
                base = "bold" if pts else ""
                cells.append((f"{v:>{w}}", base if key == "TOI" else
                              hl.style(f"p:{p.get('playerId')}:{key}", raw, base)))
            name_st = st if pts else ""
            if any(c[1] == "new" for c in cells):
                name_st = "new"
            out.append([(f"  #{pi.get('jerseyToday', ''):<3}{player_name(pi):<25}", name_st),
                        (f"{pos:<5}", "dim")] + cells)
        gks = m.roster(place, goalies=True)
        if gks:
            out.append([(f"  {'Målvakter':<30}", st),
                        (f"{'':<5}{'Skott':>7}{'Räddn':>7}{'Insl':>6}{'Räddn %':>10}", "head")])
            for gk in gks:
                pi = gk.get("playerInfo") or {}
                s = gk.get("statistics") or {}
                st_gk = hl.style(f"gk:{gk.get('playerId')}", (s.get("SOGA"), s.get("SVS"), s.get("GA")), "")
                out.append([(f"  #{pi.get('jerseyToday', ''):<3}{player_name(pi):<25}", st_gk),
                            (f"{'GK':<5}{s.get('SOGA', ''):>7}{s.get('SVS', ''):>7}{s.get('GA', ''):>6}"
                             f"{save_pct(s):>10}", st_gk)])
        out.append([])
    return out


def event_lines(m: Match, shots: bool, hl: Changes | None = None) -> list[Line]:
    hl = hl or NoChanges()
    evs = m.of_type("goal", "penalty", "timeout", "period", "goalkeeper", "shot")
    shown = sum(1 for e in evs if shots or e.get("type") != "shot")
    out: list[Line] = [[(f"  {shown} händelser" + ("" if shots else " (s visar skotten)"), "dim")]]
    for e in evs:
        n = len(out)
        t = e.get("type")
        place = (e.get("eventTeam") or {}).get("place", "home")
        pre = [(f"  P{e.get('period', '?')} {e.get('time', ''):>5}  ", "dim")]
        who = e.get("player") or {}
        if t == "goal":
            out.append(goal_line(m, e))
        elif t == "penalty":
            out.append(penalty_line(m, e))
        elif t == "shot":
            out.append(pre + [("skott     ", "dim"), (f"{m.code(place):<5}", team_style(m, place)),
                              (f"#{who.get('jerseyToday', ''):<3}{player_name(who)}", "")])
        elif t == "timeout":
            out.append(pre + [("timeout   ", "live"), (m.code(place), team_style(m, place))])
        elif t == "goalkeeper":
            way = "in" if e.get("isEntering") else "ut"
            out.append(pre + [(f"målvakt {way:<2}", "dim"), (f"{m.code(place):<5}", team_style(m, place)),
                              (f"#{who.get('jerseyToday', ''):<3}{player_name(who)}", "")])
        elif t == "period":
            what = "slut" if e.get("finished") else "start"
            out.append(pre + [(f"── period {e.get('period', '?')} {what} ──", "head")])
        if len(out) > n:
            # skotten går genom Changes även när de är dolda, så att de syns i Nytt-raden
            line = hl.event(m, e, out.pop(), whole=t == "goal")
            if shots or t != "shot":
                out.append(line)
    return out


# ─────────────────────────────────────────────────────────────────────────────
#  TUI
# ─────────────────────────────────────────────────────────────────────────────
VIEWS = ["Översikt", "Spelare", "Händelser"]


class Tui:
    def __init__(self, scr, m: Match, lock: threading.Lock, src) -> None:
        self.scr, self.m, self.lock, self.src = scr, m, lock, src
        self.view = 0
        self.scroll = [0, 0, 0]
        self.shots = False
        if isinstance(src, ReplaySource) and src.speed:
            self.hl = Changes(lambda: datetime.fromtimestamp(src.t).strftime("%H:%M:%S"))
        else:
            self.hl = Changes()
        curses.curs_set(0)
        scr.timeout(250)
        curses.start_color()
        curses.use_default_colors()
        for i, c in enumerate((curses.COLOR_GREEN, curses.COLOR_CYAN, curses.COLOR_YELLOW,
                               curses.COLOR_RED), start=1):
            curses.init_pair(i, c, -1)
        g, cy, y, r = (curses.color_pair(i) for i in range(1, 5))
        self.attrs = {"": 0, "ifb": g | curses.A_BOLD, "opp": cy, "head": y | curses.A_BOLD,
                      "dim": curses.A_DIM, "bold": curses.A_BOLD, "live": r | curses.A_BOLD,
                      "new": y | curses.A_BOLD | curses.A_REVERSE}

    def put(self, y: int, line: Line) -> None:
        h, w = self.scr.getmaxyx()
        x = 0
        for text, style in line:
            if x >= w - 1:
                break
            try:
                self.scr.addnstr(y, x, text, w - 1 - x, self.attrs.get(style, 0))
            except curses.error:
                pass
            x += len(text)

    def body(self, width: int) -> list[Line]:
        views = [overview_lines(self.m, width, self.hl), player_lines(self.m, self.hl),
                 event_lines(self.m, self.shots, self.hl)]
        return views[self.view]

    def draw(self) -> int:
        h, w = self.scr.getmaxyx()
        self.scr.erase()
        with self.lock:
            self.hl.prime(self.m)
            lines = self.body(w)
            head = header_lines(self.m, "", self.hl)
        status = self.src.status()
        head[2] = [(f"  {status}", "dim")]
        for i, line in enumerate(head):
            self.put(i, line)
        tabs: Line = [("  ", "")]
        for i, name in enumerate(VIEWS):
            tabs.append((f" {i + 1} {name} ", "head" if i == self.view else "dim"))
        self.put(len(head), tabs)
        self.put(len(head) + 1, [("  " + "─" * max(0, w - 4), "dim")])
        top = len(head) + 2
        room = h - top - 1
        self.scroll[self.view] = max(0, min(self.scroll[self.view], len(lines) - room))
        for i, line in enumerate(lines[self.scroll[self.view]:self.scroll[self.view] + room]):
            self.put(top + i, line)
        keys = "q avsluta · 1-3/Tab vy · ↑↓ rulla" + (" · s skott" if self.view == 2 else "")
        if isinstance(self.src, ReplaySource) and self.src.speed:
            keys += " · mellanslag paus · +/- fart"
        self.put(h - 1, [(f"  {keys}", "dim")])
        self.scr.refresh()
        return room

    def loop(self) -> None:
        while True:
            room = self.draw()
            k = self.scr.getch()
            if k in (ord("q"), ord("Q"), 27):
                return
            if k in (ord("1"), ord("2"), ord("3")):
                self.view = k - ord("1")
            elif k == 9:
                self.view = (self.view + 1) % len(VIEWS)
            elif k in (curses.KEY_UP, ord("k")):
                self.scroll[self.view] -= 1
            elif k in (curses.KEY_DOWN, ord("j")):
                self.scroll[self.view] += 1
            elif k == curses.KEY_PPAGE:
                self.scroll[self.view] -= room
            elif k == curses.KEY_NPAGE:
                self.scroll[self.view] += room
            elif k in (curses.KEY_HOME, ord("g")):
                self.scroll[self.view] = 0
            elif k in (curses.KEY_END, ord("G")):
                self.scroll[self.view] = 10 ** 6
            elif k == ord("s"):
                self.shots = not self.shots
            elif isinstance(self.src, ReplaySource):
                if k == ord(" "):
                    self.src.paused = not self.src.paused
                elif k == ord("+"):
                    self.src.speed *= 2
                elif k == ord("-") and self.src.speed > 1:
                    self.src.speed /= 2


def print_text(m: Match, status: str) -> None:
    for part in (header_lines(m, status), [[]], overview_lines(m, 100), [[]], player_lines(m)):
        for line in part:
            print("".join(t for t, _ in line).rstrip())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("match", nargs="?", help="gameUuid, game-center-länk eller en inspelning")
    ap.add_argument("--fart", type=float, default=0, metavar="N",
                    help="spela upp inspelningen N gånger snabbare (utan: visa slutläget)")
    ap.add_argument("--text", action="store_true", help="skriv ut sammanfattningen och avsluta")
    args = ap.parse_args()

    m, lock = Match(), threading.Lock()
    rec = recording_file(args.match) if args.match else None
    if rec:
        src = ReplaySource(rec, m, lock, 0 if args.text else args.fart)
    else:
        uuid, label = live.game_from_arg(args.match)
        if not uuid:
            raise SystemExit("Ange en match, inte hela strömmen.")
        src = LiveSource(uuid, label, m, lock)

    if args.text:
        if isinstance(src, LiveSource):
            src.poll_once()          # klubbsajtens API räcker för en ögonblicksbild
            src.stream.start()
            time.sleep(3)            # och några sekunder av strömmen
        else:
            src.start()
        status = src.status()
        with lock:
            print_text(m, status)
        src.close()
        return

    locale.setlocale(locale.LC_ALL, "")
    src.start()
    try:
        curses.wrapper(lambda scr: Tui(scr, m, lock, src).loop())
    except KeyboardInterrupt:
        pass
    src.close()


if __name__ == "__main__":
    main()
