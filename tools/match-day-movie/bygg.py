#!/usr/bin/env python3
"""
Matchdag — LövGlöds reklamfilm, från lampans STL-filer och firmwarens
ljuslägen till en färdig mp4.

    python3 tools/match-day-movie/bygg.py --kvalitet skiss # animatic, 640×360
    python3 tools/match-day-movie/bygg.py                  # utkast, 960×540
    python3 tools/match-day-movie/bygg.py --kvalitet film  # 1080p
    python3 tools/match-day-movie/bygg.py --kvalitet final # 1080p, slutversionen
    python3 tools/match-day-movie/bygg.py --stillbild 61,1745,2431
    python3 tools/match-day-movie/bygg.py --bara-klipp     # bara titlar, ljud och kodning
    python3 tools/match-day-movie/bygg.py --om             # släng gamla rutor först

Fyra steg:

  1. produktfilmens ljusspar.py räknar fram vad lampans dioder visar i varje
     ruta, med den här filmens manus (manus.py, LJUS).
  2. tv.py renderar matchsändningen med Eevee till ut/tv_ra-<kvalitet>/, en
     bild per ruta där tv:n är på, och tvgrafik.py lägger på tv-grafiken
     (Chrome ritar den ur tvgrafik.html) och skriver ut/tv-<kvalitet>/, en
     bild per ruta i filmen. Sändningen har egna kvaliteter (TV_KVALITET) och
     delas av filmkvaliteter som har samma.
  3. scen.py bygger lägenheten, huset och gården, lägger sändningen på tv:n
     och renderar varje tagning i manus.py med Cycles.
  4. ffmpeg lägger på titlarna och musiken, gör tystnaden före dropet och
     tonar in och ut.

Rutor som redan finns renderas inte om, så ett avbrutet bygge fortsätter där
det slutade. Har manus.py eller scenfilerna ändrats sedan rutorna gjordes:
kör med --om (och släng ut/tv_ra-*/ och ut/tv-*/ om sändningen ändrats),
annars blandas gamla och nya rutor.

Kräver Blender 5.2, Google Chrome och ffmpeg med libfreetype.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

HAR = Path(__file__).resolve().parent
sys.path.insert(0, str(HAR))
import manus  # noqa: E402

UT = HAR / "ut"
LJUD = HAR / "ljud"            # publikljuden, hämtas av bygg.py (checkas inte in)
# Sändningens kvalitet för varje filmkvalitet (tv.py:s KVALITET). Tv:n tar
# en del av bilden, så den behöver inte vara skarpare än filmen.
TV_KVALITET = {"skiss": "skiss", "utkast": "skiss", "film": "utkast", "final": "final"}
PRODUKTFILM = HAR.parent / "produktfilm"
TYPSNITT = PRODUKTFILM / "typsnitt"
LOGGA = PRODUKTFILM / "logga.png"

# Titlarnas stil, i andelar av bildens höjd. Klockslagen står nere till
# vänster som en tyst tidsstämpel; slutskylten står över lampan i slutbilden,
# på den mörka väggen ovanför lövet.
STILAR = {
    "tid":   dict(typsnitt="Barlow-SemiBold.ttf", storlek=0.045, x="w*0.06", y=0.86, tona=0.5,
                  farg="white@0.92"),
    "under": dict(typsnitt="Barlow-Regular.ttf", storlek=0.036, x="(w-text_w)/2", y=0.245, tona=0.8),
    "rad":   dict(typsnitt="Barlow-SemiBold.ttf", storlek=0.022, x="(w-text_w)/2", y=0.312, tona=0.8,
                  farg="0xf8d12b"),
}

# Logotypen: logga.png är produktfilmens (site/assets/logo-dark.svg i 8 px per
# SVG-enhet). Versalerna går från rad 144 till 832 av 1000.
LOGGA_VERSAL = 0.085
LOGGA_TOPP = 0.095
LOGGA_TONA = 0.8
# Överkanten mörknar under slutskylten, så att texten bär; lampan nedanför
# lämnas orörd.
SLUTMORKER = 0.55
SLUTMORKER_NER = 0.48            # var mörkret har tonat bort, i andelar av höjden


def blender() -> str:
    for kandidat in (shutil.which("blender"), "/Applications/Blender.app/Contents/MacOS/Blender"):
        if kandidat and Path(kandidat).exists():
            return kandidat
    sys.exit("Hittar inte Blender. brew install --cask blender")


def kor_blender(skript: str, args: list[str], etikett: str):
    cmd = [blender(), "-b", "--factory-startup", "-P", str(HAR / skript), "--", *args]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for rad in proc.stdout:
        # Blender pratar mycket; visa bara färdiga rutor och fel.
        if "Saved:" in rad or "Error" in rad or "Traceback" in rad or rad.startswith(f"[{etikett}]"):
            print("  ", rad.rstrip(), flush=True)
    if proc.wait():
        sys.exit(f"Blender ({skript}) avslutade med {proc.returncode}")


def tv_sandning(kvalitet: str) -> Path:
    """Rendera det som saknas av sändningen och lägg på grafiken. tv.py och
    tvgrafik.py hoppar över rutor som redan är klara."""
    tvk = TV_KVALITET[kvalitet]
    ra, tv = UT / f"tv_ra-{tvk}", UT / f"tv-{tvk}"
    print(f"[bygg] tv-sändningen ({tvk}) →", tv)
    kor_blender("tv.py", ["--ut", str(ra), "--kvalitet", tvk], "tv")
    subprocess.run([sys.executable, str(HAR / "tvgrafik.py"), "--ra", str(ra), "--ut", str(tv)], check=True)
    return tv


def alfa(a: float, b: float, f: float) -> str:
    """Toning in och ut för drawtext, som uttryck i t."""
    return (f"if(lt(t,{a}),0,if(lt(t,{a + f}),(t-{a})/{f},"
            f"if(lt(t,{b - f}),1,if(lt(t,{b}),({b}-t)/{f},0))))")


def tystnad() -> str:
    """Volymkurvan runt dropet: ner till tyst, tyst, och tillbaka i ett slag."""
    a, b, c = (x - manus.START_S for x in manus.MUSIK["tysta"])
    return (f"volume='if(lt(t,{a}),1,if(lt(t,{b}),pow(1-(t-{a})/{b - a},2),"
            f"if(lt(t,{c}),0,1)))':eval=frame")


def hamta_ljud():
    """Ladda ner publikljuden som saknas i ljud/ (JUBEL i manuset)."""
    import urllib.request
    LJUD.mkdir(exist_ok=True)
    for j in manus.JUBEL:
        fil = LJUD / j["fil"]
        if not fil.exists():
            print("[bygg] hämtar", j["url"])
            urllib.request.urlretrieve(j["url"], fil)


def ljudgraf(forsta_input: int) -> tuple[list[str], list[str]]:
    """Musiken med tystnaden före dropet, och publiken från JUBEL ovanpå.
    Ger ffmpeg-ingångarna för publikljuden och filtergrafen, som slutar i
    [ljud]. Musiken är ingång 1. Tiderna räknas om till filmens."""
    s0 = manus.START_S
    langd = manus.LANGD_S - s0
    m = manus.MUSIK
    hamta_ljud()
    ingangar, graf, spar = [], [], ["[mus]"]
    graf.append(f"[1:a]{tystnad()},afade=t=in:st=0:d={manus.TONA_IN_S},"
                f"afade=t=out:st={langd - m['tona_ut_s']}:d={m['tona_ut_s']}[mus]")
    for i, j in enumerate(manus.JUBEL):
        ingangar += ["-i", str(LJUD / j["fil"])]
        ut0, ut1 = j["ut"]
        fordrojning = round((j["start"] - s0) * 1000)
        filt = [f"atrim=start={j['fran']}:end={j['fran'] + ut1 - j['start']}", "asetpts=PTS-STARTPTS",
                "aresample=48000", "aformat=channel_layouts=stereo", f"volume={j['db']}dB"]
        if j["in_s"] > 0:
            filt.append(f"afade=t=in:st=0:d={j['in_s']}")
        filt += [f"afade=t=out:st={ut0 - j['start']}:d={ut1 - ut0}", f"adelay={fordrojning}:all=1"]
        graf.append(f"[{forsta_input + i}:a]{','.join(filt)}[j{i}]")
        spar.append(f"[j{i}]")
    # Ihop utan att sänka något, och en begränsare så att toppen vid målet
    # inte klipper.
    graf.append(f"{''.join(spar)}amix=inputs={len(spar)}:normalize=0:duration=first,"
                f"alimiter=limit=0.89:level=false:latency=true[ljud]")
    return ingangar, graf


def bara_ljud(ut: Path):
    """Bara filmens ljud, för att lyssna på mixen utan att klippa bilden."""
    s0 = manus.START_S
    ingangar, graf = ljudgraf(2)
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
           "-ss", str(manus.MUSIK["start_s"] + s0), "-t", str(manus.LANGD_S - s0),
           "-i", str(HAR / manus.MUSIK["fil"]), *ingangar,
           "-filter_complex", ";".join(graf), "-map", "[ljud]", "-c:a", "aac", "-b:a", "256k", str(ut)]
    print("[bygg] ljudet →", ut)
    subprocess.run(cmd, check=True)


def klipp(rutor_dir: Path, ut: Path):
    # Rutorna är numrerade i berättelsens tid; filmen börjar vid START_S, och
    # alla tider nedan räknas om till filmens.
    forsta, sista = manus.forsta_ruta(), manus.antal_rutor()
    s0 = manus.START_S
    antal = sum((rutor_dir / f"{f:04d}.png").exists() for f in range(forsta, sista + 1))
    if antal < sista - forsta + 1:
        print(f"[bygg] obs: {antal} av {sista - forsta + 1} rutor finns — klipper det som finns")

    textdir = UT / "texter"
    textdir.mkdir(parents=True, exist_ok=True)
    langd = manus.LANGD_S - s0
    with open(rutor_dir / f"{forsta:04d}.png", "rb") as f:
        huvud = f.read(24)
    bild_b = int.from_bytes(huvud[16:20], "big")
    bild_h = int.from_bytes(huvud[20:24], "big")

    graf = []
    forra = "[0:v]"
    texter = [(a - s0, b - s0, text, stil) for a, b, text, stil in manus.TEXTER if b > s0]
    loggor = [(a, b) for a, b, _, stil in texter if stil == "logga"]
    if loggor:
        # Mörkret under slutskylten: en toning från överkanten.
        a0 = min(a for a, _ in loggor) - 0.6
        graf.append(f"color=c=black:s={bild_b}x{bild_h}:r={manus.FPS}:d={langd},format=rgba,"
                    f"geq=r=0:g=0:b=0:a='255*{SLUTMORKER}*pow(max(0,1-Y/(H*{SLUTMORKER_NER})),1.5)',"
                    f"fade=t=in:st={a0}:d=1.4:alpha=1[mork]")
        graf.append(f"{forra}[mork]overlay=enable='gte(t,{a0})'[vm]")
        forra = "[vm]"
        logga_h = round(bild_h * LOGGA_VERSAL * 1000 / (832 - 144))
        logga_y = round(bild_h * LOGGA_TOPP - logga_h * 144 / 1000)
        graf.append(f"[2:v]scale=-1:{logga_h},format=rgba,split={len(loggor)}"
                    + "".join(f"[lg{i}]" for i in range(len(loggor))))
        for i, (a, b) in enumerate(loggor):
            graf.append(
                f"[lg{i}]fade=t=in:st={a}:d={LOGGA_TONA}:alpha=1,"
                f"fade=t=out:st={b - LOGGA_TONA}:d={LOGGA_TONA}:alpha=1[lgt{i}]")
            graf.append(f"{forra}[lgt{i}]overlay=x=(W-w)/2:y={logga_y}"
                        f":enable='between(t,{a},{b})'[v{i}]")
            forra = f"[v{i}]"

    filter_ = []
    for i, (a, b, text, stil) in enumerate(texter):
        if stil == "logga":
            continue
        s = STILAR[stil]
        # Texten går via fil, så att å, ä, ö och skiljetecken slipper escapas.
        tf = textdir / f"{i}.txt"
        tf.write_text(text, encoding="utf-8")
        filter_.append(
            f"drawtext=fontfile='{TYPSNITT / s['typsnitt']}':textfile='{tf}'"
            f":fontsize=h*{s['storlek']}:fontcolor={s.get('farg', 'white')}"
            f":shadowcolor=black@0.55:shadowx=0:shadowy=2"
            f":x={s['x']}:y=h*{s['y']}"
            f":alpha='{alfa(a, b, s['tona'])}':enable='between(t,{a},{b})'")
    filter_ += [
        f"fade=t=in:st=0:d={manus.TONA_IN_S}",
        f"fade=t=out:st={langd - manus.TONA_UT_S}:d={manus.TONA_UT_S}",
        "format=yuv420p",
    ]
    m = manus.MUSIK
    cmd = ["ffmpeg", "-loglevel", "error", "-stats", "-y",
           "-framerate", str(manus.FPS), "-start_number", str(forsta),
           "-i", str(rutor_dir / "%04d.png"),
           # Låten från filmens start, oklippt, lika lång som filmen.
           "-ss", str(m["start_s"] + s0), "-t", str(langd), "-i", str(HAR / m["fil"]),
           "-framerate", str(manus.FPS), "-loop", "1", "-t", str(langd), "-i", str(LOGGA)]
    graf.append(f"{forra}{','.join(filter_)}[ut]")
    ingangar, ljud = ljudgraf(3)
    cmd += ingangar
    graf += ljud
    cmd += ["-filter_complex", ";".join(graf), "-map", "[ut]", "-map", "[ljud]",
            "-c:a", "aac", "-b:a", "256k", "-shortest",
            "-c:v", "libx264", "-preset", "slow", "-crf", "16",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-movflags", "+faststart", str(ut)]
    print("[bygg] klipper →", ut)
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--kvalitet", default="utkast", choices=["skiss", "utkast", "film", "final"])
    ap.add_argument("--stillbild", help="bara de här rutorna, t.ex. 61,1745,2431")
    ap.add_argument("--bara-klipp", action="store_true", help="rendera inget, klipp det som finns")
    ap.add_argument("--bara-ljud", action="store_true", help="bara ljudet, till ut/lovglod-matchdag-ljud.m4a")
    ap.add_argument("--om", action="store_true", help="släng tidigare rutor i den här kvaliteten")
    a = ap.parse_args()

    if a.bara_ljud:
        bara_ljud(UT / "lovglod-matchdag-ljud.m4a")
        return
    rutor_dir = UT / ("stillbilder" if a.stillbild else f"rutor-{a.kvalitet}")
    if a.om and rutor_dir.exists():
        shutil.rmtree(rutor_dir)
    rutor_dir.mkdir(parents=True, exist_ok=True)

    if not a.bara_klipp:
        print("[bygg] ljusspåret")
        subprocess.run([sys.executable, str(HAR / "lampljus.py")], check=True)
        tv_dir = tv_sandning(a.kvalitet)
        print("[bygg] renderar", a.kvalitet, "→", rutor_dir)
        args = ["--kvalitet", a.kvalitet, "--ut", str(rutor_dir), "--tv", str(tv_dir)]
        if a.stillbild:
            args += ["--stillbild", a.stillbild]
        kor_blender("scen.py", args, "scen")
    if not a.stillbild:
        klipp(rutor_dir, UT / f"lovglod-matchdag-{a.kvalitet}.mp4")


if __name__ == "__main__":
    main()
