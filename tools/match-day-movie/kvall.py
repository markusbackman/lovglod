"""
Derbykvällen: en kväll i lägenheten när Björklöven möter Skellefteå AIK.
Tv:n visar Visionite Arena-simuleringens sändning (tools/visionite-arena,
derbyKvall() i src/clip.js) och LövGlöd på tv-bänken svarar på det som
händer: standbyglöden som vaknar när laget kommer ut, matchglöden, powerplayets gröna ton,
fyrverkeriet vid 1–1, hjärtslaget i slutminuterna, det avgörande målet,
segerdansen.

    python3 tools/match-day-movie/tillgangar.py           # möblerna, en gång
    python3 tools/match-day-movie/kvall_tv.py             # tv-bilden ur simuleringens klipp
    blender -b --factory-startup -P tools/match-day-movie/kvall.py -- [flaggor]

    --kvalitet skiss|utkast|film|final   (utkast är standard)
    --stillbild 100,260      bara enstaka rutor
    --rutor 1-600            bara de här rutorna
    --ut <katalog>           vart rutorna skrivs (ut/kvall/rutor-<kvalitet>)
    --spara <fil.blend>
    --skriv_over ja           rendera om rutor som redan finns

Rummet är Matchdags (rummet.py) med lägenheten inredd på nytt i hemmet.py:
riktiga ytor och möbler, praktiska lampor och det som blir liggande en
matchkväll. Lampan och dess ljus är filmens, ur firmwarens ljuslägen.
"""

import importlib.util
import sys
from pathlib import Path

HAR = Path(__file__).resolve().parent
sys.path.insert(0, str(HAR))

# Matchdags manus laddas först och skrivs om till kvällens, innan bas räknar
# ut filmens längd ur det.
_spec = importlib.util.spec_from_file_location("matchdag_manus", HAR / "manus.py")
M = importlib.util.module_from_spec(_spec)
sys.modules["matchdag_manus"] = M
_spec.loader.exec_module(M)
import kvall_manus as K  # noqa: E402

K.skriv_over(M)

import bpy  # noqa: E402

import bas  # noqa: E402
K.lagg_till_lagen(bas.ljusspar)
_s = importlib.util.spec_from_file_location("matchdag_scen", HAR / "scen.py")
scen = importlib.util.module_from_spec(_s)
_s.loader.exec_module(scen)
# Lampan lyser som den riktiga: en WS2812-diod på full styrka ger 2–5 lumen,
# och hyllans svamplampa (14 W i Blender) är en lampa på ~200 lumen, så en
# diod är ~0,07 W/lm × 3,5 lm ≈ 0,25 W. Jämfört med fotot av lampan i
# vardagsrummet (referens/lampan-vardagsrum.jpg): den lyser upp bänken och det
# som står nära, inte väggarna. Dramatiken kommer av att rummet dämpas.
scen.DIOD_W = 0.25
scen.TV_STYRKA = 1.0
import hemmet  # noqa: E402
import huset  # noqa: E402
import rummet  # noqa: E402

UT = HAR / "ut" / "kvall"


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = dict(kvalitet="utkast", stillbild=None, rutor=None, ut=None, spara=None, tv=str(UT / "tv"), skriv_over=None)
    for i in range(0, len(a), 2):
        o[a[i].lstrip("-")] = a[i + 1]
    o["ut"] = o["ut"] or str(UT / f"rutor-{o['kvalitet']}")
    return o


def tv_bild(katalog):
    """Tv-bilden från kvall_tv.py (jpg), eller en annan katalog med png."""
    for fil in ("0001.jpg", "0001.png"):
        f = Path(katalog) / fil
        if f.exists():
            img = bpy.data.images.load(str(f))
            img.source = "SEQUENCE"
            return img
    print("[kvall] ingen tv-bild i", katalog)
    return None


def handkamera():
    """Ett lätt andetag i bilden, som en kamera på stativhuvud som någon håller
    i: brus på kamerans och siktpunktens läge, olika för varje tagning."""
    for i, t in enumerate(K.TAGNINGAR):
        for namn, styrka, skala in ((t["namn"], 0.0035, 55.0), ("mal_" + t["namn"], 0.012, 70.0)):
            o = bpy.data.objects.get(namn)
            if o is None or o.animation_data is None:
                continue
            for fc in bas.fcurves(o):
                if fc.data_path != "location":
                    continue
                mod = fc.modifiers.new("NOISE")
                mod.strength = styrka * (0.5 if fc.array_index == 2 else 1.0)
                mod.scale = skala
                mod.phase = 13.0 * i + 5.0 * fc.array_index
                mod.depth = 1


