"""
Gemensamt för Matchdags Blendermoduler: manuset, produktfilmens lampa, material,
enkla former, nyckelrutor och bilder som ritas i kod.

Både produktfilmen och Matchdag har en modul som heter `manus`. Här laddas
Matchdags under namnet `matchdag_manus` och produktfilmens scen.py under
`produktfilm_scen` (som i sin tur importerar sitt eget manus och ljusspar),
så att de aldrig blandas ihop.
"""

import importlib.util
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HAR = Path(__file__).resolve().parent
ROT = HAR.parents[1]
PRODUKTFILM = HAR.parent / "produktfilm"
TYPSNITT = PRODUKTFILM / "typsnitt"
HW = ROT / "hardware" / "v2"
CACHE = HAR / "ut" / "cache"


def _ladda(namn, fil):
    if namn in sys.modules:
        return sys.modules[namn]
    spec = importlib.util.spec_from_file_location(namn, fil)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[namn] = mod
    spec.loader.exec_module(mod)
    return mod


M = _ladda("matchdag_manus", HAR / "manus.py")
P = _ladda("produktfilm_scen", PRODUKTFILM / "scen.py")
ljusspar = P.ljusspar
FPS = M.FPS
N_RUTOR = M.antal_rutor()


def ruta(t):
    """Filmsekund → Blenders bildruta (ruta 1 är t = 0)."""
    return t * FPS + 1


# ── Färger ───────────────────────────────────────────────────────────────────
def hexf(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def lin(c):
    """sRGB 0–1 → linjärt, utan alfa."""
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c[:3])


def srgb(c):
    return lin(c) + (1.0,)


GRON = hexf("124734")         # varumärkets grönt
GRON_STICK = hexf("0E5A32")
GRON_MORK = hexf("0C2A1F")
GULD = hexf("FFD000")
GULD_STICK = hexf("F2C500")
SKE_GUL = hexf("FFD21F")
SKE_SVART = hexf("141414")


# ── Material ─────────────────────────────────────────────────────────────────
def mat(namn, farg, grov=0.5, **extra):
    """Principled med färg i sRGB. Extra = andra ingångar på BSDF:en."""
    m = bpy.data.materials.new(namn)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(farg)
    b.inputs["Roughness"].default_value = grov
    for k, v in extra.items():
        if k == "Emission Color" and len(v) == 3:
            v = srgb(v)
        b.inputs[k].default_value = v
    return m


def bsdf(m):
    return m.node_tree.nodes["Principled BSDF"]


def nod(m, typ, **kw):
    n = m.node_tree.nodes.new(typ)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def koppla(m, a, b):
    m.node_tree.links.new(a, b)


