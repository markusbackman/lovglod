"""
Den som tittar på matchen: en person i soffan som lutar sig tillbaka, sitter
på helspänn i slutminuterna och jublar när Björklöven gör mål och vinner.

Personen byggs med MPFB (MakeHuman för Blender, extensions.blender.org) och
MakeHumans CC0-tillgångar (hud, hår, ögon, kläder). Båda hämtas en gång:

    blender --command extension install-file -r user_default -e mpfb.zip
    # makehuman_system_assets_cc0.zip packas upp och länkas in i MPFB:s
    # datakatalog (~/Library/Application Support/Blender/<v>/extensions/
    # .user/user_default/mpfb/data/), se README.

Tröjan är MakeHumans långärmade t-tröja, omfärgad till Björklövens grönt med
guldränder och märket på bröstet.

Ställningarna anges som riktningar för benen i armaturens rum (framåt = -y,
vänster = +x, upp = +z) och nycklas över tiden efter manuset.
"""

import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

import bas

# Var i soffan: vänstra sittplatsen, sett från soffan mot tv:n.
PLATS_X = -0.42
SOFFA_FRAM_Y = -0.88        # sittdynans framkant
RYGG_Y = -1.50              # ryggstödets framsida, ungefär
HUD_AVSTAND = 0.006         # tröjan så här långt utanför huden

# ── Ställningarna ────────────────────────────────────────────────────────────
RYGG = ("spine05", "spine04", "spine03", "spine02", "spine01")
NACKE = ("neck01", "neck02", "neck03")


def _sym(d):
    """{'upperarm01': (x, y, z)} → vänster och höger, x speglad."""
    ut = {}
    for namn, v in d.items():
        if v is None:
            continue
        ut[namn + ".L"] = v
        ut[namn + ".R"] = (-v[0], v[1], v[2])
    return ut


def _rygg(lut, nacke=(0, 0.0, 1), huvud=(0, -0.05, 1)):
    """Ryggraden från bäckenet uppåt; lut = (0, y, 1), y > 0 bakåt."""
    d = {}
    for i, b in enumerate(RYGG):
        k = 0.6 + 0.4 * i / (len(RYGG) - 1)
        d[b] = (0, lut[1] * k, 1)
    for b in NACKE:
        d[b] = nacke
    d["head"] = huvud
    return d


BEN = _sym({
    "upperleg01": (0.10, -1, 0.10), "upperleg02": (0.10, -1, 0.10),
    "lowerleg01": (0.04, -0.28, -1), "lowerleg02": (0.04, -0.28, -1),
    "foot": (0.05, -0.9, -0.42),
})

STALLNINGAR = {
    # Tillbakalutad, armarna vilar, händerna på låren.
    "luta": {**_rygg((0, 0.32, 1)), **BEN, **_sym({
        "upperarm01": (0.22, 0.12, -1), "upperarm02": (0.22, 0.12, -1),
        "lowerarm01": (0.12, -1, -0.10), "lowerarm02": (0.12, -1, -0.10), "wrist": (0.05, -1, -0.25),
    })},
    # På helspänn: framåtlutad, armbågarna mot knäna, händerna knäppta vid hakan.
    "fram": {**_rygg((0, -0.42, 1), nacke=(0, -0.05, 1), huvud=(0, 0.12, 1)), **BEN, **_sym({
        "upperarm01": (0.16, -0.72, -0.68), "upperarm02": (0.16, -0.72, -0.68),
        "lowerarm01": (-0.30, -0.45, 0.85), "lowerarm02": (-0.30, -0.45, 0.85), "wrist": (-0.35, -0.3, 0.9),
    })},
    # Jubel: dubbel knytnävspump, överarmarna i axelhöjd, nävarna uppåt. Inte
    # rakt upp över huvudet: där drar MakeHumans vikter ut bröstet och sidan.
    "jubel": {**_rygg((0, 0.0, 1), huvud=(0, 0.18, 1)), **BEN, **_sym({
        "upperarm01": (0.80, -0.55, 0.25), "upperarm02": (0.80, -0.55, 0.25),
        "lowerarm01": (0.0, -0.25, 1), "lowerarm02": (0.0, -0.25, 1), "wrist": (0.0, -0.15, 1),
    })},
    # Jubel, armarna lite lägre och längre fram: nävarna pumpar.
    "jubel2": {**_rygg((0, -0.08, 1), huvud=(0, 0.12, 1)), **BEN, **_sym({
        "upperarm01": (0.55, -0.80, 0.10), "upperarm02": (0.55, -0.80, 0.10),
        "lowerarm01": (0.0, -0.45, 1), "lowerarm02": (0.0, -0.45, 1), "wrist": (0.0, -0.3, 1),
    })},
    # Nöjd: tillbakalutad med händerna bakom huvudet.
    "nojd": {**_rygg((0, 0.38, 1), huvud=(0, -0.12, 1)), **BEN, **_sym({
        "upperarm01": (0.80, 0.25, 0.55), "upperarm02": (0.80, 0.25, 0.55),
        "lowerarm01": (-0.75, 0.45, 0.45), "lowerarm02": (-0.75, 0.45, 0.45), "wrist": (-0.8, 0.5, 0.2),
    })},
}
# Nävar i jubel och på helspänn, öppna händer annars.
NAVE = {"luta": 0.25, "fram": 0.85, "jubel": 1.0, "jubel2": 1.0, "nojd": 0.3}

