"""
Matchen på tv: vem som åker var, tagning för tagning, och var pucken är.

Varje tagning i manus.TV har en koreografi: en funktion som för varje
aktör ger ett mål — var den vill vara just nu, vad den gör (åker, tekar,
jublar, står i mål) och ibland åt vilket håll den tittar. simulera() låter
aktörerna följa sina mål med en dämpad fjäder, så att de accelererar,
glider och svänger som skridskoåkare, och räknar fram fart, riktning, steg
och lutning ruta för ruta. Mellan tagningarna får allt hoppa: det är ett
klipp, och ingen ser kontinuiteten.

Ren Python (math), så att den går att pröva utan Blender.
"""

import math
import random

FPS = 30
HZ = 120

# (id, lag, nummer, roll, vänsterfattad)
TRUPP = [
    ("ifb_c", "ifb", 87, "c", True), ("ifb_lw", "ifb", 21, "lw", True), ("ifb_rw", "ifb", 8, "rw", False),
    ("ifb_ld", "ifb", 4, "ld", True), ("ifb_rd", "ifb", 44, "rd", False), ("ifb_g", "ifb", 31, "g", True),
    ("ske_c", "ske", 11, "c", True), ("ske_lw", "ske", 19, "lw", True), ("ske_rw", "ske", 23, "rw", False),
    ("ske_ld", "ske", 6, "ld", True), ("ske_rd", "ske", 72, "rd", True), ("ske_g", "ske", 30, "g", True),
    ("dom1", "domare", 0, "dom", True), ("dom2", "domare", 0, "dom", True),
    ("lin1", "linje", 0, "lin", True), ("lin2", "linje", 0, "lin", True),
]
IDS = [a[0] for a in TRUPP]
LAG = {a[0]: a[1] for a in TRUPP}
ROLL = {a[0]: a[3] for a in TRUPP}
SKATERS = {lag: [a[0] for a in TRUPP if a[1] == lag and a[3] != "g"] for lag in ("ifb", "ske")}
BORTA = (0.0, 60.0, -4.0)      # utanför bild, under golvet


class Mal:
    __slots__ = ("x", "y", "typ", "titta", "huk", "fast", "w", "nick", "steg")

    def __init__(self, x, y, typ="aka", titta=None, huk=0.0, fast=False, w=None, nick=0.0, steg=None):
        self.x, self.y, self.typ, self.titta, self.huk = x, y, typ, titta, huk
        self.fast = fast          # stå exakt där (ingen fjäder)
        self.w = w                # fjäderns styvhet; None = standard
        self.nick = nick
        self.steg = steg


# ── Hjälpare ─────────────────────────────────────────────────────────────────
def bana(punkter, t):
    """Mjuk kurva genom [(t, x, y), ...] (Hermite med tangenter i tid, så
    att farten inte hackar vid punkterna)."""
    if t <= punkter[0][0]:
        return punkter[0][1], punkter[0][2]
    if t >= punkter[-1][0]:
        return punkter[-1][1], punkter[-1][2]
    n = len(punkter)
    for i in range(n - 1):
        if punkter[i][0] <= t <= punkter[i + 1][0]:
            break

    def tangent(j):
        a, c = punkter[max(0, j - 1)], punkter[min(n - 1, j + 1)]
        d = max(1e-9, c[0] - a[0])
        return (c[1] - a[1]) / d, (c[2] - a[2]) / d

    p1, p2 = punkter[i], punkter[i + 1]
    h = p2[0] - p1[0]
    u = (t - p1[0]) / max(1e-9, h)
    m1, m2 = tangent(i), tangent(i + 1)
    h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
    return tuple(h00 * p1[k + 1] + h10 * h * m1[k] + h01 * p2[k + 1] + h11 * h * m2[k] for k in (0, 1))


def slinga(cx, cy, rx, ry, v, t, fas0=0.0, riktning=1):
    """Punkt på en ellips som åks med farten v (ungefär)."""
    r = (rx + ry) / 2
    a = fas0 + riktning * v * t / r
    return cx + rx * math.cos(a), cy + ry * math.sin(a)


