"""
Spelarna i tv-sändningen: ishockeyspelare, målvakter och domare, byggda i
kod på ett skelett (armatur) så att de kan åka skridskor, teka, jubla och
kasta sig.

Utrustningen är det man ser på tv: hjälm med visir, en tröja som hänger
löst över axelskydden, byxor, damasker över benskydden, skridskor, handskar
och klubba. Delarna sitter styvt på sina ben i skelettet — under tjock
utrustning syns inga leder ändå. Händerna håller klubban med IK: tv.py
räknar ut var klubban är, armarna följer med.

Vilostället: spelaren står rak på isen med ansiktet mot −y, vänster sida
mot +x. Ett bens lokala x-axel är världens x; för ben som pekar nedåt
(lår, smalben) böjer en positiv x-rotation benet bakåt, för ben som pekar
uppåt (rygg) lutar den framåt.
"""

import math

import bmesh
import bpy
from mathutils import Matrix, Vector

import bas

BEN = {
    # namn: (huvud, svans, förälder, ansluten)
    "rot": ((0, 0, 0), (0, 0, 0.25), None, False),
    "backen": ((0, 0, 0.92), (0, 0, 1.05), "rot", False),
    "rygg": ((0, 0, 1.05), (0, 0, 1.50), "backen", True),
    "huvud": ((0, 0, 1.56), (0, 0, 1.82), "rygg", False),
    "overarm.L": ((0.22, 0, 1.46), (0.27, 0.0, 1.17), "rygg", False),
    "underarm.L": ((0.27, 0.0, 1.17), (0.28, -0.03, 0.93), "overarm.L", True),
    "hand.L": ((0.28, -0.03, 0.93), (0.28, -0.07, 0.83), "underarm.L", True),
    "overarm.R": ((-0.22, 0, 1.46), (-0.27, 0.0, 1.17), "rygg", False),
    "underarm.R": ((-0.27, 0.0, 1.17), (-0.28, -0.03, 0.93), "overarm.R", True),
    "hand.R": ((-0.28, -0.03, 0.93), (-0.28, -0.07, 0.83), "underarm.R", True),
    "lar.L": ((0.11, 0, 0.90), (0.11, -0.01, 0.48), "backen", False),
    "smalben.L": ((0.11, -0.01, 0.48), (0.11, 0.0, 0.12), "lar.L", True),
    "fot.L": ((0.11, 0.0, 0.12), (0.11, -0.13, 0.07), "smalben.L", True),
    "lar.R": ((-0.11, 0, 0.90), (-0.11, -0.01, 0.48), "backen", False),
    "smalben.R": ((-0.11, -0.01, 0.48), (-0.11, 0.0, 0.12), "lar.R", True),
    "fot.R": ((-0.11, 0.0, 0.12), (-0.11, -0.13, 0.07), "smalben.R", True),
    "klubba": ((0, -0.3, 1.0), (0, -0.3 - 1.45, 1.0), "rot", False),
    "grepp.ovre": ((0, -0.34, 1.0), (0, -0.40, 1.0), "klubba", False),
    "grepp.nedre": ((0, -0.85, 1.0), (0, -0.91, 1.0), "klubba", False),
    "pol.L": ((0.75, 0.35, 1.15), (0.75, 0.35, 1.25), "rygg", False),
    "pol.R": ((-0.75, 0.35, 1.15), (-0.75, 0.35, 1.25), "rygg", False),
}
KLUBBA_L = 1.45


# ── Lagen ────────────────────────────────────────────────────────────────────
def _tyg(namn, farg):
    return bas.mat(namn, farg, 0.78, **{"Sheen Weight": 0.6, "Sheen Roughness": 0.4,
                                        "Sheen Tint": (1, 1, 1, 1)})