# (sekund, ställning) — mellan nycklarna glider kroppen mjukt.
def tidslinje(K):
    return [
        (0.0, "luta"), (K.PP_MAL - 0.05, "luta"),
        (K.PP_MAL + 0.40, "jubel"), (K.PP_MAL + 0.85, "jubel2"), (K.PP_MAL + 1.30, "jubel"),
        (K.PP_MAL + 1.75, "jubel2"), (K.PP_MAL + 2.6, "jubel2"), (K.PP_MAL + 4.2, "luta"),
        (K.SLUTSPURT - 1.2, "luta"), (K.SLUTSPURT + 0.6, "fram"), (K.AVGORANDE - 0.05, "fram"),
        (K.AVGORANDE + 0.35, "jubel"), (K.AVGORANDE + 0.8, "jubel2"), (K.AVGORANDE + 1.25, "jubel"),
        (K.AVGORANDE + 1.7, "jubel2"), (K.AVGORANDE + 2.2, "jubel"), (K.AVGORANDE + 3.4, "jubel2"),
        (K.SLUTSIGNAL - 0.3, "jubel2"), (K.SLUTSIGNAL + 0.2, "jubel"), (K.SLUTSIGNAL + 0.65, "jubel2"),
        (K.SLUTSIGNAL + 1.1, "jubel"), (K.SLUTSIGNAL + 1.55, "jubel2"), (K.SLUTSIGNAL + 2.0, "jubel"),
        (K.SLUTSIGNAL + 2.5, "jubel2"), (K.SLUTSIGNAL + 3.0, "jubel"), (K.SLUTSIGNAL + 4.2, "jubel2"),
        (K.SLUTSIGNAL + 6.0, "nojd"), (K.LANGD_S, "nojd"),
    ]


# ── Benen ────────────────────────────────────────────────────────────────────
def _rikta(arm, namn, riktning):
    """Vrid benet så att det pekar i riktningen (armaturens rum), med minsta
    möjliga vridning från där det pekar nu."""
    pb = arm.pose.bones[namn]
    bpy.context.view_layer.update()
    m = pb.matrix.copy()
    y = m.col[1].xyz.normalized()
    q = y.rotation_difference(Vector(riktning).normalized())
    ny = q.to_matrix().to_4x4() @ m
    ny.translation = m.translation
    pb.matrix = ny


def _ordning(arm):
    """Benen förälder före barn."""
    ut = []

    def gå(b):
        ut.append(b.name)
        for c in b.children:
            gå(c)
    for b in arm.data.bones:
        if b.parent is None:
            gå(b)
    return ut


def _nave(arm, grad):
    """Kröker fingrarna: 0 öppen hand, 1 knuten näve."""
    for s in "LR":
        for f in range(1, 6):
            for led in range(1, 4):
                pb = arm.pose.bones.get(f"finger{f}-{led}.{s}")
                if pb is None:
                    continue
                v = (35 if f == 1 else 80 if led == 1 else 95) * grad
                if f == 1 and led == 1:
                    v = 15 * grad
                pb.rotation_mode = "QUATERNION"
                pb.rotation_quaternion = Matrix.Rotation(math.radians(v), 4, "X").to_quaternion()


def stall(arm, namn):
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
    mal = STALLNINGAR[namn]
    for b in _ordning(arm):
        if b in mal:
            _rikta(arm, b, mal[b])
    _nave(arm, NAVE[namn])


