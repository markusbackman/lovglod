"""
Manuset till Derbykvällen (kvall.py). Tider i sekunder från filmens början,
rutorna numreras från 1. Lägenheten, lampan och huset är Matchdags, så det
här skriver över Matchdags manus (skriv_over) innan scenen byggs.

Tv:n visar klipp ur simuleringen (tools/visionite-arena): kv0 inmarschen
(inmarsch(), intro.html), kvs matchstarten, kv2 utvisning och 1–1 i
powerplay, kv4 2–1 och slutsignalen (derbyKvall()). Skellefteås 0–1 har
hänt mellan tagningarna; poängtavlan visar det. TV_KLIPP säger vilken bildruta ur vilket klipp
tv:n visar vid varje sekund; kvall_tv.py lägger ut dem som en bildföljd.
Lampan reagerar i samma stund som tv:n — som en lampa med rätt inställd
tv-fördröjning.
"""

import math

FPS = 30
LANGD_S = 57.0

# Händelserna i filmen, sekunder.
INMARSCH = 5.6          # laget kommer ut på isen, sargen i grönt och gult: lampan vaknar
NEDSLAPP = 10.4         # matchstart, pucken släpps
UTVISNING = 12.3        # Skellefteå utvisas: powerplayets gröna ton
PP_MAL = 17.0           # 1–1 i powerplay
SLUTSPURT = 27.0        # tredje perioden, 1–1, slutminuterna: hjärtslaget
AVGORANDE = 36.0        # 2–1 med en minut kvar
SLUTSIGNAL = 42.0       # 2–1 håller, dansen

# Klippens loggade händelser (rutnummer i klippen, från derbyKvall()).
LJUS = [
    (0.0, "glod", {}),                                  # standby: glöden andas, matchen har inte börjat
    (INMARSCH + 0.2, "intag_block", {}),                # inmarschen: block i grönt och gult, som sargen
    (INMARSCH + 2.3, "intag_linje", {}),                # linjen växer från mitten
    (NEDSLAPP, "live", {"tona_s": 0.8}),                # nedsläpp: matchglöden
    (UTVISNING + 0.3, "pp", {"andel": 0.30, "tona_s": 1.5}),
    (PP_MAL, "mal", {"vikt": 150}),
    (SLUTSPURT, "hjarta", {"fran": 0.38, "till": 1.0}),
    (AVGORANDE, "mal", {"vikt": 255, "strobe_s": 4.0}),
    (SLUTSIGNAL, "dans", {"tona_s": 1.0}),
]

LAMPA_POS = (0.85, 1.88, 0.46)


def _lampa(x, y, z):
    """Millimeter i lampans system → meter i rummet (som manus.lampa)."""
    return (LAMPA_POS[0] + x / 1000, LAMPA_POS[1] + y / 1000, LAMPA_POS[2] + z / 1000)


# Tagningarna, i Matchdags format (se manus.py). Rummet: x åt öster, y mot
# tv-väggen, origo på golvet mitt i rummet. Tv:n står på x 0, lampan på x 0,85.
# Ingen tagning går nära tv:n: bilden från simuleringen är inte gjord för det.
#
# Ingen person i bild. Kameran är den som tittar: den går in och sätter sig i
# soffan, ser matchen i ögonhöjd från soffan, lutar sig fram i slutminuterna,
# far upp vid målen och sjunker tillbaka nöjd efteråt. Ingen tagning visar den
# tomma soffan.
#
# `bana`: nycklar (sekund i tagningen, kamera, sikte) i stället för fran/till.
# `gang`: (från, till) sekunder med steg i kameran. `hopp`: (sekund, sätter
# sig igen) — han far upp ur soffan och jublar.
OGA = (-0.40, -1.25, 1.07)          # ögonen, sittande i soffan
FRAMAT = (-0.36, -0.95, 0.99)       # ögonen, framåtlutad
LAMPAN = (0.85, 1.88, 0.66)

