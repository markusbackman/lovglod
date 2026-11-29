#!/usr/bin/env python3
"""Filmen "Visionite Arena": den tomma arenan, inmarschen och en match som Löven vinner.

Bilderna (shots/) spelas in i webbläsaren med src/film.js (va1, va2, va9) och
src/clip.js derbyKvall() (kv2, kv4). Det här skriptet klipper ihop dem och lägger
på ljudet: inmarschlåten (match-day-movie/musik/euphoric-drop-3, dropet när laget
kommer ut), publiken från Freesound (CC0, match-day-movie/ljud/) med vrål vid målen
och slutsignalen, och målhornet syntetiserat som i src/sound.js.

    python3 tools/visionite-arena/film/bygg_film.py

Ger film/visionite-arena-film.mp4 (1080p30, hög kvalitet) och
film/visionite-arena-film-mobil.mp4 (för telefonen, +faststart).
"""
import subprocess
import sys
from pathlib import Path

HAR = Path(__file__).resolve().parent
ARENA = HAR.parent
SHOTS = ARENA / "shots"
MDM = ARENA.parent / "match-day-movie"
MUSIK = MDM / "musik" / "euphoric-drop-3.mp3"
MUSIK_DROP = 50.1                       # dropet i låten
PUBLIK = MDM / "ljud" / "freesound-icmusic-detroit-publik-268932.mp3"
VRAL = (125.85, 176.5, 25.95)           # vrål i publikfilen, sekunder
BADD = (76.0, 124.0)                    # jämn publik utan vrål
FPS = 30
UT = 1.4                                # film.js inmarsch(): laget kommer ut efter 1,4 s

# (klipp, första ruta, ruta efter sista, tona in s, tona ut s)
DELAR = [
    ("va1", 0, 420, 0.8, 1.2),          # den tomma arenan
    ("va2", 0, 600, 0.3, 0.0),          # inmarschen
    ("kv2", 900, 1426, 0.0, 0.0),       # powerplay, 1–1 och repris
    ("kv4", 640, 1030, 0.0, 0.0),       # 2–1 med en minut kvar
    ("kv4", 1150, 1643, 0.0, 0.8),      # slutsekunderna, slutsignalen, SLUTRESULTAT
    ("va9", 0, 150, 0.0, 1.0),          # slutskylten
]
HANDELSER = {"kv2": {"mal": 975}, "kv4": {"mal": 746, "horn": 1282}}


def tider():
    """Varje dels starttid i filmen och när målen och slutsignalen sker."""
    t, starts, mal, horn = 0.0, [], [], None
    for klipp, a, b, *_ in DELAR:
        starts.append(t)
        h = HANDELSER.get(klipp, {})
        if "mal" in h and a <= h["mal"] < b:
            mal.append(t + (h["mal"] - a) / FPS)
        if "horn" in h and a <= h["horn"] < b:
            horn = t + (h["horn"] - a) / FPS
        t += (b - a) / FPS
    return starts, mal, horn, t


def kurva(punkter):
    """Styckvis linjär volym över tiden som ffmpeg-uttryck."""
    e = str(punkter[-1][1])
    for (t0, v0), (t1, v1) in reversed(list(zip(punkter, punkter[1:]))):
        e = f"if(lt(t,{t1}),{v0}+({v1}-{v0})*(t-{t0})/{max(t1 - t0, 1e-3)},{e})"
    return f"if(lt(t,{punkter[0][0]}),{punkter[0][1]},{e})"


def horn_ljud(namn, t):
    """Målhornet ur sound.js: fyra sågtänder (155, 155, 233, 311 Hz), 2,6 s, med hallens eko."""
    toner = [(155, 9), (155, 0), (233, -6), (311, 4)]
    s = "+".join(f"0.07*2*(t*{f * 2 ** (c / 1200):.4f}-floor(t*{f * 2 ** (c / 1200):.4f}+0.5))" for f, c in toner)
    return (f"aevalsrc='{s}':s=48000:d=2.75,aformat=channel_layouts=stereo,lowpass=f=2400,"
            f"afade=t=in:d=0.05,afade=t=out:st=2.1:d=0.6,aecho=0.8:0.6:90|170:0.35|0.25,volume=-3dB,"
            f"adelay={round(t * 1000)}:all=1[{namn}]")


