"""Uppstartens tider, mätta på två sätt.

Lampans egna milstolpar (#marks, ms sedan omstarten) är exakta men finns bara
i firmware med testriggen. Loggraderna har funnits sedan 1.8.0 och mäts med
datorns klocka från bannern; det är dem som jämför bakåt i versionerna.
"""

from __future__ import annotations

import time

from .lampa import Boot, Lamp, LampError

# Loggrad → mätvärde. Oförändrade sedan 1.8.0.
LOG = {
    "logg.wifi_ms": r"\[wifi\] ansluten",
    "logg.schema_ms": r"\[shl\] (nästa:|schema misslyckades)",
}
# #marks → mätvärde.
MARKS = {"leds": "uppstart.leds_ms", "wifi": "uppstart.wifi_ms", "online": "uppstart.online_ms",
         "time": "uppstart.tid_ms", "schedule": "uppstart.schema_ms"}


def marks(lamp: Lamp, want: tuple[str, ...], timeout: float) -> dict:
    """Väntar tills lampan har passerat någon av milstolparna i want."""
    def got():
        m = lamp.try_cmd("marks", timeout=2)
        return m if m and any(k in m for k in want) else None
    return lamp.wait(got, timeout, f"milstolpen {' eller '.join(want)}")


def record_boot(lamp: Lamp, boot: Boot, metric, protocol: bool, timeout: float = 90) -> dict:
    """Mäter en uppstart som just började (boot) och lägger värdena i metric.
    Ger alla värden som en dict, för anteckningen."""
    out: dict[str, float] = {}
    since = lamp.index_at(boot.t)
    for name, pattern in LOG.items():
        try:
            ln = lamp.wait_line_at(pattern, timeout, since)
        except LampError:
            continue
        out[name] = (ln.t - boot.t) * 1000
        metric(name, out[name])
    if protocol:
        m = marks(lamp, ("schedule", "schedule_fail"), timeout)
        for k, name in MARKS.items():
            if k in m:
                out[name] = m[k]
                metric(name, m[k])
        time.sleep(3)                        # låt första hämtningens buffertar släppas
        s = lamp.try_cmd("status")
        if s:
            out["minne.efter_start_kb"] = s["heap"] / 1000
            metric("minne.efter_start_kb", out["minne.efter_start_kb"])
    return out


def fmt(vals: dict) -> str:
    short = {"uppstart.wifi_ms": "wifi", "uppstart.online_ms": "online", "uppstart.schema_ms": "schema",
             "logg.wifi_ms": "logg wifi", "logg.schema_ms": "logg schema"}
    return ", ".join(f"{short[k]} {v / 1000:.1f} s" for k, v in vals.items() if k in short)