TAGNINGAR = [
    # Han kommer från köket och sätter sig: rummet, tv:n, lampan i standby.
    dict(namn="k_oppning", start=0.0, slut=5.0, plats="rum", klocka=("18:58", "18:59"),
         lins=26, bland=4.0, gang=(0.0, 2.9),
         bana=[(0.0, (1.90, -0.68, 1.63), (0.00, 1.85, 1.00)),
               (1.6, (0.85, -0.72, 1.61), (0.15, 1.85, 0.95)),
               (2.9, (-0.22, -0.74, 1.59), (0.30, 1.85, 0.90)),
               (3.8, (-0.40, -1.22, 1.04), (0.38, 1.85, 0.80)),
               (4.3, (-0.40, -1.24, 1.08), (0.40, 1.85, 0.80)),
               (5.0, OGA, (0.42, 1.85, 0.80))]),
    # Lampan på bänken, lågt från sidan, tv:n mjuk i bakgrunden: hallen
    # tänds på tv:n, laget kommer ut och lampan vaknar.
    dict(namn="k_vaknar", start=5.0, slut=9.0, plats="rum", klocka=("19:00", "19:00"),
         lins=45, bland=2.2, fyll=6.0, mjuk=True,
         fran=((1.60, 1.14, 0.67), (1.02, 1.96, 0.62)),
         till=((1.52, 1.22, 0.66), (1.00, 1.96, 0.62))),
    # Från köksdörren: tv-väggen snett, hyllan, lampan. Rummet dämpas, nedsläpp.
    dict(namn="k_inslapp", start=9.0, slut=11.5, plats="rum", klocka=("19:01", "19:01"),
         lins=28, bland=2.4, mjuk=True, fokus=(2.78, 2.76),
         fran=((2.12, -0.56, 1.30), (-0.17, 1.85, 0.95)),
         till=((2.05, -0.45, 1.28), (-0.10, 1.85, 0.95))),
    # Från soffan: tv:n och lampan, flaskorna och chipsen mjuka nederst.
    # Utvisningen, lampan blir grönare, och 1–1: han far upp.
    dict(namn="k_soffan", start=11.5, slut=20.0, plats="rum", klocka=("20:12", "20:22"),
         lins=40, bland=4.0, mjuk=True, hopp=[(5.5, True)],
         fran=(OGA, (1.02, 1.88, 0.78)),
         till=((-0.39, -1.21, 1.06), (1.00, 1.88, 0.78))),
    # Lampan från sidan med väggen bakom: fyrverkeriet klingar av.
    dict(namn="k_lampan", start=20.0, slut=24.0, plats="rum", klocka=("20:23", "20:23"),
         lins=50, bland=2.8, fyll=9.0, mjuk=True,
         fran=((0.25, 0.75, 0.80), (1.08, 1.90, 0.60)),
         till=((0.32, 0.85, 0.78), (1.06, 1.90, 0.60))),
    # Tillbaka i soffan: blicken från bordet, chipsen och ölen, upp till tv:n.
    dict(namn="k_paus", start=24.0, slut=27.0, plats="rum", klocka=("20:41", "20:41"),
         lins=35, bland=3.2, mjuk=True,
         fran=((-0.42, -1.30, 1.03), (0.20, 0.10, 0.36)),
         till=((-0.41, -1.27, 1.05), (0.45, 1.88, 0.76))),
    # Slutminuterna: han lutar sig fram mot tv:n, lampan slår med hjärtslaget.
    dict(namn="k_slutspurt", start=27.0, slut=33.0, plats="rum", klocka=("21:02", "21:04"),
         lins=42, bland=3.2, mjuk=True,
         fran=(OGA, (1.00, 1.88, 0.76)),
         till=(FRAMAT, (1.00, 1.88, 0.72))),
    # Lampan nära, lågt från vänster, hjärtslaget; tv:n utanför bild.
    dict(namn="k_fyrverkeri", start=33.0, slut=35.7, plats="rum", klocka=("21:04", "21:04"),
         lins=50, bland=2.0, fyll=5.0, mjuk=True,
         fran=((0.42, 1.22, 0.60), (0.88, 1.92, 0.62)),
         till=((0.46, 1.30, 0.60), (0.88, 1.92, 0.62))),
    # 2–1: framåtlutad i tystnaden, han far upp och jublar på stället genom
    # slutsignalen, och sjunker sedan tillbaka nöjd medan lampan dansar.
    # Samma tagning hela vägen: kameran går aldrig fram mot lampan.
    dict(namn="k_avgorande", start=35.7, slut=47.0, plats="rum", klocka=("21:05", "21:07"),
         lins=42, bland=3.2, mjuk=True, hopp=[(0.3, 8.3)],
         fran=(FRAMAT, (1.00, 1.88, 0.72)),
         till=((-0.35, -0.93, 0.99), (1.00, 1.88, 0.72))),
    # Efteråt: kvar i soffan, han lutar sig bakåt; rummet, tv:n och lampan.
    dict(namn="k_efter", start=47.0, slut=52.0, plats="rum", klocka=("21:09", "21:10"),
         lins=30, bland=4.0, mjuk=True,
         fran=((-0.41, -1.27, 1.05), (0.80, 1.88, 0.76)),
         till=((-0.43, -1.36, 1.02), (0.78, 1.88, 0.76))),
    # Slutbilden: lampan ensam, stor, under titeln.
    dict(namn="k_slut", start=52.0, slut=LANGD_S, plats="rum", klocka=("21:12", "21:12"),
         lins=70, bland=4.0, exponering=-0.6, fyll=9.0, mjuk=True, skift=0.22,
         fran=(_lampa(560, -2800, 900), _lampa(0, 42, 200)),
         till=(_lampa(420, -2050, 700), _lampa(0, 42, 170))),
]