def lagmaterial():
    """Material per lag. Björklöven hemma i grönt med guld; Skellefteå i
    bortavitt med svart och gult — så ser de ut i en riktig sändning, där
    hemmalaget bär mörkt och bortalaget ljust."""
    hy = bas.mat("hy", (0.86, 0.66, 0.53), 0.55, **{"Subsurface Weight": 0.2})
    svart = bas.mat("utr_svart", (0.025, 0.025, 0.03), 0.45)
    skena = bas.mat("skena", (0.85, 0.86, 0.88), 0.15, **{"Metallic": 1.0})
    tejp = bas.mat("tejp", (0.92, 0.92, 0.9), 0.7)
    visir = bas.mat("visir", (0.02, 0.025, 0.03), 0.03, **{"Coat Weight": 1.0, "Alpha": 0.85})
    vitt = bas.mat("malvakt_vit", (0.93, 0.93, 0.92), 0.5)
    ifb = dict(troja=_tyg("ifb_troja", bas.GRON), rand=_tyg("ifb_rand", bas.GULD),
               rand2=_tyg("ifb_rand2", (0.95, 0.95, 0.93)),
               byxa=_tyg("ifb_byxa", (0.03, 0.09, 0.06)), hjalm=bas.mat("ifb_hjalm", bas.GRON, 0.15,
                                                                      **{"Coat Weight": 0.8}),
               handske=bas.mat("ifb_handske", (0.04, 0.16, 0.10), 0.6), nummer=bas.GULD,
               damask=_tyg("ifb_damask", bas.GRON))
    ske = dict(troja=_tyg("ske_troja", (0.93, 0.93, 0.92)), rand=_tyg("ske_rand", (0.03, 0.03, 0.035)),
               rand2=_tyg("ske_rand2", bas.SKE_GUL),
               byxa=_tyg("ske_byxa", (0.03, 0.03, 0.035)), hjalm=bas.mat("ske_hjalm", (0.03, 0.03, 0.035), 0.15,
                                                                       **{"Coat Weight": 0.8}),
               handske=bas.mat("ske_handske", (0.04, 0.04, 0.045), 0.6), nummer=(0.03, 0.03, 0.035),
               damask=_tyg("ske_damask", (0.93, 0.93, 0.92)))
    domare = dict(troja=_randig("domare_troja"), rand=bas.mat("armband", (1.0, 0.35, 0.02), 0.6),
                  rand2=_tyg("domare_rand2", (0.03, 0.03, 0.03)),
                  byxa=_tyg("domare_byxa", (0.03, 0.03, 0.035)), hjalm=bas.mat("domare_hjalm", (0.03, 0.03, 0.035),
                                                                             0.15, **{"Coat Weight": 0.8}),
                  handske=svart, nummer=(0.03, 0.03, 0.03), damask=_tyg("domare_damask", (0.03, 0.03, 0.035)))
    # Linjedomarna: samma randiga tröja, utan de orange armbanden.
    linje = dict(domare, rand=domare["troja"])
    return dict(ifb=ifb, ske=ske, domare=domare, linje=linje, hy=hy, svart=svart, skena=skena, tejp=tejp,
                visir=visir, vitt=vitt)


def _randig(namn):
    """Domartröjan: svarta och vita lodränder, runt kroppen."""
    m = _tyg(namn, (0.9, 0.9, 0.9))
    uv = bas.nod(m, "ShaderNodeTexCoord")
    sep = bas.nod(m, "ShaderNodeSeparateXYZ")
    bas.koppla(m, uv.outputs["UV"], sep.inputs[0])
    mul = bas.nod(m, "ShaderNodeMath", operation="MULTIPLY")
    mul.inputs[1].default_value = 14.0
    bas.koppla(m, sep.outputs["X"], mul.inputs[0])
    fr = bas.nod(m, "ShaderNodeMath", operation="FRACT")
    bas.koppla(m, mul.outputs[0], fr.inputs[0])
    gt = bas.nod(m, "ShaderNodeMath", operation="GREATER_THAN")
    gt.inputs[1].default_value = 0.5
    bas.koppla(m, fr.outputs[0], gt.inputs[0])
    mix = bas.nod(m, "ShaderNodeMix", data_type="RGBA")
    mix.inputs["A"].default_value = (0.85, 0.85, 0.85, 1)
    mix.inputs["B"].default_value = (0.012, 0.012, 0.014, 1)
    bas.koppla(m, gt.outputs[0], mix.inputs["Factor"])
    bas.koppla(m, mix.outputs["Result"], bas.bsdf(m).inputs["Base Color"])
    return m


