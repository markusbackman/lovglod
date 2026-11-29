"""
Klubbprylarna i lägenheten, modellerade efter klubbshoppens sortiment
säsongen 26/27 (se FANSAKER i manus.py). Allt tryck ritas i kod: märket ur
lampans egna STL-filer, texten i Barlow. Sponsorytorna lämnas tomma.

Varje funktion bygger en sak i sitt eget koordinatsystem och lägger den på
`plats` med vridningen `rot` (radianer kring z om ett tal).
"""

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import bas
from bas import GRON, GRON_MORK, GRON_STICK, GULD, GULD_STICK

VIT_TYG = (0.94, 0.94, 0.92)


# ── Material för tyg och stickat ─────────────────────────────────────────────
def tygmaterial(namn, img, glans=0.25, ludd=0.6, stick=None, alfa=False, bump=0.25):
    """Tyg med tryck. `stick` = (maskor per meter längs u, längs v, meter
    längs u, meter längs v) ger en stickad yta med V-maskor."""
    m = bas.bildmaterial(namn, img, grov=0.78, alfa=alfa)
    b = bas.bsdf(m)
    b.inputs["Sheen Weight"].default_value = ludd
    b.inputs["Sheen Roughness"].default_value = 0.4
    b.inputs["Specular IOR Level"].default_value = glans
    if stick:
        per_u, per_v, lu, lv = stick
        uv = bas.nod(m, "ShaderNodeTexCoord")
        sep = bas.nod(m, "ShaderNodeSeparateXYZ")
        bas.koppla(m, uv.outputs["UV"], sep.inputs[0])

        def mat_(op, a, b_=None):
            n = bas.nod(m, "ShaderNodeMath", operation=op)
            for i, v in enumerate((a, b_)):
                if v is None:
                    continue
                if isinstance(v, (int, float)):
                    n.inputs[i].default_value = v
                else:
                    bas.koppla(m, v, n.inputs[i])
            return n.outputs[0]

        # Maskorna: kolumner längs v (tvärs), rader längs u. Varje maska är
        # ett V — höjden är avståndet till närmaste av två sneda linjer.
        x = mat_("MULTIPLY", sep.outputs["Y"], per_v * lv)
        y = mat_("MULTIPLY", sep.outputs["X"], per_u * lu)
        fx = mat_("SUBTRACT", mat_("FRACT", x), 0.5)
        fy = mat_("FRACT", mat_("ADD", y, mat_("MULTIPLY", mat_("ABSOLUTE", fx), 0.9)))
        h = mat_("MULTIPLY", mat_("SINE", mat_("MULTIPLY", fy, math.pi)),
                 mat_("SINE", mat_("MULTIPLY", mat_("FRACT", x), math.pi)))
        bump_n = bas.nod(m, "ShaderNodeBump")
        bump_n.inputs["Strength"].default_value = 0.8
        bump_n.inputs["Distance"].default_value = 0.002
        bas.koppla(m, h, bump_n.inputs["Height"])
        bas.koppla(m, bump_n.outputs["Normal"], b.inputs["Normal"])
        b.inputs["Roughness"].default_value = 0.92
    else:
        brus = bas.nod(m, "ShaderNodeTexNoise")
        brus.inputs["Scale"].default_value = 900
        brus.inputs["Detail"].default_value = 2
        bump_n = bas.nod(m, "ShaderNodeBump")
        bump_n.inputs["Strength"].default_value = bump
        bas.koppla(m, brus.outputs["Fac"], bump_n.inputs["Height"])
        bas.koppla(m, bump_n.outputs["Normal"], b.inputs["Normal"])
    return m


def stickat(rgba, maskor_u, maskor_v):
    """Gör ett tryck stickat: varje maska får en enda färg (närmaste av
    garnfärgerna), så att text och märken blir trappiga som på riktigt."""
    h, w = rgba.shape[:2]
    ys = ((np.arange(maskor_v) + 0.5) * h / maskor_v).astype(int)
    xs = ((np.arange(maskor_u) + 0.5) * w / maskor_u).astype(int)
    liten = rgba[ys][:, xs]
    yi = (np.arange(h) * maskor_v / h).astype(int)
    xi = (np.arange(w) * maskor_u / w).astype(int)
    return liten[yi][:, xi]


# ── Band längs en bana: halsdukar, filten, banderollen ───────────────────────
def band(namn, sam, bana, bredd, upp=(0, 0, 1), tvars=6, material=None, dela=4):
    """Ett tygband längs polylinjen `bana` (världskoordinater). UV: u längs
    banan 0–1, v tvärs 0–1. `upp` styr åt vilket håll bandets bredd ligger:
    bredden ligger vinkelrätt mot både banan och `upp`."""
    pts = [Vector(p) for p in bana]
    # Förfina banan med Catmull-Rom så att vecken blir runda.
    fin = []
    for i in range(len(pts) - 1):
        p0 = pts[max(0, i - 1)]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[min(len(pts) - 1, i + 2)]
        for k in range(dela):
            t = k / dela
            t2, t3 = t * t, t * t * t
            fin.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    fin.append(pts[-1])
    langd = [0.0]
    for a, b in zip(fin, fin[1:]):
        langd.append(langd[-1] + (b - a).length)
    L = langd[-1]
    upp = Vector(upp)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    rader = []
    for i, p in enumerate(fin):
        tng = (fin[min(i + 1, len(fin) - 1)] - fin[max(i - 1, 0)]).normalized()
        sida = tng.cross(upp)
        if sida.length < 1e-4:
            sida = tng.cross(Vector((1, 0, 0)))
        sida.normalize()
        rader.append([bm.verts.new(p + sida * bredd * (j / tvars - 0.5)) for j in range(tvars + 1)])
    for i in range(len(fin) - 1):
        for j in range(tvars):
            f = bm.faces.new((rader[i][j], rader[i + 1][j], rader[i + 1][j + 1], rader[i][j + 1]))
            for lp, (a, b) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                lp[uv].uv = (langd[a] / L, b / tvars)
    o = bas.objekt(namn, bas.mesh_fran_bm(namn, bm), sam, material)
    for p in o.data.polygons:
        p.use_smooth = True
    s = o.modifiers.new("tjocklek", "SOLIDIFY")
    s.thickness = 0.004
    s.offset = 0
    bas.subdiv(o, 1, 2)
    return o, L