def bildmaterial(namn, img, grov=0.5, alfa=False, emission=0.0, **extra):
    """Material med en bild över UV — tryck, affischer, etiketter."""
    m = mat(namn, (1, 1, 1), grov, **extra)
    t = nod(m, "ShaderNodeTexImage", image=img)
    t.interpolation = "Cubic"
    b = bsdf(m)
    koppla(m, t.outputs["Color"], b.inputs["Base Color"])
    if alfa:
        koppla(m, t.outputs["Alpha"], b.inputs["Alpha"])
    if emission:
        koppla(m, t.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emission
    return m


# ── Samlingar och objekt ─────────────────────────────────────────────────────
def samling(namn, foralder=None):
    c = bpy.data.collections.get(namn)
    if not c:
        c = bpy.data.collections.new(namn)
        (foralder or bpy.context.scene.collection).children.link(c)
    return c


def objekt(namn, me, sam, material=None, plats=(0, 0, 0), rot=(0, 0, 0), slat=True):
    o = bpy.data.objects.new(namn, me)
    sam.objects.link(o)
    o.location = plats
    o.rotation_euler = rot
    if material is not None:
        for m in (material if isinstance(material, (list, tuple)) else [material]):
            me.materials.append(m)
    if slat and hasattr(me, "polygons"):
        me.shade_smooth() if False else None
    return o


def mesh_fran_bm(namn, bm):
    me = bpy.data.meshes.new(namn)
    bm.to_mesh(me)
    bm.free()
    return me


def lada(namn, sam, storlek, plats=(0, 0, 0), material=None, fas=0.0, rot=(0, 0, 0), segment=3):
    """Låda med mått (x, y, z) i meter, centrerad på plats. `fas` = rundade
    kanter (bevel-modifierare), som allt riktigt har."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=storlek, verts=bm.verts)
    o = objekt(namn, mesh_fran_bm(namn, bm), sam, material, plats, rot)
    if fas > 0:
        b = o.modifiers.new("fas", "BEVEL")
        b.width = fas
        b.segments = segment
        b.limit_method = "ANGLE"
        b.harden_normals = False
        weighted(o)
    return o


def weighted(o):
    for p in o.data.polygons:
        p.use_smooth = True
    w = o.modifiers.new("vikt", "WEIGHTED_NORMAL")
    w.keep_sharp = True


def slat(o, vinkel=35):
    for p in o.data.polygons:
        p.use_smooth = True
    try:
        o.data.set_sharp_from_angle(angle=math.radians(vinkel))
    except Exception:
        pass


def cylinder(namn, sam, r, h, plats=(0, 0, 0), material=None, seg=32, rot=(0, 0, 0), r2=None,
             fas=0.0, lock=True):
    """Cylinder (eller kon med r2) med botten på plats, upp längs z."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=lock, cap_tris=False, segments=seg,
                          radius1=r, radius2=r if r2 is None else r2, depth=h,
                          matrix=Matrix.Translation((0, 0, h / 2)))
    o = objekt(namn, mesh_fran_bm(namn, bm), sam, material, plats, rot)
    slat(o, 40)
    if fas:
        b = o.modifiers.new("fas", "BEVEL")
        b.width = fas
        b.segments = 3
        b.limit_method = "ANGLE"
    return o


def svarv(namn, sam, profil, plats=(0, 0, 0), material=None, seg=48, rot=(0, 0, 0)):
    """Rotationskropp ur en profil [(r, z), ...] runt z-axeln."""
    bm = bmesh.new()
    ringar = []
    for r, z in profil:
        ring = [bm.verts.new((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z))
                for i in range(seg)]
        ringar.append(ring)
    for a, b in zip(ringar, ringar[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = objekt(namn, mesh_fran_bm(namn, bm), sam, material, plats, rot)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def plan(namn, sam, b, h, plats=(0, 0, 0), rot=(0, 0, 0), material=None, delning=1):
    """Plan b × h i xz-planet (står upp, framsidan mot −y), UV 0–1."""
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=delning, y_segments=delning, size=0.5)
    bmesh.ops.scale(bm, vec=(b, h, 1), verts=bm.verts)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"))
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for lp in f.loops:
            co = lp.vert.co
            lp[uv].uv = (co.x / b + 0.5, co.z / h + 0.5)
    return objekt(namn, mesh_fran_bm(namn, bm), sam, material, plats, rot)


def subdiv(o, niva=2, render=None):
    s = o.modifiers.new("sub", "SUBSURF")
    s.levels = niva
    s.render_levels = niva if render is None else render
    return s


def doljs_utom(o, intervall):
    """Objektet syns bara under [(från, till), ...] filmsekunder."""
    o.hide_render = True
    o.keyframe_insert("hide_render", frame=0)
    for a, b in intervall:
        o.hide_render = False
        o.keyframe_insert("hide_render", frame=ruta(a))
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=ruta(b))
    konstant(o)


def synlig_nar(o, fn):
    """Objektet syns de rutor där fn(t) är sant — nyckelrutor bara vid byten."""
    forra = None
    for f in range(0, N_RUTOR + 2):
        v = bool(fn((f - 1) / FPS))
        if v != forra:
            o.hide_render = not v
            o.keyframe_insert("hide_render", frame=f)
            forra = v
    konstant(o)