# ── Former ───────────────────────────────────────────────────────────────────
class Byggare:
    """Samlar delar per ben i armaturens vilorum, med materialindex."""

    def __init__(self):
        self.delar = {}          # ben → (bmesh, [material])

    def _bm(self, ben):
        if ben not in self.delar:
            bm = bmesh.new()
            bm.loops.layers.uv.new("UVMap")
            self.delar[ben] = (bm, [])
        return self.delar[ben]

    def _mi(self, ben, mat):
        bm, mats = self._bm(ben)
        if mat not in mats:
            mats.append(mat)
        return mats.index(mat)

    def loft(self, ben, p0, p1, sektioner, mat, seg=14, fram=(0, -1, 0), lock=True):
        """Rotationsliknande form längs p0 → p1. sektioner = [(t, rx, rf, df)]:
        t längs axeln 0–1, rx åt sidan, rf framåt/bakåt, df förskjutning
        framåt. Ändarna sluts."""
        bm, _ = self._bm(ben)
        mi = self._mi(ben, mat)
        uvl = bm.loops.layers.uv["UVMap"]
        p0, p1 = Vector(p0), Vector(p1)
        ax = (p1 - p0)
        axn = ax.normalized()
        f = Vector(fram)
        f = (f - axn * f.dot(axn)).normalized()
        s = axn.cross(f).normalized()
        ringar = []
        for t, rx, rf, df in sektioner:
            c = p0 + ax * t + f * df
            ringar.append([bm.verts.new(c + s * (rx * math.cos(2 * math.pi * k / seg))
                                        + f * (rf * math.sin(2 * math.pi * k / seg))) for k in range(seg)])
        for a, (ra, rb) in enumerate(zip(ringar, ringar[1:])):
            for k in range(seg):
                j = (k + 1) % seg
                fa = bm.faces.new((ra[k], ra[j], rb[j], rb[k]))
                fa.material_index = mi
                fa.smooth = True
                ta, tb = sektioner[a][0], sektioner[a + 1][0]
                for lp, (u, v) in zip(fa.loops, ((k / seg, ta), ((k + 1) / seg, ta), ((k + 1) / seg, tb),
                                                 (k / seg, tb))):
                    lp[uvl].uv = (u, v)
        if lock:
            for ring, t in ((ringar[0], sektioner[0][0]), (ringar[-1], sektioner[-1][0])):
                c = bm.verts.new(sum((v.co for v in ring), Vector()) / len(ring))
                for k in range(seg):
                    fa = bm.faces.new((ring[k], ring[(k + 1) % seg], c))
                    fa.material_index = mi
                    fa.smooth = True
        return ringar

    def klot(self, ben, c, r, mat, seg=16, ring=10):
        bm, _ = self._bm(ben)
        mi = self._mi(ben, mat)
        res = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=ring, radius=1.0)
        bmesh.ops.scale(bm, vec=r, verts=res["verts"])
        bmesh.ops.translate(bm, vec=c, verts=res["verts"])
        for fa in {fa for v in res["verts"] for fa in v.link_faces}:
            fa.material_index = mi
            fa.smooth = True
        return res["verts"]

    def lada(self, ben, c, storlek, mat, rot=None):
        bm, _ = self._bm(ben)
        mi = self._mi(ben, mat)
        res = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=storlek, verts=res["verts"])
        if rot is not None:
            bmesh.ops.rotate(bm, verts=res["verts"], cent=(0, 0, 0), matrix=rot)
        bmesh.ops.translate(bm, vec=c, verts=res["verts"])
        for fa in {fa for v in res["verts"] for fa in v.link_faces}:
            fa.material_index = mi
        return res["verts"]


def _band(b, ben, p0, p1, t0, t1, rx, rf, mat, df=0.0, seg=14):
    """En rand runt en lem: en tunn, lite större ring."""
    b.loft(ben, p0, p1, [(t0, rx * 1.03, rf * 1.03, df), (t1, rx * 1.03, rf * 1.03, df)], mat, seg, lock=False)