# Ingen person i bild (personen.py används inte).
PERSON = False

# Det som flyttar sig: kudden med märket flyger ner på golvet vid 2–1.
KUDDEN_FALLER = AVGORANDE + 0.4

# Grannarna ser samma match på strömmar som ligger lite efter vår.
GRANNAR = [
    dict(vaning=3, fonster=2, fordrojning_s=0.7),
    dict(vaning=1, fonster=1, fordrojning_s=1.2),
    dict(vaning=4, fonster=4, fordrojning_s=1.6),
    dict(vaning=2, fonster=5, fordrojning_s=2.1),
    dict(vaning=1, fonster=6, fordrojning_s=2.5),
    dict(vaning=3, fonster=7, fordrojning_s=3.0),
]

# Renderingen: kvällen är mörk, så bruströskeln ligger lägre än i Matchdag.
KVALITET = {
    "skiss": dict(res=(640, 360), sampel=16, brus=0.08),
    "utkast": dict(res=(960, 540), sampel=48, brus=0.05),
    "film": dict(res=(1920, 1080), sampel=26, brus=0.05),
    "final": dict(res=(1920, 1080), sampel=64, brus=0.025),
}


# Kvällen exponeras som en kamera i ett skumt rum: ljusare än Matchdags
# kvällsbilder, så att rummet syns och inte bara tv:n.
EXPONERING = 1.0


def skriv_over(M):
    for t in TAGNINGAR:
        if "bana" in t:
            t["fran"], t["till"] = t["bana"][0][1:], t["bana"][-1][1:]
        t["exponering"] = t.get("exponering", 0.0) + EXPONERING
    M.LANGD_S = LANGD_S
    M.START_S = 0.0
    M.LJUS = LJUS
    M.TAGNINGAR = TAGNINGAR
    M.GRANNAR = GRANNAR
    # Matchen är slut och tv:n släckt när slutbilden kommer.
    M.TV = [(0.0, "spel"), (52.0, "av")]
    # Taklampan är släckt, fönsterlampan och adventsstjärnan lyser.
    M.BELYSNING = {"tak": [(0.0, 0.0)], "fonsterlampa": [(0.0, 0.8)]}
    # Matchdags rekvisita står som den gör under matchen; hemmet.py tar bort
    # det kvällen inte behöver.
    M.REKVISITA = {sak: [(0.0, _vid(lst, 50.0))] for sak, lst in M.REKVISITA.items()}


def _vid(lst, t):
    v = lst[0][1]
    for s, x in lst:
        if s <= t:
            v = x
    return v


# ── Lägena som Matchdag inte har ─────────────────────────────────────────────
def lagg_till_lagen(ljusspar):
    """Sucken vid motståndarmål och powerplayets gröna ton, efter
    applySigh() och tintGreen() i src/leds.cpp."""
    L = ljusspar.Lampa
    SIGH_MS = 4000

    def draw_suck(self, p, dt, t_in, t_len):
        self.draw_live(p, dt, t_in, t_len)
        a = t_in * 1000
        if a < 400:
            m = ljusspar.lerp(1, 0.05, a / 400)
        elif a < SIGH_MS:
            m = ljusspar.lerp(0.05, 1, ljusspar.smooth((a - 400) / (SIGH_MS - 400)))
        else:
            m = 1.0
        self.leds = [[v * m for v in c] for c in self.leds]

    def draw_pp(self, p, dt, t_in, t_len):
        # Andetaget går lite fortare i powerplay (PP_SPEED_ONE 1,25).
        self.ms += int(dt * 1000 * 0.25)
        self.draw_live(p, dt, t_in, t_len)
        andel = p.get("andel", 0.30)
        t = self.ms / 40
        ut = []
        for i, c in enumerate(self.leds):
            v = max(c)
            n = self.brus(i * 40 + 5000, t) / 255
            k = ljusspar.clamp(andel * (0.55 + 0.9 * n))
            g = ljusspar.lov_green(v)
            ut.append([c[j] + (g[j] - c[j]) * k for j in range(3)])
        self.leds = ut

    L.draw_suck = draw_suck
    L.draw_pp = draw_pp