def inom(x, y, marg=1.0):
    return max(-30 + marg, min(30 - marg, x)), max(-15 + marg, min(15 - marg, y))


def vagg(t, f, a, seed):
    """Långsam slingring, så att ingen står helt stilla."""
    r = random.Random(seed)
    p1, p2 = r.uniform(0, 6.3), r.uniform(0, 6.3)
    return a * math.sin(t * f + p1) + 0.5 * a * math.sin(t * f * 2.3 + p2)


def domare_i_spel(px, t):
    return {
        "dom1": Mal(*inom(px - 9 + vagg(t, 0.5, 1.5, 1), -13.2), "domare"),
        "dom2": Mal(*inom(min(px + 13, 25.5), 12.8 + vagg(t, 0.4, 0.5, 2)), "domare"),
        "lin1": Mal(-7.6 if px < 0 else 7.6, -14.0, "domare", titta=math.pi / 2),
        "lin2": Mal(7.6 if px < 0 else -7.6, 14.0, "domare", titta=-math.pi / 2),
    }


def formation(px, py, t, ifb_anfaller=True):
    """Spelarna efter puckens läge, när ingen är särskilt koreograferad."""
    ut = {}
    s = 1 if ifb_anfaller else -1           # IFB anfaller mot +x
    a, f = SKATERS["ifb"], SKATERS["ske"]
    anf, forsv = (a, f) if ifb_anfaller else (f, a)
    # Anfallande lag (mot +s): forwards runt pucken, backar på blålinjen.
    pos_anf = {"c": (px - s * 3, py * 0.6), "lw": (px - s * 1, 8.5), "rw": (px - s * 2, -8.5),
               "ld": (px - s * 13, 4.5), "rd": (px - s * 13, -4.5)}
    pos_for = {"c": (px + s * 3, py * 0.7), "lw": (px + s * 7, 7.0), "rw": (px + s * 7, -7.0),
               "ld": (px + s * 11, 3.5), "rd": (px + s * 11, -3.5)}
    for lst, pos, seed in ((anf, pos_anf, 10), (forsv, pos_for, 20)):
        for i, aid in enumerate(lst):
            x, y = pos[ROLL[aid]]
            x += vagg(t, 0.7, 1.6, seed + i)
            y += vagg(t, 0.55, 1.4, seed + 5 + i)
            if ROLL[aid] in ("ld", "rd"):
                x = max(-24, min(24, x))
            ut[aid] = Mal(*inom(x, y, 1.5), w=2.6)
    ut["ifb_g"] = Mal(-25.3 + 0.3 * math.cos(math.atan2(py, px + 26)), 0.6 * math.sin(math.atan2(py, px + 26)),
                      "malvakt", titta=math.atan2(py, px + 26), fast=False, w=6)
    ut["ske_g"] = Mal(25.3 - 0.3 * math.cos(math.atan2(py, 26 - px)), 0.6 * math.sin(math.atan2(py, 26 - px)),
                      "malvakt", titta=math.atan2(py, px - 26), w=6)
    ut.update(domare_i_spel(px, t))
    return ut


