"""
Arenan för tv-sändningen: isen, sargen med sina LED-skärmar, plexiglaset,
spelarbåsen, läktarna med publiken, mediakuben, målen och ljuset.

Allt i meter: x längs rinken (60 m), y tvärs (30 m), z upp, isen på z = 0.
Huvudkameran står högt på −y-sidan; spelarbåsen ligger mitt emot, på +y.
Hemmaklacken står bakom målet på −x, Skellefteås bortasektion i hörnet
+x/+y.

Det som ändras under sändningen styrs ruta för ruta av tv.py:
  sarg_bild(t)      sargens och läktarkantens LED-skärmar, som en bild
  ljuset            arenaljus, strålkastare, rök, mållampan
  publik            hur många som står, jublar, håller upp halsduken,
                    lyser med mobilen och hoppar
"""

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import bas

L, B, HORN = 60.0, 30.0, 8.5          # rinken
MAL_X = 26.0                          # mållinjerna
BLA_X = 7.6                           # blålinjerna
SARG_H = 1.07
LED_Z = (0.24, 0.98)                  # sargskärmen, från isen
GLAS_SIDA, GLAS_GAVEL = 1.25, 1.85    # plexiglaset ovanför sargen
BAS_X = (2.6, 12.8)                   # spelarbåsen (|x|) på +y-sidan

# LED-bildernas upplösning: sargen runt om och läktarkanten runt om.
SARG_PX, SARG_PY = 8192, 40
KANT_PX, KANT_PY = 8192, 24


# ── Formen ───────────────────────────────────────────────────────────────────
def kontur(langd=L, bredd=B, horn=HORN, steg=32):
    """Rinkens rundade rektangel, moturs från gaveln på +x."""
    pts = []
    for cx, cy, a0 in ((langd / 2 - horn, bredd / 2 - horn, 0), (-langd / 2 + horn, bredd / 2 - horn, 90),
                       (-langd / 2 + horn, -bredd / 2 + horn, 180), (langd / 2 - horn, -bredd / 2 + horn, 270)):
        for k in range(steg + 1):
            a = math.radians(a0 + 90 * k / steg)
            pts.append((cx + horn * math.cos(a), cy + horn * math.sin(a)))
    return pts


def utvidgad(o, steg=32):
    """Konturen o meter utanför sargen."""
    return kontur(L + 2 * o, B + 2 * o, HORN + o, steg)


def langs(pts):
    """Kumulativ längd längs en sluten polylinje, och hela omkretsen."""
    p = np.array(pts + [pts[0]])
    d = np.hypot(*np.diff(p, axis=0).T)
    return np.concatenate([[0], np.cumsum(d)]), d.sum()


def omkrets_punkter(n, o=0.0):
    """n jämnt fördelade punkter (x, y) och inåtriktade normaler längs
    konturen o m utanför sargen, i samma ordning som kontur()."""
    pts = utvidgad(o, 64)
    s, tot = langs(pts)
    p = np.array(pts + [pts[0]])
    u = (np.arange(n) + 0.5) / n * tot
    x = np.interp(u, s, p[:, 0])
    y = np.interp(u, s, p[:, 1])
    nx, ny = -np.gradient(y), np.gradient(x)
    ln = np.hypot(nx, ny) + 1e-9
    return x, y, nx / ln, ny / ln, tot


def sdf(X, Y, hx, hy, r):
    """Signerat avstånd till en rundad rektangel (negativt inuti)."""
    qx = np.abs(X) - (hx - r)
    qy = np.abs(Y) - (hy - r)
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


