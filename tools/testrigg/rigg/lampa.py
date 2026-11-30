"""Lampan över seriekabeln: testriggens #-protokoll och den vanliga loggen.

En läsartråd tar emot allt lampan skriver. Svar på kommandon (#ok/#err) går
till den som väntar, händelser (#evt) och vanliga loggrader sparas med
mottagningstid. Försvinner porten — strömavbrott med USB-blockeraren, eller en
omstart som tar USB-chipet med sig — öppnas den igen så fort den finns.
"""

from __future__ import annotations

import glob
import json
import queue
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import serial

BOOT_RE = re.compile(r"== LövGlöd v(\S+) ==")
# Det ESP-IDF skriver när något går riktigt fel. Fångas oavsett testläge.
CRASH_RE = re.compile(
    r"Guru Meditation|Backtrace:|abort\(\) was called|Brownout detector|"
    r"Task watchdog got triggered|CORRUPT HEAP|Stack canary|assert failed"
)


SSID_RE = re.compile(r'(SSID=|ansluter till )"[^"]*"')


class LampError(RuntimeError):
    pass


class _BrokenReply(LampError):
    """Svaret kom men gick inte att tolka."""


@dataclass
class Line:
    t: float                 # time.time() när raden kom
    text: str


@dataclass
class Event:
    t: float
    data: dict

    @property
    def kind(self) -> str:
        return self.data.get("ev", "")


@dataclass
class Boot:
    t: float
    version: str


@dataclass
class Crash:
    t: float
    text: str


def find_port(spec: str = "auto") -> str:
    if spec and spec != "auto":
        return spec
    for pat in ("/dev/cu.usbserial-*", "/dev/cu.SLAB_USBtoUART*", "/dev/cu.wchusbserial*",
                "/dev/cu.usbmodem*", "/dev/ttyUSB*", "/dev/ttyACM*"):
        hits = sorted(glob.glob(pat))
        if hits:
            return hits[0]
    raise LampError("ingen USB-seriell port hittades — sitter kabeln i?")