# ── Tagningarna ──────────────────────────────────────────────────────────────
def uppvarmning(t):
    ut = {}
    for lag, cx, rikt, seed in (("ifb", -13.5, 1, 1), ("ske", 13.5, -1, 2)):
        for i, aid in enumerate(SKATERS[lag]):
            r = random.Random(seed * 10 + i)
            rx, ry, v = 9.5 + r.uniform(-0.6, 0.6), 6.0 + r.uniform(-0.5, 0.5), 5.2 + r.uniform(-0.2, 0.2)
            fas0 = i * 2 * math.pi / 5 + r.uniform(-0.3, 0.3)
            if aid == "ifb_c":
                # #87 åker längs närsidan medan teleobjektivet följer honom
                # (33,3–35,6): mitt på närsidan 34,4.
                rx, ry, v = 9.5, 6.0, 5.2
                fas0 = -math.pi / 2 - v * 34.4 / ((rx + ry) / 2)
            x, y = slinga(cx, 0, rx, ry, v, t, fas0, rikt)
            ut[aid] = Mal(x, y, huk=0.1)
    ut["ifb_g"] = Mal(-25.0 + 0.4 * math.sin(t * 0.8), 0.5 * math.sin(t * 0.5), "malvakt", titta=0.0, w=3)
    ut["ske_g"] = Mal(25.0 - 0.4 * math.sin(t * 0.7), 0.5 * math.sin(t * 0.6 + 1), "malvakt", titta=math.pi, w=3)
    for i, (aid, (x, y)) in enumerate(zip(("dom1", "dom2", "lin1", "lin2"),
                                          ((-1.4, -13.0), (0.2, -13.6), (1.5, -13.1), (0.6, -12.3)))):
        ut[aid] = Mal(x, y, "domare_sta", titta=math.pi / 2 + (i - 1.5) * 0.6, fast=True)
    return ut


INTAG_START = 38.5
GRIND = (-8.0, 14.2)


def intag(t):
    """Intåget: Skellefteå står på sin blålinje i mörkret; Björklöven åker
    ut genom grinden en och en, målvakten först, och in i en stor slinga
    runt sin planhalva."""
    ut = {}
    for i, aid in enumerate(["ske_lw", "ske_c", "ske_rw", "ske_ld", "ske_rd"]):
        ut[aid] = Mal(8.2 + 0.3 * (i % 2), -6 + 3 * i, "sta", titta=math.pi, fast=True)
    ut["ske_g"] = Mal(25.2, 0.0, "malvakt", titta=math.pi, fast=True)
    ordning = ["ifb_g", "ifb_c", "ifb_lw", "ifb_rw", "ifb_ld", "ifb_rd"]
    for i, aid in enumerate(ordning):
        t0 = INTAG_START + 0.55 * i
        if t < t0:
            ut[aid] = Mal(GRIND[0], 16.5, fast=True, titta=-math.pi / 2)
            continue
        u = t - t0
        if aid == "ifb_g":
            p = bana([(0, GRIND[0], 16.0), (0.8, GRIND[0] - 0.5, 12.0), (2.6, -16.0, 4.0), (4.2, -24.8, 0.3),
                      (5.0, -25.2, 0.0)], u)
            typ = "aka" if u < 4.6 else "malvakt"
            ut[aid] = Mal(*p, typ, titta=0.0 if u > 4.6 else None, w=7)
            continue
        # In genom grinden, sedan slingan moturs runt (−12, 0).
        if u < 0.9:
            p = bana([(0, GRIND[0], 16.0), (0.5, GRIND[0] - 0.4, 12.5), (0.9, GRIND[0] - 1.6, 9.6)], u)
        else:
            p = slinga(-12.5, 0, 10.5, 8.8, 7.0, u - 0.9, math.radians(75), 1)
        ut[aid] = Mal(*p, huk=0.2, w=8)
    for i, (aid, (x, y)) in enumerate(zip(("dom1", "dom2", "lin1", "lin2"),
                                          ((-1.4, -13.0), (0.2, -13.6), (1.5, -13.1), (0.6, -12.3)))):
        ut[aid] = Mal(x, y, "domare_sta", titta=math.pi / 2 + (i - 1.5) * 0.6, fast=True)
    return ut