# ── Isen ─────────────────────────────────────────────────────────────────────
def is_bilder(ppm=50, seed=3):
    """Isens färg och grovhet. Linjerna ligger under isen och är mjuka i
    kanten; skären efter skridskorna gör ytan matt och vitare, och närmast
    sargen ligger snö och gummimärken."""
    w, h = int(L * ppm), int(B * ppm)
    px = 1.0 / ppm
    xs = ((np.arange(w) + 0.5) / ppm - L / 2).astype(np.float32)
    ys = (B / 2 - (np.arange(h) + 0.5) / ppm).astype(np.float32)
    X, Y = np.meshgrid(xs, ys)
    col = np.empty((h, w, 3), np.float32)
    col[:] = (0.90, 0.925, 0.945)
    rod = np.array((0.78, 0.07, 0.09), np.float32)
    bla = np.array((0.07, 0.22, 0.62), np.float32)

    def tack(d, halv):
        return np.clip((halv - np.abs(d)) / px + 0.5, 0, 1)

    def mala(cov, farg, styrka=0.92):
        c = (cov * styrka)[..., None]
        col[:] = col * (1 - c) + farg * c

    def cirkel(cx, cy, r, bredd, farg):
        mala(tack(np.hypot(X - cx, Y - cy) - r, bredd / 2), farg)

    def prick(cx, cy, r, farg):
        mala(np.clip((r - np.hypot(X - cx, Y - cy)) / px + 0.5, 0, 1), farg)

    # Målburarnas område först, linjerna ovanpå.
    for s in (-1, 1):
        d = np.hypot(X - s * MAL_X, Y)
        fram = s * (X - s * MAL_X) < 0
        mala(np.clip((1.83 - d) / px + 0.5, 0, 1) * fram, np.array((0.50, 0.70, 0.92), np.float32), 0.75)
        mala(tack(d - 1.83, 0.025) * fram, rod)
    mala(tack(X, 0.15), rod)
    for s in (-1, 1):
        mala(tack(X - s * BLA_X, 0.15), bla)
        mala(tack(X - s * MAL_X, 0.025), rod)
        for cy in (-7.0, 7.0):
            cx = s * 20.0
            cirkel(cx, cy, 4.5, 0.05, rod)
            prick(cx, cy, 0.30, rod)
            # Hashmärkena utanför cirkeln och L:en kring pricken.
            for hx in (-0.9, 0.9):
                for hy in (-1, 1):
                    y0 = cy + hy * math.sqrt(4.5 ** 2 - hx ** 2)
                    m = (np.abs(X - (cx + hx)) < 0.025) & (hy * (Y - y0) > 0) & (hy * (Y - y0) < 0.6)
                    mala(m.astype(np.float32), rod)
            for lx in (-1, 1):
                for ly in (-1, 1):
                    ax, ay = cx + lx * 0.6, cy + ly * 0.45
                    m1 = (np.abs(Y - ay) < 0.025) & (lx * (X - ax) > 0) & (lx * (X - ax) < 1.2)
                    m2 = (np.abs(X - ax) < 0.025) & (ly * (Y - ay) > 0) & (ly * (Y - ay) < 0.9)
                    mala((m1 | m2).astype(np.float32), rod)
            prick(s * 6.1, cy, 0.30, rod)
    cirkel(0, 0, 4.5, 0.05, bla)
    prick(0, 0, 0.15, bla)
    # Domarens halvcirkel vid sargen på −y.
    mala(tack(np.hypot(X, Y + B / 2) - 3.0, 0.025) * (Y < -B / 2 + 3.1), rod)

    # Märket i mittcirkeln läggs som en egen dekal (mittmarke), skarp i närbild.

    # Skären: tusentals bågar, tätast där spelet går — i målområdena och
    # kring tekningsprickarna — glesast längs mitten av sidorna.
    r = np.random.default_rng(seed)
    ack = np.zeros(h * w, np.float32)
    for _ in range(2600):
        if r.random() < 0.55:
            cx = r.choice([-20, 20, -6, 6, 0, -24, 24]) + r.normal(0, 4.5)
            cy = r.choice([-7, 7, 0]) + r.normal(0, 3.5)
        else:
            cx, cy = r.uniform(-28, 28), r.uniform(-14, 14)
        rad = r.uniform(1.5, 14)
        a0 = r.uniform(0, 2 * math.pi)
        langd = r.uniform(0.6, 5.0) / rad
        a = a0 + np.linspace(0, langd, int(rad * langd * ppm * 1.5) + 2)
        bx = cx + rad * np.cos(a)
        by = cy + rad * np.sin(a)
        ix = ((bx + L / 2) * ppm).astype(int)
        iy = ((B / 2 - by) * ppm).astype(int)
        ok = (ix >= 0) & (ix < w) & (iy >= 0) & (iy < h)
        np.add.at(ack, iy[ok] * w + ix[ok], r.uniform(0.15, 0.6))
    ack = ack.reshape(h, w)
    # Mjukt, en pixel ut.
    ack = (ack + np.roll(ack, 1, 0) * 0.5 + np.roll(ack, -1, 0) * 0.5 + np.roll(ack, 1, 1) * 0.5
           + np.roll(ack, -1, 1) * 0.5) / 3.0
    skar = np.clip(ack, 0, 1)
    # Snö och gummi vid sargen.
    d = sdf(X, Y, L / 2, B / 2, HORN)
    vid_sarg = np.clip(1 - (-d) / 0.9, 0, 1) ** 2
    brus = bas.brus2d(w, h, 60, seed + 1).astype(np.float32)
    brus2 = bas.brus2d(w, h, 9, seed + 2).astype(np.float32)
    col *= (0.975 + 0.035 * brus2)[..., None]
    col = col * (1 - 0.18 * skar[..., None]) + 0.97 * 0.18 * skar[..., None]
    snoig = vid_sarg * (0.6 + 0.4 * brus)
    col = col * (1 - 0.35 * snoig[..., None]) + np.array((0.80, 0.82, 0.84), np.float32) * 0.35 * snoig[..., None]
    gummi = (vid_sarg > 0.85) & (brus > 0.72)
    col[gummi] *= 0.82

    grov = 0.035 + 0.22 * skar + 0.25 * snoig + 0.03 * brus2
    rgba = np.concatenate([col, np.ones((h, w, 1), np.float32)], -1)
    g = np.repeat(np.clip(grov, 0, 1)[..., None], 4, -1)
    g[..., 3] = 1
    return rgba, g


def isen(sam):
    pts = kontur(steg=24)
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, 0)) for x, y in pts]
    bm.faces.new(vs)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x / L + 0.5, lp.vert.co.y / B + 0.5)
    farg, grov = is_bilder()
    m = bas.mat("is", (1, 1, 1), 0.05, **{"Coat Weight": 0.35, "Coat Roughness": 0.02,
                                          "Specular IOR Level": 0.55})
    t = bas.nod(m, "ShaderNodeTexImage", image=bas.bild("is_farg", farg))
    tg = bas.nod(m, "ShaderNodeTexImage", image=bas.bild("is_grov", grov, data=True))
    b = bas.bsdf(m)
    bas.koppla(m, t.outputs["Color"], b.inputs["Base Color"])
    bas.koppla(m, tg.outputs["Color"], b.inputs["Roughness"])
    o = bas.objekt("is", bas.mesh_fran_bm("is", bm), sam, m)
    return o


MARKE_B = 5.2      # märkets bredd på isen, meter


def mittmarke(sam):
    """Märket i mittcirkeln: Lövens hemmais. Målat under isen, lite blekt —
    en egen yta med hög upplösning, så att det håller i teleobjektivet vid
    nedsläppet. Samma blanka yta som isen."""
    mk = bas.marke(1024)
    w = 1024
    h = int(w * mk["lov"].shape[0] / mk["lov"].shape[1]) + 2
    sub = np.zeros((h, w, 4), np.float32)
    bas.lagg_pa(sub, mk["lov"], bas.GRON, 0, 0, w)
    bas.lagg_pa(sub, mk["guld"], bas.GULD, 0, 0, w)
    # Blekt under isen: färgen blandad med isens vita, men täckande —
    # genomskinlighet blir brus i Eevee.
    sub[..., :3] = sub[..., :3] * 0.8 + np.array((0.93, 0.95, 0.97), np.float32) * 0.2
    hm = MARKE_B * h / w
    m = bas.mat("mittmarke", (1, 1, 1), 0.08, **{"Coat Weight": 0.35, "Coat Roughness": 0.02,
                                                  "Specular IOR Level": 0.55})
    t = bas.nod(m, "ShaderNodeTexImage", image=bas.bild("mittmarke", sub))
    b = bas.bsdf(m)
    bas.koppla(m, t.outputs["Color"], b.inputs["Base Color"])
    bas.koppla(m, t.outputs["Alpha"], b.inputs["Alpha"])
    o = bas.plan("mittmarke", sam, MARKE_B, hm, (0, 0.03 * hm, 0.0015), (0, 0, 0), m)
    o.rotation_euler = (-math.pi / 2, 0, 0)
    o.visible_shadow = False
    return o


PROJ_PX, PROJ_PY = 960, 480