# ── Halsdukarna ──────────────────────────────────────────────────────────────
def halsduk_bild(variant="evigt", px_per_m=900):
    """Tryck för halsduken, 1,40 × 0,18 m plus 8 cm frans i varje ände."""
    L, B, F = 1.40, 0.18, 0.08
    w, h = int((L + 2 * F) * px_per_m), int(B * px_per_m)
    f0, f1 = int(F * px_per_m), int((L + F) * px_per_m)
    img = bas.yta(w, h, GRON_STICK)
    m = bas.marke(256)
    if variant == "evigt":
        # Gula ändar med grönt märke, snett skarvade mot den gröna mitten.
        andar = int(0.30 * px_per_m)
        yy, xx = np.mgrid[0:h, 0:w]
        sned = (yy / h - 0.5) * 0.06 * px_per_m
        gul = (xx < f0 + andar + sned) | (xx > f1 - andar - sned)
        img[gul, :3] = GULD_STICK
        for x in (f0 + int(0.04 * px_per_m), f1 - int(0.04 * px_per_m) - int(0.17 * px_per_m)):
            bas.lagg_pa(img, m["lov"], GRON_STICK, x, int(h * 0.04), int(0.17 * px_per_m))
            bas.lagg_pa(img, m["guld"], GULD_STICK, x, int(h * 0.04), int(0.17 * px_per_m))
        bredd = f1 - f0 - 2 * andar - int(0.08 * px_per_m)
        t1 = bas.textmask("BJÖRKLÖVEN", bredd, int(h * 0.5), "Barlow-SemiBold.ttf", 0.9)
        t2 = bas.textmask("FÖR EVIGT FÖR ALLTID", bredd, int(h * 0.3), "Barlow-SemiBold.ttf", 0.8)
        x = (w - bredd) // 2
        bas.lagg_pa(img, t1, GULD_STICK, x, int(h * 0.12), bredd)
        bas.lagg_pa(img, t2, GULD_STICK, x, int(h * 0.62), bredd)
        frans = GULD_STICK
    else:
        # Klassiska blockhalsduken: grönt och gult i 20 cm-block, inget tryck.
        blk = int(0.20 * px_per_m)
        for i, x in enumerate(range(f0, f1, blk)):
            img[:, x:min(x + blk, f1), :3] = GRON_STICK if i % 2 == 0 else GULD_STICK
        for x in (f0 + int(0.03 * px_per_m), f1 - int(0.03 * px_per_m) - int(0.13 * px_per_m)):
            bas.lagg_pa(img, m["guld"], GULD_STICK, x, int(h * 0.12), int(0.13 * px_per_m))
        frans = None
    img = stickat(img, int((L + 2 * F) / 0.0045), int(B / 0.005))
    # Fransen: tofsar av garn, varannan grön och gul (eller helgul).
    r = np.random.default_rng(3)
    for a, b in ((0, f0), (f1, w)):
        img[:, a:b, 3] = 0
        x_led = np.arange(a, b)
        for k, y in enumerate(range(0, h, max(2, int(0.006 * px_per_m)))):
            tjock = max(1, int(0.0025 * px_per_m))
            img[y:y + tjock, a:b, 3] = (r.random(b - a) > 0.08)
            img[y:y + tjock, a:b, :3] = frans or (GRON_STICK if k % 2 else GULD_STICK)
    return img


def halsduk(namn, sam, bana, variant="evigt", material_cache={}):
    if variant not in material_cache:
        img = bas.bild(f"halsduk_{variant}", halsduk_bild(variant))
        material_cache[variant] = tygmaterial(f"halsduk_{variant}", img, ludd=0.8, alfa=True,
                                              stick=(1 / 0.0045, 1 / 0.005, 1.56, 0.18))
    o, _ = band(namn, sam, bana, 0.18, material=material_cache[variant])
    return o


# ── Tröjorna ─────────────────────────────────────────────────────────────────
# Tröjans kontur framifrån, upphängd: x över bröstet, z nedåt från axlarna,
# meter. Ärmarna hänger snett ner längs sidorna.
def trojkontur():
    return [(-0.09, 0.0), (-0.20, -0.03), (-0.33, -0.08), (-0.40, -0.20), (-0.43, -0.42),
            (-0.44, -0.58), (-0.36, -0.60), (-0.33, -0.42), (-0.30, -0.24), (-0.30, -0.78),
            (0.30, -0.78), (0.30, -0.24), (0.33, -0.42), (0.36, -0.60), (0.44, -0.58),
            (0.43, -0.42), (0.40, -0.20), (0.33, -0.08), (0.20, -0.03), (0.09, 0.0),
            (0.0, -0.05)]