def fcurves(id_):
    ad = id_.animation_data
    if not ad or not ad.action:
        return []
    return ad.action.layers[0].strips[0].channelbags[0].fcurves


def konstant(id_):
    for fc in fcurves(id_):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"


def linjar(id_):
    for fc in fcurves(id_):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


# ── Manusets spår ────────────────────────────────────────────────────────────
def steg(lista, t):
    """Värdet i en [(från, värde), ...]-lista vid t."""
    v = lista[0][1]
    for s, x in lista:
        if s <= t:
            v = x
    return v


def kurva(lista, t):
    """Linjärt mellan [(t, v), ...]."""
    if t <= lista[0][0]:
        return lista[0][1]
    for (a, va), (b, vb) in zip(lista, lista[1:]):
        if t <= b:
            return va + (vb - va) * (t - a) / max(1e-9, b - a)
    return lista[-1][1]


def rekvisita(sak, t):
    return steg(M.REKVISITA[sak], t)


def tagning(t):
    for tg in M.TAGNINGAR:
        if tg["start"] <= t < tg["slut"]:
            return tg
    return M.TAGNINGAR[-1]


def klockslag(t):
    """Klockslaget i berättelsen (timmar) vid filmsekund t."""
    tg = tagning(t)
    a, b = (M.timmar(k) for k in tg["klocka"])
    if b < a:
        b += 24
    u = (t - tg["start"]) / (tg["slut"] - tg["start"])
    return a + (b - a) * u


# ── Bilder som ritas i kod ───────────────────────────────────────────────────
def bild(namn, rgba, data=False):
    """numpy (h, w, 4) i 0–1, rad 0 överst → packad Blenderbild. Färgbilder
    tolkas som sRGB, data=True som rena värden."""
    h, w = rgba.shape[:2]
    img = bpy.data.images.new(namn, w, h, alpha=True, float_buffer=data)
    img.colorspace_settings.name = "Non-Color" if data else "sRGB"
    img.pixels.foreach_set(np.ascontiguousarray(rgba[::-1], dtype=np.float32).ravel())
    img.pack()
    return img


def las_stl(fil):
    """Binär STL → (n, 3, 3) i filens mm."""
    data = Path(fil).read_bytes()
    n = int.from_bytes(data[80:84], "little")
    rec = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]),
                        count=n, offset=84)
    return rec["v"].astype(np.float64)


def rastrera(tris, x0, y0, x1, y1, w, h, ss=3):
    """Fyll trianglar (n, 3, 2) i rutan x0..x1, y0..y1 (y uppåt) → täckning
    (h, w) i 0–1, rad 0 överst. `ss` × `ss` delsampel per pixel."""
    W, H = w * ss, h * ss
    ut = np.zeros((H, W), bool)
    sx, sy = W / (x1 - x0), H / (y1 - y0)
    P = np.empty_like(tris)
    P[..., 0] = (tris[..., 0] - x0) * sx
    P[..., 1] = (y1 - tris[..., 1]) * sy
    a, b, c = P[:, 0], P[:, 1], P[:, 2]
    yta = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    for i in np.nonzero(np.abs(yta) > 1e-6)[0]:
        t = P[i]
        mnx, mny = np.floor(t.min(0)).astype(int)
        mxx, mxy = np.ceil(t.max(0)).astype(int)
        mnx, mny = max(mnx, 0), max(mny, 0)
        mxx, mxy = min(mxx, W), min(mxy, H)
        if mnx >= mxx or mny >= mxy:
            continue
        X, Y = np.meshgrid(np.arange(mnx, mxx) + 0.5, np.arange(mny, mxy) + 0.5)
        s = 1 if yta[i] > 0 else -1
        inne = np.ones(X.shape, bool)
        for j in range(3):
            p, q = t[j], t[(j + 1) % 3]
            inne &= s * ((q[0] - p[0]) * (Y - p[1]) - (q[1] - p[1]) * (X - p[0])) >= 0
        ut[mny:mxy, mnx:mxx] |= inne
    return ut.reshape(h, ss, w, ss).mean((1, 3))


