"""
Arenaklippet på tv:n i Matchdag-rummet: Visionite Arena-simuleringens
utvisning och powerplaymål (tools/visionite-arena/film/utvisning-och-mal.mp4)
spelas på tv:n i vardagsrummet en kväll, och lampan på tv-bänken följer
matchen: matchljus under spelet, strobe i samma ruta som pucken går in.

    ffmpeg -i ../visionite-arena/film/utvisning-och-mal.mp4 ut/tvrummet/tv/%04d.png
    blender -b --factory-startup -P tools/match-day-movie/tvrummet.py -- [flaggor]

    --kvalitet skiss|utkast|film|final   (utkast är standard)
    --stillbild 100,260      bara enstaka rutor (räknat i klippet, från 1)
    --ut <katalog>           vart rutorna skrivs (ut/tvrummet/rutor-<kvalitet>)

Rummet, lampan och ljuset är filmens (scen.py). Berättelsens klocka står på
kvällen: klippets första ruta är filmens ruta T0_RUTA (46,0 s, nedsläppet),
där taklampan och fönsterlampan är släckta så att bara tv:n och lampan lyser.
"""

import sys
from pathlib import Path

import bpy

HAR = Path(__file__).resolve().parent
sys.path.insert(0, str(HAR))
import bas  # noqa: E402
from bas import M  # noqa: E402
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("matchdag_scen", HAR / "scen.py")
scen = importlib.util.module_from_spec(_spec)  # bas har redan lånat produktfilmens scen.py som "scen"
_spec.loader.exec_module(scen)
import huset  # noqa: E402
import rummet  # noqa: E402

T0_S = 46.0
T0_RUTA = round(T0_S * bas.FPS) + 1
TV_DIR = HAR / "ut" / "tvrummet" / "tv"
N_KLIPP = len(list(TV_DIR.glob("*.png")))
MAL_S = 251 / bas.FPS          # pucken går in på klippets ruta 252

# Lampan under klippet. Powerplay är bara en ton i matchljuset i firmwaren,
# så utvisningen syns inte; målet gör det.
M.LJUS = [
    (0.0, "live", {}),
    (T0_S + MAL_S, "mal", {"vikt": 255}),
    (T0_S + MAL_S + 7.5, "live", {"tona_s": 2.5}),
]
# Rekvisitan står som under matchen; inget flyttas mitt i klippet.
for sak, lista in M.REKVISITA.items():
    M.REKVISITA[sak] = [x for x in lista if x[0] < T0_S]

# Tagningarna, i sekunder in i klippet: (start, lins, bländare, fokus m, från, till).
TAGNINGAR = [
    # Över soffan: hela väggen, tv:n och lampan, en långsam åkning in.
    (0.0, 24, 5.6, None, ((-0.40, -1.75, 1.48), (0.30, 1.90, 0.95)),
     ((-0.25, -1.40, 1.40), (0.30, 1.90, 0.95))),
    # Tv:n och lampan bredvid varandra när målet kommer.
    (7.4, 28, 5.6, None, ((0.40, -1.30, 1.12), (0.35, 1.95, 0.90)),
     ((0.42, -1.10, 1.10), (0.35, 1.95, 0.90))),
    # Lågt över soffbordet under reprisen, skärpan på tv:n.
    (15.2, 35, 4.0, None, ((0.66, -0.50, 0.66), (0.28, 1.80, 0.84)),
     ((0.60, -0.30, 0.66), (0.20, 1.80, 0.88))),
]


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = dict(kvalitet="utkast", stillbild=None, ut=None, spara=None)
    for i in range(0, len(a), 2):
        o[a[i].lstrip("-")] = a[i + 1]
    o["ut"] = o["ut"] or str(HAR / "ut" / "tvrummet" / f"rutor-{o['kvalitet']}")
    return o


def kameror():
    sc = bpy.context.scene
    slut = N_KLIPP / bas.FPS
    for i, (start, lins, bland, fokus, fran, till) in enumerate(TAGNINGAR):
        stopp = TAGNINGAR[i + 1][0] if i + 1 < len(TAGNINGAR) else slut
        f0 = T0_RUTA + round(start * bas.FPS)
        f1 = T0_RUTA + round(stopp * bas.FPS)
        cd = bpy.data.cameras.new(f"tvrum{i}")
        cd.lens, cd.sensor_width, cd.clip_start = lins, 36, 0.02
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = bland
        cam = bpy.data.objects.new(f"tvrum{i}", cd)
        mal = bpy.data.objects.new(f"tvrum{i}_mal", None)
        for o in (cam, mal):
            sc.collection.objects.link(o)
        c = cam.constraints.new("TRACK_TO")
        c.target, c.track_axis, c.up_axis = mal, "TRACK_NEGATIVE_Z", "UP_Y"
        for f, (pos, sikte) in ((f0, fran), (f1, till)):
            cam.location, mal.location = pos, sikte
            cam.keyframe_insert("location", frame=f)
            mal.keyframe_insert("location", frame=f)
        for o in (cam, mal):
            for fc in bas.fcurves(o):
                for kp in fc.keyframe_points:
                    kp.interpolation = "SINE"
                    kp.easing = "EASE_IN_OUT"
        if fokus:
            cd.dof.focus_distance = fokus
        else:
            # Skärpan på tv-skärmen.
            cd.dof.focus_object = bpy.data.objects["tv_skarm"]
        sc.timeline_markers.new(f"tvrum{i}", frame=f0).camera = cam
        if i == 0:
            sc.camera = cam


def tv_klippet():
    """Tv:n spelar klippet från dess första ruta på T0_RUTA."""
    img = bpy.data.images.load(str(TV_DIR / "0001.png"))
    img.source = "SEQUENCE"
    return img


def bygg():
    o = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = bas.FPS

    ljus_img, medel_img, arr = scen.ljusspar_bilder()
    scen.lampan(ljus_img, arr)
    ljus = rummet.bygg(tv_klippet())
    huset.bygg(medel_img, arr.shape[0])
    scen.himlen()
    scen.portaler()
    scen.belysning(ljus, True)
    scen.ljusurval()

    m = bpy.data.materials["tv_skarm"]
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE":
            n.image_user.frame_start = T0_RUTA
            n.image_user.frame_duration = N_KLIPP
            n.image_user.frame_offset = 0
    # Fyllkortet tänds bara i filmens närbilder av lampan; här är det av.
    fk = bpy.data.lights["fyllkort"]
    fk.animation_data_clear()
    fk.energy = 0.0

    kameror()
    q = scen.KVALITET[o["kvalitet"]]
    scen.kompositor(q["res"])
    scen.rendering(q, o["ut"])
    sc.view_settings.exposure = 0.0
    sc.frame_start, sc.frame_end = T0_RUTA, T0_RUTA + N_KLIPP - 1
    # Rutorna numreras som i klippet, 0001–0745.
    sc.render.filepath = str(Path(o["ut"]) / "tmp_####")

    if o["spara"]:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(o["spara"]).resolve()))

    rutor = ([int(x) for x in o["stillbild"].split(",")] if o["stillbild"]
             else range(1, N_KLIPP + 1))
    for k in rutor:
        ut = Path(o["ut"]) / f"{k:04d}.png"
        if ut.exists():
            continue
        sc.frame_set(T0_RUTA + k - 1)
        sc.render.filepath = str(ut)
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    bygg()