def isprojektion(sam):
    """Projektorerna i taket lyser bilder på isen under intåget. En tunn yta
    strax över isen som bara lägger till ljus."""
    bild = tom_bild("isprojektion", PROJ_PX, PROJ_PY)
    m = bpy.data.materials.new("isprojektion")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bild
    t.interpolation = "Linear"
    e = nt.nodes.new("ShaderNodeEmission")
    v = nt.nodes.new("ShaderNodeValue")
    v.name = "styrka"
    v.outputs[0].default_value = 0.0
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(t.outputs["Color"], e.inputs["Color"])
    nt.links.new(v.outputs[0], e.inputs["Strength"])
    nt.links.new(tr.outputs[0], add.inputs[0])
    nt.links.new(e.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    m.surface_render_method = "BLENDED"
    o = bas.plan("isprojektion", sam, L, B, (0, 0, 0.004), (0, 0, 0), m)
    o.rotation_euler = (-math.pi / 2, 0, 0)
    o.visible_shadow = False
    return bild, v


# ── Sargen, glaset och båsen ─────────────────────────────────────────────────
def led_material(namn, bild):
    """LED-skärm: bilden som emission, med en mörk, halvblank yta över."""
    m = bas.mat(namn, (0.02, 0.02, 0.025), 0.35)
    t = bas.nod(m, "ShaderNodeTexImage", image=bild)
    t.interpolation = "Linear"
    b = bas.bsdf(m)
    bas.koppla(m, t.outputs["Color"], b.inputs["Emission Color"])
    v = bas.nod(m, "ShaderNodeValue")
    v.name = "styrka"
    v.outputs[0].default_value = 1.0
    bas.koppla(m, v.outputs[0], b.inputs["Emission Strength"])
    return m, v


def tom_bild(namn, w, h):
    img = bpy.data.images.new(namn, w, h, alpha=False)
    img.colorspace_settings.name = "sRGB"
    return img


def sargen(sam):
    """Sargen: gul sparklist nedtill, LED-skärm runt om, vit kant överst.
    Skärmens bild läggs ruta för ruta av tv.py (u = längs omkretsen)."""
    pts = kontur(steg=32)
    s, tot = langs(pts)
    n = len(pts)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    kant_ut = 0.12
    # Inre ytan i tre band, kanten ovanpå, och utsidan.
    lagren = [(0.0, LED_Z[0], 0), (LED_Z[0], LED_Z[1], 1), (LED_Z[1], SARG_H, 2)]
    ringar = {}
    for z in sorted({0.0, LED_Z[0], LED_Z[1], SARG_H}):
        ringar[z] = [bm.verts.new((x, y, z)) for x, y in pts]
    yttre = utvidgad(kant_ut, 32)
    topp_y = [bm.verts.new((x, y, SARG_H)) for x, y in yttre]
    golv_y = [bm.verts.new((x, y, -0.1)) for x, y in yttre]
    for i in range(n):
        j = (i + 1) % n
        u0, u1 = s[i] / tot, (s[i] + math.dist(pts[i], pts[j])) / tot
        for z0, z1, mi in lagren:
            f = bm.faces.new((ringar[z0][i], ringar[z0][j], ringar[z1][j], ringar[z1][i]))
            f.material_index = mi
            for lp, (uu, vv) in zip(f.loops, ((u0, 0), (u1, 0), (u1, 1), (u0, 1))):
                lp[uv].uv = (uu, vv)
        f = bm.faces.new((ringar[SARG_H][i], ringar[SARG_H][j], topp_y[j], topp_y[i]))
        f.material_index = 2
        f = bm.faces.new((topp_y[i], topp_y[j], golv_y[j], golv_y[i]))
        f.material_index = 3
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.normal_flip() if False else None
    gul = bas.mat("sparklist", (0.95, 0.78, 0.10), 0.45)
    bild = tom_bild("sargskarm", SARG_PX, SARG_PY)
    led, styrka = led_material("sargled", bild)
    vit = bas.mat("sargkant", (0.93, 0.94, 0.95), 0.35)
    ut = bas.mat("sarg_ut", (0.08, 0.08, 0.09), 0.6)
    o = bas.objekt("sarg", bas.mesh_fran_bm("sarg", bm), sam, [gul, led, vit, ut])
    for p in o.data.polygons:
        p.use_smooth = False
    return bild, styrka


def glas_material():
    m = bas.mat("plexi", (0.9, 0.95, 0.97), 0.02, **{"Alpha": 0.10, "Specular IOR Level": 0.7})
    m.surface_render_method = "BLENDED"
    m.use_backface_culling = False
    return m


def glaset(sam):
    """Plexiglaset: högre bakom målen, lägre längs sidorna, öppet framför
    spelarbåsen. Fogarna mellan skivorna syns som tunna, ljusa streck."""
    pts = kontur(steg=32)
    n = len(pts)
    gm = glas_material()
    fog = bas.mat("plexifog", (0.85, 0.9, 0.92), 0.2, **{"Alpha": 0.45})
    fog.surface_render_method = "BLENDED"

    def hojd(x, y):
        if abs(x) > L / 2 - HORN - 2:
            return GLAS_GAVEL
        return GLAS_SIDA

    def oppet(x, y):
        return y > 0 and BAS_X[0] < abs(x) < BAS_X[1]

    bm = bmesh.new()
    for i in range(n):
        j = (i + 1) % n
        (x0, y0), (x1, y1) = pts[i], pts[j]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        if oppet(mx, my):
            continue
        h0, h1 = hojd(x0, y0), hojd(x1, y1)
        v = [bm.verts.new((x0, y0, SARG_H)), bm.verts.new((x1, y1, SARG_H)),
             bm.verts.new((x1, y1, SARG_H + h1)), bm.verts.new((x0, y0, SARG_H + h0))]
        bm.faces.new(v)
    bas.objekt("plexi", bas.mesh_fran_bm("plexi", bm), sam, gm)
    # Fogarna, var 1,5 m.
    s, tot = langs(pts)
    p = np.array(pts + [pts[0]])
    bm = bmesh.new()
    for k in range(int(tot / 1.52)):
        u = k * 1.52
        x = float(np.interp(u, s, p[:, 0]))
        y = float(np.interp(u, s, p[:, 1]))
        if oppet(x, y):
            continue
        hh = hojd(x, y)
        r = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(0.025, 0.025, hh), verts=r["verts"])
        bmesh.ops.translate(bm, vec=(x, y, SARG_H + hh / 2), verts=r["verts"])
    bas.objekt("plexifogar", bas.mesh_fran_bm("plexifogar", bm), sam, fog)