def nyckla(arm, K):
    """Lägger ställningarna i tidslinjen som nyckelrutor."""
    cache = {}
    for t, namn in tidslinje(K):
        if namn not in cache:
            stall(arm, namn)
            cache[namn] = {pb.name: pb.rotation_quaternion.copy() for pb in arm.pose.bones}
        f = 1 + round(t * bas.FPS)
        for pb in arm.pose.bones:
            q = cache[namn][pb.name]
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f)
    # Mjuka övergångar, inget överskjut.
    for fc in bas.fcurves(arm):
        for k in fc.keyframe_points:
            k.interpolation = "BEZIER"
            k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"


# ── Tröjan ───────────────────────────────────────────────────────────────────
def _troja(fil_in, fil_ut):
    """MakeHumans blå t-tröja → Björklövens grönt, guldränder, märket på bröstet."""
    if fil_ut.exists():
        return
    img = bpy.data.images.load(str(fil_in))
    w, h = img.size
    a = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
    a = a[::-1].copy()                                  # rad 0 överst, som i bilden
    s = w / 800.0
    # Tröjans delar i texturen (800 px-skala, rad uppifrån): bålen fram och
    # bak, och ärmarna. Resten är jeansen.
    rutor = [(0, 0, 560, 345), (558, 45, 780, 335), (572, 455, 782, 752)]
    mask = np.zeros((h, w), bool)
    for x0, y0, x1, y1 in rutor:
        mask[int(y0 * s):int(y1 * s), int(x0 * s):int(x1 * s)] = True
    # Loggan på bröstet bort: tyget under från en bit rakt nedanför.
    lx0, ly0, lx1, ly1 = (int(v * s) for v in (395, 88, 505, 200))
    a[ly0:ly1, lx0:lx1] = a[ly0 + int(105 * s):ly1 + int(105 * s), lx0:lx1]
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = 0.30 * r + 0.55 * g + 0.15 * b
    orange = (r > g * 1.25) & (r > b * 1.6) & (r > 0.35)
    m0 = float(np.median(lum[mask & ~orange]))
    k = np.clip(lum / max(m0, 1e-3), 0.82, 1.25)[..., None]
    gron = np.array(bas.GRON_STICK[:3], np.float32) * 0.85
    guld = np.array(bas.GULD_STICK[:3], np.float32) * 0.80
    mork = np.array(bas.GRON_MORK[:3], np.float32)
    ut = a[..., :3].copy()
    ut[mask] = (gron * k)[mask]
    ut[mask & orange] = (guld * np.clip(k, 0.8, 1.2))[mask & orange]
    blaa = mask & ~orange & (b > g * 1.15) & (lum < m0 * 0.85)        # kragen, ärmsluten, sömmarna
    ut[blaa] = (mork * np.clip(k, 0.8, 1.2))[blaa]
    a[..., :3] = ut
    # Märket på bröstet, i guld.
    mk = bas.marke(512)
    bredd = int(70 * s)
    gm = mk["guld"]
    hh = int(bredd * gm.shape[0] / gm.shape[1])
    yi = (np.arange(hh) * gm.shape[0] / hh).astype(int)
    xi = (np.arange(bredd) * gm.shape[1] / bredd).astype(int)
    m = gm[yi][:, xi][..., None]
    cx, cy = int(450 * s), int(150 * s)
    y0, x0 = cy - hh // 2, cx - bredd // 2
    sub = a[y0:y0 + hh, x0:x0 + bredd, :3]
    a[y0:y0 + hh, x0:x0 + bredd, :3] = sub * (1 - m * 0.9) + guld * k[y0:y0 + hh, x0:x0 + bredd] * m * 0.9
    ny = bpy.data.images.new("troja_lov", w, h, alpha=True)
    ny.pixels[:] = a[::-1].ravel()
    ny.filepath_raw = str(fil_ut)
    ny.file_format = "PNG"
    ny.save()
    bpy.data.images.remove(ny)
    bpy.data.images.remove(img)