def bygg_spelare(namn, sam, lag, mats, nummer, malvakt=False, domare=False, vanster=True):
    """En spelare: armatur + delar. Returnerar armaturobjektet."""
    arm = bpy.data.armatures.new(namn)
    ao = bpy.data.objects.new(namn, arm)
    sam.objects.link(ao)
    bpy.context.view_layer.objects.active = ao
    bpy.ops.object.mode_set(mode="EDIT")
    for bn, (h, t, par, ans) in BEN.items():
        eb = arm.edit_bones.new(bn)
        eb.head, eb.tail = h, t
        if par:
            eb.parent = arm.edit_bones[par]
            eb.use_connect = ans
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.display_type = "STICK"

    L = mats[lag]
    if lag == "linje":
        lag = "domare"
    b = Byggare()
    s = 1.12 if malvakt else 1.0
    # Skridskorna.
    for sd, side in (("L", 1), ("R", -1)):
        x = side * 0.11
        b.loft(f"fot.{sd}", (x, 0.07, 0.07), (x, -0.20, 0.07),
               [(0, 0.045, 0.06, 0.0), (0.25, 0.052, 0.075, 0.01), (0.7, 0.05, 0.05, -0.015), (1.0, 0.03, 0.03, -0.03)],
               mats["svart"], seg=10, fram=(0, 0, 1))
        b.lada(f"fot.{sd}", (x, -0.06, 0.035), (0.03, 0.28, 0.035), mats["vitt"] if lag == "ske" else mats["svart"])
        b.lada(f"fot.{sd}", (x, -0.06, 0.010), (0.006, 0.30, 0.02), mats["skena"])
        # Damasken över benskyddet, med två ränder.
        p0, p1 = (x, -0.01, 0.50), (x, 0.0, 0.13)
        b.loft(f"smalben.{sd}", p0, p1, [(0, 0.075, 0.08, 0.0), (0.15, 0.078, 0.09, -0.01), (0.6, 0.064, 0.075, -0.012),
                                         (1.0, 0.05, 0.058, 0.0)], L["damask"])
        if not malvakt:
            _band(b, f"smalben.{sd}", p0, p1, 0.30, 0.38, 0.072, 0.086, L["rand"], -0.011)
            _band(b, f"smalben.{sd}", p0, p1, 0.44, 0.50, 0.069, 0.083, L["rand2"] if lag != "domare" else L["damask"],
                  -0.012)
        else:
            # Benskydden: breda, vita, med lagets färg i en rand.
            b.loft(f"smalben.{sd}", (x, -0.06, 0.62), (x, -0.06, 0.06),
                   [(0, 0.12, 0.08, 0), (0.1, 0.14, 0.10, 0), (0.9, 0.13, 0.09, 0), (1.0, 0.11, 0.07, 0)], mats["vitt"],
                   seg=8)
            b.lada(f"smalben.{sd}", (x, -0.155, 0.30), (0.18, 0.02, 0.08), L["troja"])
        # Låret: damasken uppåt, byxbenet över.
        p0, p1 = (x, 0, 0.90), (x, -0.01, 0.48)
        b.loft(f"lar.{sd}", p0, p1, [(0.3, 0.075, 0.08, 0), (1.0, 0.075, 0.08, 0)], L["damask"])
        b.loft(f"lar.{sd}", p0, p1, [(-0.05, 0.13 * s, 0.135 * s, 0), (0.25, 0.135 * s, 0.14 * s, 0.0),
                                    (0.52, 0.125 * s, 0.13 * s, 0.0), (0.56, 0.10, 0.10, 0)], L["byxa"])
        if lag != "domare":
            _band(b, f"lar.{sd}", p0, p1, 0.40, 0.48, 0.13 * s, 0.135 * s, L["rand"])
    # Byxorna runt bäckenet.
    b.loft("backen", (0, 0, 0.80), (0, 0, 1.06), [(0, 0.22 * s, 0.15 * s, 0), (0.45, 0.24 * s, 0.16 * s, 0.0),
                                                   (1.0, 0.21 * s, 0.14 * s, 0)], L["byxa"])
    # Tröjan: vid nedtill, axelskydden ger bredd upptill.
    sek = [(0.0, 0.285, 0.19, 0.0), (0.12, 0.27, 0.18, 0.0), (0.38, 0.25, 0.165, -0.005), (0.62, 0.27, 0.17, 0.0),
           (0.78, 0.30, 0.185, 0.0), (0.88, 0.27, 0.165, 0.0), (0.95, 0.15, 0.10, 0.0), (1.0, 0.07, 0.07, 0.0)]
    sek = [(t, rx * s, rf * s, df) for t, rx, rf, df in sek]
    t0, t1 = (0, 0, 0.84), (0, 0, 1.62)
    b.loft("rygg", t0, t1, sek, L["troja"], seg=18)
    if lag != "domare":
        _band(b, "rygg", t0, t1, 0.05, 0.10, 0.282 * s, 0.188 * s, L["rand"], seg=18)
        _band(b, "rygg", t0, t1, 0.12, 0.15, 0.272 * s, 0.181 * s, L["rand2"], seg=18)
    b.loft("rygg", (0, 0, 1.58), (0, 0, 1.68), [(0, 0.06, 0.06, 0), (1, 0.055, 0.055, 0)], mats["svart"])
    # Huvudet: ansiktet under visiret, hjälmen, visiret.
    b.klot("huvud", (0, -0.03, 1.665), (0.072, 0.085, 0.10), mats["hy"], 12, 8)
    if malvakt:
        b.klot("huvud", (0, 0.0, 1.72), (0.13, 0.15, 0.15), L["hjalm"])
        b.lada("huvud", (0, -0.14, 1.67), (0.16, 0.02, 0.15), mats["svart"])
    else:
        hv = b.klot("huvud", (0, 0.012, 1.735), (0.118, 0.135, 0.11), L["hjalm"])
        for v in hv:
            if v.co.z < 1.70 and v.co.y < -0.03:
                v.co.z = 1.70 + (v.co.z - 1.70) * 0.3
        b.loft("huvud", (0, -0.005, 1.665), (0, -0.005, 1.715), [(0, 0.118, 0.128, -0.002), (1, 0.12, 0.13, 0)],
               mats["visir"], seg=16, lock=False)
    # Armarna: ärmar över armbågsskydd, ränder vid handleden, handskar.
    for sd, side in (("L", 1), ("R", -1)):
        a0, a1, a2 = (side * 0.22, 0, 1.46), (side * 0.27, 0.0, 1.17), (side * 0.28, -0.03, 0.93)
        b.loft(f"overarm.{sd}", a0, a1, [(-0.12, 0.10 * s, 0.11 * s, 0), (0.15, 0.10 * s, 0.10 * s, 0),
                                         (0.8, 0.08 * s, 0.085 * s, 0), (1.05, 0.085 * s, 0.09 * s, 0.01)], L["troja"])
        b.loft(f"underarm.{sd}", a1, a2, [(-0.05, 0.085 * s, 0.09 * s, 0.01), (0.5, 0.075 * s, 0.08 * s, 0),
                                          (1.0, 0.068 * s, 0.07 * s, 0)], L["troja"])
        if lag == "domare":
            _band(b, f"overarm.{sd}", a0, a1, 0.35, 0.6, 0.085, 0.09, L["rand"])
        else:
            _band(b, f"underarm.{sd}", a1, a2, 0.45, 0.58, 0.076 * s, 0.081 * s, L["rand"])
            _band(b, f"underarm.{sd}", a1, a2, 0.64, 0.72, 0.073 * s, 0.078 * s, L["rand2"])
        h0, h1 = (side * 0.28, -0.03, 0.93), (side * 0.28, -0.07, 0.83)
        if domare:
            b.klot(f"hand.{sd}", (side * 0.28, -0.05, 0.88), (0.045, 0.05, 0.07), mats["svart"], 10, 6)
        elif malvakt and sd == "L":
            b.klot(f"hand.{sd}", (side * 0.33, -0.08, 0.86), (0.08, 0.14, 0.15), mats["vitt"], 12, 8)
        elif malvakt:
            b.lada(f"hand.{sd}", (side * 0.30, -0.10, 0.86), (0.05, 0.22, 0.30), mats["vitt"])
        else:
            b.loft(f"hand.{sd}", (side * 0.28, -0.0, 0.97), h1, [(0, 0.08, 0.085, 0), (0.35, 0.075, 0.08, 0),
                                                                (0.45, 0.06, 0.07, 0), (1.0, 0.055, 0.065, -0.01)],
                   L["handske"], seg=10)
    # Klubban.
    if not domare:
        kl = mats["svart"]
        bredd = 0.05 if malvakt else 0.028
        b.lada("klubba", (0, -0.3 - KLUBBA_L / 2 + 0.05, 1.0), (bredd, KLUBBA_L - 0.1, 0.02),
               mats["tejp"] if False else kl)
        b.lada("klubba", (0, -0.31, 1.0), (bredd + 0.006, 0.10, 0.026), mats["tejp"])
        # Bladet: vinkelrätt mot skaftet, och lutat bakåt med klubbans
        # lie, så att det står upprätt på isen när skaftet lutar ~45°.
        # Svart tejp; vit tejp syns som lysande lappar i de breda bilderna.
        b.lada("klubba", (0.13 if vanster else -0.13, -0.3 - KLUBBA_L + 0.03, 1.0),
               (0.30, 0.012 if not malvakt else 0.05, 0.075 if not malvakt else 0.09), mats["svart"],
               rot=Matrix.Rotation(math.radians(45), 3, "X"))

    # Delarna blir objekt, parentade till sina ben.
    for ben, (bm, ms) in b.delar.items():
        me = bpy.data.meshes.new(f"{namn}_{ben}")
        bm.to_mesh(me)
        bm.free()
        for m in ms:
            me.materials.append(m)
        o = bpy.data.objects.new(f"{namn}_{ben}", me)
        sam.objects.link(o)
        o.parent = ao
        o.parent_type = "BONE"
        o.parent_bone = ben
        bo = arm.bones[ben]
        o.matrix_parent_inverse = (bo.matrix_local @ Matrix.Translation((0, bo.length, 0))).inverted()
        if ben in ("rygg", "huvud", "backen") or ben.startswith(("lar", "smalben", "overarm", "underarm")):
            sd = o.modifiers.new("sub", "SUBSURF")
            sd.levels = 1
            sd.render_levels = 1

    # Numret på ryggen.
    if not domare:
        farg = L["nummer"]
        nm = bas.mat(f"{namn}_nrmat", farg, 0.7)
        cu = bpy.data.curves.new(f"{namn}_nr", "FONT")
        cu.body = str(nummer)
        cu.font = bas.typsnitt_ladda("Barlow-SemiBold.ttf")
        cu.size = 0.27 * s
        cu.align_x = "CENTER"
        cu.extrude = 0.002
        cu.materials.append(nm)
        t = bpy.data.objects.new(f"{namn}_nr", cu)
        sam.objects.link(t)
        t.parent = ao
        t.parent_type = "BONE"
        t.parent_bone = "rygg"
        bo = arm.bones["rygg"]
        t.matrix_parent_inverse = (bo.matrix_local @ Matrix.Translation((0, bo.length, 0))).inverted()
        t.location = (0, 0.176 * s, 1.21)
        t.rotation_euler = (math.pi / 2, 0, math.pi)
        # Märket på bröstet, bara Björklöven.
        if lag == "ifb":
            mk = bas.marke(128)
            import numpy as np
            h, w = mk["lov"].shape
            img = np.zeros((h, w, 4), np.float32)
            img[..., :3] = bas.GULD
            img[..., 3] = mk["guld"]
            ga = mk["lov"] - mk["guld"]
            img[..., :3] = img[..., :3] * mk["guld"][..., None] + np.array(bas.GRON_MORK) * ga[..., None]
            img[..., 3] = mk["lov"]
            if "brostmarke" not in bpy.data.images:
                bas.bild("brostmarke", img)
            bm_ = bas.bildmaterial(f"{namn}_marke", bpy.data.images["brostmarke"], 0.7, alfa=True)
            bm_.surface_render_method = "DITHERED"
            pl = bas.plan(f"{namn}_marke", sam, 0.20 * s, 0.20 * s * h / w, (0, 0, 0), (0, 0, 0), bm_)
            pl.parent = ao
            pl.parent_type = "BONE"
            pl.parent_bone = "rygg"
            pl.matrix_parent_inverse = t.matrix_parent_inverse
            pl.location = (0, -0.172 * s, 1.30)
            pl.rotation_euler = (0.05, 0, 0)

    # IK: händerna på klubban. Vänsterfattad: höger hand överst.
    pb = ao.pose.bones
    for pbn in pb:
        pbn.rotation_mode = "XYZ"
    pb["klubba"].rotation_mode = "QUATERNION"
    ovre, nedre = ("R", "L") if vanster else ("L", "R")
    for sd, grepp in ((ovre, "grepp.ovre"), (nedre, "grepp.nedre")):
        c = pb[f"underarm.{sd}"].constraints.new("IK")
        c.target = ao
        c.subtarget = grepp
        c.pole_target = ao
        c.pole_subtarget = f"pol.{sd}"
        c.pole_angle = 0.0 if sd == "L" else math.pi
        c.chain_count = 2
        c.name = "ik"
        if domare:
            c.influence = 0.0
    for bn in ("klubba", "grepp.ovre", "grepp.nedre", "pol.L", "pol.R"):
        arm.bones[bn].hide = True
    ao["malvakt"] = malvakt
    ao["domare"] = domare
    ao["vanster"] = vanster
    return ao
