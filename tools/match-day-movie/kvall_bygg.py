#!/usr/bin/env python3
"""
Derbykvällen, från rutorna till en färdig mp4: titlarna, slutskylten,
ljudet och kodningen.

    python3 tools/match-day-movie/kvall_bygg.py --kvalitet film
    python3 tools/match-day-movie/kvall_bygg.py --rutor ut/kvall/animatic --fps 10   # animatic, var tredje ruta

Ljudet: musik när laget kommer ut (euphoric-drop-3, dropet när lampan
vaknar), som ligger kvar svagt under matchen. Publiken (Freesound CC0, i
ljud/) hörs lågt från TV:n under hela matchen och vrålar vid målen. Slutminuternas musik
(euphoric-drop-2) kommer in med hjärtslaget, tystnar före 2–1 och slår in
med målet.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HAR = Path(__file__).resolve().parent
sys.path.insert(0, str(HAR))
import kvall_manus as K  # noqa: E402

UT = HAR / "ut" / "kvall"
LJUD = HAR / "ljud"
MUSIK = HAR / "musik" / "euphoric-drop-2.mp3"
MUSIK_INMARSCH = HAR / "musik" / "euphoric-drop-3.mp3"
MUSIK_INMARSCH_DROP = 50.1         # dropet i inmarschlåten: när laget kommer ut
VRAL = (125.85, 176.5, 25.95)      # publikens vrål i publikfilen, sekunder
PUBLIK_BADD = 76.0                 # en jämn bit utan vrål (76–125 s): TV-publiken
PUBLIK_BADD_DB = 2.0
TYPSNITT = HAR.parent / "produktfilm" / "typsnitt"
LOGGA = HAR.parent / "produktfilm" / "logga.png"

DROP_S = 58.05                     # dropet i låten
MUSIK_IN = K.SLUTSPURT             # musiken kommer in med hjärtslaget
MUSIK_FORSKJUT = DROP_S - K.AVGORANDE

# (start, slut, text, stil), filmsekunder.
TEXTER = [
    (0.8, 4.6, "IFB – SKELLEFTEÅ AIK", "tid"),
    (52.6, K.LANGD_S, "LövGlöd", "logga"),
    (53.3, K.LANGD_S, "Glöden från läktaren, hemma hos dig.", "under"),
    (54.1, K.LANGD_S, "FÖLJER VARJE MATCH  ·  FIRAR VARJE MÅL", "rad"),
]
STILAR = {
    "tid": dict(typsnitt="Barlow-SemiBold.ttf", storlek=0.034, x="w*0.06", y=0.885, tona=0.6,
                farg="white@0.85"),
    "under": dict(typsnitt="Barlow-Regular.ttf", storlek=0.036, x="(w-text_w)/2", y=0.245, tona=0.8),
    "rad": dict(typsnitt="Barlow-SemiBold.ttf", storlek=0.022, x="(w-text_w)/2", y=0.312, tona=0.8,
                farg="0xf8d12b"),
}
LOGGA_VERSAL, LOGGA_TOPP, LOGGA_TONA = 0.085, 0.095, 0.8
SLUTMORKER, SLUTMORKER_NER = 0.55, 0.48
TONA_IN_S, TONA_UT_S = 0.8, 1.4


def alfa(a, b, f):
    return (f"if(lt(t,{a}),0,if(lt(t,{a + f}),(t-{a})/{f},"
            f"if(lt(t,{b - f}),1,if(lt(t,{b}),({b}-t)/{f},0))))")


def kurva(punkter):
    """Styckvis linjär kurva i t som ffmpeg-uttryck: [(t, v), ...]."""
    ut = str(punkter[-1][1])
    for (t0, v0), (t1, v1) in reversed(list(zip(punkter, punkter[1:]))):
        ut = f"if(lt(t,{t1}),{v0}+({v1}-{v0})*(t-{t0})/{t1 - t0},{ut})"
    return f"if(lt(t,{punkter[0][0]}),{punkter[0][1]},{ut})"


def ljud(n0):
    """ffmpeg-ingångar och filtergraf som slutar i [ljud]; ljudfilerna är
    ingång n0 och framåt."""
    L = K.LANGD_S
    ing = [
        "-i", str(LJUD / "freesound-icmusic-detroit-publik-268932.mp3"),   # publikens vrål
        "-i", str(MUSIK_INMARSCH),
        "-i", str(MUSIK),
        "-i", str(LJUD / "freesound-icmusic-detroit-publik-268932.mp3"),   # TV-publiken
    ]
    g = []
    # Publiken hörs bara när det blir mål, och när matchen är vunnen: vrålen
    # ur publikfilen, utan tutor och arenamusik.
    vral = [(K.PP_MAL, VRAL[0], -2, 5.0), (K.AVGORANDE, VRAL[1], 0, 6.0), (K.AVGORANDE + 0.15, VRAL[0], -4, 5.0),
            (K.SLUTSIGNAL, VRAL[2], -3, 5.5)]
    for i, (t, kalla, db, len_) in enumerate(vral):
        g.append(f"[{n0}:a]atrim=start={kalla - 0.12}:end={kalla + len_},asetpts=PTS-STARTPTS,aresample=48000,"
                 f"aformat=channel_layouts=stereo,highpass=f=90,lowpass=f=7000,aecho=0.8:0.4:41:0.12,"
                 f"volume={db}dB,afade=t=in:d=0.08,afade=t=out:st={len_ - 2.2}:d=2.2,"
                 f"adelay={round((t - 0.1) * 1000)}:all=1[vral{i}]")
    # Inmarschen: musiken bygger i den släckta hallen och slår in i samma
    # stund som laget kommer ut och lampan vaknar.
    a = MUSIK_INMARSCH_DROP - (K.INMARSCH + 0.2)
    # Under matchen ligger den kvar på −4 dB (aldrig ett hål), lyfter till
    # full styrka med 1–1 och korsas över i slutminuternas musik.
    vol = kurva([(0, 0.8), (K.INMARSCH, 0.8), (K.INMARSCH + 0.2, 1.0), (K.NEDSLAPP - 0.4, 1.0),
                 (K.NEDSLAPP + 1.6, 0.63), (K.PP_MAL - 0.3, 0.63), (K.PP_MAL + 0.1, 1.0), (K.PP_MAL + 3.5, 1.0),
                 (K.PP_MAL + 5.5, 0.63), (K.SLUTSPURT - 0.5, 0.63), (K.SLUTSPURT + 2.5, 0.0)])
    g.append(f"[{n0 + 1}:a]atrim=start={a}:end={a + K.SLUTSPURT + 3.0},asetpts=PTS-STARTPTS,aresample=48000,"
             f"aformat=channel_layouts=stereo,volume='{vol}':eval=frame,afade=t=in:d=1.5,volume=-1dB[inm]")
    # Slutminuterna: in med hjärtslaget, tyst den sista halva sekunden före
    # 2–1, dropet med målet.
    a, b = K.AVGORANDE - 0.55, K.AVGORANDE - 0.05
    vol = (f"if(lt(t,{a - MUSIK_IN}),1,if(lt(t,{b - MUSIK_IN}),pow(1-(t-{a - MUSIK_IN})/{b - a},2),"
           f"if(lt(t,{K.AVGORANDE - MUSIK_IN}),0,1)))")
    g.append(f"[{n0 + 2}:a]atrim=start={MUSIK_IN + MUSIK_FORSKJUT}:end={L + MUSIK_FORSKJUT},asetpts=PTS-STARTPTS,"
             f"aresample=48000,aformat=channel_layouts=stereo,volume='{vol}':eval=frame,"
             f"afade=t=in:d=3.0,afade=t=out:st={L - MUSIK_IN - 2.5}:d=2.5,volume=-2dB,"
             f"adelay={round(MUSIK_IN * 1000)}:all=1[mus]")
    # TV:n: publiken i hallen, lågt under hela matchen och filtrerad som en
    # TV-högtalare. En jämn bit av publikfilen utan vrål. Tystnar med musiken
    # halvsekunden före 2–1 och tonar ut efter slutsignalen.
    a2, b2 = K.AVGORANDE - 0.55, K.AVGORANDE - 0.05
    bvol = kurva([(0, 0.0), (K.INMARSCH, 0.0), (K.INMARSCH + 1.5, 1.0), (a2, 1.0), (b2, 0.0),
                  (K.AVGORANDE, 0.0), (K.AVGORANDE + 0.3, 1.0), (K.SLUTSIGNAL + 3.0, 1.0), (K.SLUTSIGNAL + 6.0, 0.0)])
    g.append(f"[{n0 + 3}:a]atrim=start={PUBLIK_BADD}:end={PUBLIK_BADD + L},asetpts=PTS-STARTPTS,aresample=48000,"
             f"aformat=channel_layouts=stereo,highpass=f=180,lowpass=f=5500,"
             f"equalizer=f=2500:t=q:w=1.2:g=3,volume='{bvol}':eval=frame,volume={PUBLIK_BADD_DB}dB[tv]")
    # Lägenheten: ett svagt brus under allt.
    g.append(f"anoisesrc=c=brown:r=48000:a=0.006:d={L},aformat=channel_layouts=stereo,lowpass=f=400[rum]")
    # Rummet först: amix tar sin starttid från första ingången.
    spar = "[rum][inm][tv]" + "".join(f"[vral{i}]" for i in range(len(vral))) + "[mus]"
    g.append(f"{spar}amix=inputs={len(vral) + 4}:normalize=0:duration=longest,atrim=end={L},"
             f"volume=1dB,alimiter=limit=0.89:level=false[ljud]")
    return ing, g


def klipp(rutor: Path, fps: int, ut: Path, korn: bool):
    L = K.LANGD_S
    forsta = min(int(p.stem) for p in rutor.glob("*.png"))
    with open(rutor / f"{forsta:04d}.png", "rb") as f:
        h = f.read(24)
    bw, bh = int.from_bytes(h[16:20], "big"), int.from_bytes(h[20:24], "big")
    textdir = UT / "texter"
    textdir.mkdir(parents=True, exist_ok=True)
    g = []
    forra = "[0:v]"
    if fps != K.FPS:
        g.append(f"[0:v]fps={K.FPS}[v0]")
        forra = "[v0]"
    loggor = [(a, b) for a, b, _, s in TEXTER if s == "logga"]
    a0 = min(a for a, _ in loggor) - 0.6
    g.append(f"color=c=black:s={bw}x{bh}:r={K.FPS}:d={L},format=rgba,"
             f"geq=r=0:g=0:b=0:a='255*{SLUTMORKER}*pow(max(0,1-Y/(H*{SLUTMORKER_NER})),1.5)',"
             f"fade=t=in:st={a0}:d=1.4:alpha=1[mork]")
    g.append(f"{forra}[mork]overlay=enable='gte(t,{a0})'[vm]")
    forra = "[vm]"
    lh = round(bh * LOGGA_VERSAL * 1000 / (832 - 144))
    ly = round(bh * LOGGA_TOPP - lh * 144 / 1000)
    a, b = loggor[0]
    g.append(f"[1:v]scale=-1:{lh},format=rgba,fade=t=in:st={a}:d={LOGGA_TONA}:alpha=1[lg]")
    g.append(f"{forra}[lg]overlay=x=(W-w)/2:y={ly}:enable='between(t,{a},{b})'[vl]")
    forra = "[vl]"
    f_ = []
    for i, (a, b, text, stil) in enumerate(TEXTER):
        if stil == "logga":
            continue
        s = STILAR[stil]
        tf = textdir / f"{i}.txt"
        tf.write_text(text, encoding="utf-8")
        slut = b if b < L else L + 1
        f_.append(f"drawtext=fontfile='{TYPSNITT / s['typsnitt']}':textfile='{tf}'"
                  f":fontsize=h*{s['storlek']}:fontcolor={s.get('farg', 'white')}"
                  f":shadowcolor=black@0.55:shadowx=0:shadowy=2:x={s['x']}:y=h*{s['y']}"
                  f":alpha='{alfa(a, slut, s['tona'])}':enable='between(t,{a},{slut})'")
    if korn:
        # Lite korn, som en kamera i ett skumt rum.
        f_.append("noise=c0s=5:c0f=t+u:c1s=2:c1f=t+u:c2s=2:c2f=t+u")
    f_ += [f"fade=t=in:st=0:d={TONA_IN_S}", f"fade=t=out:st={L - TONA_UT_S}:d={TONA_UT_S}", "format=yuv420p"]
    g.append(f"{forra}{','.join(f_)}[ut]")
    ing, lg = ljud(2)
    cmd = ["ffmpeg", "-loglevel", "error", "-stats", "-y",
           "-framerate", str(fps), "-pattern_type", "glob", "-i", str(rutor / "????.png"),
           "-framerate", str(K.FPS), "-loop", "1", "-t", str(L), "-i", str(LOGGA), *ing,
           "-filter_complex", ";".join(g + lg), "-map", "[ut]", "-map", "[ljud]",
           "-t", str(L), "-c:a", "aac", "-b:a", "256k",
           "-c:v", "libx264", "-preset", "slow", "-crf", "16",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-movflags", "+faststart", str(ut)]
    print("[kvall] klipper →", ut)
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kvalitet", default="film")
    ap.add_argument("--rutor")
    ap.add_argument("--fps", type=int, default=K.FPS)
    ap.add_argument("--ut")
    ap.add_argument("--utan-korn", action="store_true")
    a = ap.parse_args()
    rutor = Path(a.rutor) if a.rutor else UT / f"rutor-{a.kvalitet}"
    ut = Path(a.ut) if a.ut else UT / f"lovglod-derbykvall-{a.kvalitet}.mp4"
    klipp(rutor, a.fps, ut, not a.utan_korn)


if __name__ == "__main__":
    main()
