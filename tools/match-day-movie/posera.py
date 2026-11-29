"""
Hur spelarna står och rör sig: en pose räknas fram ur några få värden —
fart, stegets fas, hur djupt de går ner, hur de lutar i svängen — och vad de
gör: åker, tekar, jublar, står i mål eller kastar sig.

posa() sätter skelettets kanaler (utom klubban); klubba() lägger klubban
efter att Blender räknat fram ryggens läge, och händerna följer den med IK.
"""

import math

from mathutils import Matrix, Vector

L1, L2, FOTLED = 0.42, 0.36, 0.12        # lår, smalben, fotledens höjd över isen
HOFT_Z = 0.90


def _r(g):
    return math.radians(g)


def ben(A, fas, huk, typ, side):
    """Ett bens vinklar i världen (lår x, lår z, knä x) för sidan
    side = +1 (vänster, +x) eller −1. A = stegets storlek 0–1."""
    ph = fas + (0.0 if side > 0 else math.pi)
    push = max(0.0, math.sin(ph))
    rec = max(0.0, -math.sin(ph))
    if typ == "tekning":
        return -_r(72), -side * _r(14), _r(98)
    if typ == "malvakt":
        return -_r(58), -side * _r(22), _r(80)
    if typ == "butterfly":
        return -_r(84), side * _r(10), _r(128)
    if typ in ("sta", "domare_sta"):
        return -_r(14), -side * _r(5), _r(22)
    lar_x = -_r(36 + 18 * huk) + A * _r(44) * push - A * _r(14) * rec
    lar_z = -side * (_r(4) + A * _r(30) * push)
    kna = _r(60 + 24 * huk) - A * _r(40) * push + A * _r(28) * rec
    if typ == "jubel":
        lar_x, kna = -_r(20), _r(30)
    return lar_x, lar_z, kna


def hojd(lar_x, lar_z, kna):
    a2 = lar_x + kna
    v = (L1 * math.cos(lar_x) + L2 * math.cos(a2)) * math.cos(lar_z)
    fram = L1 * math.sin(-lar_x) - L2 * math.sin(a2)
    return v + FOTLED, fram


def posa(ao, p):
    """p: fart (m/s), fas (rad), huk 0–1, roll (rad, + = lutar åt höger),
    typ ('aka', 'tekning', 'jubel', 'malvakt', 'butterfly', 'sta',
    'domare'), vrid (överkroppens vridning, rad)."""
    pb = ao.pose.bones
    typ = p.get("typ", "aka")
    fart, fas, huk = p.get("fart", 0.0), p.get("fas", 0.0), p.get("huk", 0.0)
    if typ == "domare":
        huk = 0.0
    luta = {"tekning": 48, "malvakt": 28, "butterfly": 12, "jubel": 6, "sta": 8, "domare_sta": 6}.get(
        typ, 14 + 26 * min(1.0, fart / 8.0) + 10 * huk)
    if typ == "domare":
        luta = 8 + 12 * min(1.0, fart / 8.0)
    luta = _r(luta)
    backen = 0.35 * luta
    btyp = "aka" if typ == "domare" else typ
    A = p.get("steg", min(1.0, fart / 7.5)) * (0.7 if typ == "domare" else 1.0)
    vinklar = {s: ben(A, fas, huk, btyp, s) for s in (1, -1)}
    hojder = {s: hojd(*vinklar[s]) for s in (1, -1)}
    h = max(hojder[1][0], hojder[-1][0])
    fram = (hojder[1][1] + hojder[-1][1]) / 2
    pb["backen"].location = (0, h - HOFT_Z, -fram * 0.8)
    pb["backen"].rotation_euler = (backen, p.get("vrid", 0.0) * 0.3 + 0.07 * math.sin(fas) * A, 0)
    pb["rygg"].rotation_euler = (luta - backen, p.get("vrid", 0.0) * 0.7, 0)
    pb["huvud"].rotation_euler = (-luta * 0.85 + p.get("nick", 0.0), p.get("titta", 0.0), 0)
    pb["rot"].rotation_euler = (0, 0, p.get("roll", 0.0))
    for s, sd in ((1, "L"), (-1, "R")):
        lx, lz, kn = vinklar[s]
        pb[f"lar.{sd}"].rotation_euler = (lx - backen, 0, lz)
        pb[f"smalben.{sd}"].rotation_euler = (kn, 0, (s * _r(55) if typ == "butterfly" else 0.0))
        pb[f"fot.{sd}"].rotation_euler = (-(lx + kn) + _r(4), 0, 0)
    # Armar utan klubba: domaren pendlar, målvaktens plockhand ut åt sidan.
    for sd, s in (("L", 1), ("R", -1)):
        pb[f"overarm.{sd}"].rotation_euler = (0, 0, 0)
        pb[f"underarm.{sd}"].rotation_euler = (0, 0, 0)
    if typ in ("domare", "domare_sta"):
        A = min(1.0, fart / 7.0)
        for sd, s in (("L", 1), ("R", -1)):
            pb[f"overarm.{sd}"].rotation_euler = (s * 0.35 * A * math.sin(fas) - 0.2, 0, -s * 0.12)
            pb[f"underarm.{sd}"].rotation_euler = (-0.5, 0, 0)
    if typ in ("malvakt", "butterfly"):
        pb["overarm.L"].rotation_euler = (-0.5, 0, -0.7)
        pb["underarm.L"].rotation_euler = (-0.9, 0, 0)


def klubba(ao, p):
    """Lägg klubban: övre handen framför magen, bladet på isen framför och
    åt fattningssidan. Anropas efter att Blender uppdaterat skelettet.
    Returnerar (location, quaternion) för benet 'klubba'."""
    pb = ao.pose.bones
    typ = p.get("typ", "aka")
    v = 1 if ao.get("vanster", True) else -1        # bladets sida
    R = pb["rygg"].matrix
    fart, fas = p.get("fart", 0.0), p.get("fas", 0.0)
    A = min(1.0, fart / 7.5)
    if typ == "jubel":
        bo = R @ Vector((-v * 0.18, 0.62, 0.10))
        rikt = Vector((v * 0.75, 0.15, 0.55)).normalized()
        blad = bo + rikt * 1.45
    elif typ in ("malvakt", "butterfly"):
        bo = R @ Vector((-0.30, 0.0, 0.32))
        blad = Vector((-0.05, -0.62, 0.03))
    else:
        bo = R @ Vector((-v * 0.10, 0.02, 0.30))
        sving = 0.14 * A * math.sin(fas) + p.get("klubbsida", 0.0)
        utat = {"tekning": 0.15}.get(typ, 0.32)
        blad = Vector((v * utat + sving, -1.2, 0.03))
        if typ == "tekning":
            blad = Vector((v * 0.12, -0.75, 0.03))
        hz = bo.z - 0.03
        hl = math.sqrt(max(0.05, 1.45 ** 2 - hz * hz))
        d = Vector((blad.x - bo.x, blad.y - bo.y))
        if d.length < 1e-6:
            d = Vector((0, -1))
        d.normalize()
        blad = Vector((bo.x + d.x * hl, bo.y + d.y * hl, 0.03))
    y = (blad - bo).normalized()
    x = Vector((0, 0, 1)).cross(y)
    if x.length < 1e-4:
        x = Vector((1, 0, 0))
    x.normalize()
    z = x.cross(y)
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = bo
    pb["klubba"].matrix = m
    return tuple(pb["klubba"].location), tuple(pb["klubba"].rotation_quaternion)
