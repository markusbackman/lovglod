"""
Tv-grafiken på sändningen: resultatrutan, skylten före matchen, målskylten
och slutresultatet. Grafiken ritas av tvgrafik.html — Chrome utan fönster
sparar en genomskinlig bild per unikt läge — och ffmpeg lägger den på tv.py:s
bilder (ut/tv_ra). Resultatet blir ut/tv/0001.png …, en bild per filmruta,
svart där tv:n är av; scen.py lägger den serien på tv-panelen.

    python3 tools/match-day-movie/tvgrafik.py [--ra ut/tv_ra] [--ut ut/tv] [--om]

Vad grafiken visar står i manus.py (RESULTAT, MATCHKLOCKA, KLOCKAN_GAR,
SLUTSIGNAL_S): klockan räknar ner det som är kvar av perioden, står still
före nedsläppet och efter målet, och visar SLUT efter slutsignalen. Målet
syns i resultatrutan en halv sekund efter att pucken gått in, som i en
riktig sändning.
"""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

HAR = Path(__file__).resolve().parent
sys.path.insert(0, str(HAR))
import manus as M  # noqa: E402

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
FPS = M.FPS
PERIOD = {1: "1:a", 2: "2:a", 3: "3:e"}
MAL_T = M.RESULTAT[-1][0]
MAL_SYNS = MAL_T + 0.55          # resultatrutan byter siffra
MAL_NR = 87
# Skyltarna: (namn, in, ut).
SKYLTAR = [("infor", 31.0, 35.4), ("mal", 59.3, 64.5), ("slut", 67.0, 74.6)]
BUG = [(37.4, 37.8, "ut"), (46.0, 46.45, "in")]      # resultatrutan glider ut och in


def steg(lista, t):
    v = lista[0][1:]
    for rad in lista:
        if rad[0] <= t:
            v = rad[1:]
    return v


def tv_pa(t):
    return steg(M.TV, t)[0] != "av"


def klocka(t):
    """(period, sekunder kvar) vid t."""
    start = [r for r in M.MATCHKLOCKA if r[0] <= t][-1]
    s, per, kvar = start
    gatt = sum(max(0.0, min(t, b) - max(s, a)) for a, b in M.KLOCKAN_GAR)
    return per, max(0.0, kvar - gatt)


def mmss(sek):
    sek = math.ceil(sek - 1e-6)
    return f"{sek // 60:02d}:{sek % 60:02d}"


def ease_in_ut(t, a, b, fade=0.4):
    if t < a or t >= b:
        return 0.0
    return min(1.0, (t - a) / fade, (b - t) / fade)


def lage(t):
    """Grafikens läge vid t, som en dict för tvgrafik.html."""
    bug = 1.0
    if t >= BUG[0][0]:
        bug = max(0.0, 1 - (t - BUG[0][0]) / (BUG[0][1] - BUG[0][0]))
    if t >= BUG[1][0]:
        bug = min(1.0, (t - BUG[1][0]) / (BUG[1][1] - BUG[1][0]))
    resultat = [(MAL_SYNS if s == MAL_T else s, h, b) for s, h, b in M.RESULTAT]
    hem, bor = steg(resultat, t)
    per, kvar = klocka(t)
    st = dict(bug=round(bug, 3), hem=hem, bor=bor, per=PERIOD[per], tid=mmss(kvar))
    if t >= M.SLUTSIGNAL_S:
        st["tid"] = "SLUT"
    if MAL_SYNS <= t < MAL_SYNS + 1.4:
        st["blixt"] = round(math.exp(-(t - MAL_SYNS) * 2.2) * (0.5 + 0.5 * math.cos((t - MAL_SYNS) * 14)), 2)
    for namn, a, b in SKYLTAR:
        u = ease_in_ut(t, a, b)
        if u > 0:
            mper, mkvar = klocka(MAL_T)
            mtid = mmss(20 * 60 - math.ceil(mkvar - 1e-6))
            hm, bm = steg(M.RESULTAT, MAL_T + 0.01)
            st.update(l3=namn, l3in=round(u, 3), malinfo=dict(hem=hm, bor=bm, nr=MAL_NR, per=PERIOD[mper], tid=mtid))
    return st


def nyckel(st):
    return json.dumps(st, sort_keys=True, ensure_ascii=False)


