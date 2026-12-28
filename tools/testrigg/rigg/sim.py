"""En låtsaslampa på en pseudoterminal, för att prova testriggen själv utan
hårdvara: uv run pytest --sim.

Den talar #-protokollet tillräckligt för att röktesterna, rendertesterna och
stresstesterna ska gå igenom på en frisk "lampa". Den bevisar ingenting om
firmwaren — bara att riggen läser, väntar och dömer som den ska. Ingen webb
och ingen plugg.
"""

from __future__ import annotations

import json
import os
import random
import select
import threading
import time
import tty
import zlib

MODES = ["boot", "portal", "portal_retry", "connecting", "working", "standby", "live", "goal",
         "victory", "updating", "error", "intermission", "overtime", "dance", "walkon_blocks",
         "walkon_line", "countdown"]


class SimLamp:
    def __init__(self, count: int = 30, version: str = "9.9.9-sim") -> None:
        self.master, slave = os.openpty()
        tty.setraw(slave)
        self.port = os.ttyname(slave)
        self._slave = slave
        self.count = count
        self.version = version
        self._stop = threading.Event()
        self._reset_state(poweron=True)
        threading.Thread(target=self._run, daemon=True).start()
        self._boot_banner()

    def _reset_state(self, poweron: bool, reason: str = "sw") -> None:
        self.test = False if poweron else getattr(self, "test", False)
        self.mode = "standby"
        self.locked = False
        self.frozen = False
        self.step_ms = 0
        self.seed = 1337
        self.pattern: bytes | None = None
        self.t0 = time.time()
        self.frames_base = 0
        self.wifi_until = 0.0
        self.wifi_retry_at = 0.0
        self.hog = 0
        self.reset = "poweron" if poweron else reason
        self.boots = getattr(self, "boots", 0) + 1
        self.goal_until = 0.0
        self.abnormal = getattr(self, "abnormal", 0) + (0 if poweron or self.reset == "sw" else 1)
        self.marks: dict[str, int] = {}
        self.fetches, self.fetch_ms, self.fetch_max = 0, 0, 0
        self.wifi_disc = getattr(self, "wifi_disc", 0) if not poweron else 0
        self.nvs_writes = 1                   # noteBoot

    def close(self) -> None:
        self._stop.set()
        os.close(self.master)
        os.close(self._slave)

    def _out(self, text: str) -> None:
        try:
            os.write(self.master, (text + "\r\n").encode())
        except OSError:
            pass

    def _mark(self, name: str) -> None:
        if name not in self.marks:
            self.marks[name] = 200 + int((time.time() - self.t0) * 1000)
            self._evt(ev="mark", m=name, ms=self.marks[name])

    def _boot_banner(self) -> None:
        self._out(f"\n\n== LövGlöd v{self.version} ==")
        self._out(f"[boot] föregående omstart: {self.reset}")
        self._mark("setup")
        self._mark("leds")
        threading.Thread(target=self._boot_flow, daemon=True).start()

    def _boot_flow(self) -> None:
        # Uppstartsflödet, i miniatyr: samma loggrader och milstolpar som firmwaren.
        t0 = self.t0
        for delay, line, mark in ((0.4, "[wifi] ansluten, IP 127.0.0.1", "wifi"),
                                  (0.1, "[tid] synkad: 2026-11-29 19:00", "time"),
                                  (0.1, None, "online"),
                                  (0.5, "[shl] nästa: IFB – LHF  lör 19:00", "schedule")):
            time.sleep(delay * random.uniform(0.8, 1.3))
            if self.t0 != t0:
                return                        # startade om igen under tiden
            if line:
                self._out(line)
            self._mark(mark)
        self.fetches += 1
        self.fetch_ms = random.randint(600, 1100)
        self.fetch_max = max(self.fetch_max, self.fetch_ms)

    def _evt(self, **d) -> None:
        if self.test:
            d.setdefault("t", int((time.time() - self.t0) * 1000))
            self._out("#evt " + json.dumps(d))

    def _set_mode(self, m: str) -> None:
        if m != self.mode:
            self.mode = m
            self._evt(ev="mode", mode=m)

    def _frames(self) -> int:
        return self.frames_base + int((time.time() - self.t0) * 120)

    def _pixels(self) -> bytes:
        if self.pattern is not None:
            return self.pattern
        # Bestämd av läge, frö och testklocka — som firmwaren med fryst klocka.
        t = self.step_ms if self.frozen else int((time.time() - self.t0) * 1000)
        h = zlib.crc32(f"{self.mode}:{self.seed}:{t}".encode())
        return bytes((h >> (i % 24)) & 0xFF for i in range(self.count * 3))

    def _run(self) -> None:
        buf, buf_at = b"", 0.0
        while not self._stop.is_set():
            # Som firmwaren: efter WIFI_CONNECT_TIMEOUT_MS utan nät, röd puls. Nätet
            # har fungerat, så setup-nätet förblir stängt och lampan provar igen.
            if self.wifi_retry_at and time.time() > self.wifi_retry_at:
                self.wifi_retry_at = 0
                self._set_mode("portal_retry")
            if self.wifi_until and time.time() > self.wifi_until:
                self.wifi_retry_at = 0
                self.wifi_until = 0
                self._set_mode("standby")
            if self.goal_until and time.time() > self.goal_until:
                self.goal_until = 0
                self._set_mode("standby")
            # Som firmwaren: en halv rad som inte fått sitt slut på 3 s släpps.
            if buf and time.time() - buf_at > 3:
                buf = b""
            try:
                ready, _, _ = select.select([self.master], [], [], 0.2)
                if not ready:
                    continue
                chunk = os.read(self.master, 4096)
            except (OSError, ValueError):
                return
            if not buf:
                buf_at = time.time()
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("utf-8", "replace").strip()
                if line.startswith("#"):
                    try:
                        self._handle(line[1:])
                    except (ValueError, IndexError):
                        self._out(f"#err {line[1:].split(' ')[0] or '?'} felaktiga argument")
                elif line[:1] == "i":
                    self._out(f"[cmd] v{self.version}  läge=Standby  SSID=\"sim\"  IP=127.0.0.1  heap=180 kB")
                    self._out(f"      LED-list:    WS2812B, {self.count} dioder")

    def _ok(self, cmd: str, d: dict | None = None) -> None:
        self._out(f"#ok {cmd} {json.dumps(d or {}, ensure_ascii=False)}")

    def _handle(self, line: str) -> None:
        w = line.split()
        cmd = w[0] if w else "help"
        a = w[1:]
        if cmd == "ping":
            return self._ok("ping", {"fw": self.version, "test": self.test})
        if cmd == "status":
            held = time.time() < self.wifi_until
            return self._ok("status", {
                "fw": self.version, "up": int((time.time() - self.t0) * 1000), "state": "Standby",
                "mode": self.mode, "test": self.test, "frozen": self.frozen,
                "heap": 180000 - self.hog * 1024, "heapMin": 150000 - self.hog * 1024,
                "heapBlock": 110000 - self.hog * 1024, "hog": self.hog,
                "stackLoop": 9000, "stackLed": 3000, "frames": self._frames(), "late": 0,
                "showUs": 1100, "showMaxUs": 1400, "frameMaxUs": 2100, "showTimeouts": 0,
                "evLost": 0, "reset": self.reset, "resetText": self.reset,
                "boots": self.boots, "abnormal": self.abnormal,
                "wifi": not held, "wifiHeld": held, "ap": False, "rssi": -55, "ip": "127.0.0.1",
                "sse": False, "push": False, "window": False, "pending": 0, "otaTrial": False,
                "dark": False, "score": "—", "next": "—", "last": "—", "sparkles": False,
                "sseReconnects": 0, "httpErrors": 0, "fetches": self.fetches,
                "fetchMs": self.fetch_ms, "fetchMaxMs": self.fetch_max, "teleOk": 0,
                "teleFail": 0, "teleMs": 0, "cpuMhz": 240, "tempC": 52.0,
                "cpu0": round(random.uniform(4, 9), 1), "cpu1": round(random.uniform(31, 37), 1),
                "wifiDisc": self.wifi_disc, "wifiReason": 201 if self.wifi_disc else 0,
                "wifiReasons": {"201": self.wifi_disc} if self.wifi_disc else {},
                "nvsWrites": self.nvs_writes, "nvsUsed": 61, "nvsFree": 569})
        if cmd == "marks":
            return self._ok("marks", self.marks)
        if cmd == "settings":
            return self._ok("settings", {"wifi": True, "wifiOk": True, "quickPower": 0,
                                         "strip": "WS2812B", "stripId": 1,
                                         "count": self.count, "bright": 160, "goalDelay": 0,
                                         "dbgpush": False, "otaSource": "markusbackman/lovglod",
                                         "teleBasic": False, "teleExt": False, "teleAvail": False})
        if cmd == "frame":
            px = self._pixels()
            return self._ok("frame", {"n": self.count, "mode": self.mode, "t": self.step_ms,
                                      "bri": 160, "fade": 255, "limited": 160,
                                      "crc": f"{zlib.crc32(px):08x}", "px": px.hex()})
        if cmd == "stats":
            return self._ok("stats")
        if cmd == "test":
            self.test = not a or a[0] != "off"
            return self._ok("test")
        if cmd == "help":
            return self._ok("help", {"read": ["ping", "status"]})
        if not self.test:
            return self._out(f"#err {cmd} kräver #test on")
        if cmd == "mode":
            if a and a[0] == "off":
                self.locked = False
                return self._ok("mode")
            if not a or a[0] not in MODES:
                return self._out("#err mode okänt läge")
            self.locked = True
            self.mode = a[0]
            self._evt(ev="mode", mode=a[0])
            return self._ok("mode")
        if cmd == "goal":
            if len(a) > 1 and int(a[1]) > 0:
                self.pending = getattr(self, "pending", 0) + 1
                if self.pending > 6:
                    self._out("[led] målkön full — hoppar över fördröjningen")
            self._evt(ev="goal", imp=int(a[0]) if a else 85)
            self._set_mode("goal")
            self.goal_until = time.time() + 2
            return self._ok("goal")
        if cmd == "sigh":
            self._evt(ev="sigh")
            return self._ok("sigh")
        if cmd == "clock":
            if a and a[0] == "freeze":
                self.frozen = True
            elif a and a[0] == "run":
                self.frozen = False
            elif a and a[0] == "step":
                if not self.frozen:
                    return self._out("#err clock klockan går — frys den först")
                self.step_ms += 8 * int(a[1])
            else:
                return self._out("#err clock freeze, run eller step <bildrutor>")
            return self._ok("clock")
        if cmd == "reset":
            self.seed = int(a[0]) if a else 1337
            self.step_ms = 0
            return self._ok("reset")
        if cmd in ("fill", "px", "pixels"):
            if cmd == "fill":
                if len(a[0]) != 6:
                    raise ValueError
                self.pattern = bytes.fromhex(a[0]) * self.count
            elif cmd == "px":
                p = bytearray(self.count * 3)
                i = int(a[0])
                if not 0 <= i < self.count:
                    raise ValueError
                p[i * 3:i * 3 + 3] = bytes.fromhex(a[1])
                self.pattern = bytes(p)
            else:
                self.pattern = bytes.fromhex(a[0]).ljust(self.count * 3, b"\0")
            return self._ok(cmd)
        if cmd == "pattern":
            self.pattern = None
            return self._ok("pattern")
        if cmd in ("bright", "mood", "dance"):
            return self._ok(cmd)
        if cmd == "wifi":
            self.wifi_until = time.time() + float(a[1])
            self.wifi_disc += 1
            if float(a[1]) > 25:
                self.wifi_retry_at = time.time() + 25
            self._ok("wifi")
            self._set_mode("connecting")
            return None
        if cmd == "hog":
            self.hog = int(a[0])
            return self._ok("hog", {"kb": self.hog, "heap": 180000 - self.hog * 1024})
        if cmd == "stall":
            self._ok("stall")
            time.sleep(int(a[0]) / 1000)
            return None
        if cmd == "crash":
            if not a or a[0] not in ("panic", "abort", "render", "restart"):
                return self._out("#err crash panic, abort, render eller restart")
            self._ok("crash")
            self._out("Guru Meditation Error: Core  1 panic'ed (LoadStoreError)")
            r = {"render": "task_wdt", "restart": "sw"}.get(a[0], "panic")
            self._reset_state(poweron=False, reason=r)
            time.sleep(0.3)
            self._boot_banner()
            return None
        self._out(f"#err {cmd} okänt kommando, se #help")