# ── Håret ───────────────────────────────────────────────────────────────────
def _har(body, kort, arm, antal=26000, seed=3):
    """Hårstrån som kurvor på hårbotten, där MakeHumans hårkort sitter, kammade
    bakåt och ner. Korten blir kvar under, mörka, som håret närmast skalpen."""
    r = random.Random(seed)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ke = kort.evaluated_get(dg); km = ke.to_mesh()
    kv = [kort.matrix_world @ v.co for v in km.vertices]
    bvh = BVHTree.FromPolygons(kv, [p.vertices[:] for p in km.polygons]); ke.to_mesh_clear()
    be = body.evaluated_get(dg); bm = be.to_mesh(); bm.calc_loop_triangles()
    mw = body.matrix_world
    V = [mw @ v.co for v in bm.vertices]
    eye = (arm.matrix_world @ arm.data.bones["eye.L"].head_local + arm.matrix_world @ arm.data.bones["eye.R"].head_local) / 2
    E, Ey = eye.z, eye.y
    def hårbotten(m):
        if m.z > E + 0.048:
            return True
        if m.y > Ey + 0.075 and m.z > E - 0.075:
            return True
        if m.y > Ey + 0.055 and m.z > E - 0.01:
            return True
        return False
    tris, ytor = [], []
    for t in bm.loop_triangles:
        a, b, c = (V[i] for i in t.vertices)
        m = (a + b + c) / 3
        loc, n, i, d = bvh.find_nearest(m, 0.03)
        if loc is None or not hårbotten(m):
            continue
        ar = ((b - a).cross(c - a)).length / 2
        tris.append((a, b, c)); ytor.append(ar)
    be.to_mesh_clear()
    cum = np.cumsum(ytor); tot = cum[-1]
    kam = Vector((0, 1.0, -0.55)).normalized()       # bakåt och ner (framåt = -y)
    strån = []
    for _ in range(antal):
        k = int(np.searchsorted(cum, r.random() * tot))
        a, b, c = tris[min(k, len(tris) - 1)]
        u, v = r.random(), r.random()
        if u + v > 1: u, v = 1 - u, 1 - v
        p = a + (b - a) * u + (c - a) * v
        n = ((b - a).cross(c - a)).normalized()
        t = (kam - n * kam.dot(n))
        t = t.normalized() if t.length > 1e-4 else kam
        langd = r.uniform(0.026, 0.046)
        pts = [p - n * 0.001]
        q = p.copy()
        brus = Vector((r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1))) * 0.25
        steg = 6
        for s in range(1, steg + 1):
            f = s / steg
            d = (n * (0.55 - 0.50 * f) + (t + brus * 0.35) * (0.45 + 0.8 * f)).normalized()
            q = q + d * langd / steg
            pts.append(q.copy())
        strån.append(pts)
    hc = bpy.data.hair_curves.new("har")
    hc.add_curves([len(s) for s in strån])
    pos = [c for s in strån for pt in s for c in pt]
    hc.position_data.foreach_set("vector", pos)
    rad = []
    for s in strån:
        for i in range(len(s)):
            rad.append(0.00009 * (1 - 0.75 * i / (len(s) - 1)))
    if "radius" not in hc.attributes:
        hc.attributes.new("radius", "FLOAT", "POINT")
    hc.attributes["radius"].data.foreach_set("value", rad)
    o = bpy.data.objects.new("personen_har", hc)
    m = bpy.data.materials.new("personen_har")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    hn = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    ut = nt.nodes.new("ShaderNodeOutputMaterial")
    hn.parametrization = "MELANIN"
    hn.inputs["Melanin"].default_value = 0.80
    hn.inputs["Melanin Redness"].default_value = 0.45
    hn.inputs["Roughness"].default_value = 0.30
    nt.links.new(hn.outputs[0], ut.inputs[0])
    hc.materials.append(m)
    # Korten under: mörka och matta.
    km = kort.active_material
    for n in km.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            src = n.inputs["Base Color"]
            if src.is_linked:
                mix = km.node_tree.nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"
                mix.blend_type = "MULTIPLY"
                mix.inputs[0].default_value = 1.0
                mix.inputs[7].default_value = (0.10, 0.07, 0.05, 1)
                km.node_tree.links.new(src.links[0].from_socket, mix.inputs[6])
                km.node_tree.links.new(mix.outputs[2], src)
            else:
                src.default_value = (0.03, 0.02, 0.015, 1)
            n.inputs["Roughness"].default_value = 0.7
    return o


# ── Personen ─────────────────────────────────────────────────────────────────
def _mpfb():
    import addon_utils
    addon_utils.enable("bl_ext.user_default.mpfb", default_set=True)
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    return HumanService


