"""
Manus för "Matchdag" — allt som bestämmer filmen, på sekunden.

En matchdag i mellandagarna — onsdag 30 december 2026 — hemma hos en Björklövenfan i Umeå. Löven är
tillbaka i SHL efter 25 år, och ikväll klockan 19.00 är det derby mot
Skellefteå AIK — säsongens andra på hemmais; det första förlorades i
oktober, så det här är revanschen. Löven vann sin senaste
match, så filmen börjar och slutar med lampans gröna kometer: från en vinst
till nästa. Ingen människa syns, men någon bor där och har just gått ur bild.

Spåren som löper parallellt:

  LJUS        vad lampan gör, läge för läge som i firmwaren. Räknas fram av
              tools/produktfilm/ljusspar.py.
  TAGNINGAR   kamerorna. Varje tagning har en plats, ett klockslag i
              berättelsen och en rörelse från `fran` till `till`.
  TV          vad tv:n visar: sändningen renderas som en egen scen.
  RESULTAT, MATCHKLOCKA   tv-grafiken.
  REKVISITA   var sakerna i lägenheten är. Ett tillstånd gäller tills nästa,
              så det som flyttas mellan klippen flyttas bara här.
  BELYSNING   rummets egna lampor (taklampan, fönsterlampan).
  FANSAKER    klubbprylarna i lägenheten, efter vad som säljs säsongen 26/27.
  GRANNAR     fönstren i huset som också har en LövGlöd.
  TEXTER, MUSIK

Koordinater i meter i lägenhetens system: origo på golvet mitt i
vardagsrummet, x åt höger sett från fönstret, y in mot tv-väggen (norr), z
upp. Fönsterväggen ligger på y = −2,1 (söder, mot gatan), tv-väggen på
y = +2,1. Köket ligger genom dörröppningen i östra väggen (x > 2,5).
Gatan är en våning ner: marken ligger på z = −3,1.

Lampan står på tv-bänken till höger om tv:n, framsidan mot rummet (−y).
lampa(x, y, z) räknar om millimeter i lampans eget system (samma som i
produktfilmens manus) till rummets meter, så att närbilderna kan skrivas
som i produktfilmen.
"""

import math

FPS = 30
# Alla tider i manuset är berättelsens, och berättelsen följer låten från
# dess början. Låten är 86,8 s och klingar ut till −30 dB vid 85,5;
# berättelsen slutar i svart på 86,0.
LANGD_S = 86.0
# Filmen börjar 16,0 s in i låten och berättelsen, två takter före slaget på
# 18,0 där första klippet ligger. Dagen fram till matchen blir en kort
# montage; allt från 18.45 (30,1 s) ligger kvar där det låg. Rutorna numreras
# från berättelsens början, så filmen är rutorna forsta_ruta()–antal_rutor():
# 70 s, 2 100 rutor.
START_S = 16.0


def antal_rutor() -> int:
    """Sista rutans nummer."""
    return round(LANGD_S * FPS)


def forsta_ruta() -> int:
    return round(START_S * FPS) + 1


# ── Platser ──────────────────────────────────────────────────────────────────
# Lampans fot (sockelns front, mitt) står här på tv-bänken.
LAMPA_POS = (0.85, 1.88, 0.46)
TV_MITT = (0.0, 1.97, 0.93)          # 55 tum, 1,22 × 0,69 m
KLOCKA_POS = (-1.55, 2.08, 1.86)     # väggklockan, vänster om tv:n
KYL_SCHEMA = (3.95, 1.495, 1.42)      # spelschemat på kylskåpsdörren
STROMBRYTARE = (2.49, -0.08, 1.10)   # vid köksdörren


def lampa(x, y, z):
    """Millimeter i lampans system → meter i rummet."""
    return (LAMPA_POS[0] + x / 1000, LAMPA_POS[1] + y / 1000, LAMPA_POS[2] + z / 1000)


