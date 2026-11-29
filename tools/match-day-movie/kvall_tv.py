"""
Tv-bilden till Derbykvällen: en bildföljd, en bild per filmruta, ur
simuleringens klipp (tools/visionite-arena/shots/kv0_0000.jpg …).

    python3 tools/match-day-movie/kvall_tv.py

Klippen spelas i realtid och läggs så att händelserna i dem hamnar på
manusets sekunder (kvall_manus.py): inmarschen från filmens början (laget
kommer ut på INMARSCH), nedsläppet på NEDSLAPP, utvisningen på UTVISNING och
så vidare. Mellan tagningarna i rummet får tv:n hoppa i
matchen — tiden har gått. Bilderna länkas, de kopieras inte.
"""

import os
from pathlib import Path

import kvall_manus as K

HAR = Path(__file__).resolve().parent
SHOTS = HAR.parent / "visionite-arena" / "shots"
UT = HAR / "ut" / "kvall" / "tv"

# Klippens händelser, i klippens rutor (derbyKvall() loggar dem).
KLIPP = dict(
    kvs=dict(drop=108),
    kv2=dict(penalty=572, goal=975),
    kv4=dict(goal=746, horn=1282),
)


_antal = {}


def antal(klipp):
    if klipp not in _antal:
        _antal[klipp] = len(list(SHOTS.glob(f"{klipp}_*.jpg")))
    return _antal[klipp]


def kalla(t):
    """(klipp, ruta) som tv:n visar vid filmsekunden t."""
    if t < 9.0:
        return "kv0", round(t * K.FPS)          # inmarsch() spelas in med laget ute på INMARSCH
    if t < 11.5:
        return "kvs", KLIPP["kvs"]["drop"] + round((t - K.NEDSLAPP) * K.FPS)
    if t < 15.0:
        return "kv2", KLIPP["kv2"]["penalty"] + round((t - K.UTVISNING) * K.FPS)
    if t < 27.0:
        return "kv2", KLIPP["kv2"]["goal"] + round((t - K.PP_MAL) * K.FPS)
    if t < 41.0:
        return "kv4", KLIPP["kv4"]["goal"] + round((t - K.AVGORANDE) * K.FPS)
    return "kv4", KLIPP["kv4"]["horn"] + round((t - K.SLUTSIGNAL) * K.FPS)


def main():
    UT.mkdir(parents=True, exist_ok=True)
    for f in UT.glob("*.jpg"):
        f.unlink()
    n = round(K.LANGD_S * K.FPS)
    for f in range(1, n + 1):
        t = (f - 1) / K.FPS
        k, r = kalla(t)
        r = max(0, min(antal(k) - 1, r))
        src = SHOTS / f"{k}_{r:04d}.jpg"
        assert src.exists(), src
        os.symlink(os.path.relpath(src, UT), UT / f"{f:04d}.jpg")
    print(f"{n} rutor i {UT}")


if __name__ == "__main__":
    main()