def baksken(arr):
    """Skenet på väggen bakom lövet. Dioderna sitter längs kanten, så lövet
    skuggar mitten av sitt eget sken och det blir en ring på väggen. En mjuk
    lampa mellan lövet och väggen, i diodernas medelfärg, fyller mitten."""
    import numpy as np
    styrka = arr.max(2)                       # (rutor, dioder)
    medel = arr.mean(1)                       # (rutor, 3)
    m = medel.max(1)
    farg = medel / np.maximum(m[:, None], 1e-6)
    lj = bpy.data.lights.new("baksken", "POINT")
    lj.shadow_soft_size = 0.06
    o = bpy.data.objects.new("baksken", lj)
    bpy.context.scene.collection.objects.link(o)
    x, y, z = K.LAMPA_POS
    o.location = (x, y + 0.10, z + 0.15)
    rutor = list(range(1, arr.shape[0] + 1))
    rummet.nyckla(lj, "energy", 0, rutor, list(styrka.sum(1) * scen.DIOD_W * 0.22))
    for k in range(3):
        rummet.nyckla(lj, "color", k, rutor, list(np.where(m > 1e-6, farg[:, k], 1.0)))


# Rummets lampor dämpas när pucken släpps, som man gör inför en stor match,
# och tänds lite igen efteråt. Ljusen, granen och tv:n rörs inte.
DAMPA = [(0.0, 1.0), (K.NEDSLAPP - 1.2, 1.0), (K.NEDSLAPP + 0.3, 0.38),
         (K.SLUTSIGNAL + 5.0, 0.38), (K.SLUTSIGNAL + 8.0, 0.7)]
DAMPADE_LJUS = ("h_golvlampa", "h_glampa_", "h_hyllampa", "h_sidolampa", "fonsterlampa", "stjarnljus", "kok", "bank")
DAMPADE_SKARMAR = ("h_glampa_skarm", "h_opal", "fl_skarm")


def dampa():
    import bas as B
    steg = 3
    rutor = list(range(1, B.N_RUTOR + 1, steg)) + [B.N_RUTOR]

    def f(ruta):
        return B.kurva(DAMPA, (ruta - 1) / B.FPS)

    def skala(fc):
        for kp in fc.keyframe_points:
            k = f(kp.co[0])
            kp.co[1] *= k
            kp.handle_left[1] *= k
            kp.handle_right[1] *= k

    antal = 0
    for o in bpy.data.objects:
        if o.type != "LIGHT" or not o.name.startswith(DAMPADE_LJUS):
            continue
        lj = o.data
        fcs = [fc for fc in B.fcurves(lj) if fc.data_path == "energy"] if lj.animation_data else []
        if fcs:
            for fc in fcs:
                # Glesa nycklar (en per sekund) skulle tappa tonen: fyll ut först.
                if len(fc.keyframe_points) < 10:
                    bas_e = [fc.evaluate(r) for r in rutor]
                    rummet.nyckla(lj, "energy", 0, rutor, [e * f(r) for e, r in zip(bas_e, rutor)])
                else:
                    skala(fc)
        else:
            rummet.nyckla(lj, "energy", 0, rutor, [lj.energy * f(r) for r in rutor])
        antal += 1
    for namn in DAMPADE_SKARMAR:
        m = bpy.data.materials.get(namn)
        if m is None:
            continue
        sock = B.bsdf(m).inputs["Emission Strength"]
        path = sock.path_from_id("default_value")
        fcs = [fc for fc in B.fcurves(m.node_tree) if fc.data_path == path] if m.node_tree.animation_data else []
        if fcs:
            for fc in fcs:
                skala(fc)
        else:
            scen._nyckla_sock(m.node_tree, sock, rutor, [sock.default_value * f(r) for r in rutor])
        antal += 1
    print("[kvall] dämpar", antal, "lampor och skärmar")


def _hopp_lage(s, sitta):
    """Förskjutning (x, y, z) av ögonen s sekunder efter målet: upp ur
    soffan, nävarna pumpar (huvudet guppar), och ner igen. `sitta`: True
    (efter ~3 s), sekunder tills han sätter sig, eller False (blir stående)."""
    import math as m
    if s < 0:
        return (0.0, 0.0, 0.0)
    def mjuk(u):
        u = max(0.0, min(1.0, u))
        return u * u * (3 - 2 * u)
    ner = 3.2 if sitta is True else sitta
    upp = mjuk(s / 0.42)
    if ner:
        upp *= 1 - mjuk((s - ner) / (1.1 if sitta is True else 1.8))
    gupp = 0.035 * m.sin(2 * m.pi * 2.3 * (s - 0.42)) * mjuk((s - 0.4) / 0.3)
    if sitta is True:
        gupp *= 1 - mjuk((s - 2.6) / 0.8)
    else:
        # Pumparna slutar efter ~3 s: ett rytmiskt gupp längre än så läses som
        # steg (Doomhammer såg honom "gå mot lampan" vid 43 s). Sedan står han
        # still och andas tills han sätter sig.
        gupp *= 1 - mjuk((s - 2.4) / 1.0)
        gupp += 0.004 * m.sin(2 * m.pi * 0.28 * (s - 3.0)) * mjuk((s - 3.0) / 1.0)
        if ner:
            gupp *= 1 - mjuk((s - (ner - 0.8)) / 0.8)
    return (0.02 * upp, 0.16 * upp, 0.50 * upp + gupp * upp)