# ── Ljuset ───────────────────────────────────────────────────────────────────
# Musiken (euphoric-drop-2) går i 120 bpm med takter om 2 s på jämna
# sekunder. Uppmätta slag: 8,0 · 18,0 · 22,1 · 26,1 · 30,1 · 38,2 · 46,0, och
# dropet på 58,05. Klippen ligger på dem.
#
# (start i sekunder, läge, parametrar). Ett läge gäller tills nästa börjar.
# `tona_s` tonar över från läget före, som firmwaren gör (IDLE_XFADE_MS 2,5 s).
LJUS = [
    (0.0,   "vann",        {}),                             # gröna kometer sedan förra vinsten
    (30.6,  "live",        {"tona_s": 2.5}),                # 18.45, matchfönstret öppnar
    (38.0,  "intag_block", {}),                             # intåget, blocken byter på takterna
    (44.0,  "intag_linje", {}),                             # linjen växer från mitten
    (46.0,  "live",        {}),                             # nedsläpp
    (52.0,  "hjarta",      {"fran": 0.55, "till": 1.0}),    # 2–2, sista minuterna
    (57.5,  "av",          {}),                             # andhämtningen
    (58.05, "mal",         {"vikt": 255, "strobe_s": 2.5}), # 3–2. Dropet.
    (66.0,  "dans",        {}),                             # slutsignal
    (73.0,  "seger",       {}),                             # dansen har tonat över i segerläget
    (76.0,  "vann",        {}),                             # natt: kometerna igen, till nästa match
]


# ── Tiden i berättelsen ──────────────────────────────────────────────────────
# Umeå, 63,83° N 20,26° Ö, onsdag 30 december, svensk normaltid (UTC+1).
# Årets mörkaste vecka: solen går upp kvart i tio och ner tjugo i två, och
# står som högst 2,9° över horisonten, kl. 11.35 — rakt i söder, rakt in
# genom vardagsrumsfönstret, och lågt nog att lysa långt in i rummet.
LAT, LON, DAG_PA_ARET = 63.826, 20.263, 364


def timmar(klockslag: str) -> float:
    h, m = klockslag.split(":")
    return int(h) + int(m) / 60


