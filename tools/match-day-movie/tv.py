"""
Tv-sändningen: matchen i arenan, renderad med Eevee till ut/tv_ra/0001.png …
— bara bilden, utan grafik. tvgrafik.py lägger på resultatrutan och skriver
ut/tv/, som scen.py lägger på tv-panelen. Rutnumren är filmens, så att tv:n
och lampan visar samma ögonblick: mållampan bakom målet tänds i samma ruta
som lampans strobe, och sargen byter grönt och guld i lampans takt.

    blender -b --factory-startup -P tools/match-day-movie/tv.py -- \\
        [--ut ut/tv_ra] [--kvalitet skiss|utkast|final] [--rutor 904-2280] \\
        [--stillbild 1250,57.9s] [--skott intag_sarg] [--om 1]

Arenan står i arenan.py, skärmarnas bilder i skarmar.py, spelarna i
spelarna.py och posera.py, och vem som åker var i spelet.py. Här: kamerorna,
arenans ljus och publik över tid, nycklarna och renderingen.

Varje ruta nycklas (spelare, puck, kamera), så att Eevee kan göra
rörelseoskärpa. Slutaren öppnar på rutan och står öppen en halv ruta framåt;
vid ett klipp får den sista rutan en extra nyckel strax före nästa tagnings
första, så att oskärpan aldrig drar ihop två tagningar.
"""

import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

HAR = Path(__file__).resolve().parent
sys.path.insert(0, str(HAR))
import arenan as A  # noqa: E402
import bas  # noqa: E402
import posera as PO  # noqa: E402
import skarmar as S  # noqa: E402
import spelarna as SP  # noqa: E402
import spelet as SL  # noqa: E402
from bas import M  # noqa: E402

FPS = bas.FPS
KVALITET = {
    "prov": dict(res=(640, 360), prover=8, vol="8", rt="2"),
    "skiss": dict(res=(960, 540), prover=16, vol="8", rt="2"),
    "utkast": dict(res=(1280, 720), prover=32, vol="4", rt="1"),
    "final": dict(res=(1920, 1080), prover=64, vol="4", rt="1"),
}
HUVUD = Vector((0.0, -27.5, 13.5))     # huvudkameran på läktartaket, mitt för mittlinjen
BORTA = Vector(SL.BORTA)
KLUBBANS_BLAD = (0.13, -0.3 - SP.KLUBBA_L + 0.03, 1.0)     # bladets mitt i vila (x speglas)
PUCK_R, PUCK_H = 0.0381, 0.0254


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = dict(ut=str(HAR / "ut" / "tv_ra"), kvalitet="skiss", rutor=None, stillbild=None, skott=None, om=None)
    for i in range(0, len(a), 2):
        o[a[i].lstrip("-")] = a[i + 1]
    return o


def ruta(t):
    return int(round(t * FPS)) + 1


def tagningar():
    """[(start, slut, namn)] för allt som inte är svart."""
    return [(t0, t1, n) for (t0, n), (t1, _) in zip(M.TV, M.TV[1:]) if n != "av"]


def smooth(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def lerp(a, b, u):
    return a + (b - a) * u


# ── Världen ──────────────────────────────────────────────────────────────────
def bygg_varld():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = FPS
    w = sc.world = bpy.data.worlds.new("arena")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.02, 0.02, 0.025, 1)
    sam = bas.samling("arenan")
    ar = A.bygg(sam)
    ar["rok"] = A.rok(w)
    lag = bas.samling("lagen")
    mats = SP.lagmaterial()
    aktorer = {}
    for aid, lagnamn, nr, roll, vanster in SL.TRUPP:
        aktorer[aid] = SP.bygg_spelare(aid, lag, lagnamn, mats, nr, malvakt=roll == "g",
                                       domare=lagnamn in ("domare", "linje"), vanster=vanster)
    bank = avbytare(lag, mats)
    gummi = bas.mat("puck", (0.012, 0.012, 0.014), 0.55)
    puck = bas.cylinder("puck", lag, PUCK_R, PUCK_H, (0, 0, 0), gummi, seg=24)
    puck.location = BORTA
    cd = bpy.data.cameras.new("tv")
    cd.sensor_width = 36
    cd.clip_start = 0.1
    cd.clip_end = 400
    cd.dof.use_dof = True
    cd.dof.aperture_blades = 7
    cam = bpy.data.objects.new("tv", cd)
    sam.objects.link(cam)
    cam.rotation_mode = "QUATERNION"
    sc.camera = cam
    return sc, ar, aktorer, puck, cam, bank