def basen(sam):
    """Spelarbåsen och utvisningsbåsen: en grop bakom sargen med bänk,
    golv och en vägg av glas mot publiken."""
    m_golv = bas.mat("basgolv", (0.05, 0.05, 0.055), 0.8)
    m_bank = bas.mat("basbank", (0.12, 0.12, 0.13), 0.5)
    for s in (-1, 1):
        x0, x1 = s * BAS_X[0], s * BAS_X[1]
        cx, bx = (x0 + x1) / 2, abs(x1 - x0)
        bas.lada(f"basgolv{s}", sam, (bx, 1.8, 0.05), (cx, B / 2 + 0.95, -0.05), m_golv)
        bas.lada(f"basbank{s}", sam, (bx, 0.35, 0.45), (cx, B / 2 + 1.6, 0.22), m_bank)
        bas.lada(f"basvagg{s}", sam, (bx, 0.05, 1.0), (cx, B / 2 + 1.85, 0.5), m_bank)
    glas = glas_material()
    bas.lada("basglas", sam, (2 * BAS_X[1], 0.02, 1.4), (0, B / 2 + 1.9, 1.7), glas)


# ── Läktarna ─────────────────────────────────────────────────────────────────
# (avstånd från sargen till radens framkant, golvhöjd, djup). Nedre ringen,
# en kant med LED-band, övre ringen. Raderna ligger tätt och brant, som i en
# modern hockeyarena.
def lakt_rader():
    rader = []
    o, z = 2.4, 0.75
    for i in range(16):
        rader.append((o, z, 0.80, "nedre"))
        o += 0.80
        z += 0.40
    kant = (o, z)
    o += 0.6
    z += 1.6
    for i in range(11):
        rader.append((o, z, 0.78, "ovre"))
        o += 0.78
        z += 0.50
    return rader, kant, (o, z)


def lakarna(sam):
    rader, kant, topp = lakt_rader()
    m_betong = bas.mat("betong", (0.10, 0.10, 0.11), 0.85)
    m_stol = bas.mat("stolar", (0.06, 0.20, 0.13), 0.5)
    bm = bmesh.new()
    forra_z = -0.1
    forra_o = 0.15
    # Gången bakom glaset.
    for (o, z, d, del_) in rader:
        fram = [bm.verts.new((x, y, forra_z)) for x, y in utvidgad(o, 20)]
        fram_upp = [bm.verts.new((x, y, z)) for x, y in utvidgad(o, 20)]
        bak = [bm.verts.new((x, y, z)) for x, y in utvidgad(o + d, 20)]
        n = len(fram)
        for i in range(n):
            j = (i + 1) % n
            f = bm.faces.new((fram[i], fram[j], fram_upp[j], fram_upp[i]))
            f.material_index = 0
            f = bm.faces.new((fram_upp[i], fram_upp[j], bak[j], bak[i]))
            f.material_index = 1
        forra_z = z
    # Gången och golvet framför första raden.
    inre = [bm.verts.new((x, y, -0.1)) for x, y in utvidgad(0.13, 20)]
    yttre = [bm.verts.new((x, y, -0.1)) for x, y in utvidgad(rader[0][0], 20)]
    n = len(inre)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((inre[i], inre[j], yttre[j], yttre[i])).material_index = 0
    # Bakväggen upp mot taket.
    sista = rader[-1]
    v0 = [bm.verts.new((x, y, sista[1])) for x, y in utvidgad(sista[0] + sista[2], 20)]
    v1 = [bm.verts.new((x, y, 30.0)) for x, y in utvidgad(sista[0] + sista[2], 20)]
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v0[i], v0[j], v1[j], v1[i])).material_index = 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bas.objekt("lakare", bas.mesh_fran_bm("lakare", bm), sam, [m_betong, m_stol])

    # LED-bandet på kanten mellan ringarna.
    o, z = kant
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    pts = utvidgad(o, 32)
    s, tot = langs(pts)
    nere = [bm.verts.new((x, y, z + 0.25)) for x, y in pts]
    uppe = [bm.verts.new((x, y, z + 1.25)) for x, y in pts]
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        u0, u1 = s[i] / tot, (s[i] + math.dist(pts[i], pts[j])) / tot
        f = bm.faces.new((nere[i], nere[j], uppe[j], uppe[i]))
        for lp, (uu, vv) in zip(f.loops, ((u0, 0), (u1, 0), (u1, 1), (u0, 1))):
            lp[uv].uv = (uu, vv)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bild = tom_bild("lakarkant", KANT_PX, KANT_PY)
    m, styrka = led_material("kantled", bild)
    bas.objekt("lakarkant", bas.mesh_fran_bm("lakarkant", bm), sam, m)
    # Taket: mörkt, med en ring av armaturer och gångbanor.
    tak = bas.mat("tak", (0.03, 0.03, 0.035), 0.9)
    bas.plan("tak", sam, 160, 120, (0, 0, 30.0), (math.pi / 2, 0, 0), tak)
    return bild, styrka


# ── Publiken ─────────────────────────────────────────────────────────────────
TROJOR = [  # (färg, vikt) — mest grönt, en del vitt och svart, lite av allt
    (bas.GRON, 22), (bas.GRON_STICK, 14), ((0.10, 0.30, 0.20), 8), ((0.92, 0.92, 0.90), 9),
    ((0.08, 0.08, 0.09), 12), ((0.20, 0.21, 0.24), 8), (bas.GULD, 5), ((0.35, 0.36, 0.40), 6),
    ((0.12, 0.16, 0.30), 6), ((0.55, 0.12, 0.10), 3), ((0.62, 0.55, 0.45), 4), ((0.75, 0.75, 0.78), 3),
]
SKE_TROJOR = [((0.08, 0.08, 0.09), 50), (bas.SKE_GUL, 35), ((0.92, 0.92, 0.90), 8), ((0.25, 0.25, 0.27), 7)]
HY = [(0.93, 0.76, 0.64), (0.88, 0.69, 0.55), (0.80, 0.60, 0.46), (0.95, 0.82, 0.72), (0.62, 0.44, 0.32),
      (0.40, 0.28, 0.20)]
HAR_ = [(0.15, 0.10, 0.07), (0.30, 0.22, 0.14), (0.55, 0.42, 0.25), (0.08, 0.07, 0.06), (0.60, 0.58, 0.55)]


def _valj(r, lista):
    tot = sum(w for _, w in lista)
    x = r.random() * tot
    for c, w in lista:
        x -= w
        if x <= 0:
            return c
    return lista[-1][0]


def bortasektion(x, y, del_):
    """Skellefteås fans: övre ringen i hörnet +x/+y."""
    return del_ == "ovre" and x > 14 and y > 6


def klacken(x, y, del_):
    """Hemmaklacken: ståplats bakom målet på −x, nedre ringen."""
    return del_ == "nedre" and x < -L / 2 + 1 and abs(y) < 9


