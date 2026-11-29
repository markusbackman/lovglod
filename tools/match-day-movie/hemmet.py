"""
Lägenheten inredd på nytt för kvällsfilmen (kvall.py): riktiga ytor och
möbler i stället för Matchdags lådor, lampor som lyser som lampor gör en
kväll, och det som blir liggande när någon tittar på derbyt.

Rummets skal — väggar, fönster, köket, hallen — är rummet.py:s. Det här tar
bort det som byggs om och ställer in det nya. Möblerna, växterna och ytorna
kommer från Poly Haven (CC0), hämtade av tillgangar.py; resten är kod.
"""

import math
import random
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

import bas
import fansaker as fs
import rummet as R
from bas import M

TILL = Path(__file__).resolve().parent / "tillgangar"

# Det rummet.py bygger som byts ut eller inte hör kvällen till.
BORT = ("soffa_", "kudde", "soffbord_", "tidning", "fjarr", "matta", "tvbank", "konsol", "hylla", "hyllkonsol",
        "kruka", "stjalk", "blad", "taklampa", "klocka", "urtavla", "visare", "morgonmugg", "smorgas",
        "post", "troja_galge", "chips", "kvallsmugg", "halsduk_", "filt", "galge", "anga", "puck", "nalle")


# ── Ytor ─────────────────────────────────────────────────────────────────────
def _bild(fil, data):
    img = bpy.data.images.load(str(fil), check_existing=True)
    if data:
        img.colorspace_settings.name = "Non-Color"
    return img