def main():
    starts, mal, horn, L = tider()
    print(f"längd {L:.2f} s, mål {[round(m, 2) for m in mal]}, slutsignal {horn:.2f}")
    # varje del som egen bildföljd med sina toningar, sedan ihop
    inp, vf = [], []
    for i, (klipp, a, b, tin, tut) in enumerate(DELAR):
        for r in (a, b - 1):
            if not (SHOTS / f"{klipp}_{r:04d}.jpg").exists():
                sys.exit(f"saknas: {klipp}_{r:04d}.jpg")
        inp += ["-framerate", str(FPS), "-start_number", str(a), "-i", str(SHOTS / f"{klipp}_%04d.jpg")]
        d = (b - a) / FPS
        f = f"[{i}:v]trim=end_frame={b - a},setpts=PTS-STARTPTS,scale=1920:1080,setsar=1,format=yuv420p"
        if tin:
            f += f",fade=t=in:d={tin}"
        if tut:
            f += f",fade=t=out:st={d - tut:.3f}:d={tut}"
        vf.append(f + f"[d{i}]")
    nv = len(DELAR)
    video = ";".join(vf) + ";" + "".join(f"[d{i}]" for i in range(nv)) + f"concat=n={nv}:v=1:a=0[v]"
    if True:
        b_in = starts[1]
        spel = starts[2]
        slut = starts[-1]
        # musiken: dropet när laget kommer ut
        off = MUSIK_DROP - (b_in + UT)
        mvol = kurva([(0, 0.45), (b_in + UT - 0.3, 0.55), (b_in + UT, 1.0), (spel - 1.0, 1.0), (spel + 0.5, 0.42),
                      (horn, 0.42), (horn + 1.5, 0.95), (L, 0.95)])
        g = [f"[{nv}:a]atrim=start={off:.3f}:end={off + L:.3f},asetpts=PTS-STARTPTS,aresample=48000,"
             f"aformat=channel_layouts=stereo,volume='{mvol}':eval=frame,afade=t=in:d=2.5,"
             f"afade=t=out:st={L - 3.5:.3f}:d=3.5,volume=-3dB[mus]"]
        # publiken: tyst i den tomma arenan, vaknar med inmarschen, ligger under matchen
        pvol = kurva([(0, 0.0), (b_in, 0.0), (b_in + UT + 1.0, 0.9), (spel, 0.9), (spel + 0.5, 1.0),
                      (slut - 1.0, 1.0), (L, 0.0)])
        bl = BADD[1] - BADD[0]
        g.append(f"[{nv + 1}:a]atrim=start={BADD[0]}:end={BADD[1]},asetpts=PTS-STARTPTS,aresample=48000,"
                 f"aformat=channel_layouts=stereo,aloop=loop=3:size={int(bl * 48000)},atrim=end={L},"
                 f"volume='{pvol}':eval=frame,volume=1dB[badd]")
        vral = [(mal[0], VRAL[0], 0, 5.5), (mal[1], VRAL[1], 1, 6.5), (horn, VRAL[2], 0, 8.0),
                (b_in + UT + 0.2, VRAL[0], -5, 5.0)]
        for i, (t, k, db, d) in enumerate(vral):
            g.append(f"[{nv + 1}:a]atrim=start={k - 0.15}:end={k + d},asetpts=PTS-STARTPTS,aresample=48000,"
                     f"aformat=channel_layouts=stereo,afade=t=in:d=0.15,afade=t=out:st={d - 1.8}:d=1.8,"
                     f"volume={db}dB,adelay={round((t - 0.05) * 1000)}:all=1[vral{i}]")
        horn_t = [b_in + UT, *mal, horn]
        for i, t in enumerate(horn_t):
            g.append(horn_ljud(f"horn{i}", t))
        g.append(f"anoisesrc=c=brown:r=48000:a=0.012:d={L},aformat=channel_layouts=stereo,lowpass=f=300,"
                 f"volume='{kurva([(0, 1.0), (b_in, 1.0), (b_in + 2, 0.0)])}':eval=frame[rum]")
        spar = "[rum][mus][badd]" + "".join(f"[vral{i}]" for i in range(len(vral))) + \
               "".join(f"[horn{i}]" for i in range(len(horn_t)))
        g.append(f"{spar}amix=inputs={3 + len(vral) + len(horn_t)}:normalize=0:duration=first,atrim=end={L},"
                 f"loudnorm=I=-14:TP=-1.2:LRA=9,aresample=48000[a]")

        filt = ";".join([video] + g)
        ut = HAR / "visionite-arena-film.mp4"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stats",
               *inp, "-i", str(MUSIK), "-i", str(PUBLIK),
               "-filter_complex", filt, "-map", "[v]", "-map", "[a]",
               "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-profile:v", "high", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(ut)]
        subprocess.run(cmd, check=True)
    mobil = HAR / "visionite-arena-film-mobil.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(ut),
                    "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-maxrate", "6M", "-bufsize", "12M",
                    "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", str(mobil)], check=True)
    print(ut, mobil)


if __name__ == "__main__":
    main()