def _folj_huden(nya, sam):
    """Tröjan krymps mot huden. Med MakeHumans egna vikter spänns tyget
    mellan ärmen och sidan när armarna lyfts, som en simhud från armhålan
    till midjan. En osynlig kopia av kroppen utan masker (MPFB gömmer huden
    under kläderna) får skelettet, och tröjan läggs strax utanför dess yta."""
    body = next(o for o in nya if o.type == "MESH" and o.name.endswith("body"))
    troja = next(o for o in nya if "casualsuit" in o.name)
    hud = body.copy()
    hud.data = body.data.copy()
    hud.name = "personen.hud"
    for m in list(hud.modifiers):       # skelettet och "Hide helpers" stannar
        if not (m.type == "ARMATURE" or (m.type == "MASK" and m.vertex_group == "body")):
            hud.modifiers.remove(m)
    hud.hide_render = True
    hud.visible_camera = hud.visible_shadow = False
    sam.objects.link(hud)
    sw = troja.modifiers.new("hud", "SHRINKWRAP")
    sw.target = hud
    sw.wrap_method = "NEAREST_SURFACEPOINT"
    sw.wrap_mode = "OUTSIDE_SURFACE"
    sw.offset = HUD_AVSTAND
    i = next(i for i, m in enumerate(troja.modifiers) if m.type == "ARMATURE")
    troja.modifiers.move(len(troja.modifiers) - 1, i + 1)
    nya.append(hud)


def _halsduk(sam, arm, body):
    """En stickad halsduk i grönt och gult runt halsen, fäst vid nacken. Den
    täcker också fogen mellan hals och axlar, där MakeHumans vikter syns."""
    nb = arm.pose.bones["neck01"]
    bas_ = arm.matrix_world @ nb.head
    # Halsduken ligger på halsens rot, där den möter axlarna. Halsens bredd
    # och djup där: kroppens hörn i ett tunt skikt, i viloställning.
    z0 = bas_.z - 0.012
    mw = body.matrix_world
    pts = [mw @ v.co for v in body.data.vertices]
    skikt = [p - bas_ for p in pts if abs(p.z - z0) < 0.01 and (p.xy - bas_.xy).length < 0.11]
    rx = max((abs(p.x) for p in skikt if abs(p.y) < 0.025), default=0.065)
    ry = max((abs(p.y) for p in skikt if abs(p.x) < 0.025), default=0.065)
    r = (rx + ry) / 2
    r_ = 0.019
    ax, ay = rx + r_ * 0.7, ry + r_ * 0.7
    me = bpy.data.meshes.new("halsduk")
    # Torus för hand: 64 × 16, lite högre än den är tjock, framkanten lägre.
    nu, nv = 64, 16
    verts, faces = [], []
    for i in range(nu):
        a = 2 * math.pi * i / nu
        ca, sa = math.cos(a), math.sin(a)
        lut = 0.018 * sa              # -y är fram: framsidan hänger lägre
        # Lite ojämn, som stickat tyg som lagts två varv runt halsen.
        tj = r_ * (1.0 + 0.18 * math.sin(2 * a + 0.7) + 0.08 * math.sin(5 * a + 2.1))
        for j in range(nv):
            b = 2 * math.pi * j / nv
            d = tj * math.cos(b)
            verts.append(((ax + d) * ca, (ay + d) * sa, 1.6 * tj * math.sin(b) + lut))
    for i in range(nu):
        for j in range(nv):
            a, b = i * nv + j, i * nv + (j + 1) % nv
            c, d = ((i + 1) % nu) * nv + (j + 1) % nv, ((i + 1) % nu) * nv + j
            faces.append((a, b, c, d))
    me.from_pydata(verts, [], faces)
    for poly in me.polygons:
        poly.use_smooth = True
    o = bpy.data.objects.new("halsduk", me)
    sam.objects.link(o)
    o.location = (bas_.x, bas_.y, z0 + 0.012)
    o.modifiers.new("slat", "SUBSURF").levels = 1

    m = bpy.data.materials.new("halsduk")
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes["Principled BSDF"]
    bs.inputs["Roughness"].default_value = 0.9
    bs.inputs["Sheen Weight"].default_value = 0.6
    bs.inputs["Sheen Roughness"].default_value = 0.5
    tc = nt.nodes.new("ShaderNodeTexCoord")
    gr = nt.nodes.new("ShaderNodeTexGradient")
    gr.gradient_type = "RADIAL"
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.interpolation = "CONSTANT"
    gron, gul = (0.012, 0.13, 0.045, 1), (0.85, 0.58, 0.03, 1)
    el = cr.color_ramp.elements
    el[0].color = gron
    el[1].position, el[1].color = 0.16, gul
    for pos, col in ((0.22, gron), (0.40, gul), (0.44, gron), (0.66, gul), (0.70, gron), (0.88, gul), (0.94, gron)):
        e = el.new(pos)
        e.color = col
    nt.links.new(tc.outputs["Object"], gr.inputs["Vector"])
    nt.links.new(gr.outputs["Fac"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], bs.inputs["Base Color"])
    # Maskorna: ett fint brus i bump.
    nz = nt.nodes.new("ShaderNodeTexWave")
    nz.wave_type = "RINGS"
    nz.inputs["Scale"].default_value = 260.0
    nz.inputs["Distortion"].default_value = 6.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    me.materials.append(m)

    bpy.context.view_layer.update()
    mv = o.matrix_world.copy()
    o.parent = arm
    o.parent_type = "BONE"
    o.parent_bone = "neck01"
    o.matrix_parent_inverse = (arm.matrix_world @ nb.matrix @ Matrix.Translation((0, nb.bone.length, 0))).inverted()
    o.matrix_basis = mv
    print("[personen] halsduk, halsens radie", round(r, 3))
    return o