def yta(namn, mapp, skala=1.0, farg=None, farg_k=1.0, grov=(0.0, 1.0), normal=1.0, ljus=1.0, box=True):
    """PBR-material ur en Poly Haven-yta, projicerat i världens koordinater
    (ingen UV behövs). `farg` målar över ytans egen färg med andelen farg_k;
    `grov` mappar ytans grovhet till (min, max); `ljus` skalar färgen."""
    d = TILL / "ytor" / mapp
    m = bpy.data.materials.new(namn)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / skala,) * 3
    nt.links.new(geo.outputs["Position"], mp.inputs["Vector"])

    def tex(suffix, data):
        f = next(d.glob(f"*_{suffix}_2k.jpg"), None)
        if f is None:
            return None
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = _bild(f, data)
        if box:
            t.projection = "BOX"
            t.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], t.inputs["Vector"])
        return t

    dif = tex("diff", False) or tex("col", False)
    c = dif.outputs["Color"]
    if farg is not None:
        # Behåll ytans ljusvariation men byt kulören: färgen gånger ytans
        # ljushet, normerad kring mitten.
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(c, bw.inputs[0])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.inputs[1].default_value = 2.2
        nt.links.new(bw.outputs[0], mul.inputs[0])
        fm = nt.nodes.new("ShaderNodeMix")
        fm.data_type = "RGBA"
        fm.blend_type = "MULTIPLY"
        fm.inputs["Factor"].default_value = 1.0
        fm.inputs["A"].default_value = bas.srgb(farg)
        nt.links.new(mul.outputs[0], fm.inputs["B"])
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        mx.inputs["Factor"].default_value = farg_k
        nt.links.new(c, mx.inputs["A"])
        nt.links.new(fm.outputs["Result"], mx.inputs["B"])
        c = mx.outputs["Result"]
    if ljus != 1.0:
        lm = nt.nodes.new("ShaderNodeMix")
        lm.data_type = "RGBA"
        lm.blend_type = "MULTIPLY"
        lm.inputs["Factor"].default_value = 1.0
        lm.inputs["B"].default_value = (ljus, ljus, ljus, 1)
        nt.links.new(c, lm.inputs["A"])
        c = lm.outputs["Result"]
    nt.links.new(c, b.inputs["Base Color"])
    r = tex("rough", True)
    if r is not None:
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = grov
        nt.links.new(r.outputs["Color"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])
    n = tex("nor_gl", True)
    if n is not None and normal > 0:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal
        nt.links.new(n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return m


def ytor():
    y = {}
    # Ekgolv, matt lackat.
    y["golv"] = yta("h_golv", "laminate_floor_02", skala=2.2, grov=(0.30, 0.62), normal=0.6)
    # Väggarna: putsad betong målad bruten vit, tv-väggen djupt skogsgrön.
    y["vagg"] = yta("h_vagg", "plastered_wall", skala=1.6, farg=(0.86, 0.83, 0.78), farg_k=0.92,
                    grov=(0.78, 0.95), normal=0.35)
    y["vagg_tv"] = yta("h_vagg_tv", "plastered_wall", skala=1.6, farg=(0.25, 0.34, 0.29), farg_k=0.95,
                       grov=(0.70, 0.92), normal=0.45)
    y["vagg_kok"] = yta("h_vagg_kok", "plastered_wall", skala=1.6, farg=(0.84, 0.82, 0.76), farg_k=0.9,
                        grov=(0.6, 0.85), normal=0.3)
    y["tak"] = yta("h_tak", "white_plaster_02", skala=2.0, farg=(0.93, 0.92, 0.90), farg_k=0.95,
                   grov=(0.85, 1.0), normal=0.2)
    y["matta"] = yta("h_matta", "poly_wool_herringbone", skala=0.35, farg=(0.70, 0.66, 0.58), farg_k=0.7,
                     grov=(0.85, 1.0), normal=1.0)
    y["filt"] = yta("h_filt", "knitted_fleece", skala=0.25, farg=(0.78, 0.74, 0.66), farg_k=0.85,
                    grov=(0.8, 1.0), normal=1.0)
    y["soffa"] = tyg("h_soffa", "wool_boucle", (0.50, 0.48, 0.44), skala=0.06)
    y["linne"] = yta("h_linne", "rough_linen", skala=0.25, farg=(0.86, 0.80, 0.68), farg_k=0.85,
                     grov=(0.7, 0.95), normal=0.6)
    y["ek"] = yta("h_ek", "oak_veneer_01", skala=0.8, grov=(0.35, 0.6), normal=0.4)
    return y


def tyg(namn, mapp, farg, skala):
    """Enfärgat tyg: ytans relief och grovhet, men en jämn färg och ludd."""
    m = yta(namn, mapp, skala=skala, farg=farg, farg_k=1.0, grov=(0.85, 1.0), normal=0.7)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Sheen Weight"].default_value = 0.5
    b.inputs["Sheen Roughness"].default_value = 0.4
    # Ytans egen ljushet ger rutmönster på stora ytor: platta ut den.
    for n in m.node_tree.nodes:
        if n.type == "MATH" and n.operation == "MULTIPLY":
            n.inputs[1].default_value = 0.0
            n.inputs[0].default_value = 0.0
            n.operation = "ADD"
            n.inputs[1].default_value = 1.0
    return m


def byt_material(gamla, ny):
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        for s in o.material_slots:
            if s.material is gamla:
                s.material = ny


# ── Modellerna ───────────────────────────────────────────────────────────────
_mallar = {}


def mall(namn):
    """Modellen som en samling utanför scenen, origo i botten mitt på."""
    if namn in _mallar:
        return _mallar[namn]
    g = next((TILL / "modeller" / namn).glob("*.gltf"))
    fore = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(g))
    nya = [o for o in bpy.data.objects if o not in fore]
    sam = bpy.data.collections.new("mall_" + namn)
    for o in nya:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        sam.objects.link(o)
    bpy.context.view_layer.update()
    mn = Vector((1e9,) * 3)
    mx = Vector((-1e9,) * 3)
    for o in nya:
        if o.type == "MESH":
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                mn = Vector(map(min, mn, w))
                mx = Vector(map(max, mx, w))
    sam.instance_offset = ((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z)
    _mallar[namn] = (sam, mx - mn, nya)
    return _mallar[namn]


def modell(namn, sam, plats, rot=0.0, skala=1.0, storlek=None, kallas=None):
    """En instans av modellen. `storlek` = (b, d, h) i meter skalar den till
    måtten (None i en axel = samma skala som i de andra)."""
    mall_, dim, _ = mall(namn)
    e = bpy.data.objects.new(kallas or namn, None)
    e.instance_type = "COLLECTION"
    e.instance_collection = mall_
    sam.objects.link(e)
    if storlek is not None:
        s = [st / d if st else None for st, d in zip(storlek, dim)]
        k = next(x for x in s if x)
        skala = tuple(x or k for x in s)
    e.scale = skala if isinstance(skala, tuple) else (skala,) * 3
    e.location = plats
    e.rotation_euler = (0, 0, rot)
    return e


def mallens_material(namn):
    return {s.material for o in mall(namn)[2] if o.type == "MESH" for s in o.material_slots if s.material}


# ── Möblerna ─────────────────────────────────────────────────────────────────
def mobler(sam, y):
    # Soffan mot fönstret, vänd mot tv:n, i grå bouclé.
    modell("sofa_02", sam, (0.10, -1.20, 0.0), rot=math.pi, storlek=(2.20, None, None))
    for m in mallens_material("sofa_02"):
        byt_material(m, y["soffa"])
    # Tv-bänken i ek med lameller, under tv:n.
    modell("modern_wooden_cabinet", sam, (0.15, 1.86, 0.0), storlek=(1.95, 0.42, 0.455))
    # Soffbordet: ek och betong.
    modell("modern_coffee_table_01", sam, (0.10, 0.10, 0.0), rot=math.pi / 2, storlek=(None, 1.15, 0.40))
    # Hyllan till vänster om tv:n: stål och ek, full av saker.
    modell("steel_frame_shelves_03", sam, (-1.72, 1.86, 0.0), storlek=(1.35, 0.34, 1.92))
    # Fåtöljen i fönsterhörnet, en lampa med arm bredvid.
    modell("mid_century_lounge_chair", sam, (-1.85, -1.30, 0.0), rot=math.pi * 0.80, storlek=(None, None, 1.0))
    modell("Ottoman_01", sam, (-1.45, -0.55, 0.0), rot=0.4, storlek=(0.62, None, None))
    # Sidobordet vid soffans högra gavel.
    modell("side_table_01", sam, (1.50, -1.25, 0.0), rot=0.1, storlek=(0.45, None, None))
    # Växterna: stor i hörnet vid tv:n, mindre på hyllan och bänken.
    modell("potted_plant_02", sam, (2.05, 1.70, 0.0), rot=1.2, storlek=(None, None, 1.05))
    modell("potted_plant_01", sam, (2.20, -1.70, 0.0), rot=0.5, storlek=(None, None, 1.20))
    # Mattan under soffbordet.
    o = bas.lada("h_matta", sam, (2.60, 1.90, 0.012), (0.10, -0.15, 0.006), y["matta"], fas=0.004)
    return o


def yta_under(x, y, z, djup=0.15):
    """Höjden på ytan rakt under (x, y, z), eller None inom `djup`."""
    dg = bpy.context.evaluated_depsgraph_get()
    hit, loc, *_ = bpy.context.scene.ray_cast(dg, Vector((x, y, z)), Vector((0, 0, -1)), distance=djup)
    return loc.z if hit else None


def hyllan(sam, y):
    """Hyllans plan, uppifrån och ner, fyllda: böcker, korgar och sakerna
    från matcherna. Planen hittas genom att känna efter dem i modellen."""
    x0, yy = -1.72, 1.86
    bpy.context.view_layer.update()
    r = random.Random(11)
    nivaer = [0.25, 0.546, 0.902, 1.093, 1.455, 1.91]
    hyllor = []
    for z in nivaer:
        xs = [x0 - 0.66 + i * 0.02 for i in range(67)]
        traff = [(x, yta_under(x, yy, z + 0.06)) for x in xs]
        traff = [(x, h) for x, h in traff if h is not None and abs(h - z) < 0.05]
        if not traff:
            continue
        # Sammanhängande bitar.
        bit = [traff[0]]
        for t in traff[1:]:
            if t[0] - bit[-1][0] > 0.03:
                hyllor.append((bit[0][0], bit[-1][0], bit[0][1]))
                bit = []
            bit.append(t)
        hyllor.append((bit[0][0], bit[-1][0], bit[0][1]))
    print("[hemmet] hyllplan:", [(round(a, 2), round(b, 2), round(h, 3)) for a, b, h in hyllor])
    # Svamplampan står på ett eget fritt ställe, inte i bokraden.
    saker = ["puck", "ljus", "nalle", "vas1", "vaxt", "ram", "vas3", "korg"]
    for i, (a, b, h) in enumerate(sorted(hyllor, key=lambda t: -t[2])):
        a, b = a + 0.03, b - 0.03
        if b - a < 0.12:
            continue
        mitt = (a + b) / 2
        if h < 0.35:
            modell("wicker_basket_02", sam, (a + 0.20, yy, h), rot=0.1, storlek=(0.36, None, None))
            if b - a > 0.6:
                modell("wicker_basket_02", sam, (b - 0.20, yy, h), rot=-0.05, storlek=(0.36, None, None))
            continue
        # Böcker längs halva planet, något på resten.
        if saker and saker[0] == "ljus":
            # Lampans skärm är 24 cm bred: böckerna får lämna plats åt den.
            bocker(sam, b - (b - a) * 0.45, b, yy, h, r)
            sx = a + 0.14
        elif (i % 2 == 0):
            bocker(sam, a, a + (b - a) * 0.62, yy, h, r)
            sx = a + (b - a) * 0.80
        else:
            bocker(sam, b - (b - a) * 0.55, b, yy, h, r)
            sx = a + (b - a) * 0.22
        if not saker:
            continue
        sak = saker.pop(0)
        if sak == "puck":
            fs.puck("h_puck", sam, (sx, yy - 0.04, h), rot=0.3)
        elif sak == "nalle":
            fs.nalle("h_nalle", sam, (sx, yy - 0.02, h), rot=0.3)
        elif sak == "vas1":
            modell("ceramic_vase_01", sam, (sx, yy, h), storlek=(None, None, 0.26))
        elif sak == "vaxt":
            modell("potted_plant_04", sam, (sx, yy, h), storlek=(None, None, 0.24))
        elif sak == "ram":
            modell("standing_picture_frame_01", sam, (sx, yy + 0.02, h), rot=-0.25, storlek=(None, None, 0.22))
        elif sak == "vas3":
            modell("ceramic_vase_03", sam, (sx, yy, h), storlek=(None, None, 0.30))
        elif sak == "korg":
            modell("wicker_basket_02", sam, (sx, yy, h), storlek=(0.30, None, None))
        elif sak == "ljus":
            svamplampa(sam, "h_hyllampa", (sx, yy, h), 0.30)


BOKFARGER = [(0.55, 0.12, 0.10), (0.12, 0.20, 0.35), (0.85, 0.80, 0.70), (0.15, 0.30, 0.18), (0.08, 0.08, 0.09),
             (0.75, 0.60, 0.20), (0.62, 0.55, 0.45), (0.30, 0.10, 0.12), (0.88, 0.86, 0.80), (0.25, 0.40, 0.45)]


def bocker(sam, xa, xb, y, z, r, ligg=False):
    """Böcker i en rad (eller en liggande trave), olika höjd, tjocklek och
    färg, några lutade."""
    if ligg:
        zz = z
        for i in range(r.randint(3, 5)):
            h = r.uniform(0.022, 0.04)
            b, d = r.uniform(0.17, 0.24), r.uniform(0.13, 0.17)
            bas.lada(f"h_bok_l{xa:.2f}_{i}", sam, (b, d, h), ((xa + xb) / 2 + r.uniform(-0.01, 0.01), y, zz + h / 2),
                     bok_mat(r), fas=0.002, rot=(0, 0, r.uniform(-0.12, 0.12)))
            zz += h
        return
    x = xa
    i = 0
    while x < xb:
        t = r.uniform(0.022, 0.05)
        h = r.uniform(0.19, 0.29)
        d = r.uniform(0.15, 0.21)
        lut = r.uniform(0.15, 0.3) if (r.random() < 0.12 and x + 0.08 < xb) else 0.0
        o = bas.lada(f"h_bok{xa:.2f}_{i}", sam, (t, d, h), (x + t / 2 + lut * h * 0.5, y, z + h / 2 * math.cos(lut)),
                     bok_mat(r), fas=0.0015, rot=(0, -lut, 0))
        x += t + (lut * h * 0.6) + 0.001
        i += 1


_bok_mat = {}


def bok_mat(r):
    f = r.choice(BOKFARGER)
    if f not in _bok_mat:
        _bok_mat[f] = bas.mat(f"h_bokpärm{len(_bok_mat)}", f, r.uniform(0.45, 0.7))
    return _bok_mat[f]


def tv_vaggen(sam, y):
    """Ramarna på tv-väggen till höger, och SM-guldaffischen."""
    fs.ram("h_smguld", sam, 0.50, 0.70, (1.62, R.Y1 - 0.02, 1.58), (0, 0, 0),
           bas.bild("h_smguld_bild", fs.smguld_bild()), farg=(0.10, 0.10, 0.10))
    modell("hanging_picture_frame_03", sam, (1.28, R.Y1 - 0.02, 1.98), storlek=(None, None, 0.40))
    modell("hanging_picture_frame_02", sam, (2.05, R.Y1 - 0.02, 2.02), storlek=(None, None, 0.30))
    # Ramen med lagtröjan på väggen vid hallen står kvar (rummet.py).


def bord_och_soffa(sam, y):
    """Det som ligger framme en matchkväll."""
    bz = 0.40       # soffbordets skiva
    r = random.Random(4)
    # Skålen med chips.
    modell("wooden_bowl_01", sam, (-0.05, 0.05, bz), storlek=(0.28, None, None))
    chips_m = bas.mat("h_chips", (0.93, 0.70, 0.30), 0.42, **{"Subsurface Weight": 0.15})
    for i in range(60):
        a = r.uniform(0, 2 * math.pi)
        rr = math.sqrt(r.random()) * 0.10
        o = bas.cylinder(f"h_chips{i}", sam, r.uniform(0.017, 0.025), 0.0012,
                         (-0.05 + rr * math.cos(a), 0.05 + rr * math.sin(a), bz + 0.035 + r.uniform(0, 0.03) * (1 - rr / 0.1)),
                         chips_m, seg=14, rot=(r.uniform(-0.9, 0.9), r.uniform(-0.9, 0.9), r.uniform(0, 3)))
        # Chips är sadlar, inte mynt: böj kanterna och gör dem lite ovala.
        k = r.uniform(25, 45)
        e = r.uniform(0.75, 1.0)
        for v in o.data.vertices:
            v.co.y *= e
            v.co.z += k * (v.co.x ** 2 - v.co.y ** 2) + r.uniform(-0.0006, 0.0006)
    # Två ölflaskor.
    for i, (x, yy) in enumerate(((0.35, 0.22), (0.47, 0.02))):
        flaska(sam, f"h_flaska{i}", (x, yy, bz))
    # Handkontrollen och fjärren, telefonen med skärmen ner.
    modell("gamepad", sam, (-0.40, 0.25, bz + 0.002), rot=0.5, storlek=(0.16, None, None))
    bas.lada("h_fjarr", sam, (0.045, 0.17, 0.018), (0.15, -0.22, bz + 0.009), bas.mat("h_fjarr", (0.03, 0.03, 0.035), 0.45),
             fas=0.006, rot=(0, 0, -0.35))
    bas.lada("h_telefon", sam, (0.072, 0.152, 0.008), (-0.38, -0.10, bz + 0.004),
             bas.mat("h_telefon", (0.08, 0.08, 0.09), 0.2, **{"Metallic": 0.6}), fas=0.004, rot=(0, 0, 0.25))
    # Kvällens muggar: Lövenmuggen och en till.
    fs.mugg("h_mugg1", sam, "nr1", (-0.30, -0.25, bz), rot=2.2)
    # Halsduken slängd över soffans ryggstöd, filten i hörnet.
    sx0 = 0.10 - 1.10
    fs.halsduk("h_halsduk", sam, [(-0.55, -1.62, 0.62), (-0.35, -1.60, 0.74), (-0.10, -1.62, 0.76),
                                  (0.15, -1.55, 0.70), (0.30, -1.38, 0.55), (0.42, -1.30, 0.47)], "evigt")
    filt = fs.filt("h_filt", sam, [(0.95, -1.62, 0.70), (1.05, -1.40, 0.52), (0.98, -1.15, 0.46), (0.85, -0.85, 0.42),
                                   (0.80, -0.70, 0.25)])
    filt.data.materials.clear()
    filt.data.materials.append(y["filt"])
    # Tröjan över fåtöljen.
    t, _ = fs.troja("h_troja", sam, "hemma", (-1.80, -1.20, 0.55), (math.pi / 2 - 0.5, 0, math.pi * 0.8), "slangd", seed=3)
    # Lövenkuddar i soffan.
    img = bas.yta(512, 512, bas.GRON_MORK)
    mk = bas.marke(512)
    bas.lagg_pa(img, mk["guld"], bas.GULD, -60, -40, 700)
    km = fs.tygmaterial("h_kudde_marke", bas.bild("h_kudde_marke", img), ludd=0.7)
    import kvall_manus as K
    for i, (p, rot, mt) in enumerate((((-0.62, -1.42, 0.62), (-0.25, 0.1, 0.35), km),
                                       ((0.78, -1.40, 0.62), (-0.30, -0.1, -0.3), y["linne"]),
                                       ((-0.25, -0.42, 0.075), (math.pi / 2 - 0.08, 0.0, 0.6), km))):
        o = bas.lada(f"h_kudde{i}", sam, (0.46, 0.14, 0.46), p, mt, fas=0.07, segment=5)
        o.rotation_euler = rot
        R.uvplan(o)
        bas.subdiv(o, 2)
        if i == 0:
            bas.synlig_nar(o, lambda t: t < K.KUDDEN_FALLER)
        elif i == 2:
            bas.synlig_nar(o, lambda t: t >= K.KUDDEN_FALLER)
    # Sidobordet: ljuset, en bild, ett glas vatten.
    st = 0.45 * 0.55 / 0.55 + 0.0
    return sx0, filt


def flaska(sam, namn, plats):
    """Brun ölflaska med etikett."""
    glas = bpy.data.materials.get("h_brunt_glas") or bas.mat(
        "h_brunt_glas", (0.30, 0.13, 0.03), 0.05, **{"Transmission Weight": 1.0, "IOR": 1.5})
    bas.svarv(namn, sam, [(0.0, 0.0), (0.030, 0.0), (0.0315, 0.004), (0.0315, 0.15), (0.028, 0.17), (0.014, 0.205),
                          (0.0125, 0.235), (0.0135, 0.24), (0.011, 0.245), (0.0, 0.245)], plats, glas)
    et = bpy.data.materials.get("h_etikett") or bas.mat("h_etikett", (0.92, 0.88, 0.75), 0.5)
    o = bas.cylinder(namn + "_etikett", sam, 0.0322, 0.07, (plats[0], plats[1], plats[2] + 0.04), et, lock=False)
    kap = bpy.data.materials.get("h_kapsyl") or bas.mat("h_kapsyl", (0.75, 0.62, 0.20), 0.3, **{"Metallic": 1.0})
    bas.cylinder(namn + "_kapsyl", sam, 0.0145, 0.008, (plats[0], plats[1], plats[2] + 0.243), kap, seg=16)
    return o


# ── Lampor ───────────────────────────────────────────────────────────────────
def golvlampa(sam, y, plats):
    """Golvlampa med tygskärm bakom fåtöljen: rummets varma kvällsljus."""
    x, yy = plats
    svart = bas.mat("h_lampsvart", (0.03, 0.03, 0.03), 0.35, **{"Metallic": 0.8})
    bas.cylinder("h_glampa_fot", sam, 0.14, 0.02, (x, yy, 0.0), svart, fas=0.004)
    bas.cylinder("h_glampa_stam", sam, 0.010, 1.42, (x, yy, 0.02), svart, seg=12)
    skarm = bas.mat("h_glampa_skarm", (0.92, 0.86, 0.74), 0.8,
                    **{"Emission Color": (1.0, 0.72, 0.42), "Emission Strength": 1.6,
                       "Subsurface Weight": 0.3, "Transmission Weight": 0.3})
    bas.cylinder("h_glampa_skarm", sam, 0.23, 0.30, (x, yy, 1.30), skarm, r2=0.19, lock=False, seg=48)
    lj = bpy.data.lights.new("h_golvlampa", "POINT")
    lj.energy = 110
    lj.shadow_soft_size = 0.08
    lj.color = (1.0, 0.70, 0.42)
    o = bpy.data.objects.new("h_golvlampa", lj)
    sam.objects.link(o)
    o.location = (x, yy, 1.45)
    # Skärmen öppen upp och ner: en kägla ner på golvet och en mot taket.
    for namn, z, rx, e in (("h_glampa_ner", 1.30, 0.0, 70), ("h_glampa_upp", 1.62, math.pi, 40)):
        s = bpy.data.lights.new(namn, "SPOT")
        s.energy = e
        s.spot_size = math.radians(115)
        s.spot_blend = 0.6
        s.shadow_soft_size = 0.12
        s.color = (1.0, 0.72, 0.45)
        so = bpy.data.objects.new(namn, s)
        sam.objects.link(so)
        so.location = (x, yy, z)
        so.rotation_euler = (rx, 0, 0)
    return lj


def ljus(sam, namn, plats, hojd=0.13):
    """Ett tänt stearinljus i en hållare; lågan fladdrar."""
    x, yy, z = plats
    vax = bpy.data.materials.get("h_stearin") or bas.mat("h_stearin", (0.95, 0.93, 0.88), 0.4,
                                                          **{"Subsurface Weight": 0.6, "Subsurface Scale": 0.02})
    bas.cylinder(namn + "_ljus", sam, 0.011, hojd, (x, yy, z), vax, seg=16)
    lag = bpy.data.materials.get("h_laga") or bas.mat("h_laga", (1.0, 0.7, 0.3), 0.5,
                                                       **{"Emission Color": (1.0, 0.62, 0.22), "Emission Strength": 40.0})
    o = bas.svarv(namn + "_laga", sam, [(0.0, 0.0), (0.004, 0.006), (0.0035, 0.014), (0.0, 0.026)],
                  (x, yy, z + hojd + 0.004), lag, seg=12)
    o.visible_shadow = False
    lj = bpy.data.lights.new(namn, "POINT")
    lj.shadow_soft_size = 0.008
    lj.color = (1.0, 0.62, 0.30)
    lo = bpy.data.objects.new(namn, lj)
    sam.objects.link(lo)
    lo.location = (x, yy, z + hojd + 0.02)
    # Fladder: brus i styrkan, och lågan lutar lite.
    r = random.Random(hash(namn) & 0xffff)
    rutor = list(range(1, bas.N_RUTOR + 1, 2))
    fas = r.uniform(0, 10)
    v = [1.3 * (0.85 + 0.10 * math.sin(f * 0.37 + fas) + 0.06 * math.sin(f * 1.13 + fas * 2) + 0.05 * r.uniform(-1, 1))
         for f in rutor]
    R.nyckla(lj, "energy", 0, rutor, v)
    return lj


def svamplampa(sam, namn, plats, hojd=0.32):
    """En liten bordslampa med svampskärm i opalglas: varmt ljus nedåt,
    skärmen lyser själv."""
    x, yy, z = plats
    fot = bpy.data.materials.get("h_svampfot") or bas.mat("h_svampfot", (0.92, 0.90, 0.85), 0.3)
    bas.cylinder(namn + "_fot", sam, 0.065, 0.012, (x, yy, z), fot, fas=0.004)
    bas.cylinder(namn + "_stam", sam, 0.008, hojd - 0.06, (x, yy, z + 0.012), fot, seg=12)
    opal = bpy.data.materials.get("h_opal") or bas.mat("h_opal", (0.95, 0.92, 0.86), 0.35,
                                                        **{"Emission Color": (1.0, 0.74, 0.46), "Emission Strength": 5.0,
                                                           "Subsurface Weight": 0.5})
    bas.svarv(namn + "_skarm", sam, [(0.0, 0.0), (0.12, 0.0), (0.118, 0.012), (0.10, 0.045), (0.06, 0.07), (0.0, 0.078)],
              (x, yy, z + hojd - 0.05), opal, seg=48)
    lj = bpy.data.lights.new(namn, "POINT")
    lj.energy = 14
    lj.shadow_soft_size = 0.05
    lj.color = (1.0, 0.72, 0.44)
    o = bpy.data.objects.new(namn, lj)
    sam.objects.link(o)
    o.location = (x, yy, z + hojd - 0.06)
    return lj


def praktiska(sam, y):
    gl = golvlampa(sam, y, (-2.20, -0.75))
    # Sidobordets skiva: känn efter den, så att lampan och ljuset står på den.
    bpy.context.view_layer.update()
    def skiva(x, yy):
        z = yta_under(x, yy, 1.2, 1.2)
        assert z is not None and z > 0.3, ("sidobordet", x, yy, z)
        return z
    svamplampa(sam, "h_sidolampa", (1.53, -1.28, skiva(1.53, -1.28)), 0.36)
    # Ljus på tv-bänken (vänster ände) och på sidobordet.
    modell("wooden_candlestick", sam, (-0.62, 1.93, 0.455), storlek=(None, None, 0.16))
    ljus(sam, "h_ljus1", (-0.62, 1.93, 0.455 + 0.16), 0.10)
    ljus(sam, "h_ljus2", (1.42, -1.14, skiva(1.42, -1.14)), 0.08)
    print("[hemmet] sidobordets skiva:", round(skiva(1.53, -1.28), 3))
    return gl


def hallen(sam, y):
    """Hallen genom dörröppningen: kängorna bort, tofsmössan upp på en
    hatthylla i ek på norra väggen, den som syns genom dörren."""
    for o in list(bpy.data.objects):
        if o.name.startswith(("kanga", "kangskaft", "hatthylla")):
            bpy.data.objects.remove(o, do_unlink=True)
    x0 = R.HALL_X0
    ek = y.get("ek") or bas.mat("h_hallek", (0.42, 0.28, 0.16), 0.5)
    svart = bpy.data.materials.get("h_lampsvart") or bas.mat("h_lampsvart", (0.03, 0.03, 0.03), 0.35, **{"Metallic": 0.8})
    # Hyllplanet på hallens norra vägg, den som syns genom dörröppningen:
    # 70 cm brett, 24 cm djupt, med två svarta konsoler.
    z, yv = 1.62, R.Y1
    bas.lada("h_hatthylla", sam, (0.70, 0.24, 0.024), (-3.45, yv - 0.12, z), ek, fas=0.003)
    for xx in (-3.72, -3.18):
        bas.lada(f"h_hattkonsol{xx}", sam, (0.018, 0.18, 0.018), (xx, yv - 0.09, z - 0.021), svart)
        bas.lada(f"h_hattkonsol_v{xx}", sam, (0.018, 0.012, 0.15), (xx, yv - 0.006, z - 0.087), svart)
    # Krokarna på västra väggen, där halsduken och jackan hänger.
    for yy in (1.10, 1.60):
        bas.lada(f"h_hattkrok{yy}", sam, (0.06, 0.012, 0.012), (x0 + 0.04, yy, 1.775), svart)
    mossa = bpy.data.objects.get("tofsmossa")
    if mossa:
        mossa.location = (-3.38, yv - 0.13, z + 0.012)
        mossa.rotation_euler = (0.0, 0.0, 0.5)
    # Klubban, jackan och hallmattan står kvar.


# ── Byggandet ────────────────────────────────────────────────────────────────
def bygg(ljus_):
    sam = R.samling()
    for o in list(bpy.data.objects):
        bok = o.name.startswith("bok") and o.name[3:].split(".")[0].isdigit()   # inte lampans "bokstaver"
        if (o.name.startswith(BORT) or bok) and not o.name.startswith(("h_", "kudde_marke")):
            bpy.data.objects.remove(o, do_unlink=True)
    y = ytor()
    for gammal, ny in (("parkett", "golv"), ("vaggfarg", "vagg"), ("vaggfarg_tv", "vagg_tv"),
                       ("vaggfarg_kok", "vagg_kok"), ("takfarg", "tak"), ("gardin", "linne")):
        m = bpy.data.materials.get(gammal)
        if m:
            if gammal == "gardin":
                continue
            byt_material(m, y[ny])
    hem = bas.samling("hemmet")
    mobler(hem, y)
    hyllan(hem, y)
    tv_vaggen(hem, y)
    bord_och_soffa(hem, y)
    praktiska(hem, y)
    hallen(hem, y)
    import kvall_manus as K
    if getattr(K, "PERSON", False):
        personen_i_soffan()
    julen(hem, y)


def julen(sam, y):
    """Granen i hörnet vid tv:n, klädd i Björklövens färger, ljusslingan,
    adventsljusstaken i fönstret och en lykta vid fåtöljen."""
    r = random.Random(12)
    # Granen ersätter den stora krukväxten i hörnet; den står i en korg.
    for o in list(sam.objects):
        if o.name.startswith("potted_plant_02"):
            bpy.data.objects.remove(o, do_unlink=True)
    gx, gy, hojd = 2.00, 1.66, 1.62
    modell("wicker_basket_02", sam, (gx, gy, 0.0), storlek=(0.46, None, None))
    # Modellen har tre granar på rad; den största (a) blir julgranen. Tre av
    # den i samma korg, vridna mot varandra: en tät gran.
    _, _, nya = mall("fir_sapling_medium")
    a = next(o for o in nya if o.name.startswith("fir_sapling_medium_a"))
    gsam = bpy.data.collections.new("mall_julgran")
    for o in nya:
        if o is a:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            gsam.objects.link(o)
    bpy.context.view_layer.update()
    pts = [a.matrix_world @ Vector(c) for c in a.bound_box]
    mn = Vector(map(min, *pts))
    mx = Vector(map(max, *pts))
    gsam.instance_offset = ((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z)
    for i, (rot, k) in enumerate(((0.7, 1.0), (2.8, 0.94), (4.9, 0.88))):
        e = bpy.data.objects.new(f"h_gran{i}", None)
        e.instance_type = "COLLECTION"
        e.instance_collection = gsam
        sam.objects.link(e)
        e.scale = (hojd * k / (mx.z - mn.z),) * 3
        e.location = (gx, gy, 0.10)
        e.rotation_euler = (0, 0, rot)
    topp = 0.10 + hojd
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    mot_rummet = math.radians(215)
    traff = {}

    def pa_granen(z, vinkel, inat=0.015):
        """Där en stråle in mot stammen träffar barren, på höjden z; None om miss."""
        d = Vector((math.cos(vinkel), math.sin(vinkel), 0))
        start = Vector((gx, gy, z)) + d * 0.75
        if not (R.X0 < start.x < R.X1 - 0.02 and R.Y0 < start.y < R.Y1 - 0.02):
            start = Vector((gx, gy, z)) + d * 0.40
        hit, loc, _, _, ob, _ = bpy.context.scene.ray_cast(dg, start, -d, distance=0.9)
        traff[ob.name if hit else "-"] = traff.get(ob.name if hit else "-", 0) + 1
        if not hit or "fir" not in ob.name.lower() and "nurbs" not in ob.name.lower():
            return None
        return tuple(loc - d * inat)

    # Kulorna: grönt och guld, några i vitt glas. Blanka, med en tunn klarlack.
    kulor = [bas.mat("h_kula_gron", (0.02, 0.20, 0.08), 0.18, **{"Metallic": 0.85, "Coat Weight": 0.6}),
             bas.mat("h_kula_guld", (0.95, 0.70, 0.18), 0.22, **{"Metallic": 1.0}),
             bas.mat("h_kula_guld_matt", (0.85, 0.62, 0.20), 0.55, **{"Metallic": 1.0}),
             bas.mat("h_kula_vit", (0.92, 0.92, 0.90), 0.12, **{"Coat Weight": 1.0, "Subsurface Weight": 0.3})]
    krok = bas.mat("h_kula_krok", (0.75, 0.62, 0.30), 0.3, **{"Metallic": 1.0})
    nk = 0
    for _ in range(400):
        if nk >= 40:
            break
        z = 0.10 + hojd * (0.22 + 0.68 * r.random() ** 1.2)
        v = mot_rummet + r.uniform(-1.9, 1.9)
        rk = r.choice((0.026, 0.030, 0.034, 0.040)) * (1.15 - 0.45 * (z - 0.1) / hojd)
        p = pa_granen(z, v, inat=rk * 0.6)
        if p is None:
            continue
        x, yy, zz = p
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=16, radius=rk)
        k = bas.objekt(f"h_kula{nk}", bas.mesh_fran_bm(f"h_kula{nk}", bm), sam, r.choice(kulor), (x, yy, zz - rk))
        for pg in k.data.polygons:
            pg.use_smooth = True
        bas.cylinder(f"h_kula{nk}_hatt", sam, rk * 0.22, rk * 0.25, (x, yy, zz - 0.02 * rk), krok, seg=10)
        nk += 1
    # Ljusslingan: små varma lampor i en spiral runt granen, i barren.
    slinga = bas.mat("h_slinga", (1.0, 0.85, 0.6), 0.4, **{"Emission Color": (1.0, 0.70, 0.38),
                                                          "Emission Strength": 28.0})
    n = 260
    j = 0
    for i in range(n):
        f = i / n
        v = f * 2 * math.pi * 7.0 + 0.4
        p = pa_granen(0.10 + hojd * (0.18 + 0.78 * f), v, inat=0.03)
        if p is None:
            continue
        o = bas.cylinder(f"h_slinga{j}", sam, 0.0035, 0.009, p, slinga, seg=8, r2=0.002)
        o.visible_shadow = False
        j += 1
    print("[hemmet] granen:", nk, "kulor,", j, "lampor", traff)
    lj = bpy.data.lights.new("h_granljus", "POINT")
    lj.energy = 6.0
    lj.color = (1.0, 0.68, 0.38)
    lj.shadow_soft_size = 0.35
    lo = bpy.data.objects.new("h_granljus", lj)
    sam.objects.link(lo)
    lo.location = (gx - 0.10, gy - 0.12, 0.10 + 0.55 * hojd)
    # Stjärnan i toppen, i guld.
    bas.stjarna("h_granstjarna", sam, 0.075, 0.030, 5, 0.022, (gx, gy, topp + 0.05),
                bas.mat("h_granstjarna", (0.95, 0.72, 0.20), 0.25, **{"Metallic": 1.0}), rot=(math.pi / 2, 0, math.radians(215)))
    # Adventsljusstaken i vardagsrumsfönstret, till höger om fönsterlampan.
    sk = bpy.data.materials.get("fl_skarm")
    fs.ljusstake("h_ljusstake", sam, (R.FONSTER[1] - 0.42, R.Y0 + 0.08, R.FONSTER[2]),
                 bas.mat("h_ljusstake", (0.90, 0.88, 0.84), 0.45), sk)
    lj = bpy.data.lights.new("h_ljusstake_sken", "POINT")
    lj.energy = 3.0
    lj.color = (1.0, 0.72, 0.42)
    lj.shadow_soft_size = 0.12
    lo = bpy.data.objects.new("h_ljusstake_sken", lj)
    sam.objects.link(lo)
    lo.location = (R.FONSTER[1] - 0.42, R.Y0 + 0.16, R.FONSTER[2] + 0.17)
    # Lyktan på golvet vid fåtöljen, med ett tänt ljus i.
    modell("Lantern_01", sam, (-1.10, -1.82, 0.0), rot=0.5, storlek=(None, None, 0.42))
    ljus(sam, "h_lyktljus", (-1.10, -1.82, 0.045), hojd=0.09)


def personen_i_soffan():
    """Den som tittar: i soffan, framför sittdynan (personen.py)."""
    import kvall_manus as K
    import personen
    bpy.context.view_layer.update()
    z = yta_under(personen.PLATS_X, -1.10, 1.0, 1.0) or 0.45
    print("[hemmet] sittdynan på", round(z, 3))
    personen.bygg(bas.samling("personen"), K, z)


def efter_belysning(ljus_):
    """Rummets egna lampor efter scen.belysning: köket lyser dovt och varmt,
    som när någon bara tänt bänkbelysningen."""
    kok, bank = ljus_["kok"], ljus_["bank"]
    for lj, e, f in ((kok, 6.0, (1.0, 0.76, 0.52)), (bank, 12.0, (1.0, 0.72, 0.46))):
        lj.animation_data_clear()
        lj.energy = e
        lj.color = f


def ljusurval():
    pass


def kompositor(res):
    pass


def rendering(q):
    sc = bpy.context.scene
    sc.cycles.diffuse_bounces = 4
    sc.cycles.use_light_tree = True