def tekning(t):
    """Nedsläppet på mitten: centrarna tekar, domaren släpper pucken 46,6."""
    ut = {
        "ifb_c": Mal(-0.72, 0.0, "tekning", titta=0.0, fast=t < 46.85),
        "ske_c": Mal(0.72, 0.0, "tekning", titta=math.pi, fast=t < 46.85),
        "ifb_lw": Mal(-1.0, 5.2, "tekning", titta=0.0, huk=0.6, fast=True),
        "ifb_rw": Mal(-1.0, -5.2, "tekning", titta=0.0, huk=0.6, fast=True),
        "ske_lw": Mal(1.0, -5.2, "tekning", titta=math.pi, fast=True),
        "ske_rw": Mal(1.0, 5.2, "tekning", titta=math.pi, fast=True),
        "ifb_ld": Mal(-8.0, 3.5, "sta", titta=0.0, fast=True), "ifb_rd": Mal(-8.0, -3.5, "sta", titta=0.0, fast=True),
        "ske_ld": Mal(8.0, -3.5, "sta", titta=math.pi, fast=True), "ske_rd": Mal(8.0, 3.5, "sta", titta=math.pi, fast=True),
        "ifb_g": Mal(-25.2, 0, "malvakt", titta=0.0, fast=True), "ske_g": Mal(25.2, 0, "malvakt", titta=math.pi, fast=True),
        "dom1": Mal(0.0, 1.6 if t < 46.7 else 3.2, "domare_sta" if t < 46.7 else "domare", titta=-math.pi / 2),
        "dom2": Mal(-9.0, -13.0, "domare_sta", titta=math.pi / 2, fast=True),
        "lin1": Mal(-7.6, -14.0, "domare_sta", titta=math.pi / 2, fast=True),
        "lin2": Mal(7.6, 14.0, "domare_sta", titta=-math.pi / 2, fast=True),
    }
    if t > 46.85:
        # Kampen om pucken: centrarna reser sig, IFB vinner den bakåt.
        u = t - 46.85
        ut["ifb_c"] = Mal(-0.7 - 1.5 * u, 0.5 * u, "aka", titta=0.0, w=5)
        ut["ske_c"] = Mal(0.7 - 1.0 * u, 0.2, "aka", titta=math.pi, w=5)
        for aid, (x, y) in (("ifb_lw", (1.5, 6)), ("ifb_rw", (2.5, -6)), ("ske_lw", (-1, -4)), ("ske_rw", (-1, 4))):
            ut[aid] = Mal(x, y, w=3)
    return ut


def spel_1(t):
    # Pucken: LD → LW längs sargen → in i hörnet.
    px, py = puck_bana_spel_1(t)
    ut = formation(px, py, t, True)
    ut["ifb_ld"] = Mal(*bana([(47.3, -9, 3.5), (47.9, -7.5, 4.0), (49.0, -2, 5.0), (50.2, 4, 4.5)], t), w=6)
    ut["ifb_lw"] = Mal(*bana([(47.3, -3.5, 10.5), (48.3, -0.5, 9.8), (49.3, 8.5, 10.4), (50.2, 17, 9)], t), w=7)
    ut["ske_rd"] = Mal(*bana([(47.3, 6, 6), (48.5, 6, 8), (49.4, 13, 10.5), (50.2, 21, 10)], t), w=5)
    return ut


def puck_bana_spel_1(t):
    return bana([(47.5, -7.0, 3.6), (47.9, -6.8, 4.2), (48.3, -0.2, 9.0), (49.3, 9.6, 10.0), (49.8, 25.5, 11.0),
                 (50.2, 27.6, 4.0)], t)


def spel_2(t):
    # Senare i matchen: Skellefteå för upp pucken, IFB:s back petar loss den.
    px, py = bana([(49.8, 13, -3), (51.2, 0.5, -4.2), (51.6, -2.5, -6.5), (52.2, -4.5, -6.0)], t)
    ut = formation(px, py, t, False)
    ut["ske_c"] = Mal(*bana([(49.8, 14, -2.2), (51.2, 1.6, -3.8), (52.2, -3, -2.0)], t), w=7)
    ut["ifb_rd"] = Mal(*bana([(49.8, -4, -5), (51.0, -2.5, -4.6), (51.3, -1.2, -4.5), (52.2, -2.5, -7)], t),
                       titta=0.0, w=6)
    ut["ifb_c"] = Mal(*bana([(49.8, 4, -1), (51.0, -1, -4), (51.7, -2.8, -6.6), (52.2, -1, -7)], t), w=6)
    return ut