# Avbytarna: fem per lag står i båset och lutar sig mot sargen, klubban
# lodrätt framför sig. Syns från nedsläppet till slutsignalen.
BANKEN = [("ifb", -1, (17, 9, 12, 28, 55)), ("ske", 1, (14, 41, 7, 22, 90))]
BANK_TID = (46.0, 66.0)


def avbytare(sam, mats):
    import random
    r = random.Random(5)
    ut = []
    for lag, s, nummer in BANKEN:
        for i, nr in enumerate(nummer):
            ao = SP.bygg_spelare(f"bank_{lag}_{nr}", sam, lag, mats, nr, vanster=i % 2 == 0)
            x = s * (3.4 + i * 2.05 + r.uniform(-0.3, 0.3))
            ao["bank_plats"] = (x, A.B / 2 + 0.5 + r.uniform(0, 0.25), 0.0)
            ao.location = BORTA
            ao.rotation_euler = (0, 0, r.uniform(-0.35, 0.35))
            PO.posa(ao, dict(typ="sta", nick=r.uniform(-0.1, 0.25), titta=r.uniform(-0.4, 0.4)))
            ut.append(ao)
    bpy.context.view_layer.update()
    for ao in ut:
        pb = ao.pose.bones
        v = 1 if ao["vanster"] else -1
        bo = pb["rygg"].matrix @ Vector((-v * 0.05, -0.30, 0.18))
        y = Vector((0.0, -0.06, -1.0)).normalized()
        x = Vector((1, 0, 0))
        z = x.cross(y)
        from mathutils import Matrix
        m = Matrix((x, y, z)).transposed().to_4x4()
        m.translation = bo
        pb["klubba"].matrix = m
    return ut


def nyckla_bank(bank, t0, t1, nk):
    syns = BANK_TID[0] <= t0 < BANK_TID[1]
    f0, f1 = ruta(t0), ruta(t1) - 1
    for ao in bank:
        p = Vector(ao["bank_plats"]) if syns else BORTA
        for fn in (f0, f1 + 1 - 0.002):
            for i in range(3):
                nk(ao, "location", i, fn, p[i])