def text_trianglar(text, typsnitt="Barlow-SemiBold.ttf", storlek=1.0, sparrning=0.0, justera="CENTER"):
    """Text → trianglar (n, 3, 2) i textens enheter, baslinjen på y = 0."""
    cu = bpy.data.curves.new("tmp_text", "FONT")
    cu.body = text
    cu.font = typsnitt_ladda(typsnitt)
    cu.size = storlek
    cu.space_character = 1 + sparrning
    cu.align_x = justera
    o = bpy.data.objects.new("tmp_text", cu)
    bpy.context.scene.collection.objects.link(o)
    dg = bpy.context.evaluated_depsgraph_get()
    me = o.evaluated_get(dg).to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    tris = np.array([[(v.co.x, v.co.y) for v in f.verts] for f in bm.faces], float).reshape(-1, 3, 2)
    bm.free()
    o.evaluated_get(dg).to_mesh_clear()
    bpy.data.objects.remove(o)
    bpy.data.curves.remove(cu)
    return tris


_fonter = {}


def typsnitt_ladda(namn):
    if namn not in _fonter:
        _fonter[namn] = bpy.data.fonts.load(str(TYPSNITT / namn), check_existing=True)
    return _fonter[namn]


def textmask(text, w, h, typsnitt="Barlow-SemiBold.ttf", fyll=0.8, sparrning=0.0, ss=3, plats=None):
    """Text centrerad i en bild w × h px; `fyll` = andel av höjden versalerna tar."""
    tr = text_trianglar(text, typsnitt, 1.0, sparrning)
    if len(tr) == 0:
        return np.zeros((h, w))
    mn, mx = tr.reshape(-1, 2).min(0), tr.reshape(-1, 2).max(0)
    th = 0.7                             # versalhöjd ungefär 0,7 em i Barlow
    skala = fyll * h / th
    bredd = (mx[0] - mn[0]) * skala
    if bredd > w * 0.96:
        skala *= w * 0.96 / bredd
    cx = (mn[0] + mx[0]) / 2
    cy = th / 2 if plats is None else plats
    return rastrera(tr, cx - w / 2 / skala, cy - h / 2 / skala, cx + w / 2 / skala, cy + h / 2 / skala,
                    w, h, ss)


# ── Märket, ritat ur lampans egna STL-filer ──────────────────────────────────
# Lövet sett framifrån: filernas framsida ligger på z = 0 med y uppåt, och x är
# spegelvänt (se LOV i produktfilmens scen.py), så bildens x = −filens x.
MARKE_RUTA = (-112.0, -8.0, 112.0, 228.0)     # x0, y0, x1, y1 i bildens mm


def marke(px=512):
    """Märkets masker (h, w): 'guld' = konturbandet och texten, 'lov' = hela
    lövet fyllt. Bilden är px bred; höjden följer lövets form."""
    CACHE.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = MARKE_RUTA
    h = round(px * (y1 - y0) / (x1 - x0))
    fil = CACHE / f"marke_{px}.npz"
    if fil.exists():
        d = np.load(fil)
        return {"guld": d["guld"], "lov": d["lov"]}

    def proj(namn):
        t = las_stl(HW / "plate-1" / namn)
        return np.stack([-t[..., 0], t[..., 1]], -1)

    guld = np.maximum(rastrera(proj("bjorkloven_window.stl"), x0, y0, x1, y1, px, h),
                      rastrera(proj("bjorkloven_letters.stl"), x0, y0, x1, y1, px, h))
    lov = np.maximum(guld, rastrera(np.concatenate([proj("bjorkloven_sign.stl"),
                                                    proj("bjorkloven_core.stl")]), x0, y0, x1, y1, px, h))
    np.savez_compressed(fil, guld=guld.astype(np.float32), lov=lov.astype(np.float32))
    return {"guld": guld, "lov": lov}