def publik_punkter(seed=11):
    """En punkt per åskådare, med färger och slumptal som attribut."""
    r = random.Random(seed)
    rader, _, _ = lakt_rader()
    P, attr = [], {k: [] for k in ("rot_z", "troja", "hy", "har", "halsduk_a", "halsduk_b",
                                   "r_sta", "r_gest", "r_mobil", "fas", "skala")}
    for (o, z, d, del_) in rader:
        x, y, nx, ny, tot = omkrets_punkter(int((2 * (L + B) + 2 * math.pi * (HORN + o)) / 0.55), o + 0.42)
        for i in range(len(x)):
            px_, py_ = float(x[i]), float(y[i])
            # Trappor upp genom läktaren var tolfte meter, och luckor.
            vinkel = math.atan2(py_, px_)
            if (i % 22) in (0, 1) or r.random() < 0.035:
                continue
            # Inga åskådare bakom spelarbåsen i nedre ringens första rader.
            P.append((px_ + r.uniform(-0.05, 0.05), py_ + r.uniform(-0.05, 0.05), z))
            attr["rot_z"].append(math.atan2(nx[i], -ny[i]) + r.uniform(-0.25, 0.25))
            borta = bortasektion(px_, py_, del_)
            tr = _valj(r, SKE_TROJOR if borta else TROJOR)
            attr["troja"].append((*bas.lin(tr), 1.0))
            attr["hy"].append((*bas.lin(r.choice(HY)), 1.0))
            mossa = r.random() < (0.18 if not borta else 0.1)
            harf = (bas.GRON if r.random() < 0.6 else bas.GULD) if mossa else r.choice(HAR_)
            if borta and mossa:
                harf = bas.SKE_GUL
            attr["har"].append((*bas.lin(harf), 1.0))
            a, b = (bas.SKE_SVART, bas.SKE_GUL) if borta else (bas.GRON_STICK, bas.GULD)
            attr["halsduk_a"].append((*bas.lin(a), 1.0))
            attr["halsduk_b"].append((*bas.lin(b), 1.0))
            attr["r_sta"].append(0.0 if klacken(px_, py_, del_) else r.random())
            attr["r_gest"].append(r.random() * (0.75 if borta else 1.0) + (0.6 if borta else 0.0))
            attr["r_mobil"].append(r.random())
            attr["fas"].append(r.random())
            attr["skala"].append(r.uniform(0.92, 1.08))
    return P, attr


def _kapsel(bm, a, b, r, seg=8):
    """Grov cylinder från a till b — armar och ben på åskådarna."""
    a, b = Vector(a), Vector(b)
    d = b - a
    q = d.to_track_quat("Z", "Y")
    m = Matrix.Translation((a + b) / 2) @ q.to_matrix().to_4x4()
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r * 0.9,
                                depth=d.length, matrix=m)
    return res["verts"]