def solen(h: float):
    """(höjd, azimut) i grader för klockslaget h (timmar, lokal tid).
    Azimut medsols från norr. NOAA:s förenklade formler, ±0,5°."""
    g = 2 * math.pi / 365 * (DAG_PA_ARET - 1 + (h - 1 - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dekl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g)
            - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
            - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    soltid = h * 60 + eqt + 4 * LON - 60
    vinkel = math.radians(soltid / 4 - 180)
    lat = math.radians(LAT)
    cos_z = math.sin(lat) * math.sin(dekl) + math.cos(lat) * math.cos(dekl) * math.cos(vinkel)
    zen = math.acos(max(-1.0, min(1.0, cos_z)))
    az = math.degrees(math.atan2(math.sin(vinkel),
                                 math.cos(vinkel) * math.sin(lat) - math.tan(dekl) * math.cos(lat))) + 180
    return 90 - math.degrees(zen), az % 360


# ── Tagningarna ──────────────────────────────────────────────────────────────
# `plats` väljer vad som byggs och syns: "ute" (huset från gatan, med
# lägenheten bakom fönstret), "rum", "kok". `klocka` är klockslaget i
# berättelsen vid tagningens början och slut; solen, himlen och väggklockan
# följer det. `fran`/`till` = (kamerans position, punkten den tittar på).
# `lins` i mm, `bland` bländartal. `fokus` = (från, till) i meter från
# kameran, annars ligger skärpan där kameran tittar; `fokus_tid` är när
# skärpan flyttar sig, i sekunder in i tagningen. `stilla` = låst kamera
# (tidsförloppet, hoppklippen) — då gäller bara `fran`. `exponering` i steg
# (EV) lyfter eller sänker bilden för just den tagningen.
TAGNINGAR = [
    # Akt 1: morgon, fortfarande glitter efter förra vinsten. Dagen går i
    # takt med låten, ett klipp per takt (2 s): huset, lampans gröna kometer
    # genom rutan, schemat på kylskåpet, och dagen som går.
    dict(namn="huset", start=16.0, slut=18.0, plats="ute", klocka=("07:30", "07:30"),
         lins=50, bland=4,
         fran=((-7.5, -24.0, -1.4), (-0.3, -2.2, 0.9)),
         till=((-5.6, -19.5, -1.0), (-0.3, -2.2, 1.0))),
    dict(namn="genom_rutan", start=18.0, slut=20.05, plats="ute", klocka=("07:34", "07:34"),
         lins=40, bland=2.8, fokus=(0.55, 4.6), fokus_tid=(0.2, 1.3),
         fran=((0.02, -2.80, 1.30), (0.80, 1.85, 0.72)),
         till=((0.05, -2.66, 1.29), (0.81, 1.85, 0.71))),
    dict(namn="kylskapet", start=20.05, slut=22.1, plats="kok", klocka=("07:41", "07:41"),
         lins=85, bland=2.2, fokus=(0.38, 0.52), fokus_tid=(0.3, 1.2),
         fran=((3.86, 1.02, 1.50), (3.93, 1.52, 1.47)),
         till=((3.88, 1.04, 1.48), (3.94, 1.52, 1.43))),

    # Akt 2: dagen går, från morgonmörker genom solen till skymningen, där
    # lampans glöd tar över rummet.
    dict(namn="tidsforlopp", start=22.1, slut=26.1, plats="rum", klocka=("08:50", "15:00"),
         lins=22, bland=8, stilla=True, exponering=0.5,
         fran=((-2.15, -1.80, 1.62), (0.25, 1.70, 0.85))),
    dict(namn="forberedelse_1", start=26.1, slut=28.1, plats="rum", klocka=("17:52", "17:52"),
         lins=28, bland=5.6, stilla=True,
         fran=((1.75, -1.35, 1.32), (-1.05, 0.55, 0.75))),
    dict(namn="forberedelse_2", start=28.1, slut=30.1, plats="rum", klocka=("18:31", "18:31"),
         lins=28, bland=5.6, stilla=True,
         fran=((1.75, -1.35, 1.32), (-1.05, 0.55, 0.75))),
    dict(namn="matchfonstret", start=30.1, slut=34.0, plats="rum", klocka=("18:45", "18:47"),
         lins=50, bland=4,
         fran=((0.30, 0.55, 0.98), lampa(0, 40, 150)),
         till=((0.38, 0.85, 0.94), lampa(0, 40, 140))),
    # Hela rummet med lamporna tända; på slaget 35,0 klickar taklampan och
    # fönsterlampan av, och kvar lyser tv:n och lampan.
    dict(namn="morkt_rum", start=34.0, slut=38.2, plats="rum", klocka=("18:51", "18:53"),
         lins=24, bland=5.6,
         fran=((2.25, -1.55, 1.62), (-0.15, 1.20, 0.90)),
         till=((2.10, -1.40, 1.58), (-0.05, 1.30, 0.90))),

    # Akt 3: intåget.
    dict(namn="intag_bred", start=38.2, slut=42.0, plats="rum", klocka=("18:57", "18:58"),
         lins=24, bland=5.6,
         fran=((-0.40, -1.75, 1.48), (0.30, 1.90, 0.95)),
         till=((-0.30, -1.45, 1.42), (0.30, 1.90, 0.95))),
    dict(namn="intag_tvatt", start=42.0, slut=44.0, plats="rum", klocka=("18:59", "18:59"),
         lins=35, bland=8,
         fran=((0.30, -0.15, 1.05), (0.45, 1.98, 0.88)),
         till=((0.32, 0.08, 1.03), (0.45, 1.98, 0.88))),
    dict(namn="intag_linje", start=44.0, slut=46.0, plats="rum", klocka=("18:59", "19:00"),
         lins=60, bland=8, exponering=-1.3, fyll=6.0,
         fran=(lampa(0, -1050, 135), lampa(0, 42, 150)),
         till=(lampa(0, -950, 135), lampa(0, 42, 150))),

    # Akt 4: matchen.
    # Lågt bakom soffbordet: chipsskålen skarp i förgrunden, skärpan går
    # till tv:n och lampan när pucken släpps.
    dict(namn="nedslapp", start=46.0, slut=52.0, plats="rum", klocka=("19:00", "19:01"),
         lins=35, bland=2.0, fokus=(0.61, 2.58), fokus_tid=(0.5, 1.6),
         fran=((0.66, -0.50, 0.60), (0.25, 1.60, 0.60)),
         till=((0.62, -0.38, 0.60), (0.25, 1.60, 0.60))),
    dict(namn="stallningen", start=52.0, slut=54.0, plats="rum", klocka=("21:13", "21:13"),
         lins=85, bland=4,
         fran=((-0.20, 0.10, 1.08), (-0.25, 1.98, 1.20)),
         till=((-0.18, 0.25, 1.08), (-0.25, 1.98, 1.20))),
    dict(namn="klocka_slut", start=54.0, slut=56.0, plats="rum", klocka=("21:14", "21:14"),
         lins=85, bland=2.8, stilla=True,
         fran=((-1.30, 1.10, 1.70), KLOCKA_POS)),
    dict(namn="hjartat", start=56.0, slut=57.5, plats="rum", klocka=("21:15", "21:15"),
         lins=60, bland=8, exponering=-1.3, fyll=8.0,
         fran=(lampa(-230, -980, 210), lampa(0, 42, 140)),
         till=(lampa(-180, -880, 200), lampa(0, 42, 140))),
    dict(namn="andhamtning", start=57.5, slut=58.05, plats="rum", klocka=("21:15", "21:15"),
         lins=28, bland=5.6, stilla=True,
         fran=((0.40, -1.30, 1.12), (0.35, 1.95, 0.90))),

    # Akt 5: MÅL. Dropet slår in på lampan: närbild, tv:n med målet mjuk
    # bakom. Sedan hela rummet.
    dict(namn="malet_nara", start=58.05, slut=60.6, plats="rum", klocka=("21:15", "21:15"),
         lins=50, bland=2.0, exponering=-1.3, fyll=8.0, fokus=(1.045, 0.937),
         fran=(lampa(360, -980, 185), lampa(-230, 42, 175)),
         till=(lampa(320, -880, 180), lampa(-230, 42, 175))),
    dict(namn="malet", start=60.6, slut=62.0, plats="rum", klocka=("21:15", "21:15"),
         lins=28, bland=5.6, stilla=True,
         fran=((0.40, -1.30, 1.12), (0.35, 1.95, 0.90))),
    dict(namn="hela_huset", start=62.0, slut=66.0, plats="ute", klocka=("21:15", "21:16"),
         lins=35, bland=5.6,
         fran=((-3.5, -27.0, 1.2), (0.4, -2.3, 5.0)),
         till=((-2.5, -25.0, 1.3), (0.4, -2.3, 5.0))),
    # Slutresultatet på tv:n först, sedan drar skärpan till lampan som dansar
    # stor i förgrunden. Kameran glider åt vänster för djupets skull.
    dict(namn="dansen", start=66.0, slut=70.0, plats="rum", klocka=("21:17", "21:17"),
         lins=30, bland=2.8, exponering=-0.6, fyll=5.0,
         fokus=(1.55, 0.80), fokus_tid=(1.5, 2.4),
         fran=((1.06, 0.95, 0.63), (0.40, 1.95, 0.70)),
         till=((0.94, 1.03, 0.63), (0.40, 1.95, 0.70))),
    dict(namn="tva_muggar", start=70.0, slut=76.0, plats="rum", klocka=("21:31", "21:33"),
         lins=24, bland=5.6,
         fran=((1.85, -1.65, 1.72), (-0.10, 0.85, 0.55)),
         till=((1.55, -1.75, 1.60), (0.00, 0.95, 0.60))),

    # Akt 6: natt, tv:n av. Lampan har gröna kometer igen, till nästa match;
    # kameran glider in tills lövet står ensamt mitt i bild under titeln.
    dict(namn="hjalten", start=76.0, slut=LANGD_S, plats="rum", klocka=("23:48", "23:50"),
         lins=70, bland=4, exponering=-0.6, fyll=7.0, mjuk=True,
         fran=(lampa(-260, -2800, 230), lampa(-120, 42, 260)),
         till=(lampa(40, -1560, 130), lampa(0, 42, 195))),
]


# ── TV:n ─────────────────────────────────────────────────────────────────────
# (start, tagning). Sändningen renderas för sig (tv.py) och läggs på
# tv-panelen. Varje tagning är en kamera i arenan; koreografin för spelarna
# står i spelet.py, kamerorna i tv.py.
#   av               svart panel
#   uppvarmning      huvudkameran brett, lagen åker sina varv
#   uppvarmning_tat  tele från sargen på #87, publiken suddig bakom
#   uppvarmning_2    brett igen; ljuset går ner 37,6
#   intag            mörk arena från hörnet högt upp: sargen i grönt och guld
#                    i lampans takt, strålkastare, Björklöven ut ur båset
#   intag_grind      lågt på isen vid grinden, spelarna susar förbi
#   intag_sarg       längs sargen i isnivå, skärmarna byter grönt och guld
#   intag_linje      högt över mitten: grönt växer ut från mitten
#   tekning          nedsläppet, tele från sargen
#   spel, spel_2     huvudkameran följer pucken
#   folj_87          tele på #87 med pucken (tredje perioden, 2–2)
#   spel_3           huvudkameran
#   anfall           #87 går upp längs högerkanten och skjuter: mål 58,05,
#                    mållampan tänds i samma ruta som lampans strobe
#   jubel            handkamera vid kramen i hörnet
#   jubel_bred       brett, laget åker tillbaka
#   slutsignal       SLUT, laget samlas runt målvakten
#   hyllning         laget på rad mot hemmaklacken, klubborna i luften
TV = [
    (0.0, "av"),
    (30.1, "uppvarmning"),
    (33.3, "uppvarmning_tat"),
    (35.6, "uppvarmning_2"),
    (38.2, "intag"),
    (40.6, "intag_grind"),
    (42.0, "intag_sarg"),
    (44.0, "intag_linje"),
    (46.0, "tekning"),
    (47.5, "spel"),
    (50.0, "spel_2"),
    (52.0, "folj_87"),
    (54.0, "spel_3"),
    (56.0, "anfall"),
    (59.6, "jubel"),
    (62.0, "jubel_bred"),
    (66.0, "slutsignal"),
    (70.0, "hyllning"),
    (76.0, "av"),
]

# Ställningen: (från sekund, IFB, SKE). Lagen bara som namn och färger:
# Björklöven grönt, Skellefteå svart och gult. Inga loggor.
RESULTAT = [(0.0, 0, 0), (52.0, 2, 2), (58.05, 3, 2)]
# Matchklockan: (från sekund, period, kvar i perioden i sekunder). Går ner i
# realtid därifrån. Hoppet vid 52 är tiden som går mellan klippen i rummet
# (19:01 → 21:13).
MATCHKLOCKA = [(0.0, 1, 20 * 60), (46.6, 1, 20 * 60), (52.0, 3, 1 * 60 + 58)]
# Klockan står still före nedsläppet och efter målet (avblåst), slutsignalen
# visar SLUT.
KLOCKAN_GAR = [(46.6, 58.05)]
SLUTSIGNAL_S = 66.0


# ── Rekvisitan ───────────────────────────────────────────────────────────────
# {sak: [(från sekund, tillstånd), ...]}. Det som ändras mellan två klipp
# flyttas av ingen — det har bara flyttat sig.
REKVISITA = {
    # Morgonmuggen på fönsterbänken, ångar i genom_rutan.
    "morgonmugg":  [(0.0, "angar"), (22.8, "borta")],
    # Halv smörgås på soffbordet; försvinner i tidsförloppet.
    "smorgas":     [(0.0, "halv"), (23.2, "borta")],
    # Posten växer på tv-bänken medan solen går.
    "post":        [(0.0, 0), (22.6, 1), (23.3, 2), (24.0, 3), (24.7, 4)],
    # Hemmatröjan: på galgen på garderobsdörren, sedan över soffkarmen.
    "troja":       [(0.0, "galge"), (28.1, "soffa")],
    "chips":       [(0.0, "ingen"), (28.1, "skal"), (62.0, "valt")],
    "kudde":       [(0.0, "soffa"), (62.0, "golv")],
    # Två muggar på soffbordet: någon fick sällskap till derbyt.
    "kvallsmuggar": [(0.0, 0), (38.0, 2)],
    # Halsduken över soffryggen; i dansen ligger den på golvet.
    "halsduk":     [(0.0, "soffrygg"), (62.0, "golv")],
}

# ── Fansakerna ───────────────────────────────────────────────────────────────
# Modellerade i kod efter klubbshoppens sortiment säsongen 26/27
# (bjorklovenshopen.se, hösten 2026). Färgerna är varumärkets: grönt
# #124734 (stickat lite ljusare, #0E5A32), guld #FFD000 (stickat #F2C500),
# vitt. Sponsorytorna på tröjorna lämnas tomma; ingen Skellefteålogga
# någonstans. Märket på sakerna ritas från lampans egen kontur.
FANSAKER = {
    # Hemmatröjan 26/27: helgrön, guldkant i halsen, två breda guldränder
    # på överarmen, smal guldkant i ärmslut och nederkant. Märket stort mitt
    # på bröstet, guldkontur på grönt. Nummer i guld på ryggen.
    "hemmatroja":  dict(nummer="87", plats="troja"),          # se REKVISITA
    # Bortatröjan 26/27 i ram på väggen ovanför soffan: vit, grön hals,
    # ärmränder grönt–guld–grönt, märket fyllt grönt med guldtext.
    "bortatroja":  dict(plats="vagg_soffa", ram="ek"),
    # Halsduken "För evigt för alltid": grön mitt med BJÖRKLÖVEN och
    # FÖR EVIGT FÖR ALLTID i guld, gula ändar med grönt märke, gula fransar.
    "halsduk":     dict(text=("BJÖRKLÖVEN", "FÖR EVIGT FÖR ALLTID")),  # se REKVISITA
    # Klassiska blockhalsduken, grönt och gult i 20 cm-block, på kroken i hallen.
    "blockhalsduk": dict(plats="hallkrok"),
    # Tofsmössan "grovstickad": grön, gul rand med BJÖRKLÖVEN, tofs i grönt
    # och gult. Ovanpå kängorna i hallen, bredvid klubban.
    "tofsmossa":   dict(plats="hall_kangor"),
    # Muggarna. Nr1: blank grön, guldmärke, ett guldband vid foten — det är
    # morgonmuggen. Kvällens andra mugg är emaljmuggen: grön, vit insida,
    # gul kant.
    "mugg_nr1":    dict(),
    "emaljmugg":   dict(),
    # Pucken med märket (fyllt grönt, guldkontur), signerad med tusch, i en
    # plastkub på hyllan. Bredvid: nallen i grön tröja.
    "puck":        dict(plats="hylla", signerad=True),
    "nalle":       dict(plats="hylla"),
    # Fleecefilten, ljusare grön med ett stort beskuret guldmärke, i soffhörnet.
    "filt":        dict(plats="soffhorn"),
    # Banderollen "VI ÄR TILLBAKA" på vår balkong — så syns vilket fönster som är
    # vårt redan i första bilden.
    "banderoll":   dict(text="VI ÄR TILLBAKA", plats="balkong"),
    # Ziphoodien "1970" över en köksstol.
    "hoodie":      dict(plats="kokstol"),
    # SM-guldet 1987 finns inte i shoppen: en egen inramad affisch,
    # "SM-GULD 1987", på väggen mot hallen.
    "smguld":      dict(text=("SM-GULD", "1987"), plats="vagg_hall"),
}

# Rummets egna lampor, styrka 0–1 över tiden, linjärt emellan. Taklampan
# tänds i skymningen och klickas av 35,0 — på ett slag, utan hand i bild.
# Fönsterlampan är den svenska vinterlampan i fönstret.
BELYSNING = {
    "tak":          [(0.0, 0.0), (26.0, 0.0), (26.03, 1.0), (35.0, 1.0), (35.03, 0.0)],
    "fonsterlampa": [(0.0, 0.8), (22.6, 0.8), (22.9, 0.0), (25.0, 0.0), (25.4, 0.8),
                     (35.0, 0.8), (35.03, 0.0), (76.0, 0.0), (76.5, 0.6)],
}


# ── Grannarna ────────────────────────────────────────────────────────────────
# Fönster i huset (våning 1–4, fönster 0–7 från vänster; vårt är våning 2,
# fönster 3) som också har en LövGlöd. De ser matchen på strömmar, som ligger
# flera sekunder efter tv:n, så målet når dem 4–7 s efter oss — och lampan,
# som väntar in sin ström, blixtrar när målet syns hos just dem. Ordningen
# går ungefär från vänster till höger, så blixtarna vandrar över fasaden i
# tagningen hela_huset (62–66 s).
GRANNAR = [
    dict(vaning=3, fonster=2, fordrojning_s=4.2),
    dict(vaning=1, fonster=1, fordrojning_s=4.8),
    dict(vaning=4, fonster=4, fordrojning_s=5.4),
    dict(vaning=2, fonster=5, fordrojning_s=6.0),
    dict(vaning=1, fonster=6, fordrojning_s=6.6),
    dict(vaning=3, fonster=7, fordrojning_s=7.2),
]
VART_FONSTER = dict(vaning=2, fonster=3)


# ── Texterna ─────────────────────────────────────────────────────────────────
# (start, slut, text, stil). Stilarna finns i bygg.py. "tid" är den lilla
# tidsstämpeln nere till vänster; bestäms slutgiltigt efter animatic.
TEXTER = [
    (16.4, 17.9, "07.30", "tid"),
    (30.4, 33.6, "18.45", "tid"),
    (38.4, 41.6, "18.57", "tid"),
    (80.8, 85.6, "LövGlöd", "logga"),
    (81.5, 85.6, "Glöden från läktaren, hemma hos dig.", "under"),
    (82.4, 85.6, "FÖLJER VARJE MATCH  ·  FIRAR VARJE MÅL", "rad"),
]

# Musiken spelas från början, oklippt. Före dropet finns ingen riktig tystnad
# i låten, så den görs: ner till tyst över 57,5–58,0, och dropet slår in med
# målet på 58,05.
MUSIK = dict(fil="musik/euphoric-drop-2.mp3", start_s=0.0, tona_ut_s=2.0,
             tysta=(57.5, 58.0, 58.05))

# Publiken på tv:n, ovanpå musiken: riktiga ishockeyarenor, inspelade på
# match (Freesound, CC0 — fria att använda utan namn). bygg.py laddar ner dem
# till ljud/, som inte checkas in.
#   start  sekund i berättelsen där ljudet börjar
#   fran   var i filen det börjar
#   db     styrka; musiken ligger runt −14 LUFS kring målet, −17 under intåget
#   in_s   toning in
#   ut     (börjar tona ut, tyst) i berättelsens sekunder
FREESOUND = "https://cdn.freesound.org/previews/"
JUBEL = [
    # Intåget: publiken i Joe Louis Arena (icmusic) när det växer, en bit
    # under musiken.
    dict(start=38.2, fil="freesound-icmusic-detroit-publik-268932.mp3",
         url=FREESOUND + "268/268932_40107-hq.mp3",
         fran=154.5, db=-9.0, in_s=0.8, ut=(45.4, 46.2)),
    # Målet: mållampans tuta och vrålet i Rogers Arena (SEF7). Tutan slår i
    # 3,60 s in i filen — i samma ruta som dropet.
    dict(start=58.05, fil="freesound-sef7-vancouver-mal-horn-702099.mp3",
         url=FREESOUND + "702/702099_15203576-hq.mp3",
         fran=3.58, db=-5.0, in_s=0.0, ut=(60.6, 63.6)),
    # Slutsignalen: tutan och jublet i Nassau Coliseum (the_toilet_guy).
    dict(start=66.0, fil="freesound-islanders-mal-580524.mp3",
         url=FREESOUND + "580/580524_1661348-hq.mp3",
         fran=4.9, db=-7.0, in_s=0.05, ut=(68.6, 71.0)),
]

TONA_IN_S = 0.6
TONA_UT_S = 1.2