def lagg_pa(bas, mask, farg, x, y, bredd):
    """Lägg en mask i färg på en bild (h, w, 4), med maskens vänstra övre hörn
    i (x, y) px, skalad till `bredd` px."""
    from math import ceil
    mh, mw = mask.shape
    h = max(1, round(mh * bredd / mw))
    ys = (np.arange(h) * mh / h).astype(int)
    xs = (np.arange(int(bredd)) * mw / bredd).astype(int)
    m = mask[ys][:, xs]
    H, W = bas.shape[:2]
    a0, b0 = max(0, y), max(0, x)
    a1, b1 = min(H, y + h), min(W, x + int(bredd))
    if a0 >= a1 or b0 >= b1:
        return bas
    mm_ = m[a0 - y:a1 - y, b0 - x:b1 - x][..., None]
    bas[a0:a1, b0:b1, :3] = bas[a0:a1, b0:b1, :3] * (1 - mm_) + np.array(farg[:3]) * mm_
    if bas.shape[2] == 4:
        bas[a0:a1, b0:b1, 3:] = np.maximum(bas[a0:a1, b0:b1, 3:], mm_)
    return bas


def yta(w, h, farg, alfa=1.0):
    b = np.zeros((h, w, 4))
    b[..., :3] = farg[:3]
    b[..., 3] = alfa
    return b


def brus2d(w, h, skala=8, seed=1):
    """Mjukt värdebrus 0–1 (h, w), för smuts, fläckar och ojämnheter."""
    r = np.random.default_rng(seed)
    g = r.random((skala + 2, skala + 2))
    ys = np.linspace(0, skala, h)
    xs = np.linspace(0, skala, w)
    yi, xi = ys.astype(int), xs.astype(int)
    fy, fx = (ys - yi)[:, None], (xs - xi)[None, :]
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    a = g[yi][:, xi]
    b = g[yi][:, xi + 1]
    c = g[yi + 1][:, xi]
    d = g[yi + 1][:, xi + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def skugga_genom(m, farg=(1.0, 1.0, 1.0)):
    """Låter skuggstrålar passera materialet med en färgton. Kameran ser
    materialet som vanligt; solen och lampor lyser igenom det. Utan det
    stänger ett glas (som bryter ljuset) ute allt direktljus."""
    nt = m.node_tree
    ut = nt.nodes["Material Output"]
    lank = ut.inputs["Surface"].links[0]
    kalla = lank.from_socket
    lp = nt.nodes.new("ShaderNodeLightPath")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = (*farg, 1.0)
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs[0])
    nt.links.new(kalla, mx.inputs[1])
    nt.links.new(tr.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], ut.inputs["Surface"])
    return m


def stjarna(namn, sam, r_ytter, r_inner, spetsar, djup, plats, material, rot=(math.pi / 2, 0, 0)):
    """Adventsstjärna: en stjärnpolygon med en upphöjd mittpunkt fram och bak,
    så att varje spets får en ås som fångar ljuset. Ligger i xy före vridning;
    standardvridningen ställer den upp med framsidan mot −y."""
    bm = bmesh.new()
    kant = []
    for i in range(2 * spetsar):
        r = r_ytter if i % 2 == 0 else r_inner
        a = math.pi / 2 + i * math.pi / spetsar
        kant.append(bm.verts.new((r * math.cos(a), r * math.sin(a), 0)))
    fram = bm.verts.new((0, 0, djup / 2))
    bak = bm.verts.new((0, 0, -djup / 2))
    n = len(kant)
    for i in range(n):
        a, b = kant[i], kant[(i + 1) % n]
        bm.faces.new((a, b, fram))
        bm.faces.new((b, a, bak))
    return objekt(namn, mesh_fran_bm(namn, bm), sam, material, plats, rot)