def bygg(sam, K, sate_z):
    """Personen i soffan; sate_z är sittdynans höjd. Returnerar armaturen."""
    HS = _mpfb()
    hi = HS._create_default_human_info_dict()
    hi["name"] = "personen"
    hi["phenotype"].update(dict(gender=1.0, age=0.52, muscle=0.50, weight=0.45, height=0.55,
                                proportions=0.6))
    hi["rig"] = "default"
    hi["eyes"] = "high-poly/high-poly.mhclo"
    hi["eyebrows"] = "eyebrow001/eyebrow001.mhclo"
    hi["eyelashes"] = "eyelashes01/eyelashes01.mhclo"
    hi["hair"] = "short02/short02.mhclo"
    hi["clothes"] = ["male_casualsuit02/male_casualsuit02.mhclo", "shoes02/shoes02.mhclo"]
    hi["skin_mhmat"] = "young_caucasian_male/young_caucasian_male.mhmat"
    hi["skin_material_type"] = "ENHANCED_SSS"
    hi["eyes_material_type"] = "PROCEDURAL_EYES"
    st = HS.get_default_deserialization_settings()
    fore = set(bpy.data.objects)
    HS.deserialize_from_dict(hi, st)
    nya = [o for o in bpy.data.objects if o not in fore]
    arm = next(o for o in nya if o.type == "ARMATURE")
    for o in nya:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        sam.objects.link(o)

    _folj_huden(nya, sam)

    # Tröjan i Björklövens färger.
    for o in nya:
        if "casualsuit" in o.name:
            for slot in o.material_slots:
                for n in slot.material.node_tree.nodes if slot.material and slot.material.use_nodes else []:
                    if n.type == "TEX_IMAGE" and n.image and "diffuse" in n.image.name:
                        src = bpy.path.abspath(n.image.filepath)
                        from pathlib import Path
                        ut = bas.CACHE / "personen_troja.png"
                        bas.CACHE.mkdir(parents=True, exist_ok=True)
                        _troja(Path(src), ut)
                        n.image = bpy.data.images.load(str(ut))

    # Håret, i viloställning, fäst vid huvudet.
    body = next(o for o in nya if o.type == "MESH" and o.parent is arm and o.name.endswith("body"))
    kort = next(o for o in nya if "short02" in o.name)
    har = _har(body, kort, arm)
    sam.objects.link(har)
    mv = har.matrix_world.copy()
    har.parent = arm
    har.parent_type = "BONE"
    har.parent_bone = "head"
    bpy.context.view_layer.update()
    hb = arm.pose.bones["head"]
    har.matrix_parent_inverse = (arm.matrix_world @ hb.matrix @ Matrix.Translation((0, hb.bone.length, 0))).inverted()
    har.matrix_basis = mv

    _halsduk(sam, arm, body)

    # Sittande: höftleden en bit ovanför dynan, ryggen mot ryggstödet.
    stall(arm, "luta")
    bpy.context.view_layer.update()
    hoft = (arm.pose.bones["upperleg01.L"].head + arm.pose.bones["upperleg01.R"].head) / 2
    arm.rotation_euler = (0, 0, math.pi)          # MakeHuman tittar mot -y; tv:n står åt +y
    arm.location = (PLATS_X + hoft.x, RYGG_Y + 0.30 + hoft.y, sate_z + 0.045 - hoft.z)
    nyckla(arm, K)
    return arm, nya