def skarmbild(st, fil):
    url = (HAR / "tvgrafik.html").as_uri() + "#" + urllib.parse.quote(nyckel(st))
    cmd = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
           "--default-background-color=00000000", "--window-size=1920,1080",
           "--virtual-time-budget=1500", f"--screenshot={fil}", url]
    # Chrome utan fönster dör ibland av sig själv (SIGKILL) när den körs
    # hundra gånger i rad; ett nytt försök brukar gå.
    for forsok in range(3):
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode == 0 and Path(fil).exists():
            return
        print(f"[tvgrafik] Chrome gav {r.returncode}, försöker igen", flush=True)
    raise subprocess.CalledProcessError(r.returncode, cmd)


def storlek(png):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", str(png)], capture_output=True, text=True, check=True)
    w, h = r.stdout.strip().split(",")
    return int(w), int(h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ra", default=str(HAR / "ut" / "tv_ra"))
    ap.add_argument("--ut", default=str(HAR / "ut" / "tv"))
    ap.add_argument("--om", action="store_true", help="gör om även rutor som redan finns")
    a = ap.parse_args()
    ra, ut = Path(a.ra), Path(a.ut)
    grafik = ut.parent / "tvgrafik"
    ut.mkdir(parents=True, exist_ok=True)
    grafik.mkdir(parents=True, exist_ok=True)
    n = M.antal_rutor()
    rarutor = sorted(ra.glob("[0-9][0-9][0-9][0-9].png"))
    if not rarutor:
        sys.exit(f"[tvgrafik] inga tv-bilder i {ra} — kör tv.py först")
    w, h = storlek(rarutor[0])

    # Lägena, ruta för ruta, och en bild per unikt läge.
    lagen, filer = {}, {}
    for f in range(1, n + 1):
        t = (f - 1) / FPS
        if tv_pa(t):
            lagen[f] = nyckel(lage(t))
    unika = sorted(set(lagen.values()))
    print(f"[tvgrafik] {len(unika)} lägen för grafiken")
    for k in unika:
        # Bilden heter som lägets fingeravtryck: ändras grafiken görs den om.
        fil = grafik / f"lage_{hashlib.sha1(k.encode()).hexdigest()[:12]}.png"
        if a.om or not fil.exists():
            skarmbild(json.loads(k), fil)
        filer[k] = fil

    # Svart där tv:n är av.
    svart = grafik / f"svart_{w}x{h}.png"
    if not svart.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=black:s={w}x{h}", "-frames:v", "1",
                        str(svart)], check=True)
    saknas = 0
    for f in range(1, n + 1):
        mal = ut / f"{f:04d}.png"
        if f not in lagen and (a.om or not mal.exists()):
            if mal.exists():
                mal.unlink()
            os.link(svart, mal)

    # Lägg grafiken på bilderna, i följder av rutor med samma läge.
    foljder = []
    for f in sorted(lagen):
        if not (ra / f"{f:04d}.png").exists():
            saknas += 1
            continue
        if not a.om and (ut / f"{f:04d}.png").exists() and (ut / f"{f:04d}.png").stat().st_mtime >= \
                (ra / f"{f:04d}.png").stat().st_mtime:
            continue
        if foljder and foljder[-1][1] == f - 1 and foljder[-1][2] == lagen[f]:
            foljder[-1][1] = f
        else:
            foljder.append([f, f, lagen[f]])
    for i, (f0, f1, k) in enumerate(foljder):
        # Lite skärpa och korn, som en sändningskamera; grafiken ovanpå, ren.
        filt = (f"[0:v]unsharp=5:5:0.35,noise=alls=3:allf=t,format=rgb24[b];"
                f"[1:v]scale={w}:{h}:flags=lanczos[g];[b][g]overlay=format=auto,format=rgb24")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-start_number", str(f0), "-framerate", str(FPS),
                        "-i", str(ra / "%04d.png"), "-loop", "1", "-i", str(filer[k]), "-filter_complex", filt,
                        "-frames:v", str(f1 - f0 + 1), "-start_number", str(f0), str(ut / "%04d.png")], check=True)
        if i % 20 == 0:
            print(f"[tvgrafik] {f0}–{f1} ({i + 1}/{len(foljder)})", flush=True)
    if saknas:
        print(f"[tvgrafik] obs: {saknas} tv-rutor saknas i {ra}")
    print(f"[tvgrafik] klart → {ut}")


if __name__ == "__main__":
    main()