def folj_87(t):
    """#87 med pucken genom mittzonen, från vänster till höger."""
    p = bana([(51.6, -15.0, -5.8), (52.0, -13.0, -6.0), (53.0, -6.0, -5.2), (54.0, 1.5, -4.0), (54.4, 4.5, -3.6)], t)
    ut = formation(p[0] + 3, p[1], t, True)
    ut["ifb_c"] = Mal(*p, w=10, huk=0.25)
    ut["ske_lw"] = Mal(*bana([(51.6, -2, -2), (53.0, -2.5, -3.2), (54.0, 2.8, -2.8)], t), w=5)
    ut["ifb_lw"] = Mal(*bana([(51.6, -16, 3), (54.0, -1, 4)], t), w=5)
    # Linjedomaren på närsidan står vid andra blålinjen, ur vägen för
    # glaskameran som följer #87.
    ut["lin1"] = Mal(7.6, -14.0, "domare_sta", titta=math.pi / 2, fast=True)
    return ut


def puck_spel_3(t):
    return bana([(53.8, 18, 8), (55.0, 22, 2), (56.2, 14, -3)], t)


def spel_3(t):
    px, py = puck_spel_3(t)
    return formation(px, py, t, True)


# #87:s anfall. Farten ligger kring 9–10 m/s, som en spelare i full fart.
# Passningen tas emot 56,35, skottet går 57,7 från höga slottet och sitter i
# krysset 58,0; mållampan och lampans strobe 58,05.
ANFALL = [(55.0, -7.0, -4.0), (56.0, 1.0, -6.0), (56.35, 3.3, -6.6), (57.0, 9.2, -7.4), (57.45, 13.3, -7.0),
          (57.7, 15.6, -6.0), (58.05, 18.0, -5.4), (58.8, 21.5, -8.4), (59.6, 23.6, -11.2), (60.4, 24.2, -12.1)]
SKOTT_T = 57.7


def anfall(t):
    """#87 tar emot vid egen blålinje, går upp längs högerkanten, skär in och
    skjuter i krysset 57,75 — målet 58,05. Sedan jublet mot hörnet."""
    px = max(-9.0, min(20.0, bana(ANFALL, min(t, SKOTT_T))[0]))
    ut = formation(px, -3, t, True)
    typ = "jubel" if t > 58.2 else "aka"
    ut["ifb_c"] = Mal(*bana(ANFALL, t), typ, w=12, huk=0.3 if t < SKOTT_T else 0.0)
    ut["ifb_rd"] = Mal(*bana([(55.0, -12, -1.5), (56.0, -9.4, -3.0), (57.0, -4, -2), (58.0, 4, -1)], t), w=6)
    ut["ske_rd"] = Mal(*bana([(55.0, 0, -5), (56.0, 5.5, -7.0), (57.0, 12.5, -8.0), (57.7, 18.2, -6.6),
                              (58.4, 21.0, -5.8), (59.5, 21, -6)], t), w=7)
    ut["ske_ld"] = Mal(*bana([(55.0, 3, 2), (56.4, 12, 2), (57.6, 20.5, 0.2), (59.5, 21.5, 2)], t), w=6)
    ut["ske_c"] = Mal(*bana([(55.0, -2, 1), (56.4, 7, 0), (57.6, 14, -2.5), (59.5, 17, -3)], t), w=5)
    ut["ifb_lw"] = Mal(*bana([(55.0, -6, 7), (56.4, 5, 6.5), (57.7, 17.5, 3.0), (58.6, 20.5, -4),
                              (60.0, 23.5, -11.0)], t), "jubel" if t > 58.3 else "aka", w=6)
    ut["ifb_rw"] = Mal(*bana([(55.0, -8, -1), (56.4, 3, -1), (57.7, 13, 1.0), (59.2, 22.5, -9),
                              (60.4, 23.4, -11.6)], t), "jubel" if t > 58.5 else "aka", w=6)
    ut["ifb_ld"] = Mal(*bana([(55.0, -12, 3), (57.0, 1, 3), (58.5, 10, -4), (60.2, 22.5, -11.8)], t), w=5)
    # Målvakten flyttar sig mot skottsidan och går ner för sent.
    if t < 57.3:
        g = Mal(25.35, -0.25, "malvakt", titta=math.pi + 0.3, w=6)
    elif t < 57.8:
        g = Mal(25.32, -0.40, "malvakt", titta=math.pi + 0.5, w=9)
    else:
        g = Mal(25.32, -0.40, "butterfly", titta=math.pi + 0.5, w=9, nick=0.35 if t > 58.6 else 0.0)
    ut["ske_g"] = g
    return ut