class Lamp:
    def __init__(self, port: str, log_path: Path | None = None, baud: int = 115200) -> None:
        self.port = port
        self.baud = baud
        self.log_path = log_path
        self._log = open(log_path, "a", encoding="utf-8") if log_path else None
        self._ser: serial.Serial | None = None
        self._wlock = threading.Lock()          # en skrivare åt gången
        self._clock = threading.Lock()          # ett kommando åt gången
        self._replies: queue.Queue[tuple[str, str, str]] = queue.Queue()
        self._stop = threading.Event()
        self._proto: bool | None = None     # has_protocol, glöms vid varje uppstart
        self._cv = threading.Condition()
        self.lines: list[Line] = []
        self.events: list[Event] = []
        self.boots: list[Boot] = []
        self.crashes: list[Crash] = []
        self.want_test = False                  # slå på testläget igen efter varje start
        self.port_lost = 0
        self._open()
        self._thread = threading.Thread(target=self._reader, name="lampa-serie", daemon=True)
        self._thread.start()

    # ── Porten ──────────────────────────────────────────────────────────────
    def _open(self) -> None:
        s = serial.Serial()
        s.port = self.port
        s.baudrate = self.baud
        s.timeout = 0.1
        # Kortets auto-reset är trasigt, men på ett kort där det fungerar
        # skulle DTR/RTS starta om lampan när porten öppnas. Håll dem låga.
        s.dtr = False
        s.rts = False
        s.open()
        self._ser = s

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)
        if self._ser:
            try:
                self._ser.close()
            except Exception:  # noqa: BLE001
                pass
        if self._log:
            self._log.close()

    def _reader(self) -> None:
        buf = b""
        while not self._stop.is_set():
            try:
                if self._ser is None or not self._ser.is_open:
                    self._open()
                    self._note("[rigg] porten tillbaka")
                chunk = self._ser.read(4096)
            except (serial.SerialException, OSError):
                if self._ser is not None:
                    self.port_lost += 1
                    self._note("[rigg] porten försvann")
                    try:
                        self._ser.close()
                    except Exception:  # noqa: BLE001
                        pass
                    self._ser = None
                time.sleep(0.5)
                continue
            if not chunk:
                continue
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                self._line(raw.decode("utf-8", "replace").rstrip("\r"))

    def _note(self, text: str) -> None:
        self._line(text, local=True)

    def _line(self, text: str, local: bool = False) -> None:
        now = time.time()
        # Loggen ska gå att lägga i ett ärende: nätets namn stryks (tangenten i
        # och [wifi]-raderna skriver ut det).
        text = SSID_RE.sub(r'\1"…"', text)
        if self._log:
            self._log.write(f"{time.strftime('%H:%M:%S', time.localtime(now))}"
                            f".{int(now * 1000) % 1000:03d} {text}\n")
            self._log.flush()
        with self._cv:
            self.lines.append(Line(now, text))
            if not local:
                if text.startswith("#ok ") or text.startswith("#err "):
                    kind, _, rest = text.partition(" ")
                    cmd, _, payload = rest.partition(" ")
                    self._replies.put((kind, cmd, payload))
                elif text.startswith("#evt "):
                    try:
                        self.events.append(Event(now, json.loads(text[5:])))
                    except json.JSONDecodeError:
                        pass
                else:
                    m = BOOT_RE.search(text)
                    if m:
                        self.boots.append(Boot(now, m.group(1)))
                        self._proto = None
                        if self.want_test:
                            threading.Thread(target=self._rearm, daemon=True).start()
                    if CRASH_RE.search(text):
                        self.crashes.append(Crash(now, text))
            self._cv.notify_all()

    def _rearm(self) -> None:
        # setup() väntar ut uppstartsflödet innan loop() läser serieporten;
        # raden ligger i bufferten tills dess.
        time.sleep(1.5)
        try:
            self.cmd("test on", timeout=10)
        except LampError:
            pass

    # ── Skriva ──────────────────────────────────────────────────────────────
    def write(self, data: str) -> None:
        with self._wlock:
            deadline = time.time() + 15
            while self._ser is None:
                if time.time() > deadline:
                    raise LampError("serieporten är borta")
                time.sleep(0.2)
            self._ser.write(data.encode("utf-8"))
            self._ser.flush()

    def key(self, c: str) -> None:
        """En av de vanliga entangentskommandona (i, n, d, g, x ...)."""
        self.write(c)

    # Kommandon som bara läser och därför tål att skickas en gång till.
    _READ_ONLY = frozenset({"ping", "status", "settings", "frame", "marks", "help"})

    def cmd(self, line: str, timeout: float = 4.0) -> dict:
        """Skickar '#<line>' och väntar på svaret. Kastar LampError vid #err.

        Ett läsande kommando vars svar inte går att tolka skickas en gång till:
        en loggrad från en annan task i lampan kunde förr klyva svarsraden
        (1.9.0-dev.k5, #frame). Firmware från 1.9.0-dev.k7 skriver varje rad
        hel, så omförsöket är bara för äldre versioner."""
        try:
            return self._cmd_once(line, timeout)
        except _BrokenReply as e:
            if line.split()[0] not in self._READ_ONLY:
                raise
            self._note(f"[rigg] {e} — försöker igen")
            return self._cmd_once(line, timeout)

    def _cmd_once(self, line: str, timeout: float) -> dict:
        name = line.split()[0]
        if line.startswith("wifi drop"):
            self._note(f"[rigg] {line}")
        with self._clock:
            while not self._replies.empty():
                self._replies.get_nowait()
            self.write("#" + line + "\n")
            deadline = time.time() + timeout
            while True:
                left = deadline - time.time()
                if left <= 0:
                    raise LampError(f"inget svar på #{line} inom {timeout:g} s")
                try:
                    kind, cmd, payload = self._replies.get(timeout=left)
                except queue.Empty:
                    continue
                if cmd != name:
                    continue                      # svar på något äldre
                if kind == "#err":
                    raise LampError(f"#{line}: {payload}")
                try:
                    return json.loads(payload) if payload else {}
                except json.JSONDecodeError as e:
                    raise _BrokenReply(f"#{line}: trasig JSON ({e}): {payload[:200]}") from e

    def try_cmd(self, line: str, timeout: float = 4.0) -> dict | None:
        try:
            return self.cmd(line, timeout)
        except LampError:
            return None

    # ── Bekvämt ─────────────────────────────────────────────────────────────
    def status(self) -> dict:
        return self.cmd("status")

    def settings(self) -> dict:
        return self.cmd("settings")

    def frame(self) -> dict:
        f = self.cmd("frame", timeout=5)
        px = bytes.fromhex(f["px"])
        f["rgb"] = [tuple(px[i:i + 3]) for i in range(0, len(px), 3)]
        return f

    def enable_test(self) -> None:
        self.want_test = True
        self.cmd("test on")

    def has_protocol(self) -> bool:
        """Falskt på en firmware från före testriggen (t.ex. 1.8.0). Frågar en
        gång per uppstart: 1.8.0 läser bara första tecknet av det som väntar och
        slänger resten, så en #ping strax före en tangent äter upp tangenten."""
        if self._proto is None:
            # Vänta på ett av de två svaren i stället för en kort timeout: loop()
            # kan vara upptagen i sekunder (första SHL-hämtningen), och en
            # sen #ok ping fick förr hela körningen att räknas som 1.8.0.
            # Äldre firmware svarar på en okänd rad med tangentlistan.
            for _ in range(2):
                m0 = self.mark()
                self.write("#ping\n")
                try:
                    ln = self.wait_line_at(r"^#(ok|err) ping|kommandon:", 15, since=m0)
                except LampError:
                    continue
                self._proto = ln.text.startswith("#")
                if not self._proto:
                    time.sleep(0.5)         # låt #ping:en tas om hand ensam
                break
            else:
                self._proto = False
        return bool(self._proto)

    def wait_ready(self, timeout: float = 60) -> dict:
        """Väntar tills loop() läser serieporten. Att öppna porten startar om
        lampan, och setup() (WiFi, nätverkstestet) tar upp mot 15 s innan
        tangenterna läses. Tangenten i finns i alla versioner.

        Lampan svarar på i medan den ansluter, men läser sedan inget under
        nätverkstestet — och 1.8.0 tar bara första tecknet av det som väntat
        under tiden. Klar är den först när svaret har en IP och läget inte är
        Ansluter."""
        deadline = time.time() + timeout
        last: Exception | str | None = None
        while time.time() < deadline:
            try:
                info = self.legacy_info(timeout=5)
            except LampError as e:
                last = e
                continue
            if info["ip"] not in ("", "0.0.0.0") and info["state"] != "Ansluter":
                time.sleep(0.5)
                return info
            last = f"läge {info['state']}, IP {info['ip']}"
            time.sleep(2)
        raise LampError(f"lampan läste inte serieporten inom {timeout:g} s ({last})")

    def mark(self) -> int:
        """Ett märke att jämföra med: index i lines/events/boots/crashes."""
        with self._cv:
            return len(self.lines)

    def lines_since(self, mark: int) -> list[Line]:
        with self._cv:
            return self.lines[mark:]

    def events_since(self, t: float) -> list[Event]:
        with self._cv:
            return [e for e in self.events if e.t >= t]

    def boots_since(self, t: float) -> list[Boot]:
        with self._cv:
            return [b for b in self.boots if b.t >= t]

    def crashes_since(self, t: float) -> list[Crash]:
        with self._cv:
            return [c for c in self.crashes if c.t >= t]

    def wait(self, pred: Callable[[], object], timeout: float, what: str = "") -> object:
        # Villkoret prövas utan låset: det får skicka kommandon själv, och då
        # måste läsartråden kunna ta emot svaret under tiden.
        deadline = time.time() + timeout
        while True:
            r = pred()
            if r:
                return r
            left = deadline - time.time()
            if left <= 0:
                raise LampError(f"väntade {timeout:g} s på {what or 'villkoret'}")
            with self._cv:
                self._cv.wait(timeout=min(left, 0.5))

    def index_at(self, t: float) -> int:
        """Märket för första raden som kom vid eller efter t."""
        with self._cv:
            for i, ln in enumerate(self.lines):
                if ln.t >= t:
                    return i
            return len(self.lines)

    def wait_line_at(self, pattern: str, timeout: float, since: int) -> Line:
        """Som wait_line, men ger raden — med tiden den kom."""
        rx = re.compile(pattern)

        def find():
            for ln in self.lines[since:]:
                if rx.search(ln.text):
                    return ln
            return None
        return self.wait(find, timeout, f"raden /{pattern}/")

    def wait_line(self, pattern: str, timeout: float, since: int | None = None) -> re.Match:
        rx = re.compile(pattern)
        start = self.mark() if since is None else since

        def find():
            for ln in self.lines[start:]:
                m = rx.search(ln.text)
                if m:
                    return m
            return None
        return self.wait(find, timeout, f"raden /{pattern}/")

    def wait_event(self, kind: str, timeout: float, since: float | None = None,
                   **match) -> Event:
        t0 = time.time() if since is None else since

        def find():
            for e in self.events:
                if e.t >= t0 and e.kind == kind and all(e.data.get(k) == v for k, v in match.items()):
                    return e
            return None
        return self.wait(find, timeout, f"händelsen {kind} {match or ''}")

    def wait_boot(self, timeout: float, since: float) -> Boot:
        return self.wait(lambda: (self.boots_since(since) or [None])[0], timeout, "en omstart")

    def wait_alive(self, timeout: float = 30) -> dict:
        """Väntar tills lampan svarar på #status igen efter en omstart."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            s = self.try_cmd("status", timeout=2)
            if s is not None:
                return s
            time.sleep(0.5)
        raise LampError(f"lampan svarade inte inom {timeout:g} s")

    def wait_online(self, timeout: float = 90) -> dict:
        """Ansluten till WiFi och ute ur uppstarten."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            s = self.try_cmd("status", timeout=2)
            if s and s.get("wifi") and s.get("mode") not in ("boot", "connecting", "working"):
                return s
            time.sleep(1)
        raise LampError(f"lampan kom inte online inom {timeout:g} s")

    def legacy_restart(self, timeout: float = 40) -> float:
        """Tangenten r, tills lampan säger att den startar om. 1.8.0 läser bara
        första tecknet av det som väntat medan loop() var upptagen (första
        SHL-hämtningen tar sekunder), så ett r bakom en #ping slängs. Ger tiden
        då lampan kvitterade."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            m0 = self.mark()
            self.key("r")
            try:
                return self.wait_line_at(r"\[cmd\] startar om", 4, since=m0).t
            except LampError:
                continue
        raise LampError(f"lampan startade inte om på r inom {timeout:g} s")

    def legacy_info(self, timeout: float = 4) -> dict:
        """Tangenten i, som alla versioner har. Det enda 1.8.0 kan svara på."""
        m0 = self.mark()
        self.key("i")
        m = self.wait_line(r"\[cmd\] v(\S+)\s+läge=(.*?)\s+SSID=.*IP=(\S+)\s+heap=(\d+) kB",
                           timeout, since=m0)
        out = {"fw": m.group(1), "state": m.group(2), "ip": m.group(3), "heapKb": int(m.group(4))}
        try:
            s = self.wait_line(r"LED-list:\s+(.*), (\d+) dioder", 2, since=m0)
            out["strip"], out["count"] = s.group(1), int(s.group(2))
        except LampError:
            pass
        return out