def _person(namn, variant):
    """En åskådare i låg upplösning. Varianter: 0 sitter, 1 står, 2 står med
    armarna uppe, 3 håller halsduken över huvudet, 4 lyser med mobilen."""
    bm = bmesh.new()
    sitter = variant == 0
    z0 = 0.42 if sitter else 0.0
    kropp_z = (z0 + 0.10, z0 + 0.62) if sitter else (0.88, 1.50)
    lager = {}

    def lada_(storlek, plats, mi, seg=1):
        r_ = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=storlek, verts=r_["verts"])
        bmesh.ops.translate(bm, vec=plats, verts=r_["verts"])
        for f in {f for v in r_["verts"] for f in v.link_faces}:
            f.material_index = mi
        return r_["verts"]

    def klot(r, plats, mi, skala=(1, 1, 1)):
        r_ = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=7, radius=r)
        bmesh.ops.scale(bm, vec=skala, verts=r_["verts"])
        bmesh.ops.translate(bm, vec=plats, verts=r_["verts"])
        for f in {f for v in r_["verts"] for f in v.link_faces}:
            f.material_index = mi

    k0, k1 = kropp_z
    # Kroppen: lite smalare upptill, axlarna rundade.
    v = lada_((0.40, 0.24, k1 - k0), (0, 0, (k0 + k1) / 2), 0)
    for vv in v:
        if vv.co.z > (k0 + k1) / 2:
            vv.co.x *= 0.92
    klot(0.11, (0, 0, k1 + 0.13), 1, (0.9, 1.0, 1.08))         # huvudet
    klot(0.112, (0, 0.012, k1 + 0.16), 2, (0.92, 1.0, 0.75))   # hår eller mössa
    if not sitter:
        for s in (-1, 1):
            vv = _kapsel(bm, (s * 0.11, 0, 0.05), (s * 0.11, 0, k0 + 0.02), 0.075)
            for f in {f for x in vv for f in x.link_faces}:
                f.material_index = 3
    axel_z = k1 - 0.06
    if variant in (0, 1):
        for s in (-1, 1):
            vv = _kapsel(bm, (s * 0.23, 0, axel_z), (s * 0.25, -0.05, axel_z - 0.52), 0.055)
            for f in {f for x in vv for f in x.link_faces}:
                f.material_index = 0
    elif variant == 2:
        for s in (-1, 1):
            vv = _kapsel(bm, (s * 0.21, 0, axel_z), (s * 0.40, -0.08, axel_z + 0.55), 0.055)
            for f in {f for x in vv for f in x.link_faces}:
                f.material_index = 0
            klot(0.05, (s * 0.42, -0.09, axel_z + 0.60), 1)
    elif variant == 3:
        for s in (-1, 1):
            vv = _kapsel(bm, (s * 0.21, 0, axel_z), (s * 0.32, -0.04, axel_z + 0.56), 0.055)
            for f in {f for x in vv for f in x.link_faces}:
                f.material_index = 0
        # Halsduken spänd mellan händerna, med fransar.
        r_ = bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
        bmesh.ops.scale(bm, vec=(1.15, 0.20, 1), verts=r_["verts"])
        bmesh.ops.rotate(bm, verts=r_["verts"], cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"))
        bmesh.ops.translate(bm, vec=(0, -0.06, axel_z + 0.56), verts=r_["verts"])
        uvl = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
        for f in {f for vv in r_["verts"] for f in vv.link_faces}:
            f.material_index = 4
            for lp in f.loops:
                lp[uvl].uv = (lp.vert.co.x / 1.15 + 0.5, (lp.vert.co.z - axel_z - 0.56) / 0.2 + 0.5)
    elif variant == 4:
        vv = _kapsel(bm, (-0.23, 0, axel_z), (-0.25, -0.05, axel_z - 0.5), 0.055)
        for f in {f for x in vv for f in x.link_faces}:
            f.material_index = 0
        vv = _kapsel(bm, (0.21, 0, axel_z), (0.30, -0.30, axel_z + 0.42), 0.055)
        for f in {f for x in vv for f in x.link_faces}:
            f.material_index = 0
        lada_((0.07, 0.01, 0.13), (0.31, -0.33, axel_z + 0.50), 5)
    me = bpy.data.meshes.new(namn)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def _instansfarg(namn, attr, grov=0.8, emission=None):
    m = bas.mat(namn, (0.5, 0.5, 0.5), grov)
    a = bas.nod(m, "ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name=attr)
    bas.koppla(m, a.outputs["Color"], bas.bsdf(m).inputs["Base Color"])
    return m


def _halsduksmaterial():
    m = bas.mat("publik_halsduk", (0.5, 0.5, 0.5), 0.9)
    m.use_backface_culling = False
    a = bas.nod(m, "ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name="halsduk_a")
    b = bas.nod(m, "ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name="halsduk_b")
    uv = bas.nod(m, "ShaderNodeTexCoord")
    sep = bas.nod(m, "ShaderNodeSeparateXYZ")
    bas.koppla(m, uv.outputs["UV"], sep.inputs[0])
    vag = bas.nod(m, "ShaderNodeMath", operation="MULTIPLY")
    vag.inputs[1].default_value = 6.0
    bas.koppla(m, sep.outputs["X"], vag.inputs[0])
    fr = bas.nod(m, "ShaderNodeMath", operation="FRACT")
    bas.koppla(m, vag.outputs[0], fr.inputs[0])
    gt = bas.nod(m, "ShaderNodeMath", operation="GREATER_THAN")
    gt.inputs[1].default_value = 0.5
    bas.koppla(m, fr.outputs[0], gt.inputs[0])
    mix = bas.nod(m, "ShaderNodeMix", data_type="RGBA")
    bas.koppla(m, gt.outputs[0], mix.inputs["Factor"])
    bas.koppla(m, a.outputs["Color"], mix.inputs["A"])
    bas.koppla(m, b.outputs["Color"], mix.inputs["B"])
    bas.koppla(m, mix.outputs["Result"], bas.bsdf(m).inputs["Base Color"])
    return m


def publiken(sam):
    """Åskådarna som instanser på punkter (geometrinoder). Vilken variant
    varje person visar räknas ut av fyra värden som tv.py nycklar: andelen
    som står, som jublar, som håller upp halsduken och som lyser med mobilen.
    `hopp` får de stående att studsa."""
    P, attr = publik_punkter()
    me = bpy.data.meshes.new("publik_punkter")
    me.vertices.add(len(P))
    me.vertices.foreach_set("co", np.array(P, np.float32).ravel())
    for k, v in attr.items():
        if isinstance(v[0], tuple):
            a = me.attributes.new(k, "FLOAT_COLOR", "POINT")
            a.data.foreach_set("color", np.array(v, np.float32).ravel())
        else:
            a = me.attributes.new(k, "FLOAT", "POINT")
            a.data.foreach_set("value", np.array(v, np.float32))
    o = bpy.data.objects.new("publik", me)
    sam.objects.link(o)

    # Varianterna i en egen, dold samling.
    vs = bpy.data.collections.new("publik_varianter")
    mats = [_instansfarg("publik_troja", "troja"), _instansfarg("publik_hy", "hy", 0.6),
            _instansfarg("publik_har", "har", 0.9), bas.mat("publik_byxa", (0.05, 0.05, 0.06), 0.8),
            _halsduksmaterial(), bas.mat("publik_mobil", (1, 1, 1), 0.3,
                                         **{"Emission Color": (1.0, 0.98, 0.95), "Emission Strength": 25.0})]
    for i in range(5):
        pm = _person(f"person{i}", i)
        for m in mats:
            pm.materials.append(m)
        po = bpy.data.objects.new(f"person{i}", pm)
        vs.objects.link(po)

    ng = bpy.data.node_groups.new("publik_gn", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    K = ng.links.new
    gin = N.new("NodeGroupInput")
    gut = N.new("NodeGroupOutput")

    def varde(namn):
        v = N.new("ShaderNodeValue")
        v.name = namn
        v.label = namn
        return v

    def attr_(namn, typ="FLOAT"):
        a = N.new("GeometryNodeInputNamedAttribute")
        a.data_type = typ
        a.inputs["Name"].default_value = namn
        return a

    def math_(op, a, b):
        m = N.new("ShaderNodeMath")
        m.operation = op
        for i, x in enumerate((a, b)):
            if isinstance(x, (int, float)):
                m.inputs[i].default_value = x
            else:
                K(x, m.inputs[i])
        return m.outputs[0]

    sta, jubel, halsduk, mobil, hopp = (varde(n) for n in ("sta", "jubel", "halsduk", "mobil", "hopp"))
    r_sta, r_gest, r_mob = attr_("r_sta"), attr_("r_gest"), attr_("r_mobil")
    star = math_("LESS_THAN", r_sta.outputs["Attribute"], sta.outputs[0])
    gest_j = math_("LESS_THAN", r_gest.outputs["Attribute"], jubel.outputs[0])
    gest_h = math_("LESS_THAN", r_gest.outputs["Attribute"], halsduk.outputs[0])
    mob = math_("LESS_THAN", r_mob.outputs["Attribute"], mobil.outputs[0])
    # index = står ? (mobil ? 4 : halsduk ? 3 : jubel ? 2 : 1) : 0
    idx = math_("ADD", 1.0, gest_j)                          # 1 eller 2
    idx = math_("ADD", idx, math_("MULTIPLY", gest_h, math_("SUBTRACT", 3.0, idx)))
    idx = math_("ADD", idx, math_("MULTIPLY", mob, math_("SUBTRACT", 4.0, idx)))
    idx = math_("MULTIPLY", idx, star)

    ci = N.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = vs
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    iop = N.new("GeometryNodeInstanceOnPoints")
    K(gin.outputs[0], iop.inputs["Points"])
    K(ci.outputs[0], iop.inputs["Instance"])
    iop.inputs["Pick Instance"].default_value = True
    K(idx, iop.inputs["Instance Index"])
    rz = attr_("rot_z")
    cx = N.new("ShaderNodeCombineXYZ")
    K(rz.outputs["Attribute"], cx.inputs["Z"])
    K(cx.outputs[0], iop.inputs["Rotation"])
    sk = attr_("skala")
    K(sk.outputs["Attribute"], iop.inputs["Scale"])

    # Hopp: de stående studsar i otakt när `hopp` > 0.
    tid = N.new("GeometryNodeInputSceneTime")
    fas = attr_("fas")
    ph = math_("ADD", math_("MULTIPLY", tid.outputs["Seconds"], 2.3), fas.outputs["Attribute"])
    sv = math_("SINE", math_("MULTIPLY", ph, 2 * math.pi), 0)
    upp = math_("MAXIMUM", sv, 0.0)
    dz = math_("MULTIPLY", math_("MULTIPLY", upp, hopp.outputs[0]), star)
    # Små rörelser hela tiden, så att publiken lever.
    sv2 = math_("SINE", math_("MULTIPLY", math_("ADD", math_("MULTIPLY", tid.outputs["Seconds"], 0.7),
                                                      fas.outputs["Attribute"]), 2 * math.pi), 0)
    dz = math_("ADD", dz, math_("MULTIPLY", sv2, 0.012))
    off = N.new("ShaderNodeCombineXYZ")
    K(dz, off.inputs["Z"])
    tr = N.new("GeometryNodeTranslateInstances")
    K(iop.outputs[0], tr.inputs["Instances"])
    K(off.outputs[0], tr.inputs["Translation"])
    tr.inputs["Local Space"].default_value = False
    K(tr.outputs[0], gut.inputs[0])
    mod = o.modifiers.new("publik", "NODES")
    mod.node_group = ng
    return ng


# ── Mål, mållampor och mediakuben ────────────────────────────────────────────
def _ror(bm, punkter, r, seg=10):
    """Rör längs en polylinje."""
    for a, b in zip(punkter, punkter[1:]):
        a, b = Vector(a), Vector(b)
        d = b - a
        if d.length < 1e-6:
            continue
        q = d.to_track_quat("Z", "Y")
        m = Matrix.Translation((a + b) / 2) @ q.to_matrix().to_4x4()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=d.length + r, matrix=m)


def nat_material():
    m = bas.mat("nat", (0.96, 0.96, 0.96), 0.8)
    m.surface_render_method = "DITHERED"
    m.use_backface_culling = False
    uv = bas.nod(m, "ShaderNodeTexCoord")
    br = bas.nod(m, "ShaderNodeTexBrick")
    br.offset = 0.0
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = 0.09
    br.inputs["Row Height"].default_value = 0.09
    br.inputs["Mortar Size"].default_value = 0.006
    br.inputs["Mortar Smooth"].default_value = 0.3
    bas.koppla(m, uv.outputs["Object"], br.inputs["Vector"])
    bas.koppla(m, br.outputs["Fac"], bas.bsdf(m).inputs["Alpha"])
    return m


def mal_bur(sam, x, riktning):
    """Målet: röda stolpar och ribba, vit bottenram som böjer sig bakåt, och
    nätet. `riktning` = −1 om öppningen vetter mot −x (målet på +x)."""
    rod = bas.mat("malbur", (0.82, 0.05, 0.05), 0.25)
    vit = bas.mat("malbas", (0.92, 0.92, 0.92), 0.5)
    nat = nat_material()
    bm = bmesh.new()
    _ror(bm, [(0, -0.915, 0), (0, -0.915, 1.22), (0, 0.915, 1.22), (0, 0.915, 0)], 0.03)
    me_rod = bpy.data.meshes.new("malram")
    bm.to_mesh(me_rod)
    bm.free()
    # Bottenramen: från stolparna bakåt i en båge, 1,0 m djup.
    bas_pts = [(0, -0.915, 0.03)]
    for k in range(13):
        a = math.pi * k / 12
        bas_pts.append((-0.45 - 0.55 * math.sin(a), -0.915 * math.cos(a), 0.03))
    bas_pts.append((0, 0.915, 0.03))
    bm = bmesh.new()
    _ror(bm, bas_pts, 0.025)
    _ror(bm, [(0, -0.915, 1.20), (-0.45, -0.7, 1.12), (-0.45, 0.7, 1.12), (0, 0.915, 1.20)], 0.015)
    me_vit = bpy.data.meshes.new("malbas")
    bm.to_mesh(me_vit)
    bm.free()
    # Nätet: tak, sidor och en sluttande bak.
    bm = bmesh.new()
    rygg = [(-0.45 - 0.55 * math.sin(math.pi * k / 12), -0.915 * math.cos(math.pi * k / 12)) for k in range(13)]
    topp = [(-0.45, -0.7 + 1.4 * k / 12) for k in range(13)]
    for k in range(12):
        a0, a1 = rygg[k], rygg[k + 1]
        t0, t1 = topp[k], topp[k + 1]
        v = [bm.verts.new((a0[0], a0[1], 0.03)), bm.verts.new((a1[0], a1[1], 0.03)),
             bm.verts.new((t1[0], t1[1], 1.12)), bm.verts.new((t0[0], t0[1], 1.12))]
        bm.faces.new(v)
    v = [bm.verts.new(p) for p in ((0, -0.915, 1.20), (0, 0.915, 1.20), (-0.45, 0.7, 1.12), (-0.45, -0.7, 1.12))]
    bm.faces.new(v)
    for s in (-1, 1):
        v = [bm.verts.new(p) for p in ((0, s * 0.915, 0.03), (0, s * 0.915, 1.20), (-0.45, s * 0.7, 1.12),
                                       (-0.45, s * 0.915, 0.03))]
        bm.faces.new(v)
    me_nat = bpy.data.meshes.new("malnat")
    bm.to_mesh(me_nat)
    bm.free()
    rot = bpy.data.objects.new(f"mal{x:+.0f}", None)
    sam.objects.link(rot)
    for nm, me, m in (("ram", me_rod, rod), ("bas", me_vit, vit), ("nat", me_nat, nat)):
        o = bas.objekt(f"mal{x:+.0f}_{nm}", me, sam, m)
        o.parent = rot
        for p in me.polygons:
            p.use_smooth = nm != "nat"
    rot.location = (x, 0, 0)
    rot.rotation_euler = (0, 0, 0 if riktning < 0 else math.pi)
    return rot


def mallampa(sam, x):
    """Mållampan uppe på glaset bakom målet: röd kupa, släckt tills målet."""
    m = bas.mat("mallampa", (0.16, 0.012, 0.008), 0.2, **{"Emission Color": (1.0, 0.06, 0.03),
                                                         "Emission Strength": 0.0, "Alpha": 0.9})
    z = SARG_H + GLAS_GAVEL + 0.05
    xx = x + math.copysign(L / 2 - MAL_X + 0.15, x)
    fot = bas.cylinder("mallampa_fot", sam, 0.12, 0.08, (xx, 0, z), bas.mat("lampfot", (0.1, 0.1, 0.1), 0.5))
    kupa = bas.cylinder("mallampa", sam, 0.10, 0.22, (xx, 0, z + 0.08), m, r2=0.08)
    lj = bpy.data.lights.new("mallampa_ljus", "POINT")
    lj.color = (1.0, 0.08, 0.04)
    lj.energy = 0
    lj.shadow_soft_size = 0.1
    lo = bpy.data.objects.new("mallampa_ljus", lj)
    sam.objects.link(lo)
    lo.location = (xx - math.copysign(0.4, x), 0, z + 0.3)
    return bas.bsdf(m).inputs["Emission Strength"], lj


def mediakuben(sam):
    """Kuben över mittcirkeln: fyra skärmar med märket, och en LED-ring under."""
    mk = bas.marke(256)
    img = np.zeros((288, 512, 4), np.float32)
    img[..., :3] = bas.GRON_MORK
    img[..., 3] = 1
    bas.lagg_pa(img, mk["lov"], bas.GRON, 176, 12, 160)
    bas.lagg_pa(img, mk["guld"], bas.GULD, 176, 12, 160)
    bild = bas.bild("kubbild", img)
    m, styrka = led_material("kubskarm", bild)
    for i, (x, y, rz, b) in enumerate(((0, -2.8, 0, 6.4), (0, 2.8, math.pi, 6.4),
                                       (-3.3, 0, -math.pi / 2, 5.6), (3.3, 0, math.pi / 2, 5.6))):
        bas.plan(f"kub{i}", sam, b, 3.6, (x, y, 18.0), (math.pi / 2, 0, rz), m)
    bas.lada("kubram", sam, (6.55, 5.55, 4.0), (0, 0, 18.0), bas.mat("kubram", (0.04, 0.04, 0.045), 0.5))
    return styrka


# ── Ljuset ───────────────────────────────────────────────────────────────────
def ljuset(sam):
    """Arenaljuset: ett rutnät av ytljus över isen, svagare över läktarna.
    Strålkastarna för intåget hänger i taket och sveper över isen."""
    ovan = []
    for x in (-25, -15, -5, 5, 15, 25):
        for y in (-9, 0, 9):
            lj = bpy.data.lights.new(f"arena{x}{y}", "AREA")
            lj.shape = "RECTANGLE"
            lj.size, lj.size_y = 5.0, 3.0
            lj.color = (0.97, 0.98, 1.0)
            o = bpy.data.objects.new(f"arena{x}{y}", lj)
            sam.objects.link(o)
            o.location = (x, y, 24)
            ovan.append(lj)
    lakt = []
    for k in range(10):
        a = 2 * math.pi * k / 10
        lj = bpy.data.lights.new(f"laktljus{k}", "AREA")
        lj.size = 12
        lj.color = (1.0, 0.95, 0.88)
        o = bpy.data.objects.new(f"laktljus{k}", lj)
        sam.objects.link(o)
        o.location = (44 * math.cos(a), 30 * math.sin(a), 26)
        o.rotation_euler = Vector((-math.cos(a), -math.sin(a), -0.9)).to_track_quat("-Z", "Y").to_euler()
        lakt.append(lj)
    spotar = []
    for i in range(8):
        lj = bpy.data.lights.new(f"spot{i}", "SPOT")
        lj.spot_size = math.radians(4.5)
        lj.spot_blend = 0.6
        lj.energy = 0
        lj.shadow_soft_size = 0.05
        lj.color = (1, 1, 1) if i % 3 else (0.55, 1.0, 0.6)
        o = bpy.data.objects.new(f"spot{i}", lj)
        sam.objects.link(o)
        o.location = (-28 + 8 * i, 24 if i % 2 else -24, 27)
        mal = bpy.data.objects.new(f"spotmal{i}", None)
        sam.objects.link(mal)
        c = o.constraints.new("TRACK_TO")
        c.target = mal
        c.track_axis = "TRACK_NEGATIVE_Z"
        c.up_axis = "UP_Y"
        spotar.append((lj, mal))
    # Sargens sken på isen: ett ytljus per sida, färgat som skärmen där.
    sken = []
    for nm, (x, y, rz, b) in {"n": (0, B / 2, 0, 40), "s": (0, -B / 2, math.pi, 40),
                             "o": (L / 2, 0, -math.pi / 2, 12), "v": (-L / 2, 0, math.pi / 2, 12)}.items():
        lj = bpy.data.lights.new(f"sargsken_{nm}", "AREA")
        lj.shape = "RECTANGLE"
        lj.size, lj.size_y = b, 0.7
        lj.energy = 0
        o = bpy.data.objects.new(f"sargsken_{nm}", lj)
        sam.objects.link(o)
        # På skärmens yta, så att inget av isen ligger alldeles intill ljuset.
        o.location = (x * 0.998, y * 0.998, 0.62)
        o.rotation_euler = (-math.pi / 2, 0, rz)      # lyser in över isen
        sken.append((nm, lj))
    return ovan, lakt, spotar, sken


def rok(world):
    """Rök i luften för intåget: volymspridning i världen, styrka nycklas."""
    nt = world.node_tree
    vs = nt.nodes.new("ShaderNodeVolumeScatter")
    vs.inputs["Density"].default_value = 0.0
    vs.inputs["Anisotropy"].default_value = 0.55
    nt.links.new(vs.outputs[0], nt.nodes["World Output"].inputs["Volume"])
    return vs.inputs["Density"]


def bygg(sam):
    """Hela arenan. Returnerar det som tv.py styr över tid."""
    isen(sam)
    mittmarke(sam)
    proj_bild, proj_styrka = isprojektion(sam)
    sarg_bild, sarg_styrka = sargen(sam)
    glaset(sam)
    basen(sam)
    kant_bild, kant_styrka = lakarna(sam)
    publik = publiken(sam)
    mal_bur(sam, -MAL_X, 1)
    mal_bur(sam, MAL_X, -1)
    mal_e, mal_lj = mallampa(sam, MAL_X)
    kub = mediakuben(sam)
    ovan, lakt, spotar, sken = ljuset(sam)
    for _, lj in sken:
        lj.volume_factor = 0.0
        lj.use_shadow = False
    for lj in lakt:
        lj.use_shadow = False
        lj.volume_factor = 0.0
    for lj in ovan:
        lj.volume_factor = 0.3
    return dict(proj_bild=proj_bild, proj_styrka=proj_styrka, sarg_bild=sarg_bild, sarg_styrka=sarg_styrka, kant_bild=kant_bild, kant_styrka=kant_styrka,
                publik=publik, mal_e=mal_e, mal_lj=mal_lj, kub=kub, ovan=ovan, lakt=lakt, spotar=spotar,
                sken=sken)