def blickar():
    """Kameran som den som tittar: banor med flera nycklar, steg när han går
    och språnget upp ur soffan vid målen. Läggs ovanpå scen.kameror()."""
    import math as m
    import random as rnd
    for t in K.TAGNINGAR:
        if not ("bana" in t or "gang" in t or "hopp" in t):
            continue
        cam = bpy.data.objects[t["namn"]]
        mal = bpy.data.objects["mal_" + t["namn"]]
        f0 = round(t["start"] * bas.FPS) + 1
        f1 = round(t["slut"] * bas.FPS) + 1
        if "bana" in t:
            for o in (cam, mal):
                o.animation_data_clear()
            for s_, pos, sikte in t["bana"]:
                f = f0 + s_ * bas.FPS
                cam.location, mal.location = pos, sikte
                cam.keyframe_insert("location", frame=f)
                mal.keyframe_insert("location", frame=f)
            for o in (cam, mal):
                for fc in bas.fcurves(o):
                    for kp in fc.keyframe_points:
                        kp.interpolation = "BEZIER"
                        kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
                    fc.update()
        # Per ruta: basbanan plus steg och språng.
        rutor = range(f0, f1 + 1)
        bas_cam = {f: [fc.evaluate(f) for fc in sorted(bas.fcurves(cam), key=lambda c: c.array_index)] for f in rutor}
        bas_mal = {f: [fc.evaluate(f) for fc in sorted(bas.fcurves(mal), key=lambda c: c.array_index)] for f in rutor}
        import zlib
        r = rnd.Random(zlib.crc32(t["namn"].encode()))
        skak = [(r.uniform(0, 6.3), r.uniform(0, 6.3), r.uniform(0, 6.3)) for _ in range(3)]
        for o in (cam, mal):
            o.animation_data_clear()
        for f in rutor:
            s_ = (f - f0) / bas.FPS
            d = [0.0, 0.0, 0.0]
            dm = [0.0, 0.0, 0.0]
            if "gang" in t:
                a, b = t["gang"]
                if a <= s_ <= b:
                    k = min(1.0, (s_ - a) / 0.4, (b - s_) / 0.4)
                    fas = 2 * m.pi * 1.85 * (s_ - a)
                    d[2] += 0.018 * k * (0.5 - 0.5 * m.cos(2 * fas))
                    d[0] += 0.010 * k * m.sin(fas)
                    dm[0] += 0.03 * k * m.sin(fas)
            for (ts, sitta) in t.get("hopp", []):
                h = _hopp_lage(s_ - ts, sitta)
                d = [d[i] + h[i] for i in range(3)]
                # Kameran skakar i jublet: siktet darrar.
                if s_ >= ts:
                    e = max(0.0, 1 - (s_ - ts) / (4.0 if sitta is True else 7.0))
                    for i in range(3):
                        p1, p2, p3 = skak[i]
                        # Lugnt nog för en reklamfilm: ~0,4° och långsamt, inte vibrationer.
                        dm[i] += 0.025 * e * (m.sin(6 * s_ + p1) + 0.6 * m.sin(11 * s_ + p2) + 0.4 * m.sin(17 * s_ + p3)) / 2
            cam.location = [bas_cam[f][i] + d[i] for i in range(3)]
            mal.location = [bas_mal[f][i] + d[i] * 0.3 + dm[i] for i in range(3)]
            cam.keyframe_insert("location", frame=f)
            mal.keyframe_insert("location", frame=f)
        print("[kvall] blicken i", t["namn"])


def bygg():
    o = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = bas.FPS

    ljus_img, medel_img, arr = scen.ljusspar_bilder()
    scen.lampan(ljus_img, arr)
    baksken(arr)
    tv = tv_bild(o["tv"])
    ljus = rummet.bygg(tv)
    hemmet.bygg(ljus)
    huset.bygg(medel_img, arr.shape[0])
    scen.himlen()
    scen.portaler()
    scen.belysning(ljus, tv is not None)
    hemmet.efter_belysning(ljus)
    dampa()
    scen.ljusurval()
    hemmet.ljusurval()
    scen.kameror()
    blickar()
    handkamera()
    scen.exponering()
    q = dict(scen.KVALITET[o["kvalitet"]])
    q.update(K.KVALITET.get(o["kvalitet"], {}))
    scen.kompositor(q["res"])
    hemmet.kompositor(q["res"])
    scen.rendering(q, o["ut"])
    hemmet.rendering(q)
    sc.frame_start, sc.frame_end = 1, bas.N_RUTOR
    sc.render.filepath = str(Path(o["ut"]) / "####")

    if o["spara"]:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(o["spara"]).resolve()))

    if o["stillbild"]:
        for f in (int(x) for x in o["stillbild"].split(",")):
            sc.frame_set(f)
            sc.render.filepath = str(Path(o["ut"]) / f"{f:04d}")
            bpy.ops.render.render(write_still=True)
    else:
        if o["skriv_over"]:
            sc.render.use_overwrite = True
            sc.render.use_placeholder = False
        if o["rutor"]:
            a, b = (int(x) for x in o["rutor"].split("-"))
            sc.frame_start, sc.frame_end = a, b
        bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    bygg()