def installningar(sc, kv):
    sc.render.engine = "BLENDER_EEVEE"
    e = sc.eevee
    e.taa_render_samples = kv["prover"]
    e.use_raytracing = True
    e.ray_tracing_method = "SCREEN"
    ro = e.ray_tracing_options
    ro.resolution_scale = kv["rt"]
    ro.trace_max_roughness = 0.6
    ro.screen_trace_quality = 1.0
    e.use_shadows = True
    e.shadow_pool_size = "1024"
    e.volumetric_end = 120
    e.volumetric_tile_size = kv["vol"]
    e.volumetric_samples = 64
    e.use_volumetric_shadows = True
    r = sc.render
    r.resolution_x, r.resolution_y = kv["res"]
    r.resolution_percentage = 100
    r.use_motion_blur = True
    r.motion_blur_shutter = 0.5
    if hasattr(r, "motion_blur_position"):
        r.motion_blur_position = "START"
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Base Contrast"
    r.image_settings.file_format = "PNG"
    r.image_settings.color_depth = "8"
    # Kompositorn: lite bloom runt skärmarna och mållampan, som i en
    # sändningskamera.
    ng = bpy.data.node_groups.new("komp", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    sc.compositing_node_group = ng
    rl = ng.nodes.new("CompositorNodeRLayers")
    gl = ng.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Threshold"].default_value = 1.0
    gl.inputs["Strength"].default_value = 0.25
    gu = ng.nodes.new("NodeGroupOutput")
    ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
    ng.links.new(gl.outputs["Image"], gu.inputs[0])


# ── Nycklar ──────────────────────────────────────────────────────────────────
class Nycklar:
    """Samlar nyckelvärden för många kanaler och skriver dem på en gång."""

    def __init__(self):
        self.k = {}
        self.idn = {}

    def __call__(self, id_, sokvag, index, f, v):
        p = id_.as_pointer()
        self.idn[p] = id_
        self.k.setdefault((p, sokvag, index), []).append((f, float(v)))

    def skriv(self):
        linjar = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
        per_id = {}
        for (p, sokvag, index), lista in self.k.items():
            per_id.setdefault(p, []).append((sokvag, index, lista))
        for p, kanaler in per_id.items():
            id_ = self.idn[p]
            for sokvag, index, lista in kanaler:
                lista.sort()
                skalar = not hasattr(id_.path_resolve(sokvag), "__len__")
                id_.keyframe_insert(sokvag, index=-1 if skalar else index, frame=lista[0][0])
            fcs = {(fc.data_path, fc.array_index): fc for fc in kanalpase(id_).fcurves}
            for sokvag, index, lista in kanaler:
                fc = fcs[(sokvag, index)]
                fc.keyframe_points.clear()
                fc.keyframe_points.add(len(lista))
                fc.keyframe_points.foreach_set("co", [c for fv in lista for c in fv])
                fc.keyframe_points.foreach_set("interpolation", [linjar] * len(lista))
                fc.update()


def kanalpase(id_):
    """Kanalerna för just detta ID: i Blender 5 kan objektets data dela
    action med objektet, i en egen slot."""
    ad = id_.animation_data
    for lager in ad.action.layers:
        for remsa in lager.strips:
            cb = remsa.channelbag(ad.action_slot)
            if cb:
                return cb
    raise KeyError(id_.name)


KANALER = ([("backen", "location", 3), ("backen", "rotation_euler", 3), ("rygg", "rotation_euler", 3),
            ("huvud", "rotation_euler", 3), ("rot", "rotation_euler", 3)]
           + [(f"{b}.{s}", "rotation_euler", 3) for b in ("lar", "smalben", "fot", "overarm", "underarm")
              for s in "LR"])
KLUBBKANALER = [("klubba", "location", 3), ("klubba", "rotation_quaternion", 4)]


def nyckelrutor(f0, f1):
    """Rutorna att nyckla för en tagning: alla dess rutor, och rutan efter
    sista som en nyckel strax före klippet."""
    return [(f, f) for f in range(f0, f1 + 1)] + [(f1 + 1, f1 + 1 - 0.002)]


# ── Spelarna och pucken ──────────────────────────────────────────────────────
def animera_tagning(t0, t1, namn, aktorer, puck, nk, minne):
    """Simulera tagningen, posera alla, nyckla. Returnerar {aid: {f: pos}}
    och {f: puckens läge} för kameran."""
    vl = bpy.context.view_layer
    f0, f1 = ruta(t0), ruta(t1) - 1
    sim = SL.simulera(SL.KOREO[namn], t0, t1 + 2.0 / FPS)
    pos = {aid: {} for aid in aktorer}
    blad = {aid: {} for aid in aktorer}
    for f, fn in nyckelrutor(f0, f1):
        poser = {}
        for aid, ao in aktorer.items():
            st = sim[aid].get(f)
            if st is None or (st.x, st.y) == (BORTA.x, BORTA.y):
                ao.location = BORTA
                p = dict(typ="sta")
            else:
                ao.location = (st.x, st.y, 0.0)
                p = dict(typ=st.typ, fart=st.fart, fas=st.fas, huk=st.huk, steg=st.steg, roll=st.roll,
                         nick=st.nick)
                if ao["domare"] and p["typ"] == "aka":
                    p["typ"] = "domare"
                rz = st.rikt + math.pi / 2
                forra = minne.get(("rz", aid))
                if forra is not None:
                    rz += 2 * math.pi * round((forra - rz) / (2 * math.pi))
                minne[("rz", aid)] = rz
                ao.rotation_euler = (0, 0, rz)
            PO.posa(ao, p)
            poser[aid] = p
            pos[aid][f] = Vector(ao.location)
        vl.update()
        for aid, ao in aktorer.items():
            pb = ao.pose.bones
            if not ao["domare"]:
                PO.klubba(ao, poser[aid])
                q = pb["klubba"].rotation_quaternion.copy()
                forra = minne.get(("q", aid))
                if forra is not None and forra.dot(q) < 0:
                    q.negate()
                    pb["klubba"].rotation_quaternion = q
                minne[("q", aid)] = q
                v = 1 if ao["vanster"] else -1
                b = Vector((v * KLUBBANS_BLAD[0], KLUBBANS_BLAD[1], KLUBBANS_BLAD[2]))
                lokal = pb["klubba"].matrix @ ao.data.bones["klubba"].matrix_local.inverted() @ b
                blad[aid][f] = ao.matrix_world @ lokal
            kanaler = KANALER + ([] if ao["domare"] else KLUBBKANALER)
            for ben, prop, n in kanaler:
                varde = getattr(pb[ben], prop)
                for i in range(n):
                    nk(ao, f'pose.bones["{ben}"].{prop}', i, fn, varde[i])
            for i in range(3):
                nk(ao, "location", i, fn, ao.location[i])
            nk(ao, "rotation_euler", 2, fn, ao.rotation_euler[2])
    # Pucken.
    puckar = {}
    for f, fn in nyckelrutor(f0, f1):
        p = puck_lage((f - 1) / FPS, f, f0, f1, blad, pos)
        puckar[f] = p
        for i in range(3):
            nk(puck, "location", i, fn, p[i])
    return pos, puckar


def puck_lage(t, f, f0, f1, blad, pos):
    a, b, satt, vad = SL.puck_segment(t)

    def pa_bladet(aid, ff):
        ff = max(f0, min(f1 + 1, ff))
        bl = blad[aid].get(ff)
        if bl is None:
            return Vector((pos[aid][ff].x, pos[aid][ff].y, 0.0))
        # Pucken ligger framför bladet, i åkriktningen.
        fram = Vector((0, 0, 0))
        if ff + 1 in pos[aid]:
            fram = pos[aid][ff + 1] - pos[aid][ff]
            fram.z = 0
            fram = fram.normalized() * 0.09 if fram.length > 1e-4 else fram
        return Vector((bl.x + fram.x, bl.y + fram.y, 0.0))

    def losa(e, tt):
        if isinstance(e, str) and e.startswith("bar:"):
            return pa_bladet(e[4:], ruta(tt))
        return Vector(e)

    if satt == "borta":
        return BORTA.copy()
    if satt == "bar":
        return pa_bladet(vad, f)
    if satt == "fn":
        x, y = SL.PUCK_FN[vad](t)
        return Vector((x, y, 0.0))
    p0, p1 = losa(vad[0], a), losa(vad[1], b)
    u = (t - a) / max(1e-9, b - a)
    p = p0.lerp(p1, u)
    if satt == "fall":
        p.z = p0.z + (p1.z - p0.z) * u * u
    return p


# ── Kamerorna ────────────────────────────────────────────────────────────────
def fjader(varden, w, ff=1.0, vmax=12.0, dt=1.0 / FPS, sub=4):
    """Kritiskt dämpad följning av en serie vektorer: kameraoperatören som
    följer spelet. ff = hur mycket hen förutser rörelsen (1 = inget
    eftersläp, 0 = släpar som en ren fjäder); vmax tar udden av passningar."""
    n = len(varden)

    def fart(i):
        a, b = max(0, i - 1), min(n - 1, i + 1)
        v = (varden[b] - varden[a]) / (dt * max(1, b - a))
        if v.length > vmax:
            v *= vmax / v.length
        return v * ff

    ut = []
    x = varden[0].copy()
    v = fart(0)
    h = dt / sub
    for i, mal in enumerate(varden):
        mv = fart(i)
        for _ in range(sub):
            a = (mal - x) * (w * w) + (mv - v) * (2 * w)
            v += a * h
            x += v * h
        ut.append(x.copy())
    return ut


def skak(t, a, seed=0):
    """Handkamerans darr."""
    return Vector((a * (math.sin(t * 2.1 + seed) * 0.6 + math.sin(t * 5.3 + 1.7 * seed) * 0.4),
                   a * (math.sin(t * 1.7 + 2 * seed) * 0.6 + math.sin(t * 4.1 + seed) * 0.4),
                   a * (math.sin(t * 2.6 + 3 * seed) * 0.5 + math.sin(t * 6.7 + seed) * 0.3)))


def kameror(t0, t1, namn, pos, puckar):
    """[(f, läge, sikte, lins, bländare, fokusavstånd)] för tagningens rutor."""
    f0, f1 = ruta(t0), ruta(t1) - 1
    rutor = list(range(f0, f1 + 2))
    T = [(f - 1) / FPS for f in rutor]
    U = [(t - t0) / (t1 - t0) for t in T]
    n = len(rutor)

    def akt(aid, hojd=1.0):
        return [Vector((pos[aid][f].x, pos[aid][f].y, hojd)) for f in rutor]

    def grupp(aids, hojd=0.0):
        ut = []
        for f in rutor:
            ps = [pos[a][f] for a in aids if pos[a][f].z > -1]
            c = sum(ps, Vector((0, 0, 0))) / max(1, len(ps))
            ut.append(Vector((c.x, c.y, hojd)))
        return ut

    def huvudkamera(punkter, baslins, w=2.2):
        mal = [Vector((max(-21, min(21, p.x)), max(-5, min(5, p.y * 0.45)), 0.0)) for p in punkter]
        sikte = fjader(mal, w, ff=0.6, vmax=8.0)
        ut = []
        for s in sikte:
            d = (s - HUVUD).length
            ut.append((HUVUD.copy(), s, baslins * d / 30.6, 11.0, d))
        return ut

    if namn == "uppvarmning":
        rad = [(HUVUD.copy(), Vector((lerp(-9, 4, smooth(u)), -1.0, 0)), lerp(24, 27, u), 11.0, 30.0) for u in U]
    elif namn == "uppvarmning_tat":
        sp = fjader(akt("ifb_c", 1.0), 6.0)
        kx = fjader([Vector((p.x + 3.0, -16.6, 2.7)) for p in sp], 1.6)
        rad = [(k, s, 100.0, 2.0, (s - k).length) for k, s in zip(kx, sp)]
    elif namn == "uppvarmning_2":
        rad = [(HUVUD.copy(), Vector((lerp(2, -3, smooth(u)), 0.5, 0)), lerp(27, 25, u), 11.0, 30.0) for u in U]
    elif namn == "intag":
        rad = [(Vector((lerp(-33.5, -31.5, u), lerp(-24.5, -23.5, u), 17.0)), Vector((lerp(-8, -6, u), lerp(4, 2, u), 0)),
                24.0, 11.0, 30.0) for u in U]
    elif namn == "intag_grind":
        rad = [(Vector((-17.5, 11.3, 0.55)) + skak(t, 0.01, 1), Vector((-8.5, 11.2, 1.0)), 28.0, 2.0, 6.5)
               for t in T]
    elif namn == "intag_sarg":
        rad = [(Vector((lerp(-25.5, -24.5, u), 12.0, 0.9)), Vector((5.0, lerp(13.6, 13.0, u), 0.7)), 24.0, 2.8, 15.0)
               for u in U]
    elif namn == "intag_linje":
        rad = [(Vector((0, lerp(-24.5, -23.0, smooth(u)), lerp(16.5, 15.5, u))), Vector((0, 1.0, 0)), 22.0, 11.0, 30.0)
               for u in U]
    elif namn == "tekning":
        # Från en kamera halvhögt på närsidan, över huvudena på yttrarna.
        k = Vector((-4.0, -17.0, 6.5))
        mal = [Vector((0.0, 0.3, 0.45)) if t < 46.9 else Vector((p.x * 0.5, 0.3 + p.y * 0.5, 0.45))
               for t, p in zip(T, (puckar[f] for f in rutor))]
        sikte = fjader(mal, 3.0)
        rad = [(k, s, 120.0, 2.8, (Vector((0, 0, 0.8)) - k).length) for s in sikte]
    elif namn in ("spel", "spel_2", "spel_3"):
        rad = huvudkamera([puckar[f] for f in rutor], {"spel": 54, "spel_2": 58, "spel_3": 56}[namn])
    elif namn == "folj_87":
        # Glaskameran: bakom plexiglaset på närsidan, i höjd med spelarna.
        sp = fjader(akt("ifb_c", 1.0), 5.0)
        kx = fjader([Vector((p.x - 2.0, -15.9, 1.45)) for p in sp], 1.4)
        rad = [(k, s, 85.0, 2.0, (s - k).length) for k, s in zip(kx, sp)]
    elif namn == "anfall":
        punkter = []
        for t, f in zip(T, rutor):
            p = puckar[f] if t < 58.05 else pos["ifb_c"][f]
            punkter.append(p)
        rad = huvudkamera(punkter, 60, w=2.6)
    elif namn == "jubel":
        # Hörnkameran högt på glaset: ner på kramen, sargen och isen bakom.
        sikte = fjader([Vector((SL.KRAM[0] - 0.1, SL.KRAM[1] + 0.2, 1.35)) for _ in rutor], 3.0)
        rad = []
        for t, u, s in zip(T, U, sikte):
            k = Vector((lerp(19.6, 20.2, u), lerp(-7.4, -7.9, u), 3.4)) + skak(t, 0.025, 2)
            rad.append((k, s + skak(t, 0.03, 5), 50.0, 2.0, (s - k).length))
    elif namn == "jubel_bred":
        rad = huvudkamera(grupp(SL.SKATERS["ifb"]), 34, w=1.5)
    elif namn == "slutsignal":
        g = grupp(SL.SKATERS["ifb"] + ["ifb_g"])
        rad = huvudkamera(g, 0, w=1.2)
        rad = [(k, s, lerp(36, 46, smooth(u)) * (s - k).length / 30.6, b, d) for (k, s, _, b, d), u in zip(rad, U)]
    elif namn == "hyllning":
        rad = []
        for t, u in zip(T, U):
            k = Vector((lerp(7.0, -1.0, smooth(u)), lerp(-5.5, -3.5, smooth(u)), lerp(2.3, 2.6, u))) + skak(t, 0.015, 3)
            s = Vector((-26.0, lerp(-1.0, 0.5, u), lerp(2.6, 3.4, u)))
            fok = Vector((lerp(-10, -15.4, u), 0, 1.2))
            rad.append((k, s, 30.0, 4.0, (fok - k).length))
    else:
        raise KeyError(namn)
    assert len(rad) == n
    return list(zip(rutor, *zip(*rad)))


def nyckla_kamera(cam, rader, f1, nk):
    cd = cam.data
    for f, k, s, lins, blandare, fokus in rader:
        fn = f if f <= f1 else f1 + 1 - 0.002
        q = (s - k).to_track_quat("-Z", "Y")
        forra = getattr(nyckla_kamera, "q", None)
        if forra is not None and forra.dot(q) < 0:
            q.negate()
        nyckla_kamera.q = q
        for i in range(3):
            nk(cam, "location", i, fn, k[i])
        for i in range(4):
            nk(cam, "rotation_quaternion", i, fn, q[i])
        nk(cd, "lens", 0, fn, lins)
        nk(cd, "dof.aperture_fstop", 0, fn, blandare)
        nk(cd, "dof.focus_distance", 0, fn, max(0.5, fokus))


# ── Arenan över tid ──────────────────────────────────────────────────────────
# Arenaljuset: fullt, ner inför intåget (37,6), upp igen till nedsläppet.
LJUS = [(0.0, 1.0), (37.6, 1.0), (38.0, 0.006), (45.6, 0.006), (46.0, 1.0)]
SPOTAR = [(0.0, 0.0), (37.8, 0.0), (38.1, 1.0), (45.5, 1.0), (45.9, 0.0)]
# Publiken: andel som står, jublar, håller upp halsduken, lyser med mobilen,
# hoppar.
PUBLIK = [
    (0.0, (0.25, 0.0, 0.05, 0.0, 0.0)),
    (37.4, (0.25, 0.0, 0.05, 0.0, 0.0)),
    (38.2, (0.9, 0.15, 0.6, 0.14, 0.0)),
    (45.8, (0.9, 0.15, 0.6, 0.14, 0.0)),
    (46.4, (0.4, 0.0, 0.1, 0.0, 0.0)),
    (51.9, (0.4, 0.0, 0.1, 0.0, 0.0)),
    (52.0, (0.5, 0.0, 0.25, 0.0, 0.0)),
    (57.0, (0.6, 0.05, 0.3, 0.0, 0.0)),
    (58.0, (0.8, 0.1, 0.3, 0.0, 0.0)),
    (58.2, (1.0, 1.0, 0.7, 0.0, 1.0)),
    (62.0, (1.0, 0.8, 0.8, 0.0, 0.6)),
    (65.8, (0.9, 0.5, 0.7, 0.0, 0.2)),
    (66.1, (1.0, 1.0, 0.9, 0.0, 1.0)),
    (70.0, (1.0, 0.6, 1.0, 0.25, 0.3)),
]
MAL_T = M.RESULTAT[-1][0]


def publik(t):
    for (a, va), (b, vb) in zip(PUBLIK, PUBLIK[1:]):
        if a <= t <= b:
            u = (t - a) / max(1e-9, b - a)
            return tuple(x + (y - x) * u for x, y in zip(va, vb))
    return PUBLIK[-1][1]


def styr_arena(t, ar, sk):
    img, lage = sk.sarg(t)
    S.lagg_i_bild(ar["sarg_bild"], img)
    kimg, _ = sk.kant(t)
    S.lagg_i_bild(ar["kant_bild"], kimg)
    ljus = bas.kurva(LJUS, t)
    mork = ljus < 0.5
    for lj in ar["ovan"]:
        lj.energy = max(25.0, 2500.0 * ljus)
    for lj in ar["lakt"]:
        lj.energy = 2400.0 * ljus
    sp = bas.kurva(SPOTAR, t)
    u = t - 38.0
    for i, (lj, mal) in enumerate(ar["spotar"]):
        lj.energy = 6e5 * sp
        mal.location = (13 * math.sin(u * 0.8 + i * 1.3), 9 * math.sin(u * 1.1 + i * 2.1), 0)
    led = {"block": 1.25, "linje": 1.25, "mal": 1.6, "dans": 1.4, "seger": 1.4}.get(lage, 1.3)
    ar["sarg_styrka"].outputs[0].default_value = led
    ar["kant_styrka"].outputs[0].default_value = led
    ar["kub"].outputs[0].default_value = 3.0 if mork else 1.6
    sken = sk.sken(img)
    for nm, lj in ar["sken"]:
        c = sken[nm]
        lj.color = tuple(bas.lin(tuple(c / max(1e-3, float(c.max())))))
        lj.energy = (100.0 if mork else (150.0 if lage in ("mal", "dans", "seger") else 0.0)) * float(c.max())
    ar["rok"].default_value = 0.006 if mork else 0.0
    pi = sk.projektion(t)
    if pi is not None:
        S.lagg_i_bild(ar["proj_bild"], pi)
    ar["proj_styrka"].outputs[0].default_value = 2.5 if pi is not None else 0.0
    ng = ar["publik"]
    for nm, v in zip(("sta", "jubel", "halsduk", "mobil", "hopp"), publik(t)):
        ng.nodes[nm].outputs[0].default_value = v
    # Mållampan: tänds i målets ruta, blinkar tills slutsignalen.
    tand = MAL_T <= t < M.SLUTSIGNAL_S
    blink = 1.0 if int((t - MAL_T) * 3) % 2 == 0 else 0.45
    ar["mal_e"].default_value = 60.0 * blink if tand else 0.0
    ar["mal_lj"].energy = 2500.0 * blink if tand else 0.0


# ── Allt ─────────────────────────────────────────────────────────────────────
def valda_rutor(o, tagn):
    alla = [f for t0, t1, _ in tagn for f in range(ruta(t0), ruta(t1))]
    if o["skott"]:
        namn = set(o["skott"].split(","))
        alla = [f for t0, t1, n in tagn if n in namn for f in range(ruta(t0), ruta(t1))]
    if o["rutor"]:
        a, b = (int(x) for x in o["rutor"].split("-"))
        alla = [f for f in alla if a <= f <= b]
    if o["stillbild"]:
        v = set()
        for x in o["stillbild"].split(","):
            v.add(ruta(float(x[:-1])) if x.endswith("s") else int(x))
        alla = [f for f in alla if f in v]
    return alla


def main():
    o = args()
    kv = KVALITET[o["kvalitet"]]
    tagn = tagningar()
    rutor = valda_rutor(o, tagn)
    ut = Path(o["ut"])
    ut.mkdir(parents=True, exist_ok=True)
    if not o["om"] and not o["stillbild"]:
        rutor = [f for f in rutor if not (ut / f"{f:04d}.png").exists()]
    if not rutor:
        print("[tv] inget att rendera")
        return
    t_start = time.time()
    sc, ar, aktorer, puck, cam, bank = bygg_varld()
    installningar(sc, kv)
    print(f"[tv] världen byggd {time.time() - t_start:.1f} s", flush=True)
    # Animera de tagningar som behövs.
    behov = [(t0, t1, n) for t0, t1, n in tagn if any(ruta(t0) <= f < ruta(t1) for f in rutor)]
    nk = Nycklar()
    minne = {}
    for t0, t1, namn in behov:
        ts = time.time()
        pos, puckar = animera_tagning(t0, t1, namn, aktorer, puck, nk, minne)
        nyckla_kamera(cam, kameror(t0, t1, namn, pos, puckar), ruta(t1) - 1, nk)
        nyckla_bank(bank, t0, t1, nk)
        print(f"[tv] {namn}: {ruta(t1) - ruta(t0)} rutor animerade {time.time() - ts:.1f} s", flush=True)
    nk.skriv()
    sk = S.Skarmar()
    sc.frame_start, sc.frame_end = min(rutor), max(rutor)
    for i, f in enumerate(rutor):
        ts = time.time()
        t = (f - 1) / FPS
        sc.frame_set(f)
        styr_arena(t, ar, sk)
        sc.render.filepath = str(ut / f"{f:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"[tv] {f} ({i + 1}/{len(rutor)}) {time.time() - ts:.1f} s", flush=True)


if __name__ == "__main__":
    main()