KRAM = (24.25, -12.15)


def jubel(t):
    """Kramen vid sargen i hörnet; publiken bakom glaset."""
    ut = formation(15, -5, t, True)
    for i, aid in enumerate(["ifb_c", "ifb_lw", "ifb_rw", "ifb_ld", "ifb_rd"]):
        a = i * 2 * math.pi / 5 + 0.4
        r = 0.55 if aid != "ifb_c" else 0.0
        x = KRAM[0] + r * math.cos(a) + 0.08 * math.sin(t * 3 + i)
        y = KRAM[1] + r * math.sin(a) * 0.7 + 0.05 * math.cos(t * 2.5 + i)
        ut[aid] = Mal(x, y, "jubel" if (i + int(t * 1.2)) % 3 else "sta",
                      titta=math.atan2(KRAM[1] - y, KRAM[0] - x) if aid != "ifb_c" else -math.pi / 2 + 0.3,
                      w=8)
    ut["ske_g"] = Mal(25.25, -0.55, "butterfly", titta=math.pi + 0.35, nick=0.45, fast=True)
    for aid, p in (("ske_c", (18, -2)), ("ske_rd", (20.5, -4)), ("ske_ld", (21.5, 1.5)), ("ske_lw", (16, 4)),
                   ("ske_rw", (14, -6))):
        ut[aid] = Mal(p[0] + vagg(t, 0.3, 0.8, hash(aid) % 97), p[1], "sta", nick=0.3, w=2)
    return ut


def jubel_bred(t):
    ut = jubel(t)
    u = max(0.0, t - 63.0)
    for i, aid in enumerate(["ifb_c", "ifb_lw", "ifb_rw", "ifb_ld", "ifb_rd"]):
        if u > 0:
            ut[aid] = Mal(KRAM[0] - u * 4.5 - i * 1.2, KRAM[1] + u * 2.0 + i * 0.6, w=3)
    return ut


def slutsignal(t):
    """Slutsignalen: Björklöven samlas runt sin målvakt, Skellefteå åker av
    mot båset med böjda huvuden."""
    u = t - 66.0
    ut = {}
    start = {"ifb_c": (2, -3), "ifb_lw": (5, 6), "ifb_rw": (-3, -8), "ifb_ld": (-9, 3), "ifb_rd": (-6, -4)}
    for i, (aid, (x0, y0)) in enumerate(start.items()):
        a = i * 2 * math.pi / 5
        mx, my = -23.4 + 1.1 * math.cos(a), 0.9 * math.sin(a)
        k = min(1.0, max(0.0, (u - 0.2 * i) / 3.2))
        k = k * k * (3 - 2 * k)
        ut[aid] = Mal(x0 + (mx - x0) * k, y0 + (my - y0) * k, "jubel" if k > 0.85 else "aka", w=4)
    ut["ifb_g"] = Mal(-24.6, 0.0, "jubel", titta=0.0, w=3)
    for i, aid in enumerate(SKATERS["ske"]):
        ut[aid] = Mal(*bana([(66.0, 6 + 3 * i, -4 + 2 * i), (70.0, 7 + 1.4 * i, 13.5)], t), "aka", nick=0.5, w=2,
                      steg=0.35)
    ut["ske_g"] = Mal(*bana([(66.0, 25.2, 0), (67.0, 25.2, 0), (70.0, 14, 11)], t), "aka", nick=0.5, w=2, steg=0.3)
    ut.update(domare_i_spel(-5, t))
    ut["dom1"] = Mal(0, -1.5, "domare_sta", titta=math.pi / 2, w=2)
    ut["dom2"] = Mal(0.8, -1.0, "domare_sta", titta=math.pi / 2 + 0.5, w=2)
    return ut


