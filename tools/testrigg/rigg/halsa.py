"""Hälsokontrollen alla tester delar: det en frisk lampa ska klara i varje läge."""

from __future__ import annotations

from .config import Config


def problems(s: dict, cfg: Config, since: dict | None = None) -> list[str]:
    """Vad som är fel i en #status. since = en tidigare #status att jämföra
    räknarna med (omstarter, utskrifter som gav upp, sena bildrutor)."""
    out = []
    g = cfg.grans
    # heapMin är det lägsta sedan start. Med en tidigare #status att jämföra
    # med räknas bara ett nytt bottenrekord under testet — annars skulle ett
    # avsiktligt #hog döma alla tester efter det.
    new_low = since is None or s["heapMin"] < since["heapMin"] or s["boots"] != since["boots"]
    if new_low and s["heapMin"] < g("heap_min_byte", 40000):
        out.append(f"heapens lägsta {s['heapMin']} B < {g('heap_min_byte', 40000)}")
    if s["heapBlock"] < g("heap_block_min_byte", 20000):
        out.append(f"största block {s['heapBlock']} B < {g('heap_block_min_byte', 20000)}")
    if s["stackLed"] and s["stackLed"] < g("stack_led_min_byte", 1024):
        out.append(f"rendertaskens stack {s['stackLed']} B kvar < {g('stack_led_min_byte', 1024)}")
    if s["stackLoop"] < g("stack_loop_min_byte", 2048):
        out.append(f"loopens stack {s['stackLoop']} B kvar < {g('stack_loop_min_byte', 2048)}")
    if s["frameMaxUs"] > g("bildruta_max_us", 8000):
        out.append(f"längsta bildruta {s['frameMaxUs']} µs > {g('bildruta_max_us', 8000)}")
    if s["showMaxUs"] > g("show_max_us", 6000):
        out.append(f"längsta show() {s['showMaxUs']} µs > {g('show_max_us', 6000)}")
    if since:
        if s["boots"] != since["boots"]:
            out.append(f"lampan startade om ({since['boots']} → {s['boots']}, {s['reset']})")
        if s["showTimeouts"] > since["showTimeouts"]:
            out.append(f"{s['showTimeouts'] - since['showTimeouts']} utskrifter gav upp (RMT)")
        frames = s["frames"] - since["frames"]
        late = s["late"] - since["late"] if s["late"] >= since["late"] else s["late"]
        if frames > 600 and late / frames > g("sena_bildrutor_andel", 0.01):
            out.append(f"{late} av {frames} bildrutor kom sent")
        if s["evLost"] > since["evLost"]:
            out.append(f"{s['evLost'] - since['evLost']} händelser tappades i kön")
    return out
