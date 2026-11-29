"""
Utsidan: lamellhuset i fyra våningar, gården med björkar, parkeringen med
insnöade bilar, gatan, gatlyktorna, huset mitt emot och snöfallet.

Fasaden ligger på y = −2,45 och vetter mot söder (−y). Marken ligger på
z = −3,1. Vår lägenhet är våning 2, och dess två fönster (vardagsrummet och
köket) är riktiga: bakom dem står rummet som rummet.py bygger. Bakom alla
andra fönster finns en grund låda med en upplyst bakvägg — en lägenhet sedd
från gatan.
"""

import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import bas
import fansaker as fs
import rummet
from bas import M

MARK = -3.1
VANING_H = 3.0
FASAD_Y = rummet.FASAD_UT
KOLUMNER = 8
KOL_AVSTAND = 4.3


def kolumn_x(c):
    return -0.3 + (c - 3) * KOL_AVSTAND


def vaning_z(v):
    """Golvet på våning v (1–4) i rummets koordinater."""
    return (v - 2) * VANING_H


HUS_X0 = kolumn_x(0) - 2.4
HUS_X1 = kolumn_x(KOLUMNER - 1) + 2.4
HUS_TOPP = vaning_z(4) + VANING_H - 0.2


def fonster_ruta(v, c):
    """(x0, x1, z0, z1) för fönstret i våning v, kolumn c."""
    if v == 2 and c == 3:
        return rummet.FONSTER
    if v == 2 and c == 4:
        return rummet.KOKSFONSTER
    x = kolumn_x(c)
    z = vaning_z(v)
    return (x - 0.7, x + 0.7, z + 0.80, z + 2.20)


def samling():
    return bas.samling("ute")


