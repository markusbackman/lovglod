#!/usr/bin/env python3
"""
Lampans ljus i Matchdag — ljusspåret ur manuset, räknat av produktfilmens
ljusspar.py (firmwarens lägen portade till Python).

    python3 tools/match-day-movie/lampljus.py           # ut/ljusspar.png och ut/ljusoversikt.png
    python3 tools/match-day-movie/lampljus.py --ascii   # grovt i terminalen

ljusspar.png    en rad per filmruta, en kolumn per diod (som i produktfilmen)
ljusoversikt.png  hela filmen liggande: tiden åt höger, listen uppifrån och
                  ner, klippen som streck ovanför och tv:ns bild under

Båda filmerna har en modul som heter manus, så ljusspar.py laddas här under
eget namn och får manuset som argument, i stället för att importera sitt eget.
"""

from __future__ import annotations

import importlib.util
import struct
import sys
import zlib
from pathlib import Path

HAR = Path(__file__).resolve().parent
PRODUKTFILM = HAR.parent / "produktfilm"


def ladda(namn: str, fil: Path):
    spec = importlib.util.spec_from_file_location(namn, fil)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ljusspar = ladda("produktfilm_ljusspar", PRODUKTFILM / "ljusspar.py")
manus = ladda("matchdag_manus", HAR / "manus.py")

N = ljusspar.N
BRIGHTNESS = ljusspar.BRIGHTNESS


def rakna_ut():
    return ljusspar.rakna_ut(manus)


def _png(sokvag: Path, w: int, h: int, rader):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    data = b"".join(b"\x00" + bytes(r) for r in rader)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(data, 9)) + chunk(b"IEND", b"")
    sokvag.write_bytes(png)


def _srgb(v):
    v = max(0.0, min(1.0, v * BRIGHTNESS / 255 / 255))
    return int(v ** (1 / 2.2) * 255)


# Tv-bildernas färg i översikten, ungefär det de lyser med.
TV_FARG = {"av": (8, 8, 8), "uppvarmning": (190, 200, 210), "intag": (40, 60, 90),
           "tekning": (200, 210, 220), "spel": (200, 210, 220), "folj": (185, 195, 210),
           "anfall": (170, 185, 200), "mal": (255, 60, 40), "jubel": (60, 170, 90),
           "slutsignal": (220, 200, 120), "hyllning": (60, 170, 90)}


def tv_farg(bild):
    """Färgen för en tv-bild; varianter som intag_sarg tar familjens färg."""
    return TV_FARG.get(bild) or TV_FARG.get(bild.split("_")[0], (180, 190, 200))


def oversikt(rutor, sokvag: Path, px_per_s=16, diod_h=5):
    """Hela filmen liggande, för en snabb blick på ljusets dramaturgi."""
    fps = manus.FPS
    w = int(manus.LANGD_S * px_per_s)
    klipp_h, tv_h, glapp = 10, 8, 2
    h = klipp_h + glapp + N * diod_h + glapp + tv_h
    starter = {round(t["start"] * px_per_s) for t in manus.TAGNINGAR}
    sekunder = {round(s * px_per_s) for s in range(0, int(manus.LANGD_S) + 1, 2)}
    rader = []
    for y in range(klipp_h):
        rad = []
        for x in range(w):
            if x in starter:
                c = (255, 255, 255)
            elif x in sekunder and y >= klipp_h - 3:
                c = (90, 90, 90)
            else:
                c = (20, 20, 20)
            rad += c
        rader.append(rad)
    rader += [[20, 20, 20] * w] * glapp
    for d in range(N):
        rad = []
        for x in range(w):
            r = rutor[min(len(rutor) - 1, int(x / px_per_s * fps))][d]
            rad += (_srgb(r[0]), _srgb(r[1]), _srgb(r[2]))
        rader += [rad] * diod_h
    rader += [[20, 20, 20] * w] * glapp
    tv = []
    for x in range(w):
        t = x / px_per_s
        bild = [b for s, b in manus.TV if s <= t][-1]
        tv += tv_farg(bild)
    rader += [tv] * tv_h
    _png(sokvag, w, h, rader)


def main():
    rutor = rakna_ut()
    if "--ascii" in sys.argv:
        tecken = " .:-=+*#%@"
        for i, r in enumerate(rutor[:: manus.FPS // 3]):
            rad = "".join(tecken[min(9, int(sum(c) / 765 * 10))] for c in r)
            print(f"{i / 3:5.1f}s |{rad}|")
        return
    ut = HAR / "ut"
    ut.mkdir(exist_ok=True)
    ljusspar.skriv_png(rutor, ut / "ljusspar.png")
    oversikt(rutor, ut / "ljusoversikt.png")
    print(f"{len(rutor)} rutor → {ut / 'ljusspar.png'}, {ut / 'ljusoversikt.png'}")


if __name__ == "__main__":
    main()