def troj_bild(variant, sida, px=1024):
    """Tröjans tryck i en bild som täcker x −0,45..0,45, z −0,80..0,02."""
    x0, x1, z0, z1 = -0.45, 0.45, -0.80, 0.02
    h = int(px * (z1 - z0) / (x1 - x0))
    hemma = variant == "hemma"
    kropp = GRON if hemma else (0.96, 0.96, 0.95)
    rand_a = GULD if hemma else GRON
    img = bas.yta(px, h, kropp)

    def til_px(x, z):
        return int((x - x0) / (x1 - x0) * px), int((z1 - z) / (z1 - z0) * h)

    yy, xx = np.mgrid[0:h, 0:px]
    X = x0 + (xx + 0.5) / px * (x1 - x0)
    Z = z1 - (yy + 0.5) / h * (z1 - z0)
    arm = np.abs(X) > 0.30
    # Ärmränderna: följer ärmens lutning, mätt längs ärmen.
    s = -Z + (np.abs(X) - 0.30) * 0.3
    if hemma:
        for a, b in ((0.22, 0.27), (0.31, 0.36)):
            img[arm & (s > a) & (s < b), :3] = GULD
        img[arm & (s > 0.585), :3] = GULD
    else:
        for a, b, f in ((0.22, 0.245, GRON), (0.245, 0.285, GULD), (0.285, 0.31, GRON)):
            img[arm & (s > a) & (s < b), :3] = f
        img[arm & (s > 0.58), :3] = GRON
    # Nederkanten.
    if hemma:
        img[(~arm) & (Z < -0.755), :3] = GULD
    else:
        img[(~arm) & (Z < -0.75) & (Z > -0.762), :3] = GRON_MORK
        img[(~arm) & (Z < -0.762), :3] = GULD
    # Halsen.
    hals = np.hypot(X / 1.6, Z + 0.0) < 0.075
    img[hals & ~(np.hypot(X / 1.6, Z) < 0.06), :3] = GULD if hemma else GRON
    m = bas.marke(512)
    if sida == "fram":
        bredd = int(0.20 / (x1 - x0) * px)
        x, y = til_px(-0.10, -0.14)
        if hemma:
            bas.lagg_pa(img, m["guld"], GULD, x, y, bredd)
        else:
            bas.lagg_pa(img, m["lov"], GRON, x, y, bredd)
            bas.lagg_pa(img, m["guld"], GULD, x, y, bredd)
    else:
        nr = bas.textmask("87", int(0.36 / (x1 - x0) * px), int(0.30 / (z1 - z0) * h),
                          "Barlow-SemiBold.ttf", 0.95, sparrning=0.05)
        x, y = til_px(-0.18, -0.28)
        bas.lagg_pa(img, nr, GULD if hemma else GRON, x, y, nr.shape[1])
    return img, (x0, x1, z0, z1)


def _inne(px, pz, poly):
    """Jämn–udda-test för punkter mot en polygon."""
    inne = np.zeros(px.shape, bool)
    n = len(poly)
    for i in range(n):
        x1, z1 = poly[i]
        x2, z2 = poly[(i + 1) % n]
        korsar = ((z1 > pz) != (z2 > pz)) & (px < (x2 - x1) * (pz - z1) / (z2 - z1 + 1e-12) + x1)
        inne ^= korsar
    return inne


def troja(namn, sam, variant="hemma", plats=(0, 0, 0), rot=(0, 0, 0), pose="galge", seed=1):
    """Tröja, fram- och baksida. pose: 'galge' hänger platt, 'slangd' är
    kastad på en soffa — lagd ner och skrynklad."""
    poly = trojkontur()
    steg = 0.012
    xs = np.arange(-0.45, 0.45 + 1e-9, steg)
    zs = np.arange(-0.80, 0.02 + 1e-9, steg)
    X, Z = np.meshgrid(xs, zs)
    cx = (X[:-1, :-1] + X[1:, 1:]) / 2
    cz = (Z[:-1, :-1] + Z[1:, 1:]) / 2
    behall = _inne(cx, cz, poly)
    imgs = {s: troj_bild(variant, s) for s in ("fram", "bak")}
    rng = np.random.default_rng(seed)
    objs = []
    for sida, dy in (("fram", -0.012), ("bak", 0.012)):
        bm = bmesh.new()
        uv = bm.loops.layers.uv.new("UVMap")
        vid = {}

        def v(i, j):
            if (i, j) not in vid:
                x, z = X[i, j], Z[i, j]
                # Bröstet buktar, ärmarna är platta.
                bukt = 0.035 * math.exp(-(x / 0.22) ** 2) * math.exp(-((z + 0.35) / 0.35) ** 2)
                vid[(i, j)] = bm.verts.new((x, dy + (-bukt if sida == "fram" else bukt), z))
            return vid[(i, j)]

        x0, x1, z0, z1 = imgs[sida][1]
        for i in range(len(zs) - 1):
            for j in range(len(xs) - 1):
                if not behall[i, j]:
                    continue
                kv = (v(i, j), v(i, j + 1), v(i + 1, j + 1), v(i + 1, j))
                if sida == "bak":
                    kv = kv[::-1]
                f = bm.faces.new(kv)
                for lp in f.loops:
                    co = lp.vert.co
                    u = (co.x - x0) / (x1 - x0)
                    if sida == "bak":
                        u = 1 - u
                    lp[uv].uv = (u, (co.z - z0) / (z1 - z0))
        me = bas.mesh_fran_bm(f"{namn}_{sida}", bm)
        img = bas.bild(f"{namn}_{sida}", imgs[sida][0])
        mt = tygmaterial(f"{namn}_{sida}", img, glans=0.45, ludd=0.35, bump=0.15)
        o = bas.objekt(f"{namn}_{sida}", me, sam, mt)
        for p in o.data.polygons:
            p.use_smooth = True
        objs.append(o)
    # Fogarna: kanten runt om, så att tröjan inte ser ut som två blad.
    rot_obj = bpy.data.objects.new(namn, None)
    sam.objects.link(rot_obj)
    for o in objs:
        o.parent = rot_obj
        if pose == "slangd":
            # Lagd ner: skrynklor med brus och ärmarna åt olika håll.
            for vtx in o.data.vertices:
                x, z = vtx.co.x, vtx.co.z
                vtx.co.y += 0.02 * math.sin(x * 23 + seed) * math.cos(z * 17) + 0.012 * math.sin(z * 41)
                if abs(x) > 0.30:
                    vinkel = 0.5 if x > 0 else -0.25
                    px, pz = math.copysign(0.30, x), -0.20
                    dx, dz = x - px, z - pz
                    vtx.co.x = px + dx * math.cos(vinkel) - dz * math.sin(vinkel)
                    vtx.co.z = pz + dx * math.sin(vinkel) + dz * math.cos(vinkel)
        s = o.modifiers.new("tjocklek", "SOLIDIFY")
        s.thickness = 0.003
        bas.subdiv(o, 1, 1)
    rot_obj.location = plats
    rot_obj.rotation_euler = rot
    return rot_obj, objs