# ── Material ─────────────────────────────────────────────────────────────────
def puts():
    """Ljust gulputsad fasad, lite smutsig nedtill och under fönstren."""
    m = bas.mat("puts", (0.85, 0.79, 0.65), 0.92)
    b = bas.bsdf(m)
    k = bas.nod(m, "ShaderNodeTexCoord")
    n = bas.nod(m, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 0.6
    n.inputs["Detail"].default_value = 6
    bas.koppla(m, k.outputs["Object"], n.inputs["Vector"])
    cr = bas.nod(m, "ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = bas.srgb((0.74, 0.68, 0.56))
    cr.color_ramp.elements[1].color = bas.srgb((0.89, 0.83, 0.69))
    bas.koppla(m, n.outputs["Fac"], cr.inputs["Fac"])
    bas.koppla(m, cr.outputs["Color"], b.inputs["Base Color"])
    f = bas.nod(m, "ShaderNodeTexNoise")
    f.inputs["Scale"].default_value = 220
    bp = bas.nod(m, "ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.35
    bas.koppla(m, f.outputs["Fac"], bp.inputs["Height"])
    bas.koppla(m, bp.outputs["Normal"], b.inputs["Normal"])
    return m


def sno_material(namn="sno", farg=(0.93, 0.95, 1.0), grov=0.55):
    m = bas.mat(namn, farg, grov, **{"Subsurface Weight": 0.6, "Subsurface Radius": (0.9, 0.95, 1.0),
                                     "Subsurface Scale": 0.03, "Specular IOR Level": 0.4})
    n = bas.nod(m, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 40
    n.inputs["Detail"].default_value = 8
    bp = bas.nod(m, "ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.25
    bas.koppla(m, n.outputs["Fac"], bp.inputs["Height"])
    # Glitter: små, skarpa speglingar i kristallerna.
    v = bas.nod(m, "ShaderNodeTexVoronoi")
    v.inputs["Scale"].default_value = 900
    bp2 = bas.nod(m, "ShaderNodeBump")
    bp2.inputs["Strength"].default_value = 0.6
    bas.koppla(m, v.outputs["Distance"], bp2.inputs["Height"])
    bas.koppla(m, bp.outputs["Normal"], bp2.inputs["Normal"])
    bas.koppla(m, bp2.outputs["Normal"], bas.bsdf(m).inputs["Normal"])
    return m


def sno_ovanpa(m, tjocklek=0.75):
    """Lägger snö på uppåtvända ytor i ett material: allt med normalen uppåt
    blir vitt."""
    nt = m.node_tree
    b = bas.bsdf(m)
    ut = nt.nodes["Material Output"]
    sno = nt.nodes.new("ShaderNodeBsdfPrincipled")
    sno.inputs["Base Color"].default_value = (0.86, 0.9, 0.97, 1)
    sno.inputs["Roughness"].default_value = 0.6
    sno.inputs["Subsurface Weight"].default_value = 0.4
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep.inputs[0])
    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.inputs["From Min"].default_value = tjocklek
    rm.inputs["From Max"].default_value = tjocklek + 0.1
    nt.links.new(sep.outputs["Z"], rm.inputs["Value"])
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(rm.outputs["Result"], mx.inputs[0])
    nt.links.new(b.outputs[0], mx.inputs[1])
    nt.links.new(sno.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], ut.inputs["Surface"])
    return m


# ── Fasaden ──────────────────────────────────────────────────────────────────
def fasad(sam):
    m_puts = puts()
    m_inne = bas.mat("vaggfarg_fasad_inne", (0.90, 0.89, 0.86), 0.85)
    m_sockel = bas.mat("sockel", (0.28, 0.28, 0.29), 0.9)
    tjock = FASAD_Y - rummet.Y0       # negativ: fasaden går från −2,1 ut till −2,45
    mitt_y = (FASAD_Y + rummet.Y0) / 2
    for v in range(1, 5):
        oppn = [(x0, x1, z0, z1) for c in range(KOLUMNER) for (x0, x1, z0, z1) in [fonster_ruta(v, c)]]
        z0 = MARK if v == 1 else vaning_z(v)
        z1 = vaning_z(v) + VANING_H
        bitar = rummet.vagg(f"fasad_v{v}", sam, "x", mitt_y, abs(tjock), HUS_X0, HUS_X1, z0, z1, oppn,
                            m_puts, m_inne)
        for o in bitar:
            # Insidan (ytorna mot +y) i rummets väggfärg.
            for p in o.data.polygons:
                if p.normal.y > 0.5:
                    p.material_index = 1
    sno_ovanpa(m_puts, 0.8)
    # Sockeln, takfoten, gavlarna och taket.
    bas.lada("sockel", sam, (HUS_X1 - HUS_X0 + 0.1, 0.40, 0.7), ((HUS_X0 + HUS_X1) / 2, FASAD_Y + 0.15, MARK + 0.35), m_sockel)
    bas.lada("takfot", sam, (HUS_X1 - HUS_X0 + 0.6, 0.6, 0.25), ((HUS_X0 + HUS_X1) / 2, FASAD_Y - 0.15, HUS_TOPP + 0.12),
             bas.mat("takfot", (0.3, 0.22, 0.18), 0.7))
    # Taket reser sig bakåt från takfoten mot nocken mitt på huset; från gatan
    # syns bara snökanten. Lutar det åt andra hållet blir undersidan ett vitt
    # band ovanför översta våningen.
    tak = bas.lada("tak", sam, (HUS_X1 - HUS_X0 + 0.6, 7.0, 0.2), ((HUS_X0 + HUS_X1) / 2, FASAD_Y + 2.9, HUS_TOPP + 1.30),
                   sno_material("taksno"))
    tak.rotation_euler = (0.30, 0, 0)
    for x in (HUS_X0, HUS_X1):
        bas.lada(f"gavel{x}", sam, (0.3, 12.0, HUS_TOPP - MARK), (x, FASAD_Y + 6.0, (HUS_TOPP + MARK) / 2), m_puts)
    # Bjälklag mellan våningarna, så att lådorna bakom fönstren inte syns
    # genom varandra.
    for v in range(1, 5):
        bas.lada(f"bjalklag{v}", sam, (HUS_X1 - HUS_X0, 12.0, 0.25), ((HUS_X0 + HUS_X1) / 2, FASAD_Y + 6.2, vaning_z(v) - 0.12 - 0.13),
                 m_inne) if v != 2 else None
    # Fönsterblecken under varje fönster, med snö.
    bleck = sno_ovanpa(bas.mat("fonsterbleck", (0.25, 0.25, 0.26), 0.4, **{"Metallic": 0.6}), 0.6)
    snom = sno_material()
    for v in range(1, 5):
        for c in range(KOLUMNER):
            x0, x1, z0, z1 = fonster_ruta(v, c)
            bas.lada(f"bleck_{v}_{c}", sam, (x1 - x0 + 0.08, 0.14, 0.02), ((x0 + x1) / 2, FASAD_Y - 0.06, z0 - 0.01), bleck)
            s = bas.lada(f"bleck_sno_{v}_{c}", sam, (x1 - x0 + 0.02, 0.10, 0.035), ((x0 + x1) / 2, FASAD_Y - 0.06, z0 + 0.012),
                         snom, fas=0.015)
            bas.subdiv(s, 1)
    return m_puts


def falska_rum(sam, medel_img, n_rutor):
    """Lådor bakom alla fönster utom våra: en upplyst bakvägg, gardiner, en
    adventsstjärna, ljusstake eller fönsterlampa. Grannarna med LövGlöd blinkar med samma ljusspår, förskjutet
    med deras tv-fördröjning."""
    r = random.Random(1970)
    fm = rummet.material()
    stake_m = bas.mat("grann_ljusstake", (0.90, 0.88, 0.84), 0.5)
    grannar = {(g["vaning"], g["fonster"]): g for g in M.GRANNAR}
    lampor = []
    for v in range(1, 5):
        for c in range(KOLUMNER):
            if v == 2 and c in (3, 4):
                continue
            x0, x1, z0, z1 = fonster_ruta(v, c)
            rummet.fonster(sam, fm, x0, x1, z0, z1, namn=f"f_{v}_{c}")
            xm = (x0 + x1) / 2
            fz = vaning_z(v)
            g = grannar.get((v, c))
            mt = rum_material(f"rum_{v}_{c}", r, medel_img, n_rutor, g)
            # Bakväggen, golvet, taket och sidorna.
            bak = bas.plan(f"rum_{v}_{c}_bak", sam, 3.2, 2.6, (xm, rummet.Y0 + 2.6, fz + 1.3), material=mt)
            for nm, s, p in (("golv", (3.2, 2.6, 0.02), (xm, rummet.Y0 + 1.3, fz)),
                             ("tak", (3.2, 2.6, 0.02), (xm, rummet.Y0 + 1.3, fz + 2.6)),
                             ("v", (0.02, 2.6, 2.6), (xm - 1.6, rummet.Y0 + 1.3, fz + 1.3)),
                             ("h", (0.02, 2.6, 2.6), (xm + 1.6, rummet.Y0 + 1.3, fz + 1.3))):
                bas.lada(f"rum_{v}_{c}_{nm}", sam, s, p, mt if nm != "golv" else fm["golv"])
            # Gardiner: tunna plan i fönstrets kanter.
            for side in (-1, 1):
                gp = bas.plan(f"rum_{v}_{c}_gardin{side}", sam, 0.40, z1 - z0 + 0.3,
                              (xm + side * ((x1 - x0) / 2 - 0.1), rummet.Y0 + 0.12, (z0 + z1) / 2 + 0.1),
                              material=fm["gardin"])
            # Fönsterlampan — de flesta svenska fönster har en i mellandagarna.
            # Mellan jul och trettonhelgen: adventsstjärnor och ljusstakar.
            val = r.random()
            if val < 0.40:
                ljusm = fonsterlampa_material(f"fl_{v}_{c}", r)
                for d in fs.ljusstake(f"rum_{v}_{c}_ljusstake", sam,
                                      (xm + r.uniform(-0.2, 0.2), rummet.Y0 + 0.08, z0 + 0.01),
                                      stake_m, ljusm):
                    lampor.append(d)
            elif val < 0.75:
                ljusm = fonsterlampa_material(f"fl_{v}_{c}", r)
                fs_stj = bas.stjarna(f"rum_{v}_{c}_stjarna", sam, 0.16, 0.07, 8, 0.07,
                                     (xm + r.uniform(-0.15, 0.15), rummet.Y0 + 0.12, z1 - 0.45), ljusm)
                lampor.append(fs_stj)
            elif val < 0.92:
                fl = bas.cylinder(f"rum_{v}_{c}_fl", sam, 0.08, 0.13, (xm + r.uniform(-0.3, 0.3), rummet.Y0 + 0.08, z0 + 0.18),
                                  fonsterlampa_material(f"fl_{v}_{c}", r), r2=0.055, lock=False)
                lampor.append(fl)
    return lampor


def tande_tider(r):
    """När lampan i ett grannfönster lyser: [(från h, till h), ...]."""
    morgon = (r.uniform(6.0, 7.2), r.uniform(8.6, 10.4)) if r.random() < 0.55 else None
    kvall = (r.uniform(13.4, 16.5), r.uniform(22.0, 25.5)) if r.random() < 0.85 else None
    return [p for p in (morgon, kvall) if p]


def rum_material(namn, r, medel_img, n_rutor, granne):
    """Ett grannrums bakvägg. Varmt eller kallt lampsken, styrka efter tid på
    dygnet; hos en granne med LövGlöd dessutom lampans ljus i grönt och guld."""
    farg = r.choice([(1.0, 0.72, 0.45), (1.0, 0.80, 0.55), (1.0, 0.68, 0.40), (0.85, 0.88, 1.0)])
    vagg = r.choice([(0.85, 0.82, 0.76), (0.70, 0.75, 0.72), (0.80, 0.70, 0.62)])
    m = bas.mat(namn, vagg, 0.9, **{"Emission Color": farg})
    b = bas.bsdf(m)
    # Ljusstyrkan över filmen.
    tider = tande_tider(r) if granne is None else [(6.5, 9.8), (13.6, 26.0)]
    st = bas.nod(m, "ShaderNodeValue")
    st.name = "styrka"
    ut = st.outputs[0]
    forra = None
    for f in range(1, bas.N_RUTOR + 1):
        h = bas.klockslag((f - 1) / bas.FPS)
        if h < 5:
            h += 24
        v = 0.0
        for a, bb in tider:
            if a <= h <= bb:
                v = 1.2
        if v != forra:
            ut.default_value = v
            ut.keyframe_insert("default_value", frame=f)
            forra = v
    for fc in bas.fcurves(m.node_tree):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"
    # Lite variation över väggen: en tavla, en lampa i hörnet.
    n = bas.nod(m, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 1.5
    rm = bas.nod(m, "ShaderNodeMapRange")
    rm.inputs["To Min"].default_value = 0.4
    rm.inputs["To Max"].default_value = 1.4
    bas.koppla(m, n.outputs["Fac"], rm.inputs["Value"])
    mul = bas.nod(m, "ShaderNodeMath", operation="MULTIPLY")
    bas.koppla(m, ut, mul.inputs[0])
    bas.koppla(m, rm.outputs["Result"], mul.inputs[1])
    if granne is None:
        bas.koppla(m, mul.outputs[0], b.inputs["Emission Strength"])
        return m
    # Grannens LövGlöd: lampans medelfärg ur ljusspåret, förskjuten.
    rad = bas.nod(m, "ShaderNodeValue")
    off = granne["fordrojning_s"] * bas.FPS / n_rutor
    rad.outputs[0].default_value = 0.5 / n_rutor - off
    rad.outputs[0].keyframe_insert("default_value", frame=1)
    rad.outputs[0].default_value = (n_rutor - 0.5) / n_rutor - off
    rad.outputs[0].keyframe_insert("default_value", frame=n_rutor)
    for fc in bas.fcurves(m.node_tree):
        if "rad" in fc.data_path or fc.data_path.endswith("]"):
            pass
    for fc in bas.fcurves(m.node_tree):
        if len(fc.keyframe_points) == 2:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
    xyz = bas.nod(m, "ShaderNodeCombineXYZ")
    xyz.inputs["X"].default_value = 0.5
    bas.koppla(m, rad.outputs[0], xyz.inputs["Y"])
    t = bas.nod(m, "ShaderNodeTexImage", image=medel_img)
    t.interpolation = "Closest"
    t.extension = "EXTEND"
    bas.koppla(m, xyz.outputs["Vector"], t.inputs["Vector"])
    # Lampans ljus lyser upp väggen nära fönstret starkt.
    lamp = bas.nod(m, "ShaderNodeMix", data_type="RGBA")
    lamp.blend_type = "MULTIPLY"
    lamp.inputs["Factor"].default_value = 1.0
    lamp.clamp_result = False
    bas.koppla(m, t.outputs["Color"], lamp.inputs["A"])
    lamp.inputs["B"].default_value = (10.0, 10.0, 10.0, 1.0)
    summa = bas.nod(m, "ShaderNodeMix", data_type="RGBA")
    summa.blend_type = "ADD"
    summa.inputs["Factor"].default_value = 1.0
    summa.clamp_result = False
    grund = bas.nod(m, "ShaderNodeMix", data_type="RGBA")
    grund.blend_type = "MULTIPLY"
    grund.inputs["Factor"].default_value = 1.0
    grund.clamp_result = False
    grund.inputs["A"].default_value = bas.srgb(farg)
    kom = bas.nod(m, "ShaderNodeCombineColor")
    for k in ("Red", "Green", "Blue"):
        bas.koppla(m, mul.outputs[0], kom.inputs[k])
    bas.koppla(m, kom.outputs["Color"], grund.inputs["B"])
    bas.koppla(m, grund.outputs["Result"], summa.inputs["A"])
    bas.koppla(m, lamp.outputs["Result"], summa.inputs["B"])
    bas.koppla(m, summa.outputs["Result"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 0.5
    # Dämpa grundljuset: lampan ska synas, ett tänt rum ska inte bränna ut den.
    mul.inputs[1].default_value = 1.0
    return m


def fonsterlampa_material(namn, r):
    m = bas.mat(namn, (0.95, 0.9, 0.8), 0.8, **{"Emission Color": (1.0, 0.75, 0.45)})
    m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0.0
    st = m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    forra = None
    tider = [(6.5, 10.0), (13.5, 26.0)]
    for f in range(1, bas.N_RUTOR + 1):
        h = bas.klockslag((f - 1) / bas.FPS)
        if h < 5:
            h += 24
        v = 6.0 if any(a <= h <= b for a, b in tider) else 0.0
        if v != forra:
            st.default_value = v
            st.keyframe_insert("default_value", frame=f)
            forra = v
    for fc in bas.fcurves(m.node_tree):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"
    return m


def balkonger(sam):
    """Balkonger i några kolumner: betongplatta, räcke av korrugerad plåt."""
    betong = sno_ovanpa(bas.mat("betong", (0.6, 0.6, 0.58), 0.85), 0.7)
    plat = bas.mat("balkongplat", (0.30, 0.38, 0.33), 0.5, **{"Metallic": 0.4})
    for c in (1, 6):
        x = kolumn_x(c) + 0.0
        for v in (2, 3, 4):
            z = vaning_z(v)
            bas.lada(f"balkong_{v}_{c}", sam, (2.8, 1.4, 0.16), (x, FASAD_Y - 0.7, z - 0.08), betong)
            bas.lada(f"balkongracke_{v}_{c}", sam, (2.8, 0.03, 1.0), (x, FASAD_Y - 1.39, z + 0.5), plat)
            for s in (-1, 1):
                bas.lada(f"balkongsida_{v}_{c}_{s}", sam, (0.03, 1.4, 1.0), (x + s * 1.39, FASAD_Y - 0.7, z + 0.5), plat)
            snolager = bas.lada(f"balkongsno_{v}_{c}", sam, (2.7, 1.3, 0.08), (x, FASAD_Y - 0.72, z + 0.04),
                                sno_material(), fas=0.03)
            bas.subdiv(snolager, 1)


def vart_racke(sam):
    """Fransk balkong framför vårt fönster, med banderollen VI ÄR TILLBAKA."""
    import fansaker as fs
    x0, x1, z0, _ = rummet.FONSTER
    metall = sno_ovanpa(bas.mat("racke", (0.12, 0.12, 0.13), 0.4, **{"Metallic": 0.8}), 0.6)
    y = FASAD_Y - 0.10
    bas.lada("racke_topp", sam, (x1 - x0 + 0.2, 0.03, 0.03), ((x0 + x1) / 2, y, z0 + 0.25), metall)
    bas.lada("racke_botten", sam, (x1 - x0 + 0.2, 0.03, 0.02), ((x0 + x1) / 2, y, z0 - 0.15), metall)
    for i in range(int((x1 - x0 + 0.2) / 0.11) + 1):
        bas.cylinder(f"racke_spjala{i}", sam, 0.007, 0.40, (x0 - 0.1 + i * 0.11, y, z0 - 0.15), metall, seg=8)
    img = bas.bild("banderoll", fs.banderoll_bild())
    m = fs.tygmaterial("banderoll", img, glans=0.3, ludd=0.2)
    bm = bmesh.new()
    nu, nz = 8, 16
    b, h = 0.60, 1.20
    uv = bm.loops.layers.uv.new("UVMap")
    ver = [[bm.verts.new((-b / 2 + b * j / nu, -0.03 * math.sin(math.pi * k / nz) - 0.015 * math.sin(j * 1.7 + k * 0.8),
                          -h * k / nz)) for j in range(nu + 1)] for k in range(nz + 1)]
    for k in range(nz):
        for j in range(nu):
            f = bm.faces.new((ver[k][j], ver[k + 1][j], ver[k + 1][j + 1], ver[k][j + 1]))
            for lp, (kk, jj) in zip(f.loops, ((k, j), (k + 1, j), (k + 1, j + 1), (k, j + 1))):
                lp[uv].uv = (jj / nu, 1 - kk / nz)
    o = bas.objekt("banderoll", bas.mesh_fran_bm("banderoll", bm), sam, m, ((x0 + x1) / 2 + 0.25, y - 0.03, z0 + 0.25))
    for p in o.data.polygons:
        p.use_smooth = True
    s = o.modifiers.new("tjocklek", "SOLIDIFY")
    s.thickness = 0.003


# ── Marken ───────────────────────────────────────────────────────────────────
def marken(sam):
    snom = sno_material("marksno")
    # Stor snöplan med mjuka drivor; gången och gatan är egna ytor ovanpå.
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=160, y_segments=120, size=1)
    bmesh.ops.scale(bm, vec=(70, 50, 1), verts=bm.verts)
    o = bas.objekt("mark", bas.mesh_fran_bm("mark", bm), sam, snom, (2, -24, MARK))
    for p in o.data.polygons:
        p.use_smooth = True
    d = o.modifiers.new("drivor", "DISPLACE")
    tx = bpy.data.textures.new("drivor", "CLOUDS")
    tx.noise_scale = 3.5
    d.texture = tx
    d.strength = 0.25
    d.mid_level = 0.3
    # Gången längs huset (skottad, packad snö), gatan med hjulspår.
    gang = bas.mat("gangvag", (0.62, 0.64, 0.68), 0.6, **{"Subsurface Weight": 0.2})
    bas.lada("gang", sam, (HUS_X1 - HUS_X0 + 6, 2.0, 0.06), (2, FASAD_Y - 1.4, MARK + 0.01), gang)
    gata = gatmaterial()
    g = bas.lada("gata", sam, (90, 7.0, 0.1), (2, -14.5, MARK - 0.02), gata)
    uv = g.data.uv_layers.new(name="UVMap")
    for lp in g.data.loops:
        co = g.data.vertices[lp.vertex_index].co
        uv.data[lp.index].uv = (co.x / 90 + 0.5, co.y / 7 + 0.5)
    # Plogvallar längs gatan.
    for i, y in enumerate((-10.9, -18.1)):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.7, radius2=0.7, depth=90)
        v = bas.objekt(f"plogvall{i}", bas.mesh_fran_bm("plogvall", bm), sam, snom, (2, y, MARK), (0, math.pi / 2, 0))
        v.scale = (0.55, 1, 1)
        for p in v.data.polygons:
            p.use_smooth = True
        dd = v.modifiers.new("klumpar", "DISPLACE")
        dd.texture = tx
        dd.strength = 0.3
    # Huset mitt emot, på andra sidan gatan.
    mittemot(sam)


def gatmaterial():
    m = bas.mat("gata", (0.30, 0.31, 0.33), 0.5)
    k = bas.nod(m, "ShaderNodeTexCoord")
    sep = bas.nod(m, "ShaderNodeSeparateXYZ")
    bas.koppla(m, k.outputs["UV"], sep.inputs[0])
    # Hjulspåren: mörka band längs gatan, snömodd emellan.
    w = bas.nod(m, "ShaderNodeTexWave")
    w.wave_type = "BANDS"
    w.bands_direction = "Y"
    w.inputs["Scale"].default_value = 2.0
    w.inputs["Distortion"].default_value = 1.0
    bas.koppla(m, k.outputs["UV"], w.inputs["Vector"])
    n = bas.nod(m, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 8
    bas.koppla(m, k.outputs["Object"], n.inputs["Vector"])
    mx = bas.nod(m, "ShaderNodeMath", operation="MULTIPLY")
    bas.koppla(m, w.outputs["Fac"], mx.inputs[0])
    bas.koppla(m, n.outputs["Fac"], mx.inputs[1])
    cr = bas.nod(m, "ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.25
    cr.color_ramp.elements[0].color = bas.srgb((0.16, 0.16, 0.17))
    cr.color_ramp.elements[1].position = 0.45
    cr.color_ramp.elements[1].color = bas.srgb((0.80, 0.82, 0.86))
    bas.koppla(m, mx.outputs[0], cr.inputs["Fac"])
    bas.koppla(m, cr.outputs["Color"], bas.bsdf(m).inputs["Base Color"])
    rr = bas.nod(m, "ShaderNodeMapRange")
    rr.inputs["To Min"].default_value = 0.15
    rr.inputs["To Max"].default_value = 0.6
    bas.koppla(m, mx.outputs[0], rr.inputs["Value"])
    bas.koppla(m, rr.outputs["Result"], bas.bsdf(m).inputs["Roughness"])
    return m


def mittemot(sam):
    """Ett enklare hus på andra sidan gatan, för det som syns genom vårt
    fönster och för speglingarna. Fönstren är en bild."""
    w, h = 2048, 512
    img = bas.yta(w, h, (0.55, 0.40, 0.32))
    r = np.random.default_rng(8)
    for v in range(4):
        for c in range(16):
            x = int((c + 0.5) * w / 16 - 30)
            y = int(h - (v + 0.55) * h / 4.3 - 40)
            tand = r.random() < 0.6
            farg = (1.0, 0.75, 0.45) if tand else (0.05, 0.06, 0.08)
            img[y:y + 70, x:x + 60, :3] = farg
            img[y:y + 70, x + 28:x + 32, :3] = (0.9, 0.9, 0.88)
    emis = np.zeros_like(img)
    m = bas.bildmaterial("mittemot", bas.bild("mittemot", img), 0.8, emission=0.0)
    b = bas.bsdf(m)
    # Bara de tända fönstren lyser — och bara på kvällen.
    t = [n for n in m.node_tree.nodes if n.type == "TEX_IMAGE"][0]
    sep = bas.nod(m, "ShaderNodeSeparateColor")
    bas.koppla(m, t.outputs["Color"], sep.inputs["Color"])
    rm = bas.nod(m, "ShaderNodeMapRange")
    rm.inputs["From Min"].default_value = 0.9
    rm.inputs["From Max"].default_value = 1.0
    rm.inputs["To Max"].default_value = 2.0
    bas.koppla(m, sep.outputs["Red"], rm.inputs["Value"])
    bas.koppla(m, t.outputs["Color"], b.inputs["Emission Color"])
    bas.koppla(m, rm.outputs["Result"], b.inputs["Emission Strength"])
    # Långt bort och lågt: solen står bara 8,7° upp mitt på dagen, och ett
    # högt hus mitt emot skulle skugga hela vår våning hela dagen.
    # Lågt och långt bort: solen står bara 2,9° upp i slutet av december och
    # får inte skymmas.
    o = bas.plan("mittemot", sam, 120, 6, (2, -78, MARK + 3.0), (0, 0, math.pi), m)


# ── Björkarna ────────────────────────────────────────────────────────────────
def bjorkmaterial():
    """Vit näver med svarta tvärgående fläckar, mörkare nedtill."""
    m = bas.mat("naver", (0.88, 0.87, 0.84), 0.7)
    b = bas.bsdf(m)
    k = bas.nod(m, "ShaderNodeTexCoord")
    mp = bas.nod(m, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (5.0, 5.0, 0.9)
    bas.koppla(m, k.outputs["Object"], mp.inputs["Vector"])
    n = bas.nod(m, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 6.0
    n.inputs["Detail"].default_value = 3
    bas.koppla(m, mp.outputs["Vector"], n.inputs["Vector"])
    cr = bas.nod(m, "ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.30
    cr.color_ramp.elements[0].color = (0.02, 0.02, 0.02, 1)
    cr.color_ramp.elements[1].position = 0.36
    cr.color_ramp.elements[1].color = bas.srgb((0.88, 0.87, 0.84))
    bas.koppla(m, n.outputs["Fac"], cr.inputs["Fac"])
    # Tunna grenar och kvistar är mörka: rödbruna.
    attr = bas.nod(m, "ShaderNodeAttribute")
    attr.attribute_name = "morkhet"
    mix = bas.nod(m, "ShaderNodeMix", data_type="RGBA")
    bas.koppla(m, attr.outputs["Fac"], mix.inputs["Factor"])
    bas.koppla(m, cr.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = bas.srgb((0.16, 0.10, 0.08))
    bas.koppla(m, mix.outputs["Result"], b.inputs["Base Color"])
    return m


def bjork(namn, sam, bas_pos, hojd, seed, material):
    """En hängbjörk som kurvor: stam, grenar och hängande kvistar. Varje gren
    är en kurva med radie längs punkterna."""
    r = random.Random(seed)
    kurvor = []        # (punkter [(x,y,z)], radier, mörkhet)

    def gren(start, riktning, langd, radie, niva):
        pts, rad = [], []
        p = Vector(start)
        d = Vector(riktning).normalized()
        n = max(3, int(langd / 0.25))
        for i in range(n + 1):
            t = i / n
            pts.append(p.copy())
            rad.append(radie * (1 - 0.85 * t) + (0.0008 if niva >= 3 else 0.002))
            # Böj: stammen står rak med en liten krokighet; grenarna reser sig
            # och böjer ut i en båge mot spetsen; skotten går ut och lite ner;
            # kvistarna hänger rakt ner. På avstånd blir kvistarna ett fint
            # rödbrunt dis, som en hängbjörk på vintern — inte enstaka trådar.
            if niva >= 3:
                d = (d + Vector((r.uniform(-0.05, 0.05), r.uniform(-0.05, 0.05), -0.5))).normalized()
            elif niva == 2:
                d = (d + Vector((r.uniform(-0.08, 0.08), r.uniform(-0.08, 0.08), -0.12))).normalized()
            elif niva == 1:
                d = (d + Vector((r.uniform(-0.06, 0.06), r.uniform(-0.06, 0.06), 0.10 - 0.28 * t))).normalized()
            else:
                d = (d + Vector((r.uniform(-0.03, 0.03), r.uniform(-0.03, 0.03), 0.30))).normalized()
            p = p + d * (langd / n)
        kurvor.append((pts, rad, min(1.0, niva / 2)))
        if niva >= 3:
            return
        antal = {0: 34, 1: 7, 2: 8}[niva]
        for k in range(antal):
            t = r.uniform({0: 0.28, 1: 0.2, 2: 0.1}[niva], 0.97)
            i = min(len(pts) - 1, int(t * (len(pts) - 1)))
            vinkel = r.uniform(0, 2 * math.pi)
            if niva == 0:
                # De nedre grenarna står ut, de övre reser sig.
                ny = Vector((math.cos(vinkel), math.sin(vinkel), 0.4 + 1.8 * t + r.uniform(-0.2, 0.2)))
                gren(pts[i], ny, hojd * r.uniform(0.18, 0.30) * (1.15 - t), rad[i] * 0.45, 1)
            elif niva == 1:
                ny = Vector((math.cos(vinkel), math.sin(vinkel), -0.2)) * 0.7 + d * 0.5
                gren(pts[i], ny, r.uniform(0.5, 1.2), rad[i] * 0.35, 2)
            else:
                ny = Vector((math.cos(vinkel) * 0.15, math.sin(vinkel) * 0.15, -1))
                gren(pts[i], ny, r.uniform(0.3, 0.9), 0.0015, 3)

    # Stammen, rak med lite krokighet.
    gren(bas_pos, (r.uniform(-0.02, 0.02), r.uniform(-0.02, 0.02), 1), hojd, 0.16, 0)
    cu = bpy.data.hair_curves.new(namn)
    cu.add_curves([len(k[0]) for k in kurvor])
    pos = [c for k in kurvor for p in k[0] for c in p]
    cu.position_data.foreach_set("vector", pos)
    rad = cu.attributes.get("radius") or cu.attributes.new("radius", "FLOAT", "POINT")
    rad.data.foreach_set("value", [x for k in kurvor for x in k[1]])
    mk = cu.attributes.new("morkhet", "FLOAT", "POINT")
    mk.data.foreach_set("value", [k[2] for k in kurvor for _ in k[0]])
    cu.materials.append(material)
    o = bpy.data.objects.new(namn, cu)
    sam.objects.link(o)
    return o


def bjorkar(sam):
    m = bjorkmaterial()
    platser = [(-7.2, -6.0, 11.5), (3.2, -7.4, 12.5), (8.5, -5.6, 10.5), (-13.0, -7.0, 12.0), (13.5, -6.8, 11.0),
               (-4.0, -21.0, 10.0), (6.0, -22.5, 11.5), (-11.0, -23.0, 9.5)]
    for i, (x, y, h) in enumerate(platser):
        bjork(f"bjork{i}", sam, (x, y, MARK), h, 100 + i, m)


# ── Bilarna och gatlyktorna ──────────────────────────────────────────────────
def bilar(sam):
    snom = sno_material("bilsno")
    glas = bas.mat("bilglas", (0.02, 0.025, 0.03), 0.05, **{"Coat Weight": 1.0})
    dack = bas.mat("dack", (0.02, 0.02, 0.02), 0.8)
    r = random.Random(12)
    farger = [(0.55, 0.06, 0.05), (0.06, 0.10, 0.22), (0.62, 0.63, 0.64), (0.03, 0.03, 0.035), (0.85, 0.85, 0.83)]
    for i, x in enumerate((-9.5, -4.6, 0.6, 5.6, 10.8)):
        y = -12.0
        lack = bas.mat(f"lack{i}", farger[i], 0.25, **{"Coat Weight": 1.0, "Metallic": 0.3})
        kaross = bas.lada(f"bil{i}", sam, (4.4, 1.8, 0.75), (x, y, MARK + 0.55), lack, fas=0.18)
        kupe = bas.lada(f"bilkupe{i}", sam, (2.4, 1.6, 0.55), (x - 0.2, y, MARK + 1.15), glas, fas=0.15)
        kupe.scale = (1, 1, 1)
        for dx in (-1.4, 1.4):
            for dy in (-0.82, 0.82):
                bas.cylinder(f"hjul{i}{dx}{dy}", sam, 0.32, 0.22, (x + dx, y + dy - 0.11, MARK + 0.32), dack,
                             rot=(math.pi / 2, 0, 0))
        # Snötäcket: tjock kudde på taket och huven, sjunkit ner över kanterna.
        # Rutorna syns under kanten, så att det läses som en bil och inte en kudde.
        for nm, s, p in (("tak", (2.2, 1.40, 0.13), (x - 0.2, y, MARK + 1.47)),
                         ("huv", (1.0, 1.55, 0.08), (x + 1.6, y, MARK + 0.95)),
                         ("bak", (0.7, 1.55, 0.08), (x - 1.85, y, MARK + 0.95))):
            o = bas.lada(f"bilsno{nm}{i}", sam, s, p, snom, fas=0.07, segment=4)
            bas.subdiv(o, 1)
            d = o.modifiers.new("klumpar", "DISPLACE")
            tx = bpy.data.textures.get("bilklumpar") or bpy.data.textures.new("bilklumpar", "CLOUDS")
            tx.noise_scale = 0.4
            d.texture = tx
            d.strength = 0.06
        # Snövall mot hjulen.
        o = bas.lada(f"hjulvall{i}", sam, (4.8, 2.4, 0.22), (x, y, MARK + 0.05), snom, fas=0.10)
        bas.subdiv(o, 2)


def gatlyktor(sam):
    stolpe = bas.mat("stolpe", (0.35, 0.36, 0.37), 0.5, **{"Metallic": 0.6})
    lyktor = []
    for i, x in enumerate((-16, -4, 8, 20)):
        y = -9.9
        bas.cylinder(f"stolpe{i}", sam, 0.07, 7.0, (x, y, MARK), stolpe, seg=12, r2=0.05)
        bas.lada(f"arm{i}", sam, (0.06, 1.4, 0.06), (x, y - 0.65, MARK + 6.95), stolpe)
        huv = bas.lada(f"lykta{i}", sam, (0.28, 0.55, 0.12), (x, y - 1.3, MARK + 6.92), stolpe, fas=0.03)
        glod = bas.plan(f"lyktglod{i}", sam, 0.22, 0.45, (x, y - 1.3, MARK + 6.855), (math.pi / 2, 0, 0),
                        bas.mat(f"lyktglod{i}", (1, 0.85, 0.6), 0.5, **{"Emission Color": (1.0, 0.80, 0.55),
                                                                         "Emission Strength": 30.0}))
        lj = bpy.data.lights.new(f"gatljus{i}", "SPOT")
        lj.spot_size = math.radians(130)
        lj.spot_blend = 0.6
        lj.shadow_soft_size = 0.15
        lj.color = (1.0, 0.86, 0.70)       # LED-armatur, varmvit
        lj.energy = 1500
        o = bpy.data.objects.new(f"gatljus{i}", lj)
        sam.objects.link(o)
        o.location = (x, y - 1.3, MARK + 6.8)
        lyktor.append(lj)
    return lyktor


# ── Snöfallet ────────────────────────────────────────────────────────────────
def snofall(sam, ruta=(-22, 22, -36, -2.6, -3.2, 12.0), antal=180000, seed=4):
    """Flingor som faller med geometrinoder: varje punkt flyttas med sin egen
    fart sedan filmens början och slås runt i en låda, så att varje ruta går
    att räkna fram för sig — ingen simulering, inget cacheande."""
    x0, x1, y0, y1, z0, z1 = ruta
    r = np.random.default_rng(seed)
    p = np.stack([r.uniform(x0, x1, antal), r.uniform(y0, y1, antal), r.uniform(z0, z1, antal)], -1)
    # Tätare nära kamerornas vägar: fler flingor mellan gatan och fasaden.
    me = bpy.data.meshes.new("snofall")
    me.vertices.add(antal)
    me.vertices.foreach_set("co", p.ravel())
    fart = me.attributes.new("fart", "FLOAT_VECTOR", "POINT")
    v = np.stack([r.normal(0.35, 0.15, antal), r.normal(0.05, 0.1, antal), -r.uniform(0.6, 1.2, antal)], -1)
    fart.data.foreach_set("vector", v.ravel())
    storlek = me.attributes.new("storlek", "FLOAT", "POINT")
    storlek.data.foreach_set("value", r.uniform(0.6, 1.6, antal))
    o = bpy.data.objects.new("snofall", me)
    sam.objects.link(o)

    ng = bpy.data.node_groups.new("snofall", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes
    L = ng.links.new
    gin = N.new("NodeGroupInput")
    gut = N.new("NodeGroupOutput")
    tid = N.new("GeometryNodeInputSceneTime")
    pos = N.new("GeometryNodeInputPosition")
    fa = N.new("GeometryNodeInputNamedAttribute")
    fa.data_type = "FLOAT_VECTOR"
    fa.inputs["Name"].default_value = "fart"
    sk = N.new("ShaderNodeVectorMath")
    sk.operation = "SCALE"
    L(fa.outputs["Attribute"], sk.inputs[0])
    L(tid.outputs["Seconds"], sk.inputs["Scale"])
    # Virvel: en långsam sinus i sidled, olika för varje flinga.
    ad = N.new("ShaderNodeVectorMath")
    ad.operation = "ADD"
    L(pos.outputs["Position"], ad.inputs[0])
    L(sk.outputs["Vector"], ad.inputs[1])
    wr = N.new("ShaderNodeVectorMath")
    wr.operation = "WRAP"
    L(ad.outputs["Vector"], wr.inputs[0])
    wr.inputs[1].default_value = (x1, y1, z1)
    wr.inputs[2].default_value = (x0, y0, z0)
    sp = N.new("GeometryNodeSetPosition")
    L(gin.outputs[0], sp.inputs["Geometry"])
    L(wr.outputs["Vector"], sp.inputs["Position"])
    ico = N.new("GeometryNodeMeshIcoSphere")
    ico.inputs["Radius"].default_value = 0.0035
    ico.inputs["Subdivisions"].default_value = 1
    st = N.new("GeometryNodeInputNamedAttribute")
    st.data_type = "FLOAT"
    st.inputs["Name"].default_value = "storlek"
    inst = N.new("GeometryNodeInstanceOnPoints")
    L(sp.outputs["Geometry"], inst.inputs["Points"])
    L(ico.outputs["Mesh"], inst.inputs["Instance"])
    L(st.outputs["Attribute"], inst.inputs["Scale"])
    sm = N.new("GeometryNodeSetMaterial")
    L(inst.outputs["Instances"], sm.inputs["Geometry"])
    flinga = bas.mat("flinga", (0.95, 0.96, 1.0), 0.5, **{"Subsurface Weight": 0.5, "Emission Color": (0.9, 0.92, 1.0),
                                                         "Emission Strength": 0.0})
    sm.inputs["Material"].default_value = flinga
    L(sm.outputs["Geometry"], gut.inputs[0])
    mod = o.modifiers.new("snofall", "NODES")
    mod.node_group = ng
    o.visible_shadow = False
    return o


def bygg(medel_img, n_rutor):
    sam = samling()
    fasad(sam)
    falska_rum(sam, medel_img, n_rutor)
    balkonger(sam)
    vart_racke(sam)
    marken(sam)
    bjorkar(sam)
    bilar(sam)
    lyktor = gatlyktor(sam)
    sno = snofall(sam)
    return dict(lyktor=lyktor, snofall=sno)