def hyllning(t):
    """Laget tackar hemmaklacken bakom målet: på en rad, klubborna i luften."""
    u = t - 70.0
    ut = {}
    for i, aid in enumerate(["ifb_rd", "ifb_lw", "ifb_c", "ifb_g", "ifb_rw", "ifb_ld"]):
        y = -6.25 + 2.5 * i
        x = -10.0 - u * 0.9
        ut[aid] = Mal(x, y, "jubel", titta=math.pi, w=4, steg=0.2)
    for aid in SKATERS["ske"] + ["ske_g"]:
        ut[aid] = Mal(BORTA[0], BORTA[1], fast=True)
    for aid in ("dom1", "dom2", "lin1", "lin2"):
        ut[aid] = Mal(5 + 1.2 * IDS.index(aid) % 4, -13.5, "domare_sta", titta=math.pi / 2, fast=True)
    return ut


KOREO = {
    "uppvarmning": uppvarmning, "uppvarmning_tat": uppvarmning, "uppvarmning_2": uppvarmning,
    "intag": intag, "intag_grind": intag, "intag_sarg": intag, "intag_linje": intag,
    "tekning": tekning, "spel": spel_1, "spel_2": spel_2, "folj_87": folj_87, "spel_3": spel_3,
    "anfall": anfall, "jubel": jubel, "jubel_bred": jubel_bred, "slutsignal": slutsignal,
    "hyllning": hyllning,
}


# ── Pucken ───────────────────────────────────────────────────────────────────
# (från, till, sätt, vad): 'bar' = på aktörens blad, 'linje' = rakt mellan
# två punkter (x, y, z), 'borta' = inte i bild.
PUCK = [
    (0.0, 46.5, "borta", None),
    (46.5, 46.62, "linje", ((0.0, 0.85, 1.15), (0.0, 0.85, 1.15))),
    (46.62, 46.85, "fall", ((0.0, 0.85, 1.15), (0.0, 0.05, 0.0))),
    (46.85, 47.5, "linje", ((0.0, 0.05, 0.0), (-4.6, 2.7, 0.0))),
    (47.5, 50.0, "fn", "spel_1"),
    (50.0, 51.2, "bar", "ske_c"),
    (51.2, 51.65, "linje", ("bar:ske_c", (-2.6, -6.3, 0.0))),
    (51.65, 54.0, "bar", "ifb_c"),
    (54.0, 56.0, "fn", "spel_3"),
    (56.0, 56.05, "bar", "ifb_rd"),
    (56.05, 56.35, "linje", ("bar:ifb_rd", "bar:ifb_c")),
    (56.35, 57.7, "bar", "ifb_c"),
    (57.7, 58.0, "linje", ("bar:ifb_c", (25.95, 0.55, 0.88))),
    (58.0, 58.06, "linje", ((25.95, 0.55, 0.88), (26.55, 0.35, 0.55))),
    (58.06, 58.35, "linje", ((26.55, 0.35, 0.55), (26.5, 0.3, 0.0))),
    (58.35, 66.0, "linje", ((26.5, 0.3, 0.0), (26.5, 0.3, 0.0))),
    (66.0, 999.0, "borta", None),
]


# ── Simuleringen ─────────────────────────────────────────────────────────────
class Tillstand:
    __slots__ = ("x", "y", "rikt", "fart", "fas", "roll", "typ", "huk", "steg", "nick", "vx", "vy")


