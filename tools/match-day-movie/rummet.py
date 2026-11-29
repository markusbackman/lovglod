"""
Lägenheten: vardagsrummet, köket genom dörröppningen i öster och en bit av
hallen i väster. Koordinater som i manus.py: meter, origo på golvet mitt i
vardagsrummet, y mot tv-väggen (norr), fönsterväggen på y = −2,1.

Det som flyttar sig under dagen (REKVISITA i manuset) byggs i alla sina
lägen, och varje läge syns bara när manuset säger det.
"""

import math
import random

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

import bas
import fansaker as fs
from bas import M

# Rummets mått.
X0, X1 = -2.5, 2.5            # vardagsrummets väggar, insida
Y0, Y1 = -2.1, 2.1
TAK = 2.55
VAGG = 0.12                   # innerväggar
FASAD_UT = -2.45              # fasadens utsida
KOK_X1 = 5.4                  # köket: x 2,62–5,4
HALL_X0 = -4.0                # hallen: x −4,0 – −2,62, y 0,3–2,1
HALL_Y0 = 0.3

# Fönstren i söderfasaden (x0, x1, z0, z1) — vardagsrummets och köksfönstret.
# Fasadens alla fönster ligger i samma kolumner, se huset.py.
FONSTER = (-1.1, 0.5, 0.80, 2.20)
KOKSFONSTER = (3.4, 4.6, 0.90, 2.20)
DORR_KOK = (0.10, 1.10, 2.05)    # y0, y1, höjd — i östra väggen
DORR_HALL = (1.00, 1.85, 2.05)   # i västra väggen
GLAS_Y = -2.24


def samling():
    return bas.samling("rummet")


