"""Kameran som tittar på lampan.

En webbkamera är ett trubbigt mätinstrument: den justerar exponering och
vitbalans själv, tar 30 bilder i sekunden medan listen ritar 120, och
diffusorn smetar ihop grannarna. Därför mäter vi relativt och grovt:

  · Kartan: en diod i taget tänds och kameran letar upp var den syns. Ger en
    liten mätyta per diod — och avslöjar döda dioder på köpet.
  · Färgordningen: rött, grönt, blått över hela listen. Fel ordning (GRB mot
    RGB) syns som fel kanal, oavsett exponering.
  · Överensstämmelse: med fryst klocka står en bildruta still på listen, och
    #frame säger exakt vad den innehåller. Kameran ska se samma mönster —
    korrelation per diod, inte absoluta värden.
  · Rörelse: skillnaden mellan bilderna i mätytorna, för lägen som ska röra sig.

Bilderna sparas i resultatmappen så att den som läser rapporten kan titta själv.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


def list_devices() -> list[str]:
    """Kamerornas namn i AVFoundations ordning — samma index som OpenCV."""
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-f", "avfoundation",
                              "-list_devices", "true", "-i", ""],
                             capture_output=True, text=True, timeout=10).stderr
    except (OSError, subprocess.TimeoutExpired):
        return []
    names, video = [], False
    for line in out.splitlines():
        if "AVFoundation video devices" in line:
            video = True
            continue
        if "AVFoundation audio devices" in line:
            break
        m = re.search(r"\[(\d+)\] (.+)$", line)
        if video and m:
            names.append(m.group(2).strip())
    return names


def resolve(spec: str) -> int:
    if spec.isdigit():
        return int(spec)
    names = list_devices()
    for i, n in enumerate(names):
        if spec.lower() in n.lower():
            return i
    raise RuntimeError(f"kameran '{spec}' finns inte. Finns: {', '.join(names) or 'inga'}")


@dataclass
class Spot:
    x: float
    y: float
    r: float
    signal: float            # hur mycket ljusare än mörkret dioden syntes


class Camera:
    def __init__(self, spec: str, width: int = 1280, height: int = 720, settle: int = 8,
                 out_dir: Path | None = None) -> None:
        self.index = resolve(spec)
        self.cap = cv2.VideoCapture(self.index, cv2.CAP_AVFOUNDATION)
        if not self.cap.isOpened():
            raise RuntimeError(f"kameran {spec} gick inte att öppna (kamerabehörighet för terminalen?)")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        # Fast exponering om drivrutinen går med på det. AVFoundation gör det
        # sällan; mätningarna nedan klarar sig utan.
        self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
        self.settle = settle
        self.out_dir = out_dir
        self.spots: list[Spot] = []
        self.dark: np.ndarray | None = None
        for _ in range(15):                 # låt kameran vakna
            self.cap.read()

    def close(self) -> None:
        self.cap.release()

    def grab(self, settle: int | None = None) -> np.ndarray:
        """En färsk bild. Kastar de första så att bufferten och exponeringen
        hinner ikapp ett mönsterbyte."""
        for _ in range(self.settle if settle is None else settle):
            self.cap.grab()
        ok, img = self.cap.read()
        if not ok:
            raise RuntimeError("kameran gav ingen bild")
        return img

    def grab_many(self, seconds: float) -> list[np.ndarray]:
        out, end = [], time.time() + seconds
        while time.time() < end:
            ok, img = self.cap.read()
            if ok:
                out.append(img)
        return out

    def save(self, name: str, img: np.ndarray) -> Path | None:
        if not self.out_dir:
            return None
        p = self.out_dir / f"{name}.png"
        cv2.imwrite(str(p), img)
        return p

    # ── Kartan ──────────────────────────────────────────────────────────────
    def calibrate(self, light_one, count: int, all_off) -> list[Spot]:
        """light_one(i) tänder bara diod i, all_off() släcker. Returnerar en
        mätyta per diod; signal 0 = syntes inte alls."""
        all_off()
        self.dark = self.grab().astype(np.float32)
        spots: list[Spot] = []
        for i in range(count):
            light_one(i)
            img = self.grab().astype(np.float32)
            diff = np.clip(img - self.dark, 0, None).max(axis=2)
            diff = cv2.GaussianBlur(diff, (0, 0), 3)
            peak = float(diff.max())
            noise = float(np.percentile(diff, 50)) + 1.0
            if peak < 6 * noise or peak < 12:
                spots.append(Spot(0, 0, 0, 0))
                continue
            mask = diff >= 0.5 * peak
            ys, xs = np.nonzero(mask)
            w = diff[ys, xs]
            spots.append(Spot(float((xs * w).sum() / w.sum()), float((ys * w).sum() / w.sum()),
                              float(np.sqrt(mask.sum() / np.pi)), peak / noise))
        all_off()
        # Mätytans radie: lite mindre än avståndet till grannen, så att två
        # dioder inte mäts i samma yta trots diffusorn.
        found = [s for s in spots if s.signal]
        if len(found) >= 2:
            d = [np.hypot(a.x - b.x, a.y - b.y) for a, b in zip(found, found[1:])]
            r = max(2.0, 0.4 * float(np.median(d)))
            for s in spots:
                if s.signal:
                    s.r = r
        self.spots = spots
        if self.out_dir:
            self._draw_map()
            (self.out_dir / "kamera_karta.json").write_text(
                json.dumps([s.__dict__ for s in spots], indent=1))
        return spots

    def _draw_map(self) -> None:
        img = self.dark.astype(np.uint8).copy() if self.dark is not None else None
        if img is None:
            return
        img = cv2.convertScaleAbs(img, alpha=2.5, beta=20)
        for i, s in enumerate(self.spots):
            if not s.signal:
                continue
            cv2.circle(img, (int(s.x), int(s.y)), int(s.r), (0, 255, 255), 1)
            cv2.putText(img, str(i), (int(s.x) + 4, int(s.y) - 4), cv2.FONT_HERSHEY_SIMPLEX,
                        0.4, (0, 255, 255), 1)
        self.save("kamera_karta", img)

    # ── Mätning ─────────────────────────────────────────────────────────────
    def sample(self, img: np.ndarray, subtract_dark: bool = True) -> np.ndarray:
        """Medelfärg (R, G, B, 0–255) i varje diods mätyta. NaN för dioder
        som inte syntes vid kalibreringen."""
        src = img.astype(np.float32)
        if subtract_dark and self.dark is not None:
            src = np.clip(src - self.dark, 0, None)
        out = np.full((len(self.spots), 3), np.nan, dtype=np.float32)
        h, w = src.shape[:2]
        yy, xx = np.ogrid[:h, :w]
        for i, s in enumerate(self.spots):
            if not s.signal:
                continue
            m = (xx - s.x) ** 2 + (yy - s.y) ** 2 <= s.r ** 2
            b, g, r = src[m].mean(axis=0)
            out[i] = (r, g, b)
        return out

    def motion(self, frames: list[np.ndarray]) -> float:
        """Medelskillnaden mellan på varandra följande bilder, i mätytorna."""
        if len(frames) < 2:
            return 0.0
        samples = [self.sample(f, subtract_dark=False) for f in frames]
        diffs = [np.nanmean(np.abs(a - b)) for a, b in zip(samples, samples[1:])]
        return float(np.nanmean(diffs))


def luminance(rgb: np.ndarray) -> np.ndarray:
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def correlation(a: np.ndarray, b: np.ndarray) -> float:
    ok = ~(np.isnan(a) | np.isnan(b))
    if ok.sum() < 3 or np.std(a[ok]) < 1e-6 or np.std(b[ok]) < 1e-6:
        return float("nan")
    return float(np.corrcoef(a[ok], b[ok])[0, 1])