def simulera(koreo, t0, t1, forspel=1.5):
    """Kör koreografin från t0 − forspel till t1 och returnera
    {aktör: [Tillstand per filmruta f]} för rutorna i [t0, t1]."""
    dt = 1.0 / HZ
    stat = {}
    ut = {a: {} for a in IDS}
    n = int(round((t1 - t0 + forspel) * HZ)) + 1
    ta = t0 - forspel
    for k in range(n):
        t = ta + k * dt
        mal = koreo(t)
        for aid in IDS:
            m = mal.get(aid) or Mal(BORTA[0], BORTA[1], fast=True)
            s = stat.get(aid)
            if s is None:
                s = dict(x=m.x, y=m.y, vx=0.0, vy=0.0, rikt=m.titta if m.titta is not None else math.pi / 2,
                         fas=random.Random(hash(aid) % 1000).uniform(0, 6.28), roll=0.0, steg=0.0)
                stat[aid] = s
            if m.fast:
                nvx, nvy = (m.x - s["x"]) / dt, (m.y - s["y"]) / dt
                if math.hypot(nvx, nvy) > 12:      # hopp: ingen fart
                    nvx = nvy = 0.0
                s["x"], s["y"], s["vx"], s["vy"] = m.x, m.y, nvx * 0.0, nvy * 0.0
            else:
                w = m.w or 4.0
                mvx, mvy = 0.0, 0.0
                if "mx" in s:
                    mvx, mvy = (m.x - s["mx"]) / dt, (m.y - s["my"]) / dt
                    mv = math.hypot(mvx, mvy)
                    if mv > 11.0:          # målet hoppade: följ inte hoppet
                        mvx, mvy = (0.0, 0.0) if mv > 30 else (mvx * 11 / mv, mvy * 11 / mv)
                ax = w * w * (m.x - s["x"]) + 2 * w * (mvx - s["vx"])
                ay = w * w * (m.y - s["y"]) + 2 * w * (mvy - s["vy"])
                s["vx"] += ax * dt
                s["vy"] += ay * dt
                v = math.hypot(s["vx"], s["vy"])
                if v > 10.5:
                    s["vx"] *= 10.5 / v
                    s["vy"] *= 10.5 / v
                s["x"] += s["vx"] * dt
                s["y"] += s["vy"] * dt
            s["mx"], s["my"] = m.x, m.y
            v = math.hypot(s["vx"], s["vy"])
            # Riktningen: titta om den är satt, annars dit farten pekar.
            if m.titta is not None:
                onskad = m.titta
            elif v > 0.7:
                onskad = math.atan2(s["vy"], s["vx"])
            else:
                onskad = s["rikt"]
            d = (onskad - s["rikt"] + math.pi) % (2 * math.pi) - math.pi
            maxv = 7.0 * dt
            forra = s["rikt"]
            s["rikt"] += max(-maxv, min(maxv, d * 0.25))
            omega = (s["rikt"] - forra) / dt
            s["roll"] += (max(-0.45, min(0.45, -omega * v * 0.06)) - s["roll"]) * 0.08
            # Steget: aktivt när farten är hög; glid när man saktar in.
            stegmal = m.steg if m.steg is not None else min(1.0, v / 7.0)
            s["steg"] += (stegmal - s["steg"]) * 0.05
            s["fas"] += 2 * math.pi * v / 2.9 * dt
            f = t * FPS + 1
            if t >= t0 - 1e-9 and abs(f - round(f)) < 1e-6:
                st = Tillstand()
                st.x, st.y, st.rikt, st.fart, st.fas = s["x"], s["y"], s["rikt"], v, s["fas"]
                st.roll, st.typ, st.huk, st.steg, st.nick = s["roll"], m.typ, m.huk, s["steg"], m.nick
                st.vx, st.vy = s["vx"], s["vy"]
                ut[aid][int(round(f))] = st
    return ut


PUCK_FN = {"spel_1": puck_bana_spel_1, "spel_3": puck_spel_3}


def puck_segment(t):
    for a, b, satt, vad in PUCK:
        if a <= t < b:
            return a, b, satt, vad
    return PUCK[-1]