# ── Material ─────────────────────────────────────────────────────────────────
def material():
    m = {}
    m["vagg"] = bas.mat("vaggfarg", (0.90, 0.89, 0.86), 0.85)
    b = bas.nod(m["vagg"], "ShaderNodeTexNoise")
    b.inputs["Scale"].default_value = 60
    bp = bas.nod(m["vagg"], "ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.05
    bas.koppla(m["vagg"], b.outputs["Fac"], bp.inputs["Height"])
    bas.koppla(m["vagg"], bp.outputs["Normal"], bas.bsdf(m["vagg"]).inputs["Normal"])
    # Tv-väggen är målad mörk, blågrå: tv:n och lampan bär rummet på kvällen,
    # och lövet som bakluckan ritar på väggen syns som ett mjukt sken.
    m["vagg_tv"] = bas.mat("vaggfarg_tv", (0.40, 0.43, 0.46), 0.9)
    b = bas.nod(m["vagg_tv"], "ShaderNodeTexNoise")
    b.inputs["Scale"].default_value = 60
    bp = bas.nod(m["vagg_tv"], "ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.05
    bas.koppla(m["vagg_tv"], b.outputs["Fac"], bp.inputs["Height"])
    bas.koppla(m["vagg_tv"], bp.outputs["Normal"], bas.bsdf(m["vagg_tv"]).inputs["Normal"])
    m["vagg_kok"] = bas.mat("vaggfarg_kok", (0.86, 0.87, 0.82), 0.8)
    m["tak"] = bas.mat("takfarg", (0.95, 0.95, 0.94), 0.9)
    m["golv"] = golv_material()
    m["vitt"] = bas.mat("vitlack", (0.93, 0.93, 0.91), 0.35)
    m["ek"] = tra_material("ek", (0.62, 0.45, 0.28))
    m["ek_ljus"] = tra_material("ek_ljus", (0.74, 0.58, 0.40))
    m["svart"] = bas.mat("svart", (0.012, 0.012, 0.013), 0.4)
    m["metall"] = bas.mat("metall", (0.75, 0.75, 0.74), 0.3, **{"Metallic": 1.0})
    m["glas"] = bas.skugga_genom(bas.mat("fonsterglas", (1, 1, 1), 0.0,
                                         **{"Transmission Weight": 1.0, "Thin Wall": True, "IOR": 1.25}), (0.92, 0.94, 0.94))
    m["soffa"] = tyg("soffa", (0.42, 0.43, 0.44), 1400)
    m["kudde_gron"] = tyg("kudde_gron", bas.GRON, 1200)
    m["kudde_guld"] = tyg("kudde_guld", (0.86, 0.66, 0.10), 1200)
    m["matta"] = matta_material()
    m["gardin"] = gardin_material()
    m["porslin"] = bas.mat("porslin", (0.95, 0.95, 0.94), 0.12, **{"Coat Weight": 0.5})
    m["krom"] = bas.mat("krom", (0.9, 0.9, 0.9), 0.08, **{"Metallic": 1.0})
    m["brod"] = bas.mat("brod", (0.72, 0.50, 0.28), 0.8)
    m["ost"] = bas.mat("ost", (0.95, 0.80, 0.40), 0.5, **{"Subsurface Weight": 0.3})
    m["chips"] = bas.mat("chips", (0.95, 0.75, 0.35), 0.45)
    m["kylskap"] = bas.mat("kylskap", (0.92, 0.92, 0.92), 0.25)
    m["bank"] = bas.mat("bankskiva", (0.20, 0.21, 0.22), 0.35)
    m["skap"] = bas.mat("skapslucka", (0.80, 0.82, 0.78), 0.4)
    m["kruka"] = bas.mat("kruka", (0.75, 0.42, 0.30), 0.7)
    m["blad"] = bas.mat("blad", (0.08, 0.28, 0.08), 0.5, **{"Subsurface Weight": 0.2})
    m["papper"] = bas.mat("kuvert", (0.95, 0.94, 0.90), 0.8)
    m["kuvert_brun"] = bas.mat("kuvert_brun", (0.72, 0.58, 0.40), 0.85)
    return m


def tra_material(namn, farg):
    m = bas.mat(namn, farg, 0.45)
    v = bas.nod(m, "ShaderNodeTexWave")
    v.wave_type = "BANDS"
    v.inputs["Scale"].default_value = 3.0
    v.inputs["Distortion"].default_value = 6.0
    v.inputs["Detail"].default_value = 3.0
    k = bas.nod(m, "ShaderNodeTexCoord")
    mp = bas.nod(m, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 12.0, 1.0)
    bas.koppla(m, k.outputs["Object"], mp.inputs["Vector"])
    bas.koppla(m, mp.outputs["Vector"], v.inputs["Vector"])
    r = bas.nod(m, "ShaderNodeMix", data_type="RGBA")
    r.inputs["Factor"].default_value = 0.25
    r.blend_type = "MULTIPLY"
    r.inputs["A"].default_value = bas.srgb(farg)
    bas.koppla(m, v.outputs["Color"], r.inputs["B"])
    lj = bas.nod(m, "ShaderNodeMix", data_type="RGBA")
    lj.inputs["Factor"].default_value = 0.5
    lj.inputs["A"].default_value = bas.srgb(farg)
    bas.koppla(m, r.outputs["Result"], lj.inputs["B"])
    bas.koppla(m, lj.outputs["Result"], bas.bsdf(m).inputs["Base Color"])
    return m


def golv_material():
    """Ekparkett: plankor i förband, varje planka lite olika ton, ådring."""
    m = bas.mat("parkett", (0.66, 0.50, 0.33), 0.38, **{"Coat Weight": 0.25, "Coat Roughness": 0.25})
    k = bas.nod(m, "ShaderNodeTexCoord")
    bt = bas.nod(m, "ShaderNodeTexBrick")
    bt.offset = 0.37
    bt.inputs["Scale"].default_value = 1.0
    bt.inputs["Brick Width"].default_value = 1.8
    bt.inputs["Row Height"].default_value = 0.14
    bt.inputs["Mortar Size"].default_value = 0.0015
    bt.inputs["Color1"].default_value = bas.srgb((0.70, 0.53, 0.35))
    bt.inputs["Color2"].default_value = bas.srgb((0.58, 0.42, 0.26))
    bt.inputs["Mortar"].default_value = bas.srgb((0.25, 0.17, 0.10))
    bt.inputs["Bias"].default_value = 0.0
    bas.koppla(m, k.outputs["Object"], bt.inputs["Vector"])
    v = bas.nod(m, "ShaderNodeTexWave")
    v.inputs["Scale"].default_value = 2.0
    v.inputs["Distortion"].default_value = 8.0
    v.inputs["Detail"].default_value = 4
    mp = bas.nod(m, "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.4, 9.0, 1.0)
    bas.koppla(m, k.outputs["Object"], mp.inputs["Vector"])
    bas.koppla(m, mp.outputs["Vector"], v.inputs["Vector"])
    mx = bas.nod(m, "ShaderNodeMix", data_type="RGBA")
    mx.blend_type = "MULTIPLY"
    mx.inputs["Factor"].default_value = 0.22
    bas.koppla(m, bt.outputs["Color"], mx.inputs["A"])
    bas.koppla(m, v.outputs["Color"], mx.inputs["B"])
    bas.koppla(m, mx.outputs["Result"], bas.bsdf(m).inputs["Base Color"])
    bp = bas.nod(m, "ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.3
    bas.koppla(m, bt.outputs["Fac"], bp.inputs["Height"])
    bas.koppla(m, bp.outputs["Normal"], bas.bsdf(m).inputs["Normal"])
    # Ytan är lite ojämn i glansen, så att sol och lampor inte speglas perfekt.
    g = bas.nod(m, "ShaderNodeTexNoise")
    g.inputs["Scale"].default_value = 3.0
    gr = bas.nod(m, "ShaderNodeMapRange")
    gr.inputs["To Min"].default_value = 0.28
    gr.inputs["To Max"].default_value = 0.5
    bas.koppla(m, g.outputs["Fac"], gr.inputs["Value"])
    bas.koppla(m, gr.outputs["Result"], bas.bsdf(m).inputs["Roughness"])
    return m


def tyg(namn, farg, skala):
    m = bas.mat(namn, farg, 0.85, **{"Sheen Weight": 0.6, "Sheen Roughness": 0.4})
    b = bas.nod(m, "ShaderNodeTexWave")
    b.inputs["Scale"].default_value = skala
    b.wave_profile = "SIN"
    b2 = bas.nod(m, "ShaderNodeTexNoise")
    b2.inputs["Scale"].default_value = 300
    ad = bas.nod(m, "ShaderNodeMath", operation="ADD")
    bas.koppla(m, b.outputs["Fac"], ad.inputs[0])
    bas.koppla(m, b2.outputs["Fac"], ad.inputs[1])
    bp = bas.nod(m, "ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.2
    bas.koppla(m, ad.outputs[0], bp.inputs["Height"])
    bas.koppla(m, bp.outputs["Normal"], bas.bsdf(m).inputs["Normal"])
    return m


def matta_material():
    m = bas.mat("matta", (0.78, 0.74, 0.66), 0.95, **{"Sheen Weight": 0.8})
    k = bas.nod(m, "ShaderNodeTexCoord")
    w = bas.nod(m, "ShaderNodeTexWave")
    w.wave_type = "BANDS"
    w.bands_direction = "X"
    w.inputs["Scale"].default_value = 4.0
    w.inputs["Distortion"].default_value = 0.5
    bas.koppla(m, k.outputs["UV"], w.inputs["Vector"])
    cr = bas.nod(m, "ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.45
    cr.color_ramp.elements[0].color = bas.srgb((0.80, 0.76, 0.68))
    cr.color_ramp.elements[1].position = 0.5
    cr.color_ramp.elements[1].color = bas.srgb((0.30, 0.31, 0.30))
    bas.koppla(m, w.outputs["Fac"], cr.inputs["Fac"])
    bas.koppla(m, cr.outputs["Color"], bas.bsdf(m).inputs["Base Color"])
    n = bas.nod(m, "ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = 800
    bp = bas.nod(m, "ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.6
    bas.koppla(m, n.outputs["Fac"], bp.inputs["Height"])
    bas.koppla(m, bp.outputs["Normal"], bas.bsdf(m).inputs["Normal"])
    return m


def gardin_material():
    m = bpy.data.materials.new("gardin")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    ut = [n for n in nt.nodes][0]
    tl = nt.nodes.new("ShaderNodeBsdfTranslucent")
    tl.inputs["Color"].default_value = (0.85, 0.84, 0.80, 1)
    df = nt.nodes.new("ShaderNodeBsdfDiffuse")
    df.inputs["Color"].default_value = (0.85, 0.84, 0.80, 1)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    a = nt.nodes.new("ShaderNodeMixShader")
    a.inputs[0].default_value = 0.5
    nt.links.new(tl.outputs[0], a.inputs[1])
    nt.links.new(df.outputs[0], a.inputs[2])
    b = nt.nodes.new("ShaderNodeMixShader")
    b.inputs[0].default_value = 0.45
    nt.links.new(a.outputs[0], b.inputs[1])
    nt.links.new(tr.outputs[0], b.inputs[2])
    nt.links.new(b.outputs[0], ut.inputs["Surface"])
    return m


# ── Väggar med öppningar ─────────────────────────────────────────────────────
def vagg(namn, sam, langs, fast, tjock, u0, u1, z0, z1, oppningar, mat, inne_mat=None):
    """En vägg längs x (langs='x', fast = y-läge för väggens mitt) eller y.
    `oppningar` = [(u0, u1, z0, z1), ...]. Väggen byggs av lådor runt hålen."""
    bitar = []
    u = u0
    for a, b, oz0, oz1 in sorted(oppningar):
        if a > u:
            bitar.append((u, a, z0, z1))
        if oz0 > z0:
            bitar.append((a, b, z0, oz0))
        if oz1 < z1:
            bitar.append((a, b, oz1, z1))
        u = b
    if u < u1:
        bitar.append((u, u1, z0, z1))
    obj = []
    for i, (a, b, c, d) in enumerate(bitar):
        if langs == "x":
            storlek, plats = (b - a, tjock, d - c), ((a + b) / 2, fast, (c + d) / 2)
        else:
            storlek, plats = (tjock, b - a, d - c), (fast, (a + b) / 2, (c + d) / 2)
        o = bas.lada(f"{namn}_{i}", sam, storlek, plats, mat)
        if inne_mat is not None:
            o.data.materials.append(inne_mat)
        obj.append(o)
    return obj


def vaggar(sam, m):
    # Golv och tak över hela lägenheten.
    bas.lada("golv", sam, (KOK_X1 - HALL_X0 + 0.3, Y1 - Y0 + 0.1, 0.2),
             ((KOK_X1 + HALL_X0) / 2, 0, -0.1), m["golv"])
    bas.lada("tak", sam, (KOK_X1 - HALL_X0 + 0.3, Y1 - Y0 + 0.4, 0.25),
             ((KOK_X1 + HALL_X0) / 2, 0.1, TAK + 0.125), m["tak"])
    # Norra väggen, bakom tv:n, genom hela lägenheten.
    vagg("vagg_n_hall", sam, "x", Y1 + VAGG / 2, VAGG, HALL_X0 - VAGG, X0, 0, TAK, [], m["vagg"])
    vagg("vagg_n", sam, "x", Y1 + VAGG / 2, VAGG, X0, X1, 0, TAK, [], m["vagg_tv"])
    vagg("vagg_n_kok", sam, "x", Y1 + VAGG / 2, VAGG, X1, KOK_X1 + VAGG, 0, TAK, [], m["vagg"])
    # Västra väggen med hallens dörröppning, östra med köksdörren.
    vagg("vagg_v", sam, "y", X0 - VAGG / 2, VAGG, Y0, Y1, 0, TAK,
         [(DORR_HALL[0], DORR_HALL[1], 0, DORR_HALL[2])], m["vagg"])
    vagg("vagg_o", sam, "y", X1 + VAGG / 2, VAGG, Y0, Y1, 0, TAK,
         [(DORR_KOK[0], DORR_KOK[1], 0, DORR_KOK[2])], m["vagg"])
    # Köket och hallen.
    vagg("vagg_kok_o", sam, "y", KOK_X1 + VAGG / 2, VAGG, Y0, Y1, 0, TAK, [], m["vagg_kok"])
    vagg("vagg_hall_v", sam, "y", HALL_X0 - VAGG / 2, VAGG, HALL_Y0, Y1, 0, TAK, [], m["vagg"])
    vagg("vagg_hall_s", sam, "x", HALL_Y0 - VAGG / 2, VAGG, HALL_X0 - VAGG, X0 - VAGG, 0, TAK, [], m["vagg"])
    # Golvlister.
    for namn, s, p in (("list_n", (X1 - X0, 0.012, 0.06), (0, Y1 - 0.006, 0.03)),
                       ("list_v", (0.012, Y1 - Y0, 0.06), (X0 + 0.006, 0, 0.03)),
                       ("list_o", (0.012, Y1 - Y0, 0.06), (X1 - 0.006, 0, 0.03))):
        bas.lada(namn, sam, s, p, m["vitt"])
    # Dörrfoder runt öppningarna.
    for x, (a, b, h), s in ((X0, DORR_HALL, 1), (X1, DORR_KOK, -1)):
        for y in (a - 0.03, b + 0.03):
            bas.lada(f"foder_{x}_{y}", sam, (0.02, 0.06, h + 0.06), (x + s * 0.01, y, (h + 0.06) / 2), m["vitt"])
        bas.lada(f"foder_{x}_o", sam, (0.02, b - a + 0.12, 0.06), (x + s * 0.01, (a + b) / 2, h + 0.03), m["vitt"])


# ── Fönstret ─────────────────────────────────────────────────────────────────
def fonster(sam, m, x0, x1, z0, z1, namn="fonster"):
    """Tvåluftsfönster i fasaden: vita bågar, glas, fönsterbänk inne."""
    b = x1 - x0
    h = z1 - z0
    bage = 0.055
    # Karmen.
    for n, s, p in ((f"{namn}_karm_u", (b, 0.12, bage), ((x0 + x1) / 2, GLAS_Y, z0 + bage / 2)),
                    (f"{namn}_karm_o", (b, 0.12, bage), ((x0 + x1) / 2, GLAS_Y, z1 - bage / 2)),
                    (f"{namn}_karm_v", (bage, 0.12, h), (x0 + bage / 2, GLAS_Y, (z0 + z1) / 2)),
                    (f"{namn}_karm_h", (bage, 0.12, h), (x1 - bage / 2, GLAS_Y, (z0 + z1) / 2)),
                    (f"{namn}_post", (bage * 1.4, 0.12, h), ((x0 + x1) / 2, GLAS_Y, (z0 + z1) / 2))):
        bas.lada(n, sam, s, p, m["vitt"], fas=0.004)
    # Två glas i varje båge (kopplade bågar, som i svenska hus).
    for dy in (0.0,):
        g = bas.lada(f"{namn}_glas{dy}", sam, (b - 0.06, 0.004, h - 0.06),
                     ((x0 + x1) / 2, GLAS_Y + dy, (z0 + z1) / 2), m["glas"])
        g.visible_shadow = True
    # Fönsterbänk inne.
    bas.lada(f"{namn}_bank", sam, (b + 0.2, 0.2, 0.025), ((x0 + x1) / 2, Y0 + 0.02, z0 - 0.0125),
             bas.mat("fonsterbank", (0.92, 0.92, 0.90), 0.25), fas=0.003)
    # Smygarna (fönsternischens sidor) i vägg.
    return


def gardiner(sam, m, x0, x1, z1):
    """Tunna vita gardiner på var sida om fönstret, med mjuka veck."""
    for i, (a, b) in enumerate(((x0 - 0.35, x0 + 0.05), (x1 - 0.05, x1 + 0.35))):
        bm = bmesh.new()
        n_u, n_z = 30, 10
        ver = [[bm.verts.new((a + (b - a) * j / n_u,
                              Y0 + 0.10 + 0.03 * math.sin(j / n_u * 7 * math.pi),
                              0.05 + (z1 + 0.25 - 0.05) * k / n_z)) for j in range(n_u + 1)] for k in range(n_z + 1)]
        for k in range(n_z):
            for j in range(n_u):
                bm.faces.new((ver[k][j], ver[k][j + 1], ver[k + 1][j + 1], ver[k + 1][j]))
        o = bas.objekt(f"gardin_{i}", bas.mesh_fran_bm(f"gardin_{i}", bm), sam, m["gardin"])
        for p in o.data.polygons:
            p.use_smooth = True
    bas.cylinder("gardinstang", sam, 0.01, x1 - x0 + 0.9, ((x0 + x1) / 2 + (x1 - x0 + 0.9) / 2, Y0 + 0.10, z1 + 0.30),
                 m["metall"], rot=(0, -math.pi / 2, 0))


# ── Möblerna ─────────────────────────────────────────────────────────────────
SOFFA = dict(x0=-1.0, x1=1.2, y0=-1.62, y1=-0.72, sits=0.42, rygg=0.84)


def soffa(sam, m):
    s = SOFFA
    xm = (s["x0"] + s["x1"]) / 2
    bas.lada("soffa_bas", sam, (s["x1"] - s["x0"], s["y1"] - s["y0"], 0.22),
             (xm, (s["y0"] + s["y1"]) / 2, 0.08 + 0.11), m["soffa"], fas=0.02)
    bas.lada("soffa_rygg", sam, (s["x1"] - s["x0"], 0.22, s["rygg"] - 0.08),
             (xm, s["y0"] + 0.11, 0.08 + (s["rygg"] - 0.08) / 2), m["soffa"], fas=0.04)
    for i, x in enumerate((s["x0"] + 0.09, s["x1"] - 0.09)):
        bas.lada(f"soffa_arm{i}", sam, (0.18, s["y1"] - s["y0"], 0.60 - 0.08),
                 (x, (s["y0"] + s["y1"]) / 2, 0.08 + 0.26), m["soffa"], fas=0.04)
    sb = (s["x1"] - s["x0"] - 0.36) / 2
    for i in range(2):
        x = s["x0"] + 0.18 + sb * (i + 0.5)
        o = bas.lada(f"soffa_sits{i}", sam, (sb - 0.01, s["y1"] - s["y0"] - 0.22, 0.13),
                     (x, (s["y0"] + 0.22 + s["y1"]) / 2, s["sits"] - 0.065), m["soffa"], fas=0.05, segment=4)
        o.rotation_euler = (0.02, 0, 0.004 * (i - 0.5))
        r = bas.lada(f"soffa_ryggdyna{i}", sam, (sb - 0.02, 0.16, 0.42),
                     (x, s["y0"] + 0.29, s["sits"] + 0.19), m["soffa"], fas=0.06, segment=4)
        r.rotation_euler = (-0.18, 0, 0)
    for x in (s["x0"] + 0.05, s["x1"] - 0.05):
        for y in (s["y0"] + 0.05, s["y1"] - 0.05):
            bas.cylinder(f"soffa_ben{x}{y}", sam, 0.018, 0.08, (x, y, 0), m["ek"], r2=0.014)


def kuddar(sam, m):
    """Gröna och gula kuddar; den gröna med märket hamnar på golvet efter målet."""
    s = SOFFA
    lagen = [("kudde_guld", m["kudde_guld"], (s["x0"] + 0.30, s["y0"] + 0.40, s["sits"] + 0.20), (-0.35, 0.25, 0.2)),
             ("kudde_gron2", m["kudde_gron"], (s["x1"] - 0.32, s["y0"] + 0.40, s["sits"] + 0.20), (-0.35, -0.2, -0.3))]
    for namn, mt, p, r in lagen:
        o = bas.lada(namn, sam, (0.44, 0.13, 0.44), p, mt, fas=0.06, segment=5)
        o.rotation_euler = r
        bas.subdiv(o, 1)
    # Örngottskudden: mörkgrön med stort beskuret guldmärke i skrivstil.
    img = bas.yta(512, 512, bas.GRON_MORK)
    mk = bas.marke(512)
    bas.lagg_pa(img, mk["guld"], bas.GULD, -60, -40, 700)
    km = fs.tygmaterial("kudde_marke", bas.bild("kudde_marke", img), ludd=0.7)
    lagen2 = {"soffa": ((0.05, s["y0"] + 0.38, s["sits"] + 0.21), (-0.30, 0.05, 0.08)),
              "golv": ((-0.35, -0.25, 0.07), (math.pi / 2 - 0.05, 0.0, 0.5))}
    for lage, (p, r) in lagen2.items():
        o = bas.lada(f"kudde_{lage}", sam, (0.46, 0.13, 0.46), p, km, fas=0.06, segment=5)
        o.rotation_euler = r
        uvplan(o)
        bas.subdiv(o, 1)
        bas.synlig_nar(o, lambda t, l=lage: bas.rekvisita("kudde", t) == l)


def uvplan(o):
    """Planprojicerad UV längs objektets xz (framsidan)."""
    me = o.data
    uv = me.uv_layers.new(name="UVMap")
    xs = [v.co.x for v in me.vertices]
    zs = [v.co.z for v in me.vertices]
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    for lp in me.loops:
        co = me.vertices[lp.vertex_index].co
        uv.data[lp.index].uv = ((co.x - x0) / (x1 - x0), (co.z - z0) / (z1 - z0))


def soffbord(sam, m):
    bas.lada("soffbord_skiva", sam, (1.10, 0.60, 0.035), (0.10, 0.15, 0.40), m["ek_ljus"], fas=0.004)
    bas.lada("soffbord_hylla", sam, (1.0, 0.50, 0.02), (0.10, 0.15, 0.12), m["ek_ljus"], fas=0.003)
    for x in (-0.40, 0.60):
        for y in (-0.10, 0.40):
            bas.lada(f"soffbord_ben{x}{y}", sam, (0.04, 0.04, 0.38), (x, y, 0.19), m["ek_ljus"], fas=0.003)
    # Tidningar och fjärrkontrollen på hyllan och skivan.
    bas.lada("tidning", sam, (0.30, 0.23, 0.008), (-0.15, 0.20, 0.134), m["papper"]).rotation_euler = (0, 0, 0.2)
    bas.lada("fjarr", sam, (0.05, 0.17, 0.018), (0.45, 0.30, 0.427), m["svart"], fas=0.006).rotation_euler = (0, 0, -0.4)


def matta(sam, m):
    o = bas.lada("matta", sam, (2.30, 1.70, 0.012), (0.10, 0.05, 0.006), m["matta"], fas=0.004)
    uv = o.data.uv_layers.new(name="UVMap")
    for lp in o.data.loops:
        co = o.data.vertices[lp.vertex_index].co
        uv.data[lp.index].uv = (co.x / 2.3 + 0.5, co.y / 1.7 + 0.5)


def tvbank(sam, m):
    bas.lada("tvbank", sam, (1.90, 0.40, 0.34), (0.15, 1.89, 0.06 + 0.17), m["vitt"], fas=0.006)
    bas.lada("tvbank_skiva", sam, (1.92, 0.42, 0.03), (0.15, 1.89, 0.445), m["ek"], fas=0.004)
    for x in (-0.75, 1.05):
        for y in (1.73, 2.05):
            bas.cylinder(f"tvbank_ben{x}{y}", sam, 0.015, 0.06, (x, y, 0), m["ek"])
    # Luckorna: tunna skuggfogar.
    for x in (-0.33, 0.30, 0.95):
        bas.lada(f"tvbank_fog{x}", sam, (0.004, 0.005, 0.30), (x, 1.685, 0.23), m["svart"])
    # En spelkonsol och router-lampa på bänken, lite vardag.
    bas.lada("konsol", sam, (0.27, 0.20, 0.05), (-0.55, 1.95, 0.485), m["svart"], fas=0.01)


def tv(sam, m, tv_bild):
    """55-tummaren. Panelen lyser med sändningen — och lyser upp rummet."""
    cx, cy, cz = M.TV_MITT
    b, h = 1.23, 0.705
    ram_ = bas.lada("tv_ram", sam, (b + 0.012, 0.030, h + 0.012), (cx, cy + 0.016, cz), m["svart"], fas=0.003)
    ram_.data.materials[0] = bas.mat("tv_bakstycke", (0.02, 0.02, 0.022), 0.5)
    skarm = bas.plan("tv_skarm", sam, b, h, (cx, cy - 0.0005, cz), material=tv_material(tv_bild))
    for x in (-0.45, 0.45):
        f = bas.lada(f"tv_fot{x}", sam, (0.03, 0.20, 0.012), (cx + x, cy - 0.01, 0.466), m["metall"], fas=0.004)
        bas.lada(f"tv_fotben{x}", sam, (0.025, 0.02, cz - h / 2 - 0.46), (cx + x, cy + 0.01, (cz - h / 2 + 0.46) / 2),
                 m["metall"]).rotation_euler = (0.15, 0, 0)
    return skarm


def tv_material(tv_bild):
    """Bilden som emission under en blank glasyta. Avstängd är panelen
    nästan svart men speglar rummet."""
    m = bas.mat("tv_skarm", (0.004, 0.004, 0.005), 0.06, **{"Coat Weight": 0.0, "Specular IOR Level": 0.6})
    b = bas.bsdf(m)
    if tv_bild is not None:
        t = bas.nod(m, "ShaderNodeTexImage", image=tv_bild)
        t.interpolation = "Linear"
        t.image_user.use_auto_refresh = True
        t.image_user.frame_duration = bas.N_RUTOR
        t.image_user.frame_start = 1
        t.image_user.frame_offset = 0
        uv = bas.nod(m, "ShaderNodeTexCoord")
        bas.koppla(m, uv.outputs["UV"], t.inputs["Vector"])
        # Pixelstrukturen syns bara i närbild — ett fint rutnät av RGB-kolumner.
        bas.koppla(m, t.outputs["Color"], b.inputs["Emission Color"])
        styrka = bas.nod(m, "ShaderNodeValue")
        styrka.name = "tv_styrka"
        styrka.outputs[0].default_value = 3.2
        bas.koppla(m, styrka.outputs[0], b.inputs["Emission Strength"])
    return m


def hylla(sam, m):
    """Vägghyllan till vänster om tv:n: signerade pucken, nallen, böcker."""
    x, y, z = -1.50, 2.10 - 0.11, 1.35
    bas.lada("hylla", sam, (0.85, 0.22, 0.025), (x, y, z), m["ek"], fas=0.003)
    for dx in (-0.35, 0.35):
        bas.lada(f"hyllkonsol{dx}", sam, (0.02, 0.18, 0.05), (x + dx, y + 0.01, z - 0.035), m["svart"])
    fs.puck("puck", sam, (x - 0.22, y - 0.02, z + 0.0125), rot=0.15)
    fs.nalle("nalle", sam, (x + 0.06, y - 0.01, z + 0.0125), rot=-0.25)
    r = random.Random(5)
    bx = x + 0.20
    for i in range(9):
        bredd = r.uniform(0.018, 0.035)
        hojd = r.uniform(0.17, 0.24)
        farg = r.choice([(0.55, 0.12, 0.10), (0.12, 0.20, 0.35), (0.85, 0.80, 0.70), (0.15, 0.30, 0.18),
                         (0.08, 0.08, 0.09), (0.75, 0.60, 0.20)])
        o = bas.lada(f"bok{i}", sam, (bredd, 0.15, hojd), (bx + bredd / 2, y, z + 0.0125 + hojd / 2),
                     bas.mat(f"bok{i}", farg, 0.6), fas=0.002)
        if i == 8:
            o.rotation_euler = (0, 0.22, 0)
            o.location.x += 0.025
        bx += bredd + 0.002


def klocka(sam, m):
    """Väggklockan med märket på urtavlan. Visarna följer berättelsens tid."""
    x, y, z = M.KLOCKA_POS
    r = 0.16
    rot_o = bpy.data.objects.new("klocka", None)
    sam.objects.link(rot_o)
    rot_o.location = (x, y, z)
    o = bas.cylinder("klocka_ram", sam, r, 0.035, (0, 0, 0), m["svart"], seg=64, fas=0.006)
    o.rotation_euler = (-math.pi / 2, 0, 0)
    o.parent = rot_o
    # Urtavlan: vit, timstreck, liten guldkontur av märket.
    px = 1024
    img = bas.yta(px, px, (0.96, 0.96, 0.94))
    import numpy as np
    yy, xx = np.mgrid[0:px, 0:px]
    dx, dy = (xx - px / 2) / (px / 2), (yy - px / 2) / (px / 2)
    rr = np.hypot(dx, dy)
    vinkel = np.arctan2(dx, -dy)
    for k in range(60):
        a = k / 60 * 2 * np.pi
        lang = 0.12 if k % 5 == 0 else 0.05
        tj = 0.022 if k % 5 == 0 else 0.008
        streck = (rr > 0.86 - lang) & (rr < 0.86) & (np.abs(np.angle(np.exp(1j * (vinkel - a)))) * rr < tj)
        img[streck, :3] = (0.05, 0.05, 0.05)
    mk = bas.marke(256)
    bas.lagg_pa(img, mk["lov"], bas.GRON, int(px * 0.42), int(px * 0.24), int(px * 0.16))
    bas.lagg_pa(img, mk["guld"], bas.GULD, int(px * 0.42), int(px * 0.24), int(px * 0.16))
    img[rr > 0.98, :3] = (0.05, 0.05, 0.05)
    tavla = bas.plan("urtavla", sam, 2 * r * 0.94, 2 * r * 0.94, (0, -0.036, 0),
                     material=bas.bildmaterial("urtavla", bas.bild("urtavla", img), 0.4))
    tavla.parent = rot_o
    glas = bas.cylinder("klocka_glas", sam, r * 0.95, 0.002, (0, -0.040, 0),
                        bas.mat("klockglas", (1, 1, 1), 0.02, **{"Transmission Weight": 1.0}), seg=64)
    glas.rotation_euler = (-math.pi / 2, 0, 0)
    glas.parent = rot_o

    def visare(namn, langd, bredd, dy, farg):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1)
        bmesh.ops.scale(bm, vec=(bredd, 0.002, langd + 0.025), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(0, 0, (langd - 0.025) / 2), verts=bm.verts)
        v = bas.objekt(namn, bas.mesh_fran_bm(namn, bm), sam, bas.mat(namn, farg, 0.4))
        v.parent = rot_o
        v.location = (0, dy, 0)
        return v

    tim = visare("timvisare", r * 0.52, 0.012, -0.0375, (0.03, 0.03, 0.03))
    mn = visare("minutvisare", r * 0.78, 0.008, -0.0380, (0.03, 0.03, 0.03))
    sek = visare("sekundvisare", r * 0.82, 0.003, -0.0385, (0.75, 0.05, 0.05))
    # Visarna vrids kring y. Positiv vinkel kring y vrider medurs sett från −y.
    rutor = range(1, bas.N_RUTOR + 1)
    for v, fn in ((tim, lambda h: (h % 12) / 12), (mn, lambda h: (h % 1)), (sek, lambda h: (h * 60) % 1)):
        varden = []
        for f in rutor:
            t = (f - 1) / bas.FPS
            h = bas.klockslag(t)
            if v is sek:
                # Sekundvisaren tickar i hela sekunder av filmens tid i realtidsscener.
                h = math.floor(h * 3600) / 3600 if bas.tagning(t).get("stilla") else h
            varden.append(fn(h) * 2 * math.pi)
        nyckla(v, "rotation_euler", 1, list(rutor), varden)
    rot_o.rotation_euler = (0, 0, 0)
    return rot_o


def nyckla(id_, prop, index, rutor, varden, interp="LINEAR"):
    """Många nyckelrutor på en gång."""
    if not id_.animation_data:
        id_.animation_data_create()
    if not id_.animation_data.action:
        id_.animation_data.action = bpy.data.actions.new(id_.name + "_handling")
    act = id_.animation_data.action
    # Blender 5: kanalerna ligger i lager och remsor; keyframe_insert skapar
    # dem. Sätt en nyckel först, sedan kan alla läggas in direkt.
    if hasattr(getattr(id_, prop), "__len__"):
        id_.keyframe_insert(prop, index=index, frame=rutor[0])
    else:
        index = 0
        id_.keyframe_insert(prop, frame=rutor[0])
    fc = next(f for f in bas.fcurves(id_) if f.data_path == prop and f.array_index == index)
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(rutor))
    co = [c for p in zip(rutor, varden) for c in p]
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation",
                                   [bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items[interp].value] * len(rutor))
    fc.update()
    return fc


def strombrytare(sam, m):
    x, y, z = M.STROMBRYTARE
    bas.lada("brytare_ram", sam, (0.012, 0.085, 0.085), (x, y, z), m["vitt"], fas=0.006)
    vipp = bas.lada("brytare_vippa", sam, (0.012, 0.055, 0.060), (x - 0.007, y, z), m["vitt"], fas=0.008)
    # Vippan står nedtryckt upptill (på) och slår om när ljuset släcks.
    vipp.rotation_euler = (0, 0, 0)
    for s, v in ((0, 0.10), (bas.ruta(34.97), 0.10), (bas.ruta(35.03), -0.10)):
        vipp.rotation_euler[1] = v
        vipp.keyframe_insert("rotation_euler", index=1, frame=max(1, s))
    bas.konstant(vipp)


def taklampa(sam, m):
    """Pendeln över soffbordet. Lyser enligt BELYSNING['tak']."""
    x, y = 0.10, 0.15
    bas.cylinder("taklampa_sladd", sam, 0.003, 0.55, (x, y, TAK - 0.55), m["svart"], seg=8)
    skarm_m = bas.mat("taklampa_skarm", (0.92, 0.91, 0.88), 0.5, **{"Emission Color": (1.0, 0.82, 0.62)})
    skarm = bas.svarv("taklampa_skarm", sam, [(0.02, 0.0), (0.06, -0.03), (0.15, -0.16), (0.21, -0.25),
                                               (0.208, -0.252), (0.145, -0.162), (0.055, -0.03), (0.017, -0.003)],
                      (x, y, TAK - 0.55), skarm_m)
    lj = bpy.data.lights.new("taklampa", "POINT")
    lj.shadow_soft_size = 0.04
    lj.color = (1.0, 0.80, 0.58)
    o = bpy.data.objects.new("taklampa", lj)
    sam.objects.link(o)
    o.location = (x, y, TAK - 0.55 - 0.12)
    return lj, skarm_m


def fonsterlampa(sam, m, x, y):
    """Den svenska fönsterlampan: liten fot, tygskärm, varmt sken."""
    bas.cylinder("fl_fot", sam, 0.05, 0.015, (x, y, FONSTER[2]), bas.mat("fl_fot", (0.85, 0.82, 0.75), 0.3))
    bas.cylinder("fl_stam", sam, 0.008, 0.20, (x, y, FONSTER[2]), m["metall"])
    sk = bas.mat("fl_skarm", (0.95, 0.90, 0.80), 0.8, **{"Emission Color": (1.0, 0.78, 0.50),
                                                         "Subsurface Weight": 0.4})
    s = bas.cylinder("fl_skarm", sam, 0.09, 0.14, (x, y, FONSTER[2] + 0.17), sk, r2=0.06, lock=False)
    lj = bpy.data.lights.new("fonsterlampa", "POINT")
    lj.shadow_soft_size = 0.02
    lj.color = (1.0, 0.72, 0.45)
    o = bpy.data.objects.new("fonsterlampa", lj)
    sam.objects.link(o)
    o.location = (x, y, FONSTER[2] + 0.23)
    # Adventsstjärnan hänger kvar till trettonhelgen, mitt i fönstret i samma
    # papper som lampskärmen — den tänds och släcks med fönsterlampan.
    xm = (FONSTER[0] + FONSTER[1]) / 2
    bas.cylinder("stjarna_snore", sam, 0.0015, 0.30, (xm, Y0 + 0.11, FONSTER[3] - 0.30), m["metall"], seg=6)
    bas.stjarna("adventsstjarna", sam, 0.17, 0.075, 8, 0.07, (xm, Y0 + 0.11, FONSTER[3] - 0.47), sk)
    lj2 = bpy.data.lights.new("stjarnljus", "POINT")
    lj2.shadow_soft_size = 0.03
    lj2.color = (1.0, 0.75, 0.48)
    o2 = bpy.data.objects.new("stjarnljus", lj2)
    sam.objects.link(o2)
    o2.location = (xm, Y0 + 0.11, FONSTER[3] - 0.47)
    # I köksfönstret: ljusstaken.
    fs.ljusstake("kok_ljusstake", sam, ((KOKSFONSTER[0] + KOKSFONSTER[1]) / 2, Y0 + 0.08, KOKSFONSTER[2]),
                 bas.mat("ljusstake", (0.92, 0.91, 0.88), 0.5), sk)
    return lj, sk


def element(sam, m):
    """Radiatorn under fönstret."""
    x0, x1 = FONSTER[0] + 0.1, FONSTER[1] - 0.1
    for i in range(int((x1 - x0) / 0.05)):
        bas.lada(f"element{i}", sam, (0.035, 0.08, 0.55), (x0 + 0.025 + i * 0.05, Y0 + 0.08, 0.40), m["vitt"],
                 fas=0.012, segment=2)


def vaxt(sam, m, x, y):
    bas.svarv("kruka", sam, [(0.0, 0.0), (0.13, 0.0), (0.16, 0.32), (0.165, 0.33), (0.15, 0.33), (0.0, 0.30)],
              (x, y, 0), m["kruka"])
    # En monstera-aktig krukväxt: stjälkar som sprider sig ut ur krukan och ett
    # blad i toppen av var och en, vänt utåt och hängande lite.
    r = random.Random(9)
    for i in range(18):
        a = 2 * math.pi * i / 18 + r.uniform(-0.2, 0.2)
        hoj = r.uniform(0.45, 1.05)
        lut = r.uniform(0.12, 0.50)
        rot = Euler((-lut * math.sin(a), lut * math.cos(a), 0))
        bas.cylinder(f"stjalk{i}", sam, 0.005, hoj, (x, y, 0.30), m["blad"], seg=6, rot=tuple(rot))
        topp = Vector((x, y, 0.30)) + rot.to_matrix() @ Vector((0, 0, hoj))
        langd = r.uniform(0.26, 0.38)
        bm = bmesh.new()
        n = 10
        ver = []
        for k in range(n + 1):
            t = k / n
            bredd = langd * 0.42 * math.sin(math.pi * t ** 0.8) ** 0.7
            kupa = 0.05 * math.sin(math.pi * t)
            ver.append((bm.verts.new((-bredd, langd * t, kupa)),
                        bm.verts.new((0, langd * t, 0.01)),
                        bm.verts.new((bredd, langd * t, kupa))))
        for k in range(n):
            bm.faces.new((ver[k][0], ver[k][1], ver[k + 1][1], ver[k + 1][0]))
            bm.faces.new((ver[k][1], ver[k][2], ver[k + 1][2], ver[k + 1][1]))
        o = bas.objekt(f"blad{i}", bas.mesh_fran_bm(f"blad{i}", bm), sam, m["blad"])
        for p in o.data.polygons:
            p.use_smooth = True
        o.location = topp
        # +y i bladets system pekar utåt; lyft eller häng efter hur högt det sitter.
        o.rotation_euler = (r.uniform(-0.55, 0.25), r.uniform(-0.25, 0.25), a - math.pi / 2)


# ── Det som ändras under dagen ───────────────────────────────────────────────
def rekvisita(sam, m):
    s = SOFFA
    # Morgonmuggen på fönsterbänken, med ånga.
    mug = fs.mugg("morgonmugg", sam, "nr1", (0.18, Y0 + 0.06, FONSTER[2]), rot=2.6)
    bas.synlig_nar(mug, lambda t: bas.rekvisita("morgonmugg", t) == "angar")
    for c in mug.children:
        bas.synlig_nar(c, lambda t: bas.rekvisita("morgonmugg", t) == "angar")
    kaffe = bas.cylinder("kaffe", sam, 0.038, 0.002, (0.18, Y0 + 0.06, FONSTER[2] + 0.085),
                         bas.mat("kaffe", (0.05, 0.025, 0.01), 0.05))
    bas.synlig_nar(kaffe, lambda t: bas.rekvisita("morgonmugg", t) == "angar")
    anga(sam, (0.18, Y0 + 0.06, FONSTER[2] + 0.10))

    # Halv smörgås på en tallrik på soffbordet.
    tall = bas.svarv("tallrik", sam, [(0, 0.0), (0.06, 0.0), (0.085, 0.004), (0.105, 0.016), (0.103, 0.018),
                                      (0.083, 0.008), (0.0, 0.006)], (-0.20, 0.10, 0.4175), m["porslin"])
    brod = bas.lada("brod", sam, (0.075, 0.09, 0.012), (-0.21, 0.10, 0.433), m["brod"], fas=0.004)
    brod.rotation_euler = (0, 0, 0.4)
    ost = bas.lada("ost", sam, (0.065, 0.075, 0.003), (-0.21, 0.10, 0.441), m["ost"], fas=0.001)
    ost.rotation_euler = (0, 0, 0.45)
    for o in (tall, brod, ost):
        bas.synlig_nar(o, lambda t: bas.rekvisita("smorgas", t) == "halv")

    # Posten på tv-bänken.
    r = random.Random(4)
    for i in range(4):
        k = bas.lada(f"post{i}", sam, (0.22, 0.11, 0.004), (-0.68 + r.uniform(-0.02, 0.02), 1.80 + r.uniform(-0.02, 0.02),
                                                             0.4625 + 0.0042 * i),
                     m["papper"] if i % 2 == 0 else m["kuvert_brun"])
        k.rotation_euler = (0, 0, r.uniform(-0.3, 0.3))
        bas.synlig_nar(k, lambda t, i=i: bas.rekvisita("post", t) > i)

    # Tröjan: på galgen vid hallen, sedan slängd i soffan.
    galge_plats = (X0 + 0.07, 0.45, 1.86)
    tr_g, _ = fs.troja("troja_galge", sam, "hemma", (galge_plats[0], galge_plats[1], galge_plats[2] - 0.05),
                       (0, 0, -math.pi / 2), "galge")
    galge(sam, m, galge_plats)
    tr_s, _ = fs.troja("troja_soffa", sam, "hemma", (s["x0"] + 0.45, s["y0"] + 0.50, s["sits"] + 0.04),
                       (-math.pi / 2 + 0.08, 0.05, 0.35), "slangd", seed=7)
    for rot_o, lage in ((tr_g, "galge"), (tr_s, "soffa")):
        for c in rot_o.children:
            bas.synlig_nar(c, lambda t, l=lage: bas.rekvisita("troja", t) == l)

    # Chipsskålen: fylld, sedan vält.
    for lage, p, rot in (("skal", (0.42, 0.05, 0.4175), (0, 0, 0)), ("valt", (0.40, 0.02, 0.48), (1.25, 0.2, 0.6))):
        sk = bas.svarv(f"chipsskal_{lage}", sam, [(0, 0), (0.05, 0), (0.10, 0.05), (0.12, 0.075), (0.115, 0.077),
                                                   (0.095, 0.05), (0.045, 0.006), (0, 0.006)], p,
                       bas.mat("skal", (0.85, 0.83, 0.78), 0.15, **{"Coat Weight": 0.5}), rot=rot)
        bas.synlig_nar(sk, lambda t, l=lage: bas.rekvisita("chips", t) == l)
        rr = random.Random(2)
        for i in range(40 if lage == "skal" else 26):
            if lage == "skal":
                a, d = rr.uniform(0, 2 * math.pi), rr.uniform(0, 0.08)
                cp = (p[0] + d * math.cos(a), p[1] + d * math.sin(a), p[2] + 0.02 + 0.045 * (1 - d / 0.08) * rr.random())
            else:
                cp = (p[0] + rr.uniform(-0.25, 0.25), p[1] + rr.uniform(-0.20, 0.15), 0.4175 + 0.003)
                if rr.random() < 0.3:
                    cp = (p[0] + rr.uniform(-0.4, 0.4), p[1] + rr.uniform(-0.5, -0.2), 0.016)
            c = bas.cylinder(f"chips_{lage}{i}", sam, 0.022, 0.002, cp, m["chips"], seg=10)
            c.scale = (1, rr.uniform(0.7, 1.0), 1)
            c.rotation_euler = (rr.uniform(-0.8, 0.8), rr.uniform(-0.8, 0.8), rr.uniform(0, 3))
            sd = c.modifiers.new("bojd", "SIMPLE_DEFORM")
            sd.deform_method = "BEND"
            sd.angle = rr.uniform(0.6, 1.4)
            bas.synlig_nar(c, lambda t, l=lage: bas.rekvisita("chips", t) == l)

    # Kvällens två muggar.
    m1 = fs.mugg("kvallsmugg1", sam, "nr1", (-0.25, 0.30, 0.4175), rot=0.9)
    m2 = fs.mugg("kvallsmugg2", sam, "emalj", (0.05, 0.36, 0.4175), rot=2.4)
    for o in (m1, m2):
        bas.synlig_nar(o, lambda t: bas.rekvisita("kvallsmuggar", t) >= 2)
        for c in o.children:
            bas.synlig_nar(c, lambda t: bas.rekvisita("kvallsmuggar", t) >= 2)

    # Halsduken över soffryggen, sedan på golvet.
    ry = s["y0"] + 0.11
    top = s["rygg"]
    bana_rygg = [(-0.05, ry - 0.28, s["sits"] + 0.30), (-0.02, ry - 0.13, top - 0.02), (0.05, ry - 0.02, top + 0.012),
                 (0.20, ry + 0.06, top + 0.01), (0.40, ry + 0.13, top - 0.06), (0.52, ry + 0.135, top - 0.35)]
    hd_r = fs.halsduk("halsduk_rygg", sam, bana_rygg)
    bana_golv = [(-0.95, -0.45, 0.012), (-0.70, -0.35, 0.02), (-0.50, -0.42, 0.012), (-0.30, -0.30, 0.03),
                 (-0.10, -0.40, 0.012), (0.20, -0.30, 0.012)]
    hd_g = fs.halsduk("halsduk_golv", sam, bana_golv)
    bas.synlig_nar(hd_r, lambda t: bas.rekvisita("halsduk", t) == "soffrygg")
    bas.synlig_nar(hd_g, lambda t: bas.rekvisita("halsduk", t) == "golv")

    # Filten i soffhörnet.
    fs.filt("filt", sam, [(s["x1"] - 0.15, s["y0"] + 0.20, s["sits"] + 0.45), (s["x1"] - 0.20, s["y0"] + 0.28, s["sits"] + 0.10),
                          (s["x1"] - 0.30, s["y0"] + 0.45, s["sits"] + 0.02), (s["x1"] - 0.30, s["y1"] - 0.02, s["sits"] + 0.0),
                          (s["x1"] - 0.30, s["y1"] + 0.03, s["sits"] - 0.15), (s["x1"] - 0.30, s["y1"] + 0.06, 0.20)])


def galge(sam, m, plats):
    x, y, z = plats
    bas.lada("krok", sam, (0.03, 0.02, 0.06), (x - 0.04, y, z + 0.06), m["metall"], fas=0.005)
    bas.lada("galge", sam, (0.012, 0.42, 0.02), (x, y, z - 0.02), m["ek_ljus"], fas=0.005)
    bas.cylinder("galge_krok", sam, 0.003, 0.08, (x, y, z), m["metall"])


def anga(sam, plats):
    """Ånga från muggen: korsade plan med brus som stiger och tonar ut."""
    m = bpy.data.materials.new("anga")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    ut = [n for n in nt.nodes][0]
    tid = nt.nodes.new("ShaderNodeValue")
    tid.outputs[0].default_value = 0.0
    tid.outputs[0].keyframe_insert("default_value", frame=1)
    tid.outputs[0].default_value = bas.N_RUTOR / bas.FPS * 0.6
    tid.outputs[0].keyframe_insert("default_value", frame=bas.N_RUTOR)
    for fc in m.node_tree.animation_data.action.layers[0].strips[0].channelbags[0].fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sep.inputs[0])
    kom = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(sep.outputs["X"], kom.inputs["X"])
    sub = nt.nodes.new("ShaderNodeMath")
    sub.operation = "SUBTRACT"
    nt.links.new(sep.outputs["Y"], sub.inputs[0])
    nt.links.new(tid.outputs[0], sub.inputs[1])
    nt.links.new(sub.outputs[0], kom.inputs["Y"])
    no = nt.nodes.new("ShaderNodeTexNoise")
    no.noise_dimensions = "4D"
    no.inputs["Scale"].default_value = 3.0
    no.inputs["Detail"].default_value = 3.0
    no.inputs["Distortion"].default_value = 1.5
    nt.links.new(kom.outputs[0], no.inputs["Vector"])
    nt.links.new(tid.outputs[0], no.inputs["W"])
    # Smal i botten, bredare och svagare uppåt; mitten tätast.
    grad = nt.nodes.new("ShaderNodeMath")
    grad.operation = "MULTIPLY"
    kant = nt.nodes.new("ShaderNodeMath")
    kant.operation = "PINGPONG"
    kant.inputs[1].default_value = 0.5
    nt.links.new(sep.outputs["X"], kant.inputs[0])
    nt.links.new(kant.outputs[0], grad.inputs[0])
    hoj = nt.nodes.new("ShaderNodeMath")
    hoj.operation = "SUBTRACT"
    hoj.inputs[0].default_value = 1.0
    nt.links.new(sep.outputs["Y"], hoj.inputs[1])
    nt.links.new(hoj.outputs[0], grad.inputs[1])
    tat = nt.nodes.new("ShaderNodeMath")
    tat.operation = "MULTIPLY"
    rm = nt.nodes.new("ShaderNodeMapRange")
    rm.inputs["From Min"].default_value = 0.5
    rm.inputs["From Max"].default_value = 0.8
    nt.links.new(no.outputs["Fac"], rm.inputs["Value"])
    nt.links.new(rm.outputs["Result"], tat.inputs[0])
    nt.links.new(grad.outputs[0], tat.inputs[1])
    tat2 = nt.nodes.new("ShaderNodeMath")
    tat2.operation = "MULTIPLY"
    tat2.inputs[1].default_value = 0.55
    nt.links.new(tat.outputs[0], tat2.inputs[0])
    df = nt.nodes.new("ShaderNodeBsdfTranslucent")
    df.inputs["Color"].default_value = (0.9, 0.9, 0.9, 1)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tat2.outputs[0], mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(df.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], ut.inputs["Surface"])
    for i, v in enumerate((0, math.pi / 2, math.pi / 4)):
        p = bas.plan(f"anga{i}", sam, 0.09, 0.22, (plats[0], plats[1], plats[2] + 0.11), (0, 0, v), m, delning=1)
        p.visible_shadow = False
        bas.synlig_nar(p, lambda t: bas.rekvisita("morgonmugg", t) == "angar")


# ── Köket och hallen ─────────────────────────────────────────────────────────
def koket(sam, m):
    # Kylskåpet mot norra väggen, dörren mot söder.
    fx, fy = 3.95, 1.80
    kyl = bas.lada("kylskap", sam, (0.60, 0.60, 1.85), (fx, fy, 0.925), m["kylskap"], fas=0.015)
    bas.lada("kylskap_fog", sam, (0.61, 0.004, 0.006), (fx, 1.499, 0.85), m["svart"])
    bas.lada("kylskap_handtag", sam, (0.02, 0.03, 0.40), (fx + 0.26, 1.48, 1.25), m["metall"], fas=0.006)
    bas.lada("kylskap_handtag2", sam, (0.02, 0.03, 0.25), (fx + 0.26, 1.48, 0.62), m["metall"], fas=0.006)
    # Schemat, med två magneter.
    sx, sy, sz = M.KYL_SCHEMA
    sch = bas.plan("schema", sam, 0.21, 0.297, (sx, sy, sz),
                   material=bas.bildmaterial("schema", bas.bild("schema", fs.schema_bild()), 0.7))
    sch.rotation_euler = (0.0, 0.012, 0)
    for i, (dx, dz, farg) in enumerate(((-0.08, 0.135, bas.GULD), (0.085, 0.13, bas.GRON))):
        bas.cylinder(f"magnet{i}", sam, 0.012, 0.008, (sx + dx, sy, sz + dz), bas.mat(f"magnet{i}", farg, 0.3),
                     rot=(math.pi / 2, 0, 0), fas=0.002)
    # Fler lappar och magneter på dörren: ett barnteckning-gult papper, ett kvitto.
    bas.plan("lapp1", sam, 0.12, 0.09, (fx - 0.18, 1.496, 1.68), (0, 0.08, 0),
             bas.mat("lapp1", (0.97, 0.92, 0.55), 0.8))
    bas.plan("lapp2", sam, 0.07, 0.16, (fx + 0.18, 1.496, 1.60), (0, -0.05, 0),
             bas.mat("lapp2", (0.95, 0.95, 0.93), 0.8))
    # Bänkar och skåp.
    for namn, x0, x1 in (("bank_v", 2.62, 3.62), ("bank_h", 4.28, KOK_X1)):
        xm = (x0 + x1) / 2
        bas.lada(namn, sam, (x1 - x0, 0.60, 0.86), (xm, 1.80, 0.43), m["skap"], fas=0.004)
        bas.lada(namn + "_skiva", sam, (x1 - x0, 0.62, 0.03), (xm, 1.79, 0.875), m["bank"], fas=0.003)
        bas.lada(namn + "_over", sam, (x1 - x0, 0.35, 0.70), (xm, 1.92, 1.95), m["skap"], fas=0.004)
        n = max(1, round((x1 - x0) / 0.5))
        for k in range(1, n):
            xx = x0 + (x1 - x0) * k / n
            bas.lada(f"{namn}_fog{k}", sam, (0.004, 0.005, 0.80), (xx, 1.495, 0.45), m["svart"])
            bas.lada(f"{namn}_fogo{k}", sam, (0.004, 0.005, 0.66), (xx, 1.745, 1.95), m["svart"])
    # Vattenkokare och en kaffebryggare på bänken.
    bas.svarv("vattenkokare", sam, [(0, 0), (0.08, 0), (0.085, 0.02), (0.075, 0.22), (0.05, 0.24), (0, 0.24)],
              (3.30, 1.85, 0.89), m["krom"])
    # Köksbord och stol med hoodien.
    bas.lada("koksbord", sam, (0.80, 0.80, 0.03), (4.60, 0.0, 0.73), m["ek_ljus"], fas=0.004)
    for x in (4.25, 4.95):
        for y in (-0.35, 0.35):
            bas.lada(f"koksbord_ben{x}{y}", sam, (0.04, 0.04, 0.72), (x, y, 0.36), m["ek_ljus"])
    stol(sam, m, (4.20, 0.55), 0.5)
    hoodie, _ = fs.troja("hoodie", sam, "hemma", (4.16, 0.75, 0.93), (math.pi / 2 - 0.3, 0, 0.5 + math.pi), "slangd", seed=5)
    hoodie.scale = (0.85, 1, 0.75)
    # Köksfönstret.
    fonster(sam, m, *KOKSFONSTER, namn="koksfonster")
    lj = bpy.data.lights.new("kokslampa", "AREA")
    lj.size = 0.5
    lj.energy = 60
    lj.color = (1.0, 0.85, 0.7)
    o = bpy.data.objects.new("kokslampa", lj)
    sam.objects.link(o)
    o.location = (4.0, 0.6, TAK - 0.02)
    # Ljuset under överskåpen.
    lj2 = bpy.data.lights.new("bankbelysning", "AREA")
    lj2.shape = "RECTANGLE"
    lj2.size, lj2.size_y = 1.0, 0.05
    lj2.energy = 25
    lj2.color = (1.0, 0.82, 0.6)
    o2 = bpy.data.objects.new("bankbelysning", lj2)
    sam.objects.link(o2)
    o2.location = (3.1, 1.78, 1.58)
    return lj, lj2


def stol(sam, m, plats, rot):
    x, y = plats
    rot_o = bpy.data.objects.new("stol", None)
    sam.objects.link(rot_o)
    for n, s, p in (("stol_sits", (0.44, 0.42, 0.03), (0, 0, 0.45)),
                    ("stol_rygg", (0.44, 0.03, 0.40), (0, 0.20, 0.68))):
        o = bas.lada(n, sam, s, p, m["ek_ljus"], fas=0.006)
        o.parent = rot_o
    for dx in (-0.19, 0.19):
        for dy in (-0.18, 0.18):
            o = bas.lada(f"stol_ben{dx}{dy}", sam, (0.03, 0.03, 0.45), (dx, dy, 0.225), m["ek_ljus"])
            o.parent = rot_o
    rot_o.location = (x, y, 0)
    rot_o.rotation_euler = (0, 0, rot)


def hallen(sam, m):
    """Det som syns genom hallens dörröppning: kängor, klubban, krokar."""
    x = X0 - VAGG - 0.40
    # Klubban lutad mot hallens norra vägg.
    k = bas.lada("klubba_skaft", sam, (0.032, 0.022, 1.50), (x - 0.30, Y1 - 0.06, 0.75), m["svart"], fas=0.004)
    k.rotation_euler = (0.06, 0.10, 0)
    blad = bas.lada("klubba_blad", sam, (0.30, 0.015, 0.07), (x - 0.21, Y1 - 0.10, 0.04),
                    bas.mat("tejp", (0.95, 0.95, 0.95), 0.7), fas=0.004)
    blad.rotation_euler = (0, 0, -0.2)
    # Kängorna på en matta, tofsmössan på dem.
    bas.lada("hallmatta", sam, (0.70, 0.45, 0.01), (x, 1.45, 0.005), bas.mat("hallmatta", (0.25, 0.22, 0.2), 0.95))
    for i, dx in enumerate((-0.10, 0.10)):
        bas.lada(f"kanga{i}", sam, (0.11, 0.30, 0.10), (x + dx, 1.42, 0.06), bas.mat("kanga", (0.15, 0.10, 0.07), 0.6), fas=0.03)
        bas.lada(f"kangskaft{i}", sam, (0.11, 0.12, 0.22), (x + dx, 1.50, 0.20), bas.mat("kanga", (0.15, 0.10, 0.07), 0.6), fas=0.03)
    fs.tofsmossa("tofsmossa", sam, (x + 0.02, 1.47, 0.32), (0.5, 0.3, 0.4))
    # Hatthylla med krokar och blockhalsduken.
    bas.lada("hatthylla", sam, (0.025, 0.90, 0.025), (HALL_X0 + 0.03, 1.30, 1.75), m["ek"], fas=0.003)
    hx = HALL_X0 + 0.07
    fs.halsduk("blockhalsduk", sam, [(hx, 1.10, 1.76), (hx + 0.02, 1.08, 1.40), (hx + 0.03, 1.07, 1.05),
                                     (hx + 0.03, 1.12, 1.00), (hx + 0.02, 1.15, 1.30), (hx, 1.14, 1.76)], "klassisk")
    jacka = bas.lada("jacka", sam, (0.18, 0.50, 0.90), (hx + 0.08, 1.60, 1.30), bas.mat("jacka", (0.08, 0.09, 0.10), 0.7),
                     fas=0.06)
    bas.subdiv(jacka, 1)
    lj = bpy.data.lights.new("hallampa", "POINT")
    lj.energy = 0
    o = bpy.data.objects.new("hallampa", lj)
    sam.objects.link(o)
    o.location = (-3.3, 1.2, 2.3)


def bygg(tv_bild):
    """Hela lägenheten. Returnerar ljuskällorna som manuset styr."""
    sam = samling()
    m = material()
    vaggar(sam, m)
    fonster(sam, m, *FONSTER)
    gardiner(sam, m, FONSTER[0], FONSTER[1], FONSTER[3])
    element(sam, m)
    soffa(sam, m)
    kuddar(sam, m)
    soffbord(sam, m)
    matta(sam, m)
    tvbank(sam, m)
    skarm = tv(sam, m, tv_bild)
    hylla(sam, m)
    klocka(sam, m)
    strombrytare(sam, m)
    vaxt(sam, m, -2.15, 1.80)
    fs.ram_troja("ram_troja", sam, (X0 + 0.04, -0.75, 1.45), (0, 0, math.pi / 2))
    fs.ram("smguld", sam, 0.50, 0.70, (X1 - 0.02, -1.15, 1.45), (0, 0, -math.pi / 2),
           bas.bild("smguld", fs.smguld_bild()), farg=(0.12, 0.12, 0.12))
    rekvisita(sam, m)
    tak, tak_skarm = taklampa(sam, m)
    fl, fl_skarm = fonsterlampa(sam, m, FONSTER[0] + 0.35, Y0 + 0.07)
    kok, bank = koket(sam, m)
    hallen(sam, m)
    return dict(tak=(tak, tak_skarm), fonsterlampa=(fl, fl_skarm), kok=kok, bank=bank, tv_skarm=skarm)