# ── Muggarna ─────────────────────────────────────────────────────────────────
def svarv_uv(namn, sam, profil, seg=48, material=None):
    """Rotationskropp med UV: u runt om, v längs profilen."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    ringar = [[bm.verts.new((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z))
               for i in range(seg)] for r, z in profil]
    langd = [0.0]
    for (r0, z0), (r1, z1) in zip(profil, profil[1:]):
        langd.append(langd[-1] + math.hypot(r1 - r0, z1 - z0))
    for k, (a, b) in enumerate(zip(ringar, ringar[1:])):
        for i in range(seg):
            j = (i + 1) % seg
            if a[i] is a[j]:
                continue
            f = bm.faces.new((a[i], a[j], b[j], b[i]))
            for lp, (uu, vv) in zip(f.loops, ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1))):
                lp[uv].uv = (uu / seg, langd[vv] / langd[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = bas.objekt(namn, bas.mesh_fran_bm(namn, bm), sam, material)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def mugg_profil(h=0.098, r_fot=0.036, r_topp=0.044, vagg=0.004):
    """Klockformad mugg: sluttar ut mot kanten. Från botten ut, upp, över
    kanten och ner på insidan."""
    ut = [(0.0, 0.0), (r_fot - 0.004, 0.0), (r_fot, 0.003)]
    for k in range(1, 9):
        t = k / 8
        ut.append((r_fot + (r_topp - r_fot) * t ** 1.4, 0.003 + (h - 0.003) * t))
    ut += [(r_topp - vagg * 0.5, h + 0.0015), (r_topp - vagg, h)]
    for k in range(8, 0, -1):
        t = k / 8
        ut.append((r_fot - vagg + (r_topp - r_fot) * t ** 1.4, 0.008 + (h - 0.012) * t))
    ut += [(r_fot - vagg - 0.002, 0.008), (0.0, 0.008)]
    return ut


def mugg_bild(variant, px=1024):
    """Muggens tryck runt om (u) och nerifrån och upp (v, längs profilen)."""
    h = px // 2
    if variant == "nr1":
        img = bas.yta(px, h, GRON)
        # Profilen: utsidan är ungefär v 0,02–0,48, insidan 0,52–1.
        img[int(h * 0.50):, :, :3] = GRON
        img[int(h * (1 - 0.10)):int(h * (1 - 0.06)), :, :3] = GULD      # guldbandet vid foten
        m = bas.marke(256)
        bredd = int(px * 0.16)
        for x in (int(px * 0.17), int(px * 0.67)):
            bas.lagg_pa(img, m["guld"], GULD, x, int(h * 0.62), bredd)
        # Bilden räknas nerifrån i v, men rad 0 är överst.
        img = img[::-1].copy()
        return img
    # Emaljmuggen: grön utsida, vit insida, gul kant.
    img = bas.yta(px, h, GRON)
    img[:int(h * 0.50)] = bas.yta(px, h - int(h * 0.50) + 0, (0.95, 0.95, 0.93))[:int(h * 0.50)]
    img[int(h * 0.47):int(h * 0.53), :, :3] = GULD
    m = bas.marke(256)
    bas.lagg_pa(img, m["guld"], GULD, int(px * 0.30), int(h * 0.62), int(px * 0.14))
    return img


def mugg(namn, sam, variant="nr1", plats=(0, 0, 0), rot=0.0, cache={}):
    if variant not in cache:
        img = bas.bild(f"mugg_{variant}", mugg_bild(variant))
        m = bas.bildmaterial(f"mugg_{variant}", img, grov=0.08 if variant == "nr1" else 0.25,
                             **{"Coat Weight": 0.6 if variant == "nr1" else 0.2})
        hm = bas.mat(f"mugg_{variant}_ora", GRON, 0.08 if variant == "nr1" else 0.25,
                     **{"Coat Weight": 0.6})
        cache[variant] = (m, hm)
    m, hm = cache[variant]
    if variant == "nr1":
        prof, hoj, r = mugg_profil(), 0.098, 0.040
    else:
        prof = [(0, 0), (0.038, 0), (0.040, 0.002), (0.040, 0.082), (0.0415, 0.084), (0.039, 0.085),
                (0.0375, 0.083), (0.0375, 0.004), (0, 0.004)]
        hoj, r = 0.085, 0.040
    o = svarv_uv(namn, sam, prof, material=m)
    # Örat: en halv torus på sidan.
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, segments=10, radius=0.0055)
    ora_r = hoj * 0.28
    prof_v = list(bm.verts)
    bm.free()
    bm = bmesh.new()
    ring = []
    steg_n = 14
    for k in range(steg_n + 1):
        a = -math.pi / 2 + math.pi * k / steg_n
        c = Vector((r + 0.003 + ora_r * math.cos(a) * 0.9, 0, hoj * 0.52 + ora_r * math.sin(a)))
        nrm = Vector((math.cos(a), 0, math.sin(a)))
        ring.append([bm.verts.new(c + nrm * 0.0055 * math.cos(2 * math.pi * i / 10)
                                  + Vector((0, 1, 0)) * 0.0045 * math.sin(2 * math.pi * i / 10))
                     for i in range(10)])
    for a_, b_ in zip(ring, ring[1:]):
        for i in range(10):
            j = (i + 1) % 10
            bm.faces.new((a_[i], a_[j], b_[j], b_[i]))
    ora = bas.objekt(namn + "_ora", bas.mesh_fran_bm(namn + "_ora", bm), sam, hm)
    for p in ora.data.polygons:
        p.use_smooth = True
    ora.parent = o
    o.location = plats
    o.rotation_euler = (0, 0, rot)
    return o


# ── Pucken, signerad, i sin kub ──────────────────────────────────────────────
def puck(namn, sam, plats=(0, 0, 0), rot=0.0, kub=True):
    gummi = bas.mat("gummi", (0.025, 0.025, 0.027), 0.55)
    # Pucken står på högkant i ett ställ, märket mot rummet.
    o = bas.cylinder(namn, sam, 0.038, 0.025, material=gummi, seg=48, fas=0.0015)
    o.rotation_euler = (math.pi / 2, 0, rot)
    o.location = (plats[0], plats[1], plats[2] + 0.038 + 0.008)
    # Märket och signaturen på framsidan.
    m = bas.marke(512)
    hh, ww = m["lov"].shape
    img = np.zeros((ww, ww, 4))
    off = (ww - hh) // 2
    sub = np.zeros((hh, ww, 4))
    bas.lagg_pa(sub, m["lov"], bas.hexf("1E9C73"), 0, 0, ww)
    bas.lagg_pa(sub, m["guld"], GULD, 0, 0, ww)
    img[max(0, off):max(0, off) + hh] = sub[:ww]
    # Signaturen: en snabb silverpennekrumelur tvärs över.
    r = np.random.default_rng(11)
    t = np.linspace(0, 1, 400)
    xs = 0.12 + 0.76 * t
    ys = 0.62 + 0.10 * np.sin(t * 19 + 1.3) * np.sin(t * 3.1) + 0.05 * np.sin(t * 47)
    for x, y in zip(xs, ys):
        cx, cy = int(x * ww), int(y * ww)
        img[cy - 3:cy + 3, cx - 3:cx + 3] = (0.85, 0.86, 0.88, 1.0)
    dekal = bas.plan(namn + "_tryck", sam, 0.064, 0.064,
                     material=bas.bildmaterial("puck_tryck", bas.bild("puck_tryck", img), 0.35, alfa=True,
                                               **{"Metallic": 0.0}))
    dekal.parent = o
    dekal.location = (0, 0, 0.0)
    dekal.rotation_euler = (-math.pi / 2, 0, 0)
    dekal.location = (0, 0, -0.0003)
    # Planet ligger i xz; pucken är vriden så att dess botten vetter mot −y.
    dekal.rotation_euler = (math.pi / 2, 0, 0)
    dekal.location = (0, 0, -0.0004)
    if kub:
        glas = bas.skugga_genom(bas.mat("kubglas", (1, 1, 1), 0.02, **{"Transmission Weight": 1.0, "IOR": 1.49}))
        k = bas.lada(namn + "_kub", sam, (0.095, 0.095, 0.095), (plats[0], plats[1], plats[2] + 0.0525),
                     glas, fas=0.002)
        k.rotation_euler = (0, 0, rot)
        bas.lada(namn + "_sockel", sam, (0.10, 0.10, 0.006), (plats[0], plats[1], plats[2] + 0.003),
                 bas.mat("svart_blank", (0.01, 0.01, 0.01), 0.15), fas=0.001).rotation_euler = (0, 0, rot)
        bas.lada(namn + "_stall", sam, (0.05, 0.03, 0.008), (plats[0], plats[1], plats[2] + 0.010),
                 bas.mat("klar_akryl", (0.9, 0.9, 0.9), 0.05, **{"Transmission Weight": 0.9}),
                 fas=0.001).rotation_euler = (0, 0, rot)
    return o


# ── Nallen ───────────────────────────────────────────────────────────────────
def nalle(namn, sam, plats=(0, 0, 0), rot=0.0):
    """Gosedjuret: ljusbrun plyschnalle i grön tröja med guldkanter, sittande."""
    plysch = bas.mat("plysch", (0.62, 0.45, 0.30), 0.9, **{"Sheen Weight": 1.0, "Sheen Roughness": 0.3})
    nos = bas.mat("plysch_ljus", (0.90, 0.80, 0.64), 0.9, **{"Sheen Weight": 1.0})
    svart = bas.mat("nalle_ogon", (0.01, 0.01, 0.01), 0.1)
    trojm = bas.mat("nalle_troja", GRON, 0.8, **{"Sheen Weight": 0.5})
    guld = bas.mat("nalle_guld", GULD, 0.7)
    rot_o = bpy.data.objects.new(namn, None)
    sam.objects.link(rot_o)

    def klot(n, r, p, m, skala=(1, 1, 1)):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=r)
        o = bas.objekt(n, bas.mesh_fran_bm(n, bm), sam, m, p)
        o.scale = skala
        for pp in o.data.polygons:
            pp.use_smooth = True
        o.parent = rot_o
        d = o.modifiers.new("ludd", "DISPLACE")
        tx = bpy.data.textures.get("ludd") or bpy.data.textures.new("ludd", "CLOUDS")
        tx.noise_scale = 0.004
        d.texture = tx
        d.strength = 0.0025
        return o

    klot("nalle_kropp", 0.055, (0, 0, 0.060), trojm, (1, 0.85, 1.1))
    klot("nalle_guldkant", 0.051, (0, 0, 0.022), guld, (1.07, 0.92, 0.35))
    klot("nalle_huvud", 0.045, (0, -0.005, 0.150), plysch)
    klot("nalle_nos", 0.018, (0, -0.042, 0.140), nos, (1.1, 0.9, 0.8))
    klot("nalle_nostipp", 0.006, (0, -0.058, 0.146), svart)
    for s in (-1, 1):
        klot(f"nalle_ora{s}", 0.017, (s * 0.034, 0.0, 0.188), plysch, (1, 0.6, 1))
        klot(f"nalle_oga{s}", 0.0055, (s * 0.017, -0.039, 0.162), svart)
        klot(f"nalle_arm{s}", 0.022, (s * 0.058, -0.012, 0.075), trojm, (0.8, 0.8, 1.5))
        klot(f"nalle_tass{s}", 0.017, (s * 0.062, -0.022, 0.040), plysch)
        klot(f"nalle_ben{s}", 0.026, (s * 0.032, -0.050, 0.025), plysch, (0.9, 1.4, 0.8))
        klot(f"nalle_fot{s}", 0.017, (s * 0.034, -0.090, 0.028), nos, (1, 0.5, 1))
    # Litet märke på bröstet.
    m = bas.marke(128)
    img = np.zeros(m["guld"].shape + (4,))
    bas.lagg_pa(img, m["guld"], GULD, 0, 0, 128)
    d = bas.plan("nalle_marke", sam, 0.026, 0.026, material=bas.bildmaterial("nalle_marke", bas.bild("nalle_marke", img), 0.7, alfa=True))
    d.parent = rot_o
    d.location = (0.0, -0.0485, 0.085)
    rot_o.location = plats
    rot_o.rotation_euler = (0, 0, rot)
    return rot_o


# ── Filten ───────────────────────────────────────────────────────────────────
def filt_bild(px_per_m=500):
    L, B = 1.50, 1.20
    w, h = int(L * px_per_m), int(B * px_per_m)
    gron = bas.hexf("127A3A")
    img = bas.yta(w, h, gron)
    m = bas.marke(1024)
    # Ett stort märke snett ut över kanten.
    bas.lagg_pa(img, m["guld"], GULD, int(w * 0.38), int(-h * 0.10), int(w * 0.78))
    # Filtstygn runt kanten.
    k = int(0.012 * px_per_m)
    for x in range(0, w, int(0.02 * px_per_m)):
        img[:k, x:x + 2, :3] = GULD
        img[-k:, x:x + 2, :3] = GULD
    for y in range(0, h, int(0.02 * px_per_m)):
        img[y:y + 2, :k, :3] = GULD
        img[y:y + 2, -k:, :3] = GULD
    img[k:k + 2, :, :3] = GULD
    img[-k - 2:-k, :, :3] = GULD
    return img


def filt(namn, sam, bana):
    img = bas.bild("filt", filt_bild())
    m = tygmaterial("filt", img, glans=0.1, ludd=1.0, bump=0.5)
    o, _ = band(namn, sam, bana, 0.60, tvars=10, material=m)
    d = o.modifiers.new("veck", "DISPLACE")
    tx = bpy.data.textures.new("filtveck", "CLOUDS")
    tx.noise_scale = 0.12
    d.texture = tx
    d.strength = 0.03
    o.modifiers.move(len(o.modifiers) - 1, 0)
    return o


# ── Tofsmössan ───────────────────────────────────────────────────────────────
def tofsmossa(namn, sam, plats=(0, 0, 0), rot=(0, 0, 0)):
    """Grovstickade tofsmössan: grön, gul rand med BJÖRKLÖVEN, gul rand vid
    uppvikningen, märket på kanten, tofs i grönt och gult."""
    px = 1024
    h = 512
    img = bas.yta(px, h, GRON_STICK)
    # v: 0 vid kanten (nere), 1 i toppen. Bilden har rad 0 överst = toppen.
    def rad(v):
        return int((1 - v) * h)
    img[rad(0.62):rad(0.42), :, :3] = GULD_STICK
    img[rad(0.30):rad(0.26), :, :3] = GULD_STICK
    t = bas.textmask("BJÖRKLÖVEN", px // 2, rad(0.42) - rad(0.62), "Barlow-SemiBold.ttf", 0.75)
    for x in (0, px // 2):
        bas.lagg_pa(img, t, GRON_STICK, x, rad(0.62), px // 2)
    m = bas.marke(128)
    bas.lagg_pa(img, m["guld"], GULD_STICK, int(px * 0.20), rad(0.22), int(px * 0.07))
    img = stickat(img, 140, 60)
    mt = tygmaterial("mossa", bas.bild("mossa", img), ludd=0.9, stick=(1 / 0.006, 1 / 0.006, 0.6, 0.25))
    prof = [(0.0, 0.0), (0.090, 0.0), (0.094, 0.004), (0.094, 0.07), (0.090, 0.075), (0.088, 0.09),
            (0.086, 0.13), (0.078, 0.17), (0.062, 0.20), (0.038, 0.218), (0.0, 0.225)]
    # Mössan ligger tillplattad: inget innanför, så botten är en skiva.
    o = svarv_uv(namn, sam, prof, material=mt, seg=40)
    o.scale = (1, 0.75, 0.85)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.045)
    tofs = bas.objekt(namn + "_tofs", bas.mesh_fran_bm(namn + "_tofs", bm), sam,
                      bas.mat("tofs", GULD_STICK, 1.0, **{"Sheen Weight": 1.0}), (0, 0, 0.23))
    for p in tofs.data.polygons:
        p.use_smooth = True
    d = tofs.modifiers.new("ludd", "DISPLACE")
    tx = bpy.data.textures.new("tofsludd", "STUCCI")
    tx.noise_scale = 0.01
    d.texture = tx
    d.strength = 0.012
    tofs.parent = o
    o.location = plats
    o.rotation_euler = rot
    return o


# ── Banderollen, affischen, schemat ──────────────────────────────────────────
def banderoll_bild(px=600):
    w, h = px, int(px * 2.0)
    img = bas.yta(w, h, GRON)
    m = bas.marke(512)
    bas.lagg_pa(img, m["guld"], GULD, int(w * 0.12), int(h * 0.08), int(w * 0.76))
    t = bas.textmask("VI ÄR", int(w * 0.8), int(h * 0.10), "Barlow-SemiBold.ttf", 0.9)
    bas.lagg_pa(img, t, GULD, int(w * 0.1), int(h * 0.55), int(w * 0.8))
    t = bas.textmask("TILLBAKA", int(w * 0.84), int(h * 0.08), "Barlow-SemiBold.ttf", 0.9)
    bas.lagg_pa(img, t, GULD, int(w * 0.08), int(h * 0.68), int(w * 0.84))
    img[int(h * 0.90):int(h * 0.95), :, :3] = GULD
    return img


def smguld_bild(px=1200):
    """En egen inramad affisch: SM-GULD 1987, som fansen gjort själv."""
    w, h = px, int(px * 1.4)
    papper = (0.93, 0.89, 0.80)
    img = bas.yta(w, h, papper)
    pad = int(w * 0.06)
    img[pad:h - pad, pad:w - pad, :3] = GRON_MORK
    m = bas.marke(512)
    bas.lagg_pa(img, m["guld"], GULD, int(w * 0.28), int(h * 0.10), int(w * 0.44))
    t = bas.textmask("SM-GULD", int(w * 0.8), int(h * 0.13), "Barlow-SemiBold.ttf", 0.92)
    bas.lagg_pa(img, t, GULD, int(w * 0.1), int(h * 0.50), int(w * 0.8))
    t = bas.textmask("1987", int(w * 0.8), int(h * 0.20), "Barlow-SemiBold.ttf", 0.92)
    bas.lagg_pa(img, t, papper, int(w * 0.1), int(h * 0.64), int(w * 0.8))
    t = bas.textmask("IF BJÖRKLÖVEN · SVENSKA MÄSTARE", int(w * 0.7), int(h * 0.03),
                     "Barlow-Regular.ttf", 0.8, sparrning=0.15)
    bas.lagg_pa(img, t, GULD, int(w * 0.15), int(h * 0.86), int(w * 0.7))
    # Gulnat papper: lite fläckigt mot kanterna.
    b = bas.brus2d(w, h, 6, 4)[..., None]
    img[..., :3] *= 0.92 + 0.08 * b
    return img


SCHEMA = [
    ("TIS 8/12", "RÖGLE BK", "19.00"),
    ("LÖR 12/12", "FÄRJESTAD BK", "16.30"),
    ("LÖR 26/12", "VÄXJÖ LAKERS", "16.30"),
    ("MÅN 28/12", "LEKSANDS IF", "19.00"),
    ("ONS 30/12", "SKELLEFTEÅ AIK", "19.00"),
    ("LÖR 2/1", "TIMRÅ IK", "15.15"),
    ("TIS 5/1", "LULEÅ HF", "19.00"),
    ("TOR 7/1", "FRÖLUNDA HC", "19.00"),
    ("LÖR 9/1", "HV71", "15.15"),
]


def schema_bild(px=1100):
    """Spelschemat på kylskåpet, A4. Ikvällens rad inringad två gånger med röd
    tusch och IKVÄLL! skrivet i marginalen."""
    w, h = px, int(px * 1.414)
    img = bas.yta(w, h, (0.97, 0.97, 0.95))
    img[:int(h * 0.12), :, :3] = GRON
    m = bas.marke(256)
    bas.lagg_pa(img, m["guld"], GULD, int(w * 0.05), int(h * 0.015), int(h * 0.09))
    t = bas.textmask("BJÖRKLÖVEN · SHL 2026/27", int(w * 0.68), int(h * 0.05), "Barlow-SemiBold.ttf", 0.8)
    bas.lagg_pa(img, t, (1, 1, 1), int(w * 0.25), int(h * 0.02), int(w * 0.68))
    t = bas.textmask("MATCHER DECEMBER–JANUARI", int(w * 0.68), int(h * 0.03), "Barlow-Regular.ttf", 0.8, sparrning=0.2)
    bas.lagg_pa(img, t, GULD, int(w * 0.25), int(h * 0.075), int(w * 0.68))
    rad_h = int(h * 0.07)
    y0 = int(h * 0.17)
    mork = (0.12, 0.13, 0.13)
    ikvall_y = None
    for i, (dag, lag, tid) in enumerate(SCHEMA):
        # En tom rad efter ikvällens match, där IKVÄLL! får plats.
        y = y0 + (i + (ikvall_y is not None)) * rad_h
        if i % 2:
            img[y:y + rad_h, int(w * 0.05):int(w * 0.95), :3] = (0.92, 0.93, 0.91)
        for text, x, bredd, font in ((dag, 0.07, 0.22, "Barlow-Regular.ttf"),
                                     ("IFB – " + lag, 0.30, 0.48, "Barlow-SemiBold.ttf"),
                                     (tid, 0.80, 0.13, "Barlow-Regular.ttf")):
            t = bas.textmask(text, int(w * bredd), int(rad_h * 0.6), font, 0.6)
            bas.lagg_pa(img, t, mork, int(w * x), y + int(rad_h * 0.2), int(w * bredd))
        if "SKELLEFTEÅ" in lag:
            ikvall_y = y
    # Tuschringarna: två ojämna ellipser, och IKVÄLL! i marginalen.
    rod = (0.80, 0.05, 0.07)
    yy, xx = np.mgrid[0:h, 0:w]
    cy = ikvall_y + rad_h / 2
    for k, (sx, sy, vrid, tj) in enumerate(((0.46, 0.66, 0.012, 7), (0.475, 0.74, -0.010, 6))):
        dx = (xx - w * 0.5) / (w * sx)
        dy = (yy - cy - dx * w * vrid) / (rad_h * sy)
        r = np.hypot(dx, dy)
        vinkel = np.arctan2(dy, dx)
        # Ringen sluter inte riktigt, och är tjockare där pennan trycktes.
        # Avstånd till ringen i pixlar: |r − 1| / |∇r|.
        grad = np.hypot(dx / (w * sx), dy / (rad_h * sy)) / np.maximum(r, 1e-6)
        bredd = tj * w / 1100 * (0.7 + 0.5 * np.sin(vinkel * 1.5 + k))
        ring = np.abs(r - 1) / np.maximum(grad, 1e-9) < bredd
        ring &= ~((vinkel > 2.4 + k * 0.3) & (vinkel < 2.6 + k * 0.3))
        img[ring, :3] = rod
    t = bas.textmask("IKVÄLL!", int(w * 0.30), int(rad_h * 0.9), "Barlow-SemiBold.ttf", 0.75)
    # Snett, som skrivet på fri hand.
    sned = np.zeros_like(t)
    for yv in range(t.shape[0]):
        sk = int((t.shape[0] - yv) * 0.35)
        sned[yv, sk:] = t[yv, :t.shape[1] - sk]
    bas.lagg_pa(img, sned, rod, int(w * 0.60), ikvall_y + int(rad_h * 1.12), int(w * 0.30))
    return img


def ram(namn, sam, b, h, plats, rot, bild_img, djup=0.03, list_=0.025, glas=True, farg=(0.55, 0.40, 0.25)):
    """Tavelram med bild, framsidan mot −y före vridning."""
    rot_o = bpy.data.objects.new(namn, None)
    sam.objects.link(rot_o)
    tra = bas.mat(namn + "_tra", farg, 0.45)
    for n, s, p in ((namn + "_u", (b + 2 * list_, djup, list_), (0, 0, -h / 2 - list_ / 2)),
                    (namn + "_o", (b + 2 * list_, djup, list_), (0, 0, h / 2 + list_ / 2)),
                    (namn + "_v", (list_, djup, h), (-b / 2 - list_ / 2, 0, 0)),
                    (namn + "_h", (list_, djup, h), (b / 2 + list_ / 2, 0, 0))):
        o = bas.lada(n, sam, s, p, tra, fas=0.002)
        o.parent = rot_o
    tavla = bas.plan(namn + "_bild", sam, b, h, (0, 0.004, 0),
                     material=bas.bildmaterial(namn + "_bild", bild_img, 0.6))
    tavla.parent = rot_o
    if glas:
        g = bas.plan(namn + "_glas", sam, b, h, (0, -djup / 2 + 0.004, 0),
                     material=bas.skugga_genom(bas.mat("tavelglas", (1, 1, 1), 0.02,
                                                       **{"Transmission Weight": 1.0, "Thin Wall": True})))
        g.parent = rot_o
    rot_o.location = plats
    rot_o.rotation_euler = rot
    return rot_o


def ram_troja(namn, sam, plats, rot):
    """Bortatröjan i en djup ram (shadowbox) med mörkgrön bakgrund."""
    rot_o = ram(namn, sam, 0.78, 0.82, plats, rot,
                bas.bild("ram_bakgrund", bas.yta(8, 8, GRON_MORK)), djup=0.07, list_=0.035,
                farg=(0.62, 0.48, 0.32))
    t, _ = troja(namn + "_troja", sam, "borta", (0, -0.010, 0.39), (0, 0, 0), seed=3)
    t.scale = (0.85, 0.3, 0.85)
    t.parent = rot_o
    return rot_o


def ljusstake(namn, sam, plats, kropp_m, glod_m, bredd=0.42):
    """Elektrisk adventsljusstake: en trappstegsformad fot med sju ljus, det
    mittersta högst. Står i fönstret med framsidan mot −y."""
    x, y, z = plats
    s = bredd / 0.42
    fot = bas.lada(namn + "_fot", sam, (bredd, 0.05 * s, 0.035 * s), (x, y, z + 0.0175 * s), kropp_m, fas=0.006)
    delar = [fot]
    for i in range(7):
        k = i - 3
        hoj = (0.16 - 0.028 * abs(k)) * s
        lx = x + k * 0.058 * s
        delar.append(bas.cylinder(f"{namn}_ljus{i}", sam, 0.009 * s, hoj, (lx, y, z + 0.035 * s), kropp_m, seg=10))
        # Lågan: en liten spetsig kon.
        delar.append(bas.cylinder(f"{namn}_lagan{i}", sam, 0.007 * s, 0.026 * s, (lx, y, z + 0.035 * s + hoj),
                                  glod_m, seg=8, r2=0.001))
    return delar
